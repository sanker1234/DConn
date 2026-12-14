
from dataclasses import dataclass, field
import random
import math

import networkx as nx
import simpy


@dataclass
class FloodResult:
    message_id: str
    source: int
    delivered_nodes: set[int] = field(default_factory=set)
    transmissions: list[dict] = field(default_factory=list)
    duplicate_drops: int = 0
    delivery_times: dict[int, float] = field(default_factory=dict)
    destination: int | None = None
    # Evaluator-only provenance & chronological journey trace. Never expose to Observer.
    first_arrival_parent: dict[int, int] = field(default_factory=dict)
    first_arrival_tree_edges: set[tuple[int, int]] = field(default_factory=set)
    journey_events: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class MessageScheduleItem:
    """Single message injection specification within a multi-message flood."""

    message_id: str
    source: int
    ttl: int
    start_time: float = 0.0


@dataclass
class MultiMessageFloodResult:
    """
    Aggregated results from executing multiple message floods on one SimPy clock.

    Evaluator-only provenance fields (`first_arrival_parent` and
    `first_arrival_tree_edges`) capture true runtime first-arrival links and
    must NEVER be exposed to passive-observer or attacker interfaces.
    """

    schedule: list[MessageScheduleItem]
    transmissions: list[dict] = field(default_factory=list)
    delivered_nodes: dict[str, set[int]] = field(default_factory=dict)
    delivery_times: dict[str, dict[int, float]] = field(default_factory=dict)
    duplicate_drops: dict[str, int] = field(default_factory=dict)
    total_duplicate_drops: int = 0

    # Evaluator-only ground-truth provenance. Never pass to observer APIs.
    first_arrival_parent: dict[str, dict[int, int]] = field(default_factory=dict)
    first_arrival_tree_edges: set[tuple[int, int]] = field(default_factory=set)


def _validate_timing_and_ttl(
    ttl: int,
    transmission_delay: float,
    timing_jitter: float,
    timing_seed: int,
) -> None:
    """Validate common TTL, delay, jitter, and timing seed constraints."""

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if (
        not isinstance(transmission_delay, (int, float))
        or isinstance(transmission_delay, bool)
        or not math.isfinite(transmission_delay)
        or transmission_delay < 0
    ):
        raise ValueError("transmission_delay must be a non-negative finite number")

    if (
        not isinstance(timing_jitter, (int, float))
        or isinstance(timing_jitter, bool)
        or not math.isfinite(timing_jitter)
        or timing_jitter < 0
    ):
        raise ValueError("timing_jitter must be a non-negative finite number")

    if timing_jitter > transmission_delay:
        raise ValueError("timing_jitter cannot exceed transmission_delay")

    if not isinstance(timing_seed, int) or isinstance(timing_seed, bool):
        raise ValueError("timing_seed must be an integer")


def compute_worst_case_flood_horizon(
    ttl: int,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
) -> float:
    """
    Compute the worst-case SimPy flood execution horizon from injection start.

    In SimPy flooding with budget `ttl`, up to `ttl` sequential hop timeouts
    occur before every forwarding/delivery process terminates, each bounded by
    `transmission_delay + timing_jitter`.
    """

    _validate_timing_and_ttl(ttl, transmission_delay, timing_jitter, 0)
    return float(ttl) * (float(transmission_delay) + float(timing_jitter))


def compute_non_overlapping_slot_stride(
    ttl: int,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    injection_jitter: float = 0.0,
    guard: float = 1.0,
) -> float:
    """
    Compute a slot stride guaranteeing zero temporal overlap across staggered floods.

    Satisfies: slot_stride >= ttl * (delay + jitter) + 2 * injection_jitter + guard.
    """

    if (
        not isinstance(injection_jitter, (int, float))
        or isinstance(injection_jitter, bool)
        or not math.isfinite(injection_jitter)
        or injection_jitter < 0
    ):
        raise ValueError("injection_jitter must be a non-negative finite number")

    if (
        not isinstance(guard, (int, float))
        or isinstance(guard, bool)
        or not math.isfinite(guard)
        or guard < 0
    ):
        raise ValueError("guard must be a non-negative finite number")

    horizon = compute_worst_case_flood_horizon(ttl, transmission_delay, timing_jitter)
    return horizon + 2.0 * float(injection_jitter) + float(guard)


