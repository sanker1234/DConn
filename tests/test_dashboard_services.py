"""Unit tests for dashboard data loading, analytics, and dconn simulation bridges."""

from __future__ import annotations

from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd

from dashboard.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
    derive_research_findings,
    prepare_transition_heatmap_data,
    summarize_identity_kpis,
)
from dashboard.services.data_loader import (
    compute_research_metadata,
    discover_custom_runs,
    load_all_datasets,
    save_custom_experiment_run,
)
from dashboard.services.simulation_service import (
    run_custom_correlation_study,
    run_live_graph_snapshot,
    run_live_scenario_comparison,
    run_timing_tolerance_sweep,
)


def test_load_all_datasets_succeeds_on_canonical_results():
    bundle = load_all_datasets()
    assert bundle.all_valid
    assert bundle.valid_count == 5
    assert not bundle.correlation_summary.empty
    assert not bundle.correlation_seed_means.empty
    assert not bundle.correlation_transitions.empty
    assert not bundle.graph_runs.empty
    assert not bundle.graph_summary.empty
    assert len(bundle.figures) >= 1


def test_dynamic_metadata_matches_canonical_datasets():
    bundle = load_all_datasets()
    meta = compute_research_metadata(bundle)

    assert meta.node_counts == [10, 50, 100]
    assert meta.max_node_count == 100
    assert meta.scenarios == ["B0", "B1", "B2", "B3"]
    assert len(meta.seeds) == 5
    assert meta.epochs == [0, 1, 2, 3, 4]
    assert len(meta.epoch_transitions) == 4
    assert meta.figure_count == len(bundle.figures)


def test_missing_or_corrupt_csv_handled_gracefully(tmp_path):
    bad_file = tmp_path / "correlation_study_summary.csv"
    bad_file.write_text("scenario,node_count\nB0,10\n", encoding="utf-8")

    bundle = load_all_datasets(results_dir=tmp_path)
    assert not bundle.all_valid
    assert bundle.statuses["correlation_summary"].exists is True
    assert bundle.statuses["correlation_summary"].valid is False
    assert "attack" in bundle.statuses["correlation_summary"].missing_columns
    assert bundle.statuses["graph_summary"].exists is False


def test_analytics_functions_produce_expected_findings():
    bundle = load_all_datasets()

    matrix = build_scenario_comparison_matrix(bundle, node_count=100, timing_jitter=0.0)
    assert set(matrix["scenario"]) == {"B0", "B1", "B2", "B3"}

    b1_row = matrix[matrix["scenario"] == "B1"].iloc[0]
    b3_row = matrix[matrix["scenario"] == "B3"].iloc[0]
    assert b1_row["direct_f1"] == 0.0
    assert b1_row["graph_f1"] == 1.0
    assert b3_row["direct_f1"] == 0.0
    assert b3_row["graph_f1"] == 0.0

    timing = compute_timing_jitter_deltas(bundle)
    assert not timing.empty

    confusion = compute_graph_confusion_summary(bundle)
    assert not confusion.empty

    findings = derive_research_findings(bundle)
    assert len(findings) >= 4


def test_live_simulation_bridges_invoke_dconn_cleanly():
    snap_b0 = run_live_graph_snapshot(scenario="B0", node_count=10, seed=11)
    snap_b3 = run_live_graph_snapshot(scenario="B3", node_count=10, seed=11)

    assert len(snap_b0.nodes) == 10
    assert snap_b0.metrics["f1_score"] == 1.0
    assert snap_b3.metrics["f1_score"] == 0.0
    assert len(snap_b0.inferred_edges) == len(snap_b0.ground_truth_edges)
    assert len(snap_b3.inferred_edges) == 0

    comp = run_live_scenario_comparison(node_count=10, seed=11)
    assert set(comp.summary_df["scenario"]) == {"B0", "B1", "B2", "B3"}

    sweep = run_timing_tolerance_sweep(
        node_count=10,
        seed=11,
        timing_jitter=0.2,
        tolerances=(0.0, 0.45),
    )
    assert not sweep.empty
    assert set(sweep["scenario"]) == {"B0", "B3"}


def test_save_and_discover_custom_runs_isolated(tmp_path):
    summary = pd.DataFrame({"scenario": ["B3"], "f1_mean": [0.25]})
    transitions = pd.DataFrame({"scenario": ["B3"], "f1_score": [0.25]})
    run_dir = save_custom_experiment_run(
        summary,
        transitions,
        config={"node_counts": [10], "seeds": [11]},
        results_dir=tmp_path,
    )
    assert (run_dir / "summary.csv").exists()
    discovered = discover_custom_runs(results_dir=tmp_path)
    assert len(discovered) == 1
    assert discovered[0]["node_counts"] == [10]


