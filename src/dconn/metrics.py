
from dataclasses import dataclass
from statistics import mean, median

import networkx as nx

from dconn.flooding import FloodResult
from dconn.observer import MultiEpochTTLPoolingResult, ObserverChain, ObserverResult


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


@dataclass(frozen=True)
class DualTargetTopologyEvaluation:
    """
    Separate evaluator-only scores for TTL-causality candidate edges.

    `first_arrival_forwarding_metrics` and `physical_graph_metrics` are kept
    strictly separate because duplicate-suppressed cross-edges and silent leaves
    prevent `first_arrival_tree_edges` from equaling `ground_truth_edges`.
    """

    first_arrival_forwarding_metrics: dict
    physical_graph_metrics: dict


def translate_candidate_edges_to_nodes(
    candidate_edges: set[tuple[str, str]],
    identity_to_node: dict[str, int],
) -> set[tuple[int, int]]:
    """
    Evaluator-only translation of visible-identity candidate edge pairs into
    undirected internal node pairs `(min(u, v), max(u, v))`.
    """

    if not isinstance(candidate_edges, set):
        raise ValueError("candidate_edges must be provided as a set")

    if not isinstance(identity_to_node, dict):
        raise ValueError("identity_to_node must be provided as a dictionary")

    translated: set[tuple[int, int]] = set()
    for first_id, second_id in candidate_edges:
        if first_id not in identity_to_node or second_id not in identity_to_node:
            raise ValueError("Unknown observed identity")

        first_node = identity_to_node[first_id]
        second_node = identity_to_node[second_id]
        if first_node != second_node:
            translated.add(tuple(sorted((first_node, second_node))))

    return translated


def _score_edge_sets(
    inferred_edges: set[tuple[int, int]],
    target_edges: set[tuple[int, int]],
    target_name: str,
) -> dict:
    """Score translated inferred node edges against a single reference edge set."""

    normalized_target = {tuple(sorted(edge)) for edge in target_edges}
    true_positives = len(inferred_edges & normalized_target)
    false_positives = len(inferred_edges - normalized_target)
    false_negatives = len(normalized_target - inferred_edges)

    precision_den = true_positives + false_positives
    recall_den = true_positives + false_negatives

    precision = true_positives / precision_den if precision_den else 0.0
    recall = true_positives / recall_den if recall_den else 0.0
    f1_score = (
        2.0 * precision * recall / (precision + recall)
        if (precision + recall) > 0.0
        else 0.0
    )

    union_size = len(inferred_edges | normalized_target)
    jaccard = true_positives / union_size if union_size else 1.0

    return {
        "target": target_name,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1_score": f1_score,
        "jaccard": jaccard,
        "inferred_edge_count": len(inferred_edges),
        "target_edge_count": len(normalized_target),
    }


def evaluate_ttl_candidate_topology(
    candidate_edges: set[tuple[str, str]],
    identity_to_node: dict[str, int],
    first_arrival_tree_edges: set[tuple[int, int]],
    ground_truth_edges: set[tuple[int, int]],
) -> DualTargetTopologyEvaluation:
    """
    Evaluate TTL-causality candidate links separately against:
    1. Evaluator-only `first_arrival_tree_edges` (causal forwarding links).
    2. Full physical `ground_truth_edges`.

    These two targets are never combined or treated as equivalent.
    """

    inferred_node_edges = translate_candidate_edges_to_nodes(
        candidate_edges=candidate_edges,
        identity_to_node=identity_to_node,
    )

    return DualTargetTopologyEvaluation(
        first_arrival_forwarding_metrics=_score_edge_sets(
            inferred_edges=inferred_node_edges,
            target_edges=first_arrival_tree_edges,
            target_name="first_arrival_forwarding_edges",
        ),
        physical_graph_metrics=_score_edge_sets(
            inferred_edges=inferred_node_edges,
            target_edges=ground_truth_edges,
            target_name="physical_graph_edges",
        ),
    )


