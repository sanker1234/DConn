
import hashlib
import random
from dataclasses import dataclass

import networkx as nx

from dconn.flooding import (
    FloodResult,
    MessageScheduleItem,
    MultiMessageFloodResult,
    build_staggered_message_schedule,
    simulate_flood,
    simulate_multi_message_flood,
)
from dconn.identity import generate_dynamic_identity
from dconn.neighbour_policy import create_announcement
from dconn.observer import observe_transmissions, ObserverResult


@dataclass
class PrivacySimulationResult:
    """Results from one privacy simulation experiment."""

    flood_result: FloodResult
    observer_result: ObserverResult
    observer_events: list[dict]
    announcements: list[dict]

    # Evaluator-only information. Never pass this to the observer.
    ground_truth_edges: set[tuple[int, int]]
    identity_to_node: dict[str, int]


def generate_simulation_secrets(
    graph: nx.Graph,
    seed: int = 42,
) -> dict[int, bytes]:
    """
    Generate reproducible per-node secrets.

    These are simulation-only keys, NOT production cryptographic keys.
    """

    secrets = {}

    for node in graph.nodes:
        key_material = f"DConn-simulation:{seed}:{node}".encode()
        secrets[node] = hashlib.sha256(key_material).digest()

    return secrets


def simulate_privacy_scenario(
    graph: nx.Graph,
    source: int,
    message_id: str,
    ttl: int,
    epoch: int,
    node_secrets: dict[int, bytes],
    dynamic_identity_enabled: bool = False,
    restricted_disclosure_enabled: bool = False,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
    destination: int | None = None,
) -> PrivacySimulationResult:
    """
    Run one DConn privacy experiment.

    The observer receives only:
    - Transmitting application identities and timestamps.
    - Presence announcements and disclosed neighbour lists.

    Internal node IDs, graph topology and evaluator mappings
    remain hidden from the observer.

    Timing variation is optional and reproducible through timing_seed.
    """

    if not isinstance(epoch, int) or isinstance(epoch, bool):
        raise ValueError("Epoch must be an integer")

    if not 0 <= epoch < 2**64:
        raise ValueError("Epoch must be between 0 and 2**64 - 1")

    if not isinstance(node_secrets, dict):
        raise ValueError("Node secrets must be provided as a dictionary")

    if set(node_secrets) != set(graph.nodes):
        raise ValueError("A secret must be provided for every graph node")

    # Run the internal network simulation.
    flood_result = simulate_flood(
        graph=graph,
        source=source,
        message_id=message_id,
        ttl=ttl,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        timing_seed=timing_seed,
        destination=destination,
    )

    # Generate the application identity visible for each node.
    node_to_visible_identity = {}

    for node in graph.nodes:
        if dynamic_identity_enabled:
            visible_id = generate_dynamic_identity(
                node_secrets[node],
                epoch,
            )
        else:
            visible_id = f"stable-node-{node}"

        node_to_visible_identity[node] = visible_id

    if len(set(node_to_visible_identity.values())) != graph.number_of_nodes():
        raise ValueError("Visible identity collision detected")

    # Build observer-visible transmission records.
    # Receiver identities are deliberately excluded.
    observer_events = []

    for event in flood_result.transmissions:
        sender_id = node_to_visible_identity[event["sender"]]

        observer_events.append({
            "sender": sender_id,
            "message_id": event["message_id"],
            "ttl": event["ttl"],
            "time": event["time"],
        })

    # Generate presence announcements.
    announcements = []

    # Evaluator-only identity mapping.
    identity_to_node = {
        identity: node
        for node, identity in node_to_visible_identity.items()
    }

    for node in sorted(graph.nodes):
        visible_id = node_to_visible_identity[node]

        if restricted_disclosure_enabled:
            raw_announcement = create_announcement(
                node_secrets[node],
                epoch,
            )

            announcement_id = raw_announcement["announcement_id"]

            announcement = {
                "identity": announcement_id,
                "announcement_id": announcement_id,
                "epoch": raw_announcement["epoch"],
                "protocol_version": raw_announcement["protocol_version"],
            }

            # The evaluator can map this token after observation.
            identity_to_node[announcement_id] = node

        else:
            neighbour_identities = [
                node_to_visible_identity[neighbour]
                for neighbour in sorted(graph.neighbors(node))
            ]

            announcement = {
                "identity": visible_id,
                "neighbours": neighbour_identities,
                "epoch": epoch,
            }

        announcements.append(announcement)

    # The observer receives only public observations.
    observer_result = observe_transmissions(
        observer_events,
        announcements,
    )

    # Ground truth is retained separately for evaluation.
    ground_truth_edges = {
        tuple(sorted(edge))
        for edge in graph.edges()
    }

    return PrivacySimulationResult(
        flood_result=flood_result,
        observer_result=observer_result,
        observer_events=observer_events,
        announcements=announcements,
        ground_truth_edges=ground_truth_edges,
        identity_to_node=identity_to_node,
    )


@dataclass
class WorkloadSimulationResult:
    """Results from one multi-message epoch privacy simulation."""

    flood_result: MultiMessageFloodResult
    observer_result: ObserverResult
    observer_events: list[dict]
    announcements: list[dict]

    # Evaluator-only information. Never pass to observer or correlation attackers.
    ground_truth_edges: set[tuple[int, int]]
    identity_to_node: dict[str, int]
    first_arrival_parent: dict[str, dict[int, int]]
    first_arrival_tree_edges: set[tuple[int, int]]