def test_direct_identity_kpis_separate_stable_and_dynamic_groups():
    bundle = load_all_datasets()
    direct_df = bundle.correlation_summary[
        bundle.correlation_summary["attack"] == "direct"
    ]
    kpis = summarize_identity_kpis(direct_df, "direct")

    assert kpis["mode"] == "direct"
    assert kpis["stable"]["f1"] == 1.0
    assert kpis["stable"]["precision"] == 1.0
    assert kpis["stable"]["recall"] == 1.0
    assert kpis["dynamic"]["f1"] == 0.0
    assert kpis["dynamic"]["precision"] == 0.0
    assert kpis["dynamic"]["recall"] == 0.0


def test_epoch_heatmap_grouping_preserves_scenario_distinctions():
    bundle = load_all_datasets()
    heatmap_df = prepare_transition_heatmap_data(
        bundle.correlation_transitions,
        metric_col="f1_score",
    )

    labels = set(heatmap_df["row_label"])
    assert "Direct ID stable (B0, B2)" in labels
    assert "Direct ID dynamic (B1, B3)" in labels
    assert "Exact traffic (B0, B1, B2, B3)" in labels
    assert "Approx. traffic (B0, B1, B2, B3)" in labels

    stable_vals = heatmap_df[heatmap_df["row_label"] == "Direct ID stable (B0, B2)"]["f1_score"]
    dynamic_vals = heatmap_df[heatmap_df["row_label"] == "Direct ID dynamic (B1, B3)"]["f1_score"]
    assert (stable_vals == 1.0).all()
    assert (dynamic_vals == 0.0).all()

    # If traffic scenarios ever diverge, prepare_transition_heatmap_data must not collapse them.
    synthetic = pd.DataFrame(
        [
            {"scenario": "B0", "attack": "exact_traffic", "previous_epoch": 0, "current_epoch": 1, "f1_score": 0.8},
            {"scenario": "B1", "attack": "exact_traffic", "previous_epoch": 0, "current_epoch": 1, "f1_score": 0.2},
        ]
    )
    split_df = prepare_transition_heatmap_data(synthetic, metric_col="f1_score")
    assert set(split_df["row_label"]) == {"Exact traffic (B0)", "Exact traffic (B1)"}


def test_timing_jitter_deltas_include_scenario_without_mixing_direct_groups():
    bundle = load_all_datasets()
    timing = compute_timing_jitter_deltas(bundle)

    assert "scenario" in timing.columns
    direct_rows = timing[timing["attack"] == "direct"]
    assert set(direct_rows[direct_rows["scenario"].isin(["B0", "B2"])]["f1_mean"]) == {1.0}
    assert set(direct_rows[direct_rows["scenario"].isin(["B1", "B3"])]["f1_mean"]) == {0.0}


def test_derived_findings_explain_timing_timestamp_limitation():
    bundle = load_all_datasets()
    findings = derive_research_findings(bundle)
    approx_finding = next(
        f for f in findings if "Approximate" in f["title"]
    )
    assert "one timestamp" in approx_finding["detail"]
    assert "intra-node intervals are zero" in approx_finding["detail"]


def test_custom_correlation_study_empty_and_nonempty_return_order():
    empty_summary, empty_transitions = run_custom_correlation_study(
        node_counts=(10,),
        seeds=(),
        timing_jitters=(0.0,),
    )
    assert isinstance(empty_summary, pd.DataFrame) and empty_summary.empty
    assert isinstance(empty_transitions, pd.DataFrame) and empty_transitions.empty

    summary, transitions = run_custom_correlation_study(
        node_counts=(6,),
        seeds=(11,),
        timing_jitters=(0.0,),
        epochs=(0, 1),
    )
    assert "f1_mean" in summary.columns
    assert "f1_score" in transitions.columns


def test_live_graph_snapshot_includes_inspector_fields_and_observer_separation():
    snap_b1 = run_live_graph_snapshot(scenario="B1", node_count=10, seed=11, epoch=1)
    assert snap_b1.duplicate_drops >= 0
    assert len(snap_b1.nodes) == 10
    first_b1 = snap_b1.nodes[0]
    assert isinstance(first_b1["neighbours"], list)
    assert isinstance(first_b1["inferred_neighbours"], list)
    assert isinstance(first_b1["tx_count"], int)
    assert isinstance(first_b1["announcement"], dict)
    assert "neighbours" in first_b1["announcement"]
    assert snap_b1.inferred_edges == snap_b1.ground_truth_edges

    snap_b3 = run_live_graph_snapshot(scenario="B3", node_count=10, seed=11, epoch=1)
    first_b3 = snap_b3.nodes[0]
    assert snap_b3.inferred_edges == []
    assert first_b3["inferred_neighbours"] == []
    assert len(first_b3["neighbours"]) > 0
    assert isinstance(first_b3["announcement"], dict)
    assert "neighbours" not in first_b3["announcement"]


