"""Framework-agnostic bridge between dconn_api and src/dconn/ simulation modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from dconn.experiments import (
    SCENARIOS,
    evaluate_multi_epoch_correlations,
    run_experiment_suite,
    run_multi_epoch_suite,
)
from dconn.metrics import (
    calculate_communication_overhead,
    calculate_delivery_ratio,
    calculate_graph_reconstruction_metrics,
    calculate_latency_statistics,
)
from dconn.simulation import (
    generate_simulation_secrets,
    simulate_privacy_scenario,
)
from dconn.topology import generate_mesh_topology


@dataclass
class LiveGraphSnapshot:
    """Serialized network state from one real dconn simulation run."""

    scenario: str
    node_count: int
    seed: int
    epoch: int
    ttl: int
    nodes: list[dict[str, object]]
    ground_truth_edges: list[tuple[int, int]]
    inferred_edges: list[tuple[int, int]]
    transmissions: list[dict[str, object]]
    announcements_preview: list[dict[str, object]]
    metrics: dict[str, object]
    delivery_ratio: float
    latency_stats: dict[str, object]
    overhead: dict[str, object]
    duplicate_drops: int = 0
    source_id: int = 0
    destination_id: int | None = None
    destination_reached: bool | None = None
    destination_delivery_time: float | None = None
    message_id: str = ""
    payload_label: str | None = None
    first_arrival_parent: dict[int, int] = field(default_factory=dict)
    first_arrival_tree_edges: list[tuple[int, int]] = field(default_factory=list)
    journey_events: list[dict[str, object]] = field(default_factory=list)


@dataclass
class LiveSimulationComparison:
    """Comparison across all four scenarios (B0-B3) for one live run."""

    node_count: int
    seed: int
    epoch: int
    ttl: int
    timing_jitter: float
    summary_df: pd.DataFrame
    snapshots: dict[str, LiveGraphSnapshot]


def _build_snapshot(
    *,
    graph,
    result,
    scenario: str,
    node_count: int,
    seed: int,
    epoch: int,
    ttl: int,
) -> LiveGraphSnapshot:
    """Convert a dconn PrivacySimulationResult into a serialized LiveGraphSnapshot."""
    graph_metrics = calculate_graph_reconstruction_metrics(
        observer_result=result.observer_result,
        identity_to_node=result.identity_to_node,
        ground_truth_edges=result.ground_truth_edges,
    )
    delivery_ratio = calculate_delivery_ratio(graph, result.flood_result, ttl=ttl)
    latency_stats = calculate_latency_statistics(result.flood_result)
    overhead = calculate_communication_overhead(result.flood_result)

    node_to_visible_id: dict[int, str] = {}
    for event in result.observer_events:
        sender_id = str(event["sender"])
        if sender_id in result.identity_to_node:
            node_to_visible_id[result.identity_to_node[sender_id]] = sender_id

    node_to_announcement: dict[int, dict[str, object]] = {}
    for ann in result.announcements:
        ident = str(ann["identity"])
        if ident in result.identity_to_node:
            mapped_node = int(result.identity_to_node[ident])
            node_to_announcement[mapped_node] = dict(ann)
            if mapped_node not in node_to_visible_id:
                node_to_visible_id[mapped_node] = ident

    gt_edges = sorted(tuple(sorted((int(u), int(v)))) for u, v in result.ground_truth_edges)

    inferred_node_edges_set: set[tuple[int, int]] = set()
    for first_id, second_id in result.observer_result.inferred_edges:
        u = result.identity_to_node[first_id]
        v = result.identity_to_node[second_id]
        if u != v:
            inferred_node_edges_set.add(tuple(sorted((int(u), int(v)))))
    inferred_edges = sorted(inferred_node_edges_set)

    inferred_adj: dict[int, set[int]] = {int(n): set() for n in graph.nodes}
    for u, v in inferred_edges:
        inferred_adj.setdefault(int(u), set()).add(int(v))
        inferred_adj.setdefault(int(v), set()).add(int(u))

    tx_counts: dict[int, int] = {int(n): 0 for n in graph.nodes}
    tx_list: list[dict[str, object]] = []
    for tx in result.flood_result.transmissions:
        sender_node = int(tx["sender"])
        tx_counts[sender_node] = tx_counts.get(sender_node, 0) + 1
        tx_list.append(
            {
                "sender": sender_node,
                "receiver": int(tx["receiver"]),
                "ttl": int(tx["ttl"]),
                "time": round(float(tx["time"]), 4),
                "sender_visible": node_to_visible_id.get(sender_node, str(sender_node)),
            }
        )

    nodes: list[dict[str, object]] = []
    for node_id in sorted(graph.nodes):
        attrs = graph.nodes[node_id]
        nid = int(node_id)
        vis_id = node_to_visible_id.get(nid, f"node-{nid}")
        nodes.append(
            {
                "id": nid,
                "x": float(attrs.get("x", 0.5)),
                "y": float(attrs.get("y", 0.5)),
                "degree": int(graph.degree(node_id)),
                "visible_id": vis_id,
                "short_id": vis_id[:12] + ("..." if len(vis_id) > 12 else ""),
                "delivered": nid in result.flood_result.delivered_nodes,
                "delivery_time": result.flood_result.delivery_times.get(nid),
                "neighbours": sorted(int(nb) for nb in graph.neighbors(node_id)),
                "inferred_neighbours": sorted(inferred_adj.get(nid, set())),
                "tx_count": tx_counts.get(nid, 0),
                "announcement": node_to_announcement.get(nid),
            }
        )

    return LiveGraphSnapshot(
        scenario=scenario,
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        nodes=nodes,
        ground_truth_edges=gt_edges,
        inferred_edges=inferred_edges,
        transmissions=tx_list,
        announcements_preview=result.announcements[:10],
        metrics=graph_metrics,
        delivery_ratio=delivery_ratio,
        latency_stats=latency_stats,
        overhead=overhead,
        duplicate_drops=int(result.flood_result.duplicate_drops),
    )


def run_live_graph_snapshot(
    scenario: str = "B0",
    node_count: int = 18,
    seed: int = 42,
    epoch: int = 1,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    extra_edge_probability: float = 0.15,
) -> LiveGraphSnapshot:
    """Run one real dconn simulation and return evaluator-verified graph & traffic outputs."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}'. Expected one of {sorted(SCENARIOS)}.")

    settings = SCENARIOS[scenario]
    graph = generate_mesh_topology(
        node_count=node_count,
        extra_edge_probability=extra_edge_probability,
        seed=seed,
    )
    node_secrets = generate_simulation_secrets(graph, seed=seed)

    result = simulate_privacy_scenario(
        graph=graph,
        source=0,
        message_id=f"dconn-live-{scenario}-e{epoch}",
        ttl=ttl,
        epoch=epoch,
        node_secrets=node_secrets,
        dynamic_identity_enabled=settings["dynamic_identity_enabled"],
        restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        timing_seed=1000 + seed + epoch,
    )

    return _build_snapshot(
        graph=graph,
        result=result,
        scenario=scenario,
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
    )