def build_staggered_message_schedule(
    sources: list[int] | tuple[int, ...],
    ttl: int,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    slot_stride: float | None = None,
    injection_jitter: float = 0.0,
    injection_seed: int = 42,
    guard: float = 1.0,
    message_prefix: str = "msg",
) -> list[MessageScheduleItem]:
    """
    Build a deterministic staggered multi-message schedule.

    When `slot_stride` is omitted, uses `compute_non_overlapping_slot_stride()`
    so consecutive floods are guaranteed not to overlap in time.
    """

    if not isinstance(sources, (list, tuple)) or not sources:
        raise ValueError("sources must be a non-empty sequence of node IDs")

    if not isinstance(message_prefix, str) or not message_prefix:
        raise ValueError("message_prefix cannot be empty")

    if not isinstance(injection_seed, int) or isinstance(injection_seed, bool):
        raise ValueError("injection_seed must be an integer")

    if (
        not isinstance(injection_jitter, (int, float))
        or isinstance(injection_jitter, bool)
        or not math.isfinite(injection_jitter)
        or injection_jitter < 0
    ):
        raise ValueError("injection_jitter must be a non-negative finite number")

    resolved_stride = (
        compute_non_overlapping_slot_stride(
            ttl=ttl,
            transmission_delay=transmission_delay,
            timing_jitter=timing_jitter,
            injection_jitter=injection_jitter,
            guard=guard,
        )
        if slot_stride is None
        else float(slot_stride)
    )

    if not math.isfinite(resolved_stride) or resolved_stride < 0:
        raise ValueError("slot_stride must be a non-negative finite number")

    rng = random.Random(injection_seed)
    items: list[MessageScheduleItem] = []

    for index, source in enumerate(sources):
        if not isinstance(source, int) or isinstance(source, bool):
            raise ValueError("Each source must be an integer node ID")

        base_time = float(index) * resolved_stride
        offset = rng.uniform(-injection_jitter, injection_jitter) if injection_jitter > 0 else 0.0
        start_time = max(0.0, base_time + offset)

        items.append(
            MessageScheduleItem(
                message_id=f"{message_prefix}-{index}",
                source=source,
                ttl=ttl,
                start_time=start_time,
            )
        )

    return items


