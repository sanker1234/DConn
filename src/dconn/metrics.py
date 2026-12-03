
from statistics import mean, median

import networkx as nx

from dconn.flooding import FloodResult
from dconn.observer import ObserverResult


def calculate_delivery_ratio(
    graph: nx.Graph,
    flood_result: FloodResult,
    ttl: int,
) -> float:
    """
    Calculate delivery ratio among nodes eligible for delivery.

    Eligible nodes are those within the configured TTL distance
    from the source.

    Delivery Ratio = Delivered Eligible Nodes / Eligible Nodes
    """

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if flood_result.source not in graph:
        raise ValueError("Source node does not exist in graph")

    eligible_nodes = set(
        nx.single_source_shortest_path_length(
            graph,
            flood_result.source,
            cutoff=ttl,
        ).keys()
    )

    if not eligible_nodes:
        return 0.0

    delivered = eligible_nodes.intersection(
        flood_result.delivered_nodes
    )

    return len(delivered) / len(eligible_nodes)


def calculate_latency_statistics(
    flood_result: FloodResult,
) -> dict:
    """
    Calculate delivery latency statistics.

    The source node is excluded because its delivery time is zero.
    Failed deliveries are not included in latency calculations.
    """

    latencies = [
        delivery_time
        for node, delivery_time in flood_result.delivery_times.items()
        if node != flood_result.source
    ]

    if not latencies:
        return {
            "delivered_messages": 0,
            "mean_latency": None,
            "median_latency": None,
            "p95_latency": None,
        }

    sorted_latencies = sorted(latencies)

    p95_index = max(
        0,
        int(0.95 * len(sorted_latencies) + 0.999999) - 1,
    )

    return {
        "delivered_messages": len(latencies),
        "mean_latency": mean(latencies),
        "median_latency": median(latencies),
        "p95_latency": sorted_latencies[p95_index],
    }


def calculate_communication_overhead(
    flood_result: FloodResult,
    packet_size_bytes: int | None = None,
) -> dict:
    """
    Calculate communication overhead.

    Transmission count is measured directly.
    Byte overhead is estimated only when packet size is supplied.
    """

    if packet_size_bytes is not None:
        if (
            not isinstance(packet_size_bytes, int)
            or isinstance(packet_size_bytes, bool)
            or packet_size_bytes < 0
        ):
            raise ValueError("Packet size must be a non-negative integer")

    transmission_count = len(flood_result.transmissions)

    estimated_bytes = None

    if packet_size_bytes is not None:
        estimated_bytes = transmission_count * packet_size_bytes

    return {
        "transmissions": transmission_count,
        "estimated_bytes": estimated_bytes,
    }


def calculate_graph_reconstruction_metrics(
    observer_result: ObserverResult,
    identity_to_node: dict[str, int],
    ground_truth_edges: set[tuple[int, int]],
) -> dict:
    """
    Compare observer-inferred communication edges against ground truth.

    Observer-visible identity pairs are translated into internal
    node pairs only by the evaluator, after observer inference.
    """

    inferred_edges = set()

    for first_id, second_id in observer_result.inferred_edges:

        if first_id not in identity_to_node:
            raise ValueError("Unknown observed identity")

        if second_id not in identity_to_node:
            raise ValueError("Unknown observed identity")

        first_node = identity_to_node[first_id]
        second_node = identity_to_node[second_id]

        if first_node != second_node:
            inferred_edges.add(
                tuple(sorted((first_node, second_node)))
            )

    actual_edges = {
        tuple(sorted(edge))
        for edge in ground_truth_edges
    }

    true_positives = len(inferred_edges & actual_edges)
    false_positives = len(inferred_edges - actual_edges)
    false_negatives = len(actual_edges - inferred_edges)

    precision_denominator = true_positives + false_positives
    recall_denominator = true_positives + false_negatives

    precision = (
        true_positives / precision_denominator
        if precision_denominator else 0.0
    )

    recall = (
        true_positives / recall_denominator
        if recall_denominator else 0.0
    )

    f1_score = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    union_size = len(inferred_edges | actual_edges)

    jaccard = (
        true_positives / union_size
        if union_size else 1.0
    )

    return {
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1_score": f1_score,
        "jaccard": jaccard,
    }


def calculate_direct_identifier_reuse(
    previous_identity_to_node: dict[str, int],
    current_identity_to_node: dict[str, int],
) -> dict:
    """
    Measure direct identifier reuse across two epochs.

    This measures identifier persistence only.
    It does NOT measure traffic-analysis or behavioural linkability.
    """

    previous_node_to_id = {
        node: identity
        for identity, node in previous_identity_to_node.items()
    }

    current_node_to_id = {
        node: identity
        for identity, node in current_identity_to_node.items()
    }

    common_nodes = (
        set(previous_node_to_id) & set(current_node_to_id)
    )

    reused = sum(
        previous_node_to_id[node] == current_node_to_id[node]
        for node in common_nodes
    )

    return {
        "common_nodes": len(common_nodes),
        "reused_identifiers": reused,
        "reuse_rate": (
            reused / len(common_nodes)
            if common_nodes else 0.0
        ),
    }