def _walk_dict_keys(obj: object, prefix: str = "") -> list[tuple[str, object]]:
    """Recursively collect (path, value) pairs for every nested dictionary key."""
    found: list[tuple[str, object]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            found.append((path, v))
            found.extend(_walk_dict_keys(v, path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            found.extend(_walk_dict_keys(item, f"{prefix}[{idx}]"))
    return found


def test_observer_canvas_payload_sanitizes_all_nested_evaluator_fields():
    from dashboard.components.mesh_canvas import build_mesh_canvas_payload

    for scenario in ("B0", "B1", "B2", "B3"):
        snap = run_live_graph_snapshot(scenario=scenario, node_count=12, seed=22, epoch=1)
        payload, slot_to_true = build_mesh_canvas_payload(
            snap,
            title=f"Observer {scenario}",
            initial_view_mode="observer",
            force_view_mode="observer",
            selected_node_id=0,
            show_event_dock=True,
        )

        # Ground-truth edges must be completely stripped
        assert payload["ground_truth_edges"] == []
        assert payload["force_view_mode"] == "observer"

        # Every nested path must exclude evaluator-only fields
        all_paths = _walk_dict_keys(payload)
        leaf_keys = {p.split(".")[-1] for p, _ in all_paths}
        forbidden_anywhere = {"receiver", "delivered", "delivery_time", "inferred_neighbours", "degree"}
        assert forbidden_anywhere.isdisjoint(leaf_keys), f"Leaked keys in {scenario}: {forbidden_anywhere & leaf_keys}"

        # Node objects must never expose true internal adjacency list or unmasked ordering
        nodes = payload["nodes"]
        assert isinstance(nodes, list) and len(nodes) == 12
        vis_ids = [str(n["visible_id"]) for n in nodes]
        assert vis_ids == sorted(vis_ids)
        for n in nodes:
            assert "neighbours" not in n
            ann = n.get("announcement")
            if scenario in ("B2", "B3"):
                assert isinstance(ann, dict) and "neighbours" not in ann
            elif isinstance(ann, dict) and "neighbours" in ann:
                assert all(isinstance(nb, str) for nb in ann["neighbours"])

        # Selected slot maps cleanly back to true node 0 in Python only
        sel_slot = int(payload["selected_node_id"])
        assert slot_to_true[sel_slot] == 0

        # Transmissions carry only opaque sender slot, visible ID, ttl, time
        txs = payload["transmissions"]
        assert isinstance(txs, list) and len(txs) > 0
        for tx in txs:
            assert set(tx.keys()) == {"sender", "ttl", "time", "sender_visible"}
            assert "receiver" not in tx

    # Contrast: Evaluator mode explicitly retains ground truth for evaluator rendering
    snap_eval = run_live_graph_snapshot(scenario="B1", node_count=12, seed=22, epoch=1)
    eval_payload, _ = build_mesh_canvas_payload(
        snap_eval,
        title="Evaluator B1",
        initial_view_mode="ground_truth",
        force_view_mode="ground_truth",
        selected_node_id=0,
    )
    assert len(eval_payload["ground_truth_edges"]) == len(snap_eval.ground_truth_edges)
    assert any("receiver" in tx for tx in eval_payload["transmissions"])


def test_observer_canvas_payload_sanitizes_selected_edge():
    from dashboard.components.mesh_canvas import build_mesh_canvas_payload

    # In B3 (0 inferred edges), passing an Evaluator ground-truth edge must be completely stripped in Observer mode.
    snap_b3 = run_live_graph_snapshot(scenario="B3", node_count=12, seed=22, epoch=1)
    assert len(snap_b3.ground_truth_edges) > 0
    truth_edge = snap_b3.ground_truth_edges[0]

    obs_b3, _ = build_mesh_canvas_payload(
        snap_b3,
        title="Observer B3",
        initial_view_mode="observer",
        force_view_mode="observer",
        selected_node_id=0,
        selected_edge=truth_edge,
        selection_kind="edge",
        show_event_dock=True,
    )
    assert obs_b3["selected_edge"] is None
    assert obs_b3["selection_kind"] == "node"
    assert obs_b3["ground_truth_edges"] == []

    # In B0 (inferred edges exist), selected inferred edge maps strictly to opaque visible_id slots.
    snap_b0 = run_live_graph_snapshot(scenario="B0", node_count=12, seed=22, epoch=1)
    inf_edge = snap_b0.inferred_edges[0]
    obs_b0, slot_to_true = build_mesh_canvas_payload(
        snap_b0,
        title="Observer B0",
        initial_view_mode="observer",
        force_view_mode="observer",
        selected_node_id=0,
        selected_edge=inf_edge,
        selection_kind="edge",
        show_event_dock=True,
    )
    assert obs_b0["selection_kind"] == "edge"
    assert isinstance(obs_b0["selected_edge"], list) and len(obs_b0["selected_edge"]) == 2
    su, sv = obs_b0["selected_edge"]
    assert tuple(sorted((slot_to_true[su], slot_to_true[sv]))) == tuple(sorted(inf_edge))
    assert obs_b0["ground_truth_edges"] == []