def run_live_scenario_comparison(
    node_count: int = 16,
    seed: int = 42,
    epoch: int = 1,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
) -> LiveSimulationComparison:
    """Execute B0-B3 on the exact same topology via dconn simulation modules."""
    graph = generate_mesh_topology(node_count=node_count, seed=seed)
    node_secrets = generate_simulation_secrets(graph, seed=seed)

    summary_rows: list[dict[str, object]] = []
    snapshots: dict[str, LiveGraphSnapshot] = {}

    if timing_jitter == 0.0:
        runs = run_experiment_suite(
            node_counts=(node_count,),
            seed=seed,
            epoch=epoch,
            ttl=ttl,
            transmission_delay=transmission_delay,
        )
        scenario_iter = [
            (
                run.scenario,
                run.dynamic_identity_enabled,
                run.restricted_disclosure_enabled,
                run.result,
            )
            for run in runs
        ]
    else:
        scenario_iter = []
        for scenario_name, settings in SCENARIOS.items():
            res = simulate_privacy_scenario(
                graph=graph,
                source=0,
                message_id=f"dconn-live-{scenario_name}-e{epoch}",
                ttl=ttl,
                epoch=epoch,
                node_secrets=node_secrets,
                dynamic_identity_enabled=settings["dynamic_identity_enabled"],
                restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
                transmission_delay=transmission_delay,
                timing_jitter=timing_jitter,
                timing_seed=1000 + seed + epoch,
            )
            scenario_iter.append(
                (
                    scenario_name,
                    settings["dynamic_identity_enabled"],
                    settings["restricted_disclosure_enabled"],
                    res,
                )
            )

    for scenario_name, dyn_id, rest_disc, sim_result in scenario_iter:
        snap = _build_snapshot(
            graph=graph,
            result=sim_result,
            scenario=scenario_name,
            node_count=node_count,
            seed=seed,
            epoch=epoch,
            ttl=ttl,
        )
        snapshots[scenario_name] = snap
        summary_rows.append(
            {
                "scenario": scenario_name,
                "dynamic_id": dyn_id,
                "restricted_disclosure": rest_disc,
                "delivery_ratio": snap.delivery_ratio,
                "mean_latency": snap.latency_stats["mean_latency"],
                "transmissions": snap.overhead["transmissions"],
                "ground_truth_edges": len(snap.ground_truth_edges),
                "inferred_edges": len(snap.inferred_edges),
                "graph_f1": snap.metrics["f1_score"],
                "graph_jaccard": snap.metrics["jaccard"],
            }
        )

    return LiveSimulationComparison(
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        timing_jitter=timing_jitter,
        summary_df=pd.DataFrame(summary_rows),
        snapshots=snapshots,
    )