# ---------------------------------------------------------------------------
# Stage 6 Additive Evaluator-Only Multi-Epoch Pooling & Safeguard Metrics
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainPurityDiagnostics:
    """Evaluator-only diagnostics quantifying false cross-epoch identity merges."""

    total_chains: int
    mean_chain_purity: float | None
    contaminated_chains: int
    chain_misattribution_rate: float | None
    distinct_true_nodes_per_chain: dict[str, int]
    mean_distinct_true_nodes_per_chain: float | None
    max_distinct_true_nodes_per_chain: int


@dataclass(frozen=True)
class PooledTopologyTargetMetrics:
    """Evaluator-only scoring for multi-epoch pooled candidate edges against one target."""

    target: str
    node_count: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    f1_score: float | None
    jaccard: float | None
    false_positive_rate: float | None
    inferred_edge_count: int
    target_edge_count: int
    non_target_pair_count: int


@dataclass(frozen=True)
class MultiEpochTTLEvaluationBundle:
    """Evaluator-only metrics bundle separated strictly from observer inference."""

    chain_diagnostics: ChainPurityDiagnostics
    physical_graph_metrics: PooledTopologyTargetMetrics
    first_arrival_forwarding_metrics: PooledTopologyTargetMetrics


@dataclass(frozen=True)
class OracleMultiEpochTTLEvaluation:
    """
    Evaluator-only upper bound (`oracle_upper_bound`) using true cross-epoch node
    correspondence (`identity_to_node`) to isolate linkage error from causal ambiguity.
    Must never be exposed to passive-observer code paths or API observer schemas.
    """

    diagnostic_label: str
    min_epoch_support: int
    pooled_edge_count: int
    mean_epoch_support: float | None
    mean_fractional_weight_sum: float | None
    mean_distinct_epoch_fractional_weight: float | None
    physical_graph_metrics: PooledTopologyTargetMetrics
    first_arrival_forwarding_metrics: PooledTopologyTargetMetrics


def evaluate_observer_chain_purity(
    chains: tuple[ObserverChain, ...] | list[ObserverChain],
    identity_to_node_by_epoch: dict[int, dict[str, int]],
) -> ChainPurityDiagnostics:
    """Compute post-hoc purity and contamination across observer-inferred chains."""
    if not chains:
        return ChainPurityDiagnostics(
            total_chains=0,
            mean_chain_purity=None,
            contaminated_chains=0,
            chain_misattribution_rate=None,
            distinct_true_nodes_per_chain={},
            mean_distinct_true_nodes_per_chain=None,
            max_distinct_true_nodes_per_chain=0,
        )

    purities: list[float] = []
    contaminated = 0
    distinct_counts: dict[str, int] = {}

    for chain in chains:
        node_freq: dict[int, int] = {}
        total_members = 0
        for ep, vis_id in chain.epoch_identities.items():
            if vis_id is None:
                continue
            ep_map = identity_to_node_by_epoch.get(ep, {})
            if vis_id not in ep_map:
                raise ValueError(f"Unknown observed identity ({ep}, {vis_id}) for chain {chain.chain_id}")
            true_node = ep_map[vis_id]
            node_freq[true_node] = node_freq.get(true_node, 0) + 1
            total_members += 1

        distinct_n = len(node_freq)
        distinct_counts[chain.chain_id] = distinct_n
        if distinct_n > 1:
            contaminated += 1
        if total_members > 0:
            purities.append(max(node_freq.values()) / total_members)

    total_chains = len(chains)
    mean_purity = (sum(purities) / len(purities)) if purities else None
    misattr_rate = contaminated / total_chains
    mean_distinct = sum(distinct_counts.values()) / total_chains
    max_distinct = max(distinct_counts.values())

    return ChainPurityDiagnostics(
        total_chains=total_chains,
        mean_chain_purity=mean_purity,
        contaminated_chains=contaminated,
        chain_misattribution_rate=misattr_rate,
        distinct_true_nodes_per_chain=distinct_counts,
        mean_distinct_true_nodes_per_chain=mean_distinct,
        max_distinct_true_nodes_per_chain=max_distinct,
    )