def simulate_flood(
    graph: nx.Graph,
    source: int,
    message_id: str,
    ttl: int,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
    destination: int | None = None,
) -> FloodResult:
    """
    Simulate basic message flooding in an undirected mesh.

    TTL represents the maximum number of forwarding hops.
    Each node processes a particular message only once.

    timing_jitter:
        Maximum absolute variation added to or subtracted from
        the base transmission delay.

    timing_seed:
        Seed used to make timing variation reproducible.
    """

    if source not in graph:
        raise ValueError("Source node does not exist in the graph")

    if destination is not None:
        if (
            not isinstance(destination, int)
            or isinstance(destination, bool)
            or destination not in graph
        ):
            raise ValueError("Destination node does not exist in the graph")

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if not message_id:
        raise ValueError("message_id cannot be empty")

    if (
        not isinstance(transmission_delay, (int, float))
        or isinstance(transmission_delay, bool)
        or not math.isfinite(transmission_delay)
        or transmission_delay < 0
    ):
        raise ValueError("transmission_delay must be a non-negative finite number")

    if (
        not isinstance(timing_jitter, (int, float))
        or isinstance(timing_jitter, bool)
        or not math.isfinite(timing_jitter)
        or timing_jitter < 0
    ):
        raise ValueError("timing_jitter must be a non-negative finite number")

    if timing_jitter > transmission_delay:
        raise ValueError(
            "timing_jitter cannot exceed transmission_delay"
        )

    if not isinstance(timing_seed, int) or isinstance(timing_seed, bool):
        raise ValueError("timing_seed must be an integer")

    env = simpy.Environment()
    rng = random.Random(timing_seed)

    result = FloodResult(
        message_id=message_id,
        source=source,
        destination=destination,
    )

    # Nodes that have already processed this message.
    seen = {source}

    result.delivered_nodes.add(source)
    result.delivery_times[source] = 0.0

    def _record_journey(
        *,
        event_type: str,
        node: int,
        sender: int,
        receiver: int | None,
        remaining_ttl: int,
    ) -> None:
        result.journey_events.append({
            "seq": len(result.journey_events) + 1,
            "event_type": event_type,
            "message_id": message_id,
            "node": node,
            "sender": sender,
            "receiver": receiver,
            "ttl": remaining_ttl,
            "time": env.now,
            "is_destination": destination is not None and (receiver == destination or node == destination),
        })

    if destination is not None and destination == source:
        _record_journey(
            event_type="delivery",
            node=source,
            sender=source,
            receiver=source,
            remaining_ttl=ttl,
        )

    def transmit(sender: int, receiver: int, remaining_ttl: int):
        result.transmissions.append({
            "message_id": message_id,
            "sender": sender,
            "receiver": receiver,
            "ttl": remaining_ttl,
            "time": env.now,
        })
        _record_journey(
            event_type="transmission",
            node=sender,
            sender=sender,
            receiver=receiver,
            remaining_ttl=remaining_ttl,
        )

        # Apply reproducible variation to the transmission delay.
        actual_delay = transmission_delay

        if timing_jitter > 0:
            actual_delay += rng.uniform(
                -timing_jitter,
                timing_jitter,
            )

        yield env.timeout(actual_delay)

        # Drop duplicate messages.
        if receiver in seen:
            result.duplicate_drops += 1
            _record_journey(
                event_type="suppression",
                node=receiver,
                sender=sender,
                receiver=receiver,
                remaining_ttl=remaining_ttl,
            )
            return

        seen.add(receiver)
        result.delivered_nodes.add(receiver)
        result.delivery_times[receiver] = env.now
        result.first_arrival_parent[receiver] = sender
        if sender != receiver:
            result.first_arrival_tree_edges.add(tuple(sorted((sender, receiver))))

        _record_journey(
            event_type="reception",
            node=receiver,
            sender=sender,
            receiver=receiver,
            remaining_ttl=remaining_ttl,
        )
        if destination is not None and receiver == destination:
            _record_journey(
                event_type="delivery",
                node=receiver,
                sender=sender,
                receiver=receiver,
                remaining_ttl=remaining_ttl,
            )

        # Stop forwarding when TTL reaches zero.
        if remaining_ttl <= 0:
            return

        for neighbour in sorted(graph.neighbors(receiver)):
            if neighbour != sender:
                _record_journey(
                    event_type="forwarding",
                    node=receiver,
                    sender=receiver,
                    receiver=neighbour,
                    remaining_ttl=remaining_ttl - 1,
                )
                env.process(
                    transmit(
                        receiver,
                        neighbour,
                        remaining_ttl - 1,
                    )
                )

    # The source broadcasts to its direct neighbours.
    if ttl > 0:
        for neighbour in sorted(graph.neighbors(source)):
            env.process(
                transmit(
                    source,
                    neighbour,
                    ttl - 1,
                )
            )

    env.run()

    return result


