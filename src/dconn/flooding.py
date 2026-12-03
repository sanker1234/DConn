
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


def simulate_flood(
    graph: nx.Graph,
    source: int,
    message_id: str,
    ttl: int,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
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
    )

    # Nodes that have already processed this message.
    seen = {source}

    result.delivered_nodes.add(source)
    result.delivery_times[source] = 0.0

    def transmit(sender: int, receiver: int, remaining_ttl: int):
        result.transmissions.append({
            "message_id": message_id,
            "sender": sender,
            "receiver": receiver,
            "ttl": remaining_ttl,
            "time": env.now,
        })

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
            return

        seen.add(receiver)
        result.delivered_nodes.add(receiver)
        result.delivery_times[receiver] = env.now

        # Stop forwarding when TTL reaches zero.
        if remaining_ttl <= 0:
            return

        for neighbour in sorted(graph.neighbors(receiver)):
            if neighbour != sender:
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