def evaluate_pooled_topology_target(
    inferred_node_edges: set[tuple[int, int]],
    target_edges: set[tuple[int, int]],
    *,
    node_count: int,
    target_name: str,
) -> PooledTopologyTargetMetrics:
    """
    Score translated undirected node edges against one target graph edge set,
    reporting explicit ``None`` whenever a denominator is zero.
    """
    if not isinstance(node_count, int) or isinstance(node_count, bool) or node_count < 2:
        raise ValueError("node_count must be an integer >= 2")

    normalized_inferred = {tuple(sorted((int(u), int(v)))) for u, v in inferred_node_edges if u != v}
    normalized_target = {tuple(sorted((int(u), int(v)))) for u, v in target_edges if u != v}

    tp = len(normalized_inferred & normalized_target)
    fp = len(normalized_inferred - normalized_target)
    fn = len(normalized_target - normalized_inferred)

    prec_den = tp + fp
    rec_den = tp + fn
    union_size = tp + fp + fn

    precision: float | None = (tp / prec_den) if prec_den > 0 else None
    recall: float | None = (tp / rec_den) if rec_den > 0 else None
    jaccard: float | None = (tp / union_size) if union_size > 0 else None

    if precision is not None and recall is not None:
        f1_score: float | None = (
            (2.0 * precision * recall / (precision + recall))
            if (precision + recall) > 0.0
            else 0.0
        )
    else:
        f1_score = None

    total_possible_pairs = (node_count * (node_count - 1)) // 2
    non_target_pairs = total_possible_pairs - len(normalized_target)
    fpr: float | None = (fp / non_target_pairs) if non_target_pairs > 0 else None

    return PooledTopologyTargetMetrics(
        target=target_name,
        node_count=node_count,
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=precision,
        recall=recall,
        f1_score=f1_score,
        jaccard=jaccard,
        false_positive_rate=fpr,
        inferred_edge_count=len(normalized_inferred),
        target_edge_count=len(normalized_target),
        non_target_pair_count=max(0, non_target_pairs),
    )


def evaluate_multi_epoch_ttl_pooling(
    pooling_result: MultiEpochTTLPoolingResult,
    *,
    identity_to_node_by_epoch: dict[int, dict[str, int]],
    first_arrival_tree_edges: set[tuple[int, int]],
    ground_truth_edges: set[tuple[int, int]],
    node_count: int,
) -> MultiEpochTTLEvaluationBundle:
    """
    Post-hoc evaluator scoring of observer-inferred multi-epoch TTL candidate edges.
    When an observer chain contains false identity merges (>1 true node), candidate
    edges touching that chain map across its realized true-node pairs cleanly.
    """
    chain_diag = evaluate_observer_chain_purity(
        chains=pooling_result.linkage.chains,
        identity_to_node_by_epoch=identity_to_node_by_epoch,
    )

    chain_to_nodes: dict[str, set[int]] = {}
    for chain in pooling_result.linkage.chains:
        nodes_set: set[int] = set()
        for ep, vis_id in chain.epoch_identities.items():
            if vis_id is not None:
                nodes_set.add(identity_to_node_by_epoch[ep][vis_id])
        chain_to_nodes[chain.chain_id] = nodes_set

    translated_edges: set[tuple[int, int]] = set()
    for chain_a, chain_b in pooling_result.candidate_chain_edges:
        for u in chain_to_nodes.get(chain_a, set()):
            for v in chain_to_nodes.get(chain_b, set()):
                if u != v:
                    translated_edges.add(tuple(sorted((u, v))))

    return MultiEpochTTLEvaluationBundle(
        chain_diagnostics=chain_diag,
        physical_graph_metrics=evaluate_pooled_topology_target(
            translated_edges,
            ground_truth_edges,
            node_count=node_count,
            target_name="physical_graph_edges",
        ),
        first_arrival_forwarding_metrics=evaluate_pooled_topology_target(
            translated_edges,
            first_arrival_tree_edges,
            node_count=node_count,
            target_name="first_arrival_forwarding_edges",
        ),
    )