def simulate_multi_message_flood(
    graph: nx.Graph,
    schedule: list[MessageScheduleItem] | tuple[MessageScheduleItem, ...],
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
) -> MultiMessageFloodResult:
    """
    Simulate multiple independently identified message floods on one SimPy clock.

    Each scheduled message maintains its own duplicate-suppression `seen` set.
    Evaluator-only first-arrival provenance (`first_arrival_parent` and
    `first_arrival_tree_edges`) is recorded strictly when a receiver accepts
    its first copy of a message; duplicate drops are never recorded.
    """

    if not isinstance(schedule, (list, tuple)) or not schedule:
        raise ValueError("schedule must be a non-empty sequence of MessageScheduleItem")

    seen_message_ids: set[str] = set()
    validated_pairs: list[tuple[int, MessageScheduleItem]] = []

    for index, item in enumerate(schedule):
        if not isinstance(item, MessageScheduleItem):
            raise ValueError("Each schedule entry must be a MessageScheduleItem")

        if not isinstance(item.message_id, str) or not item.message_id:
            raise ValueError("message_id cannot be empty")

        if item.message_id in seen_message_ids:
            raise ValueError(f"Duplicate message_id in schedule: {item.message_id}")
        seen_message_ids.add(item.message_id)

        if item.source not in graph:
            raise ValueError("Source node does not exist in the graph")

        if (
            not isinstance(item.start_time, (int, float))
            or isinstance(item.start_time, bool)
            or not math.isfinite(item.start_time)
            or item.start_time < 0
        ):
            raise ValueError("start_time must be a non-negative finite number")

        _validate_timing_and_ttl(
            ttl=item.ttl,
            transmission_delay=transmission_delay,
            timing_jitter=timing_jitter,
            timing_seed=timing_seed,
        )
        validated_pairs.append((index, item))

    ordered_schedule = [
        item
        for _, item in sorted(
            validated_pairs,
            key=lambda pair: (float(pair[1].start_time), pair[0]),
        )
    ]

    env = simpy.Environment()
    rng = random.Random(timing_seed)

    result = MultiMessageFloodResult(schedule=ordered_schedule)
    seen_by_message: dict[str, set[int]] = {}

    for item in ordered_schedule:
        seen_by_message[item.message_id] = set()
        result.delivered_nodes[item.message_id] = set()
        result.delivery_times[item.message_id] = {}
        result.duplicate_drops[item.message_id] = 0
        result.first_arrival_parent[item.message_id] = {}

    def transmit(
        message_id: str,
        sender: int,
        receiver: int,
        remaining_ttl: int,
    ):
        result.transmissions.append({
            "message_id": message_id,
            "sender": sender,
            "receiver": receiver,
            "ttl": remaining_ttl,
            "time": env.now,
        })

        actual_delay = transmission_delay
        if timing_jitter > 0:
            actual_delay += rng.uniform(-timing_jitter, timing_jitter)

        yield env.timeout(actual_delay)

        seen = seen_by_message[message_id]

        # Drop duplicates without recording provenance.
        if receiver in seen:
            result.duplicate_drops[message_id] += 1
            result.total_duplicate_drops += 1
            return

        # Record evaluator-only provenance strictly on first acceptance.
        seen.add(receiver)
        result.delivered_nodes[message_id].add(receiver)
        result.delivery_times[message_id][receiver] = env.now
        result.first_arrival_parent[message_id][receiver] = sender
        if sender != receiver:
            result.first_arrival_tree_edges.add(tuple(sorted((sender, receiver))))

        if remaining_ttl <= 0:
            return

        for neighbour in sorted(graph.neighbors(receiver)):
            if neighbour != sender:
                env.process(
                    transmit(
                        message_id,
                        receiver,
                        neighbour,
                        remaining_ttl - 1,
                    )
                )

    def launch_message(item: MessageScheduleItem):
        seen_by_message[item.message_id].add(item.source)
        result.delivered_nodes[item.message_id].add(item.source)
        result.delivery_times[item.message_id][item.source] = env.now

        if item.ttl > 0:
            for neighbour in sorted(graph.neighbors(item.source)):
                env.process(
                    transmit(
                        item.message_id,
                        item.source,
                        neighbour,
                        item.ttl - 1,
                    )
                )

    def delayed_launch(item: MessageScheduleItem):
        yield env.timeout(float(item.start_time))
        launch_message(item)

    for item in ordered_schedule:
        if float(item.start_time) == 0.0:
            launch_message(item)
        else:
            env.process(delayed_launch(item))

    env.run()

    return result
