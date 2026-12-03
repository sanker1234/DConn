
import hashlib
import hmac
from dataclasses import dataclass

import networkx as nx

from dconn.flooding import simulate_flood, FloodResult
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
    Generate reproducible per-node secrets for simulation experiments.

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
) -> PrivacySimulationResult:
    """
    Run one DConn privacy experiment.

    The internal flooding engine uses real simulation node IDs.
    Those IDs are replaced before transmission records reach
    the passive observer.

    The observer never receives the actual graph or node mapping.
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
    )

    # Create externally visible application identities.
    visible_identity_to_node = {}

    for node in graph.nodes:
        if dynamic_identity_enabled:
            visible_id = generate_dynamic_identity(
                node_secrets[node],
                epoch,
            )
        else:
            visible_id = f"stable-node-{node}"

        if visible_id in visible_identity_to_node:
            raise ValueError("Visible identity collision detected")

        visible_identity_to_node[visible_id] = node

    # Convert internal transmissions into observer-visible events.
    observer_events = []

    for event in flood_result.transmissions:
        sender_id = next(
            identity
            for identity, node in visible_identity_to_node.items()
            if node == event["sender"]
        )

        receiver_id = next(
            identity
            for identity, node in visible_identity_to_node.items()
            if node == event["receiver"]
        )

        observer_events.append({
            "message_id": event["message_id"],
            "sender": sender_id,
            "receiver": receiver_id,
            "ttl": event["ttl"],
            "time": event["time"],
        })

    # Generate presence announcements separately.
    announcements = []

    for node in sorted(graph.nodes):
        if restricted_disclosure_enabled:
            announcement = create_announcement(
                node_secrets[node],
                epoch,
            )
        else:
            # Baseline: expose stable node and neighbour information.
            announcement = {
                "node_id": node,
                "neighbours": sorted(graph.neighbors(node)),
                "epoch": epoch,
            }

        announcements.append(announcement)

    # The observer receives only externally visible transmission records.
    observer_result = observe_transmissions(observer_events)

    # Ground truth is retained separately for evaluation.
    ground_truth_edges = {
        tuple(sorted(edge))
        for edge in graph.edges()
    }

    identity_to_node = {
        identity: node
        for identity, node in visible_identity_to_node.items()
    }

    return PrivacySimulationResult(
        flood_result=flood_result,
        observer_result=observer_result,
        observer_events=observer_events,
        announcements=announcements,
        ground_truth_edges=ground_truth_edges,
        identity_to_node=identity_to_node,
    )