def generate_epoch_sources(
    graph: nx.Graph,
    num_messages: int,
    epoch: int,
    workload_seed: int = 2000,
    stationary_schedule: bool = True,
) -> list[int]:
    """
    Select deterministic originating source nodes for an epoch's messages.

    When `stationary_schedule=True`, the identical source sequence is returned
    across all epochs for fixed `(graph, num_messages, workload_seed)`.
    When `stationary_schedule=False`, **source selection only** varies
    deterministically per epoch (`workload_seed + epoch`), while `num_messages`
    and `ttl` remain fixed; downstream positional burst matching across varying
    sources may align unrelated bursts accidentally.
    """

    if not isinstance(num_messages, int) or isinstance(num_messages, bool) or num_messages < 1:
        raise ValueError("num_messages must be a positive integer")

    if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 0:
        raise ValueError("epoch must be a non-negative integer")

    if not isinstance(workload_seed, int) or isinstance(workload_seed, bool):
        raise ValueError("workload_seed must be an integer")

    nodes = sorted(graph.nodes)
    if not nodes:
        raise ValueError("Graph must contain at least one node")

    effective_seed = workload_seed if stationary_schedule else (workload_seed + epoch)
    rng = random.Random(effective_seed)

    if num_messages <= len(nodes):
        return rng.sample(nodes, num_messages)

    # Guarantee broad coverage before repeating nodes if num_messages > |V|.
    selected = rng.sample(nodes, len(nodes))
    while len(selected) < num_messages:
        selected.append(rng.choice(nodes))
    return selected


def generate_epoch_workload(
    graph: nx.Graph,
    num_messages: int,
    epoch: int,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    slot_stride: float | None = None,
    injection_jitter: float = 0.0,
    workload_seed: int = 2000,
    timing_seed: int = 1000,
    stationary_schedule: bool = True,
    guard: float = 1.0,
) -> list[MessageScheduleItem]:
    """
    Construct a deterministic staggered multi-message schedule for an epoch.

    When `stationary_schedule=True`, topology sources, `num_messages`, `ttl`,
    and nominal injection slots are held identical across epochs while timing
    variation uses `timing_seed + epoch`.
    When `stationary_schedule=False`, **source selection only** varies per epoch
    while `num_messages` and `ttl` remain fixed.
    """

    sources = generate_epoch_sources(
        graph=graph,
        num_messages=num_messages,
        epoch=epoch,
        workload_seed=workload_seed,
        stationary_schedule=stationary_schedule,
    )
    return build_staggered_message_schedule(
        sources=sources,
        ttl=ttl,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        slot_stride=slot_stride,
        injection_jitter=injection_jitter,
        injection_seed=timing_seed + epoch,
        guard=guard,
        message_prefix=f"dconn-workload-e{epoch}",
    )


def simulate_workload_scenario(
    graph: nx.Graph,
    schedule: list[MessageScheduleItem] | tuple[MessageScheduleItem, ...],
    epoch: int,
    node_secrets: dict[int, bytes],
    dynamic_identity_enabled: bool = False,
    restricted_disclosure_enabled: bool = False,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
) -> WorkloadSimulationResult:
    """
    Run one multi-message DConn privacy simulation for a single epoch.

    Preserves strict separation between observer-visible telemetry (`observer_events`,
    `announcements`) and evaluator-only ground truth (`ground_truth_edges`,
    `identity_to_node`, `first_arrival_parent`, `first_arrival_tree_edges`).
    """

    if not isinstance(epoch, int) or isinstance(epoch, bool):
        raise ValueError("Epoch must be an integer")

    if not 0 <= epoch < 2**64:
        raise ValueError("Epoch must be between 0 and 2**64 - 1")

    if not isinstance(node_secrets, dict) or set(node_secrets) != set(graph.nodes):
        raise ValueError("A secret must be provided for every graph node")

    flood_result = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        timing_seed=timing_seed,
    )

    node_to_visible_identity = {
        node: (
            generate_dynamic_identity(node_secrets[node], epoch)
            if dynamic_identity_enabled
            else f"stable-node-{node}"
        )
        for node in graph.nodes
    }

    if len(set(node_to_visible_identity.values())) != graph.number_of_nodes():
        raise ValueError("Visible identity collision detected")

    # Strip internal `receiver` and provenance fields strictly.
    observer_events = [
        {
            "sender": node_to_visible_identity[event["sender"]],
            "message_id": event["message_id"],
            "ttl": event["ttl"],
            "time": event["time"],
        }
        for event in flood_result.transmissions
    ]

    identity_to_node = {
        identity: node
        for node, identity in node_to_visible_identity.items()
    }

    announcements = []
    for node in sorted(graph.nodes):
        visible_id = node_to_visible_identity[node]
        if restricted_disclosure_enabled:
            raw_announcement = create_announcement(node_secrets[node], epoch)
            announcement_id = raw_announcement["announcement_id"]
            announcements.append({
                "identity": announcement_id,
                "announcement_id": announcement_id,
                "epoch": raw_announcement["epoch"],
                "protocol_version": raw_announcement["protocol_version"],
            })
            identity_to_node[announcement_id] = node
        else:
            announcements.append({
                "identity": visible_id,
                "neighbours": [
                    node_to_visible_identity[neighbour]
                    for neighbour in sorted(graph.neighbors(node))
                ],
                "epoch": epoch,
            })

    observer_result = observe_transmissions(observer_events, announcements)
    ground_truth_edges = {tuple(sorted(edge)) for edge in graph.edges()}

    return WorkloadSimulationResult(
        flood_result=flood_result,
        observer_result=observer_result,
        observer_events=observer_events,
        announcements=announcements,
        ground_truth_edges=ground_truth_edges,
        identity_to_node=identity_to_node,
        first_arrival_parent=flood_result.first_arrival_parent,
        first_arrival_tree_edges=flood_result.first_arrival_tree_edges,
    )