def evaluate_timing_tolerance_sweep_runs(
    *,
    suite: list[Any],
    node_count: int,
    timing_jitter: float,
    tolerances: tuple[float, ...],
) -> pd.DataFrame:
    """Aggregate exact vs approximate correlation across timing_tolerance values for B0 and B3."""
    rows: list[dict[str, object]] = []
    target_runs = [run for run in suite if run.scenario in ("B0", "B3")]

    for tolerance in tolerances:
        for run in target_runs:
            transitions = evaluate_multi_epoch_correlations(
                run,
                approximate_timing_tolerance=float(tolerance),
            )
            for t in transitions:
                rows.append(
                    {
                        "scenario": run.scenario,
                        "node_count": node_count,
                        "timing_jitter": timing_jitter,
                        "timing_tolerance": float(tolerance),
                        "previous_epoch": t.previous_epoch,
                        "current_epoch": t.current_epoch,
                        "direct_f1": t.direct_metrics.f1_score,
                        "exact_f1": t.metrics.f1_score,
                        "approximate_f1": t.approximate_metrics.f1_score,
                        "approximate_precision": t.approximate_metrics.precision,
                        "approximate_recall": t.approximate_metrics.recall,
                    }
                )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    return (
        df.groupby(["scenario", "timing_tolerance"], as_index=False)
        .agg(
            direct_f1=("direct_f1", "mean"),
            exact_f1=("exact_f1", "mean"),
            approximate_f1=("approximate_f1", "mean"),
            approximate_precision=("approximate_precision", "mean"),
            approximate_recall=("approximate_recall", "mean"),
        )
        .sort_values(["scenario", "timing_tolerance"])
        .reset_index(drop=True)
    )


def run_timing_tolerance_sweep(
    node_count: int = 30,
    seed: int = 11,
    timing_jitter: float = 0.2,
    tolerances: tuple[float, ...] = (0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8),
    epochs: tuple[int, ...] = (0, 1, 2, 3, 4),
    ttl: int = 10,
    transmission_delay: float = 1.0,
) -> pd.DataFrame:
    """Evaluate exact vs approximate correlation across timing_tolerance values using dconn."""
    suite = run_multi_epoch_suite(
        node_counts=(node_count,),
        epochs=epochs,
        seed=seed,
        ttl=ttl,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        timing_seed=1000 + seed,
    )
    return evaluate_timing_tolerance_sweep_runs(
        suite=suite,
        node_count=node_count,
        timing_jitter=timing_jitter,
        tolerances=tolerances,
    )


def run_custom_correlation_study(
    node_counts: tuple[int, ...],
    seeds: tuple[int, ...],
    timing_jitters: tuple[float, ...],
    epochs: tuple[int, ...] = (0, 1, 2, 3, 4),
    ttl: int = 10,
    transmission_delay: float = 1.0,
    approximate_timing_tolerance: float = 0.45,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run a user-configured multi-seed correlation experiment through dconn.experiments."""
    transition_rows: list[dict[str, object]] = []
    total_steps = len(timing_jitters) * len(node_counts) * len(seeds)
    completed = 0

    for jitter in timing_jitters:
        for node_count in node_counts:
            for seed in seeds:
                completed += 1
                if progress_callback is not None:
                    progress_callback(
                        completed,
                        total_steps,
                        f"Nodes={node_count}, Seed={seed}, Jitter={jitter}",
                    )

                suite = run_multi_epoch_suite(
                    node_counts=(node_count,),
                    epochs=epochs,
                    seed=seed,
                    ttl=ttl,
                    transmission_delay=transmission_delay,
                    timing_jitter=jitter,
                    timing_seed=1000 + seed,
                )

                for run in suite:
                    transitions = evaluate_multi_epoch_correlations(
                        run,
                        approximate_timing_tolerance=approximate_timing_tolerance,
                    )
                    for transition in transitions:
                        for attack_name, metrics_obj in (
                            ("direct", transition.direct_metrics),
                            ("exact_traffic", transition.metrics),
                            ("approximate_traffic", transition.approximate_metrics),
                        ):
                            transition_rows.append(
                                {
                                    "scenario": str(run.scenario),
                                    "node_count": int(run.node_count),
                                    "seed": int(seed),
                                    "timing_jitter": float(jitter),
                                    "previous_epoch": int(transition.previous_epoch),
                                    "current_epoch": int(transition.current_epoch),
                                    "attack": attack_name,
                                    "precision": float(metrics_obj.precision),
                                    "recall": float(metrics_obj.recall),
                                    "f1_score": float(metrics_obj.f1_score),
                                }
                            )

    transitions_df = pd.DataFrame(transition_rows)
    if transitions_df.empty:
        return pd.DataFrame(), transitions_df

    seed_means_df = (
        transitions_df.groupby(
            ["scenario", "node_count", "seed", "timing_jitter", "attack"],
            as_index=False,
        )
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            transitions=("f1_score", "count"),
        )
    )

    summary_df = (
        seed_means_df.groupby(
            ["scenario", "node_count", "timing_jitter", "attack"],
            as_index=False,
        )
        .agg(
            precision_mean=("precision", "mean"),
            precision_std=("precision", "std"),
            recall_mean=("recall", "mean"),
            recall_std=("recall", "std"),
            f1_mean=("f1_score", "mean"),
            f1_std=("f1_score", "std"),
            seed_count=("seed", "nunique"),
        )
        .fillna(0.0)
    )

    return summary_df, transitions_df
