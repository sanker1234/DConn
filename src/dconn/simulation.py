
import hashlib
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