def evaluate_oracle_multi_epoch_ttl_upper_bound(
    *,
    per_epoch_results: dict[int, object],
    identity_to_node_by_epoch: dict[int, dict[str, int]],
    first_arrival_tree_edges: set[tuple[int, int]],
    ground_truth_edges: set[tuple[int, int]],
    node_count: int,
    min_epoch_support: int = 1,
) -> OracleMultiEpochTTLEvaluation:
    """
    Evaluator-only ``oracle_upper_bound`` diagnostic using true cross-epoch identity
    correspondence (`identity_to_node`) to pool per-epoch TTL observations.
    """
    if min_epoch_support < 1:
        raise ValueError("min_epoch_support must be >= 1")

    edge_obs_records: dict[tuple[int, int], list[tuple[int, float]]] = {}
    for ep in sorted(per_epoch_results):
        ttl_res = per_epoch_results[ep]
        ep_map = identity_to_node_by_epoch[ep]
        cap = getattr(ttl_res, "max_parent_candidates", None)
        mode = getattr(ttl_res, "mode", "unique_candidate_only")
        resolved_cap = None if mode == "all_candidates" else cap

        seen_ep_msg: set[tuple[str, int, int, int]] = set()
        for obs in getattr(ttl_res, "candidate_observations", ()):
            p_count = len(obs.candidate_parents)
            if p_count == 0 or (resolved_cap is not None and p_count > resolved_cap):
                continue
            weight = 1.0 / p_count
            child_node = ep_map[obs.child_identity]
            for parent_id in obs.candidate_parents:
                parent_node = ep_map[parent_id]
                if parent_node == child_node:
                    continue
                dedup = (obs.message_id, child_node, parent_node, obs.child_ttl)
                if dedup in seen_ep_msg:
                    continue
                seen_ep_msg.add(dedup)
                node_edge = tuple(sorted((parent_node, child_node)))
                edge_obs_records.setdefault(node_edge, []).append((ep, weight))

    emitted_edges: set[tuple[int, int]] = set()
    epoch_sups: list[int] = []
    frac_sums: list[float] = []
    distinct_fracs: list[float] = []

    for node_edge, recs in sorted(edge_obs_records.items()):
        distinct_eps = sorted({ep for ep, _ in recs})
        ep_sup = len(distinct_eps)
        if ep_sup >= min_epoch_support:
            emitted_edges.add(node_edge)
            epoch_sups.append(ep_sup)
            frac_sums.append(sum(w for _, w in recs))
            distinct_fracs.append(
                sum(max(w for e, w in recs if e == dep) for dep in distinct_eps)
            )

    return OracleMultiEpochTTLEvaluation(
        diagnostic_label="oracle_upper_bound",
        min_epoch_support=min_epoch_support,
        pooled_edge_count=len(emitted_edges),
        mean_epoch_support=(sum(epoch_sups) / len(epoch_sups)) if epoch_sups else None,
        mean_fractional_weight_sum=(sum(frac_sums) / len(frac_sums)) if frac_sums else None,
        mean_distinct_epoch_fractional_weight=(
            (sum(distinct_fracs) / len(distinct_fracs)) if distinct_fracs else None
        ),
        physical_graph_metrics=evaluate_pooled_topology_target(
            emitted_edges,
            ground_truth_edges,
            node_count=node_count,
            target_name="physical_graph_edges",
        ),
        first_arrival_forwarding_metrics=evaluate_pooled_topology_target(
            emitted_edges,
            first_arrival_tree_edges,
            node_count=node_count,
            target_name="first_arrival_forwarding_edges",
        ),
    )
