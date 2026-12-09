"""Phase 6A.2 tests for Stage 6 multi-epoch TTL-causality topology pooling."""

from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path
import sys

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dconn.experiments import run_multi_epoch_ttl_pooling_study
from dconn.metrics import (
    evaluate_multi_epoch_ttl_pooling,
    evaluate_observer_chain_purity,
    evaluate_pooled_topology_target,
)
from dconn.observer import (
    build_observer_chains,
    pool_ttl_causality_across_epochs,
)
from experiments.run_stage6_multi_epoch_ttl_pooling import run_and_save_stage6


def _ev(sender: str, message_id: str, ttl: int, time: float) -> dict:
    return {"sender": sender, "message_id": message_id, "ttl": ttl, "time": time}


# ----------------------------------------------------------------------
# 1. Observer / Evaluator Boundary & Oracle Isolation
# ----------------------------------------------------------------------


def test_observer_pooling_never_imports_metrics_or_accepts_evaluator_fields():
    obs_path = _ROOT / "src" / "dconn" / "observer.py"
    tree = ast.parse(obs_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "metrics" not in node.module
        if isinstance(node, ast.FunctionDef) and node.name in {
            "build_observer_chains",
            "normalize_ttl_candidate_evidence",
            "pool_ttl_causality_across_epochs",
        }:
            arg_names = {a.arg for a in [*node.args.args, *node.args.kwonlyargs]}
            forbidden = {
                "identity_to_node",
                "identity_to_node_by_epoch",
                "node_secrets",
                "ground_truth_edges",
                "first_arrival_tree_edges",
                "receiver",
            }
            assert arg_names.isdisjoint(forbidden)


def test_observer_outputs_identical_with_or_without_oracle_upper_bound():
    without_oracle = run_multi_epoch_ttl_pooling_study(
        node_counts=(8,),
        seeds=(11,),
        epochs=(0, 1),
        scenarios=("B0", "B3"),
        workload_regimes=("stationary",),
        pooling_scopes=("multi_epoch",),
        linkage_methods=("direct", "approximate_message_aware"),
        modes=("unique_candidate_only",),
        min_epoch_supports=(1, 2),
        num_messages=3,
        timing_jitters=(0.0,),
        include_oracle_upper_bound=False,
    )
    with_oracle = run_multi_epoch_ttl_pooling_study(
        node_counts=(8,),
        seeds=(11,),
        epochs=(0, 1),
        scenarios=("B0", "B3"),
        workload_regimes=("stationary",),
        pooling_scopes=("multi_epoch",),
        linkage_methods=("direct", "approximate_message_aware"),
        modes=("unique_candidate_only",),
        min_epoch_supports=(1, 2),
        num_messages=3,
        timing_jitters=(0.0,),
        include_oracle_upper_bound=True,
    )

    assert len(without_oracle) == len(with_oracle)
    for a, b in zip(without_oracle, with_oracle):
        assert a.oracle_upper_bound is None
        assert b.oracle_upper_bound is not None
        assert b.oracle_upper_bound.diagnostic_label == "oracle_upper_bound"
        assert a.observer_pooling.candidate_chain_edges == b.observer_pooling.candidate_chain_edges
        assert a.observer_pooling.pooled_edge_evidence == b.observer_pooling.pooled_edge_evidence
        assert a.observer_pooling.linkage.chains == b.observer_pooling.linkage.chains
        assert a.evaluator_metrics == b.evaluator_metrics


# ----------------------------------------------------------------------
# 2. Cross-Epoch Linkage, Abstention, Ambiguity & Chain Conflicts
# ----------------------------------------------------------------------


def test_direct_vs_dynamic_linkage_and_missing_epochs():
    # Static identities persist across epochs -> direct links 100%, dynamic IDs never direct-link.
    static_events = [
        (0, [_ev("stable-node-0", "m0", 5, 0.0), _ev("stable-node-1", "m0", 4, 1.0)]),
        (1, [_ev("stable-node-0", "m1", 5, 0.0), _ev("stable-node-1", "m1", 4, 1.0)]),
        (2, [_ev("stable-node-0", "m2", 5, 0.0)]),  # stable-node-1 absent in epoch 2
    ]
    res_static = build_observer_chains(static_events, linkage_method="direct")
    assert res_static.chain_count == 2
    assert res_static.linkage_coverage == pytest.approx((2 + 1) / (2 + 2))
    assert res_static.abstention_rate == pytest.approx(1.0 - res_static.linkage_coverage)
    chain_sizes = sorted(len(c.active_epochs) for c in res_static.chains)
    assert chain_sizes == [2, 3]
    # Explicit None for missing epoch 2 on node-1's chain
    short_chain = next(c for c in res_static.chains if len(c.active_epochs) == 2)
    assert short_chain.epoch_identities[2] is None

    dynamic_events = [
        (0, [_ev("hex_ep0_a", "m0", 5, 0.0), _ev("hex_ep0_b", "m0", 4, 1.0)]),
        (1, [_ev("hex_ep1_a", "m1", 5, 0.0), _ev("hex_ep1_b", "m1", 4, 1.0)]),
    ]
    res_dyn = build_observer_chains(dynamic_events, linkage_method="direct")
    assert res_dyn.linked_identities == 0
    assert res_dyn.linkage_coverage == 0.0
    assert res_dyn.abstention_rate == 1.0
    assert res_dyn.chain_count == 4


def test_approximate_linkage_preserves_abstentions_and_ambiguity():
    # Two nodes in epoch 0 and epoch 1 with identical (tx_count=2, ttls=(5, 4), gap=10.0)
    # cannot be uniquely matched -> remain unresolved (ambiguous=2, linked=0).
    ep0 = [
        _ev("a0", "m0", 5, 0.0), _ev("a0", "m1", 4, 10.0),
        _ev("b0", "m0", 5, 1.0), _ev("b0", "m1", 4, 11.0),
    ]
    ep1 = [
        _ev("a1", "m0", 5, 0.0), _ev("a1", "m1", 4, 10.0),
        _ev("b1", "m0", 5, 1.0), _ev("b1", "m1", 4, 11.0),
    ]
    res = build_observer_chains(
        [(0, ep0), (1, ep1)],
        linkage_method="approximate_message_aware",
        timing_tolerance=0.45,
    )
    assert res.linked_identities == 0
    assert res.ambiguous_identities == 2
    assert res.abstention_rate == 1.0
    assert res.chain_count == 4


def test_chain_conflict_rejection_prevents_silent_same_epoch_merges():
    # Conflicting pairwise links attempting to assign two epoch-0 IDs to one epoch-1 ID.
    ep0 = [_ev("u0", "m0", 5, 0.0), _ev("w0", "m0", 5, 0.0)]
    ep1 = [_ev("v1", "m0", 5, 0.0)]
    res = build_observer_chains(
        [(0, ep0), (1, ep1)],
        linkage_method="direct",
        extra_pairwise_links=(
            (0, "u0", 1, "v1"),
            (0, "w0", 1, "v1"),
        ),
    )
    assert len(res.accepted_links) == 1
    assert len(res.conflicting_links) == 1
    assert "epoch_overlap_conflict" in res.conflicting_links[0].reason
    assert res.chain_count == 2
    # Invariant: every chain has at most one non-None identity per epoch and no duplicate ownership.
    seen_pairs: set[tuple[int, str]] = set()
    for chain in res.chains:
        for ep, ident in chain.epoch_identities.items():
            if ident is not None:
                assert (ep, ident) not in seen_pairs
                seen_pairs.add((ep, ident))
    assert seen_pairs == {(0, "u0"), (0, "w0"), (1, "v1")}


# ----------------------------------------------------------------------
# 3. Evidence Normalization, Support Accumulation & Ambiguity Preservation
# ----------------------------------------------------------------------


def test_within_epoch_messages_do_not_inflate_epoch_support_and_duplicates_deduped():
    # Epoch 0 has 3 distinct messages observing stable-node-0 -> stable-node-1,
    # PLUS a duplicate transmission of msg-0 at later time for the same (sender, ttl).
    # Epoch 1 has 1 message observing stable-node-0 -> stable-node-1, and 1 message observing 0 -> 2.
    ep0 = [
        _ev("stable-node-0", "m0", 5, 0.0), _ev("stable-node-1", "m0", 4, 1.0),
        _ev("stable-node-1", "m0", 4, 1.2),  # duplicate same-message sibling/drop
        _ev("stable-node-0", "m1", 5, 10.0), _ev("stable-node-1", "m1", 4, 11.0),
        _ev("stable-node-0", "m2", 5, 20.0), _ev("stable-node-1", "m2", 4, 21.0),
    ]
    ep1 = [
        _ev("stable-node-0", "m3", 5, 0.0), _ev("stable-node-1", "m3", 4, 1.0),
        _ev("stable-node-0", "m4", 5, 10.0), _ev("stable-node-2", "m4", 4, 11.0),
    ]

    # Single-epoch baseline (epoch 0 only): 3 messages in 1 epoch -> message_support=3, epoch_support=1!
    single_pool = pool_ttl_causality_across_epochs(
        [(0, ep0)],
        linkage_method="direct",
        mode="unique_candidate_only",
        min_epoch_support=1,
    )
    assert len(single_pool.candidate_chain_edges) == 1
    ev_single = next(iter(single_pool.pooled_edge_evidence.values()))
    assert ev_single.message_support == 3
    assert ev_single.epoch_support == 1
    assert ev_single.observed_epochs == (0,)
    assert ev_single.fractional_weight_sum == pytest.approx(3.0)
    assert ev_single.distinct_epoch_fractional_weight == pytest.approx(1.0)

    # Multi-epoch min_epoch_support=1 keeps both (0,1) [ep_sup=2] and (0,2) [ep_sup=1]
    union_pool = pool_ttl_causality_across_epochs(
        [(0, ep0), (1, ep1)],
        linkage_method="direct",
        mode="unique_candidate_only",
        min_epoch_support=1,
    )
    assert len(union_pool.candidate_chain_edges) == 2

    # Multi-epoch min_epoch_support=2 retains only persistent (0,1), filtering one-off (0,2)
    thresh_pool = pool_ttl_causality_across_epochs(
        [(0, ep0), (1, ep1)],
        linkage_method="direct",
        mode="unique_candidate_only",
        min_epoch_support=2,
    )
    assert len(thresh_pool.candidate_chain_edges) == 1
    kept_ev = thresh_pool.pooled_edge_evidence[next(iter(thresh_pool.candidate_chain_edges))]
    assert kept_ev.message_support == 4
    assert kept_ev.epoch_support == 2
    assert kept_ev.observed_epochs == (0, 1)
    assert kept_ev.distinct_epoch_fractional_weight == pytest.approx(2.0)


def test_ambiguous_candidate_weights_retained_without_probability_conversion():
    # Two candidate parents (p1, p2) at ttl=5 for child c at ttl=4 -> fractional weight = 0.5 each.
    ep0 = [
        _ev("p1", "m0", 5, 0.0),
        _ev("p2", "m0", 5, 0.1),
        _ev("c", "m0", 4, 1.0),
    ]
    res = pool_ttl_causality_across_epochs(
        [(0, ep0)],
        linkage_method="direct",
        mode="ambiguity_bounded",
        max_parent_candidates=2,
        timing_jitter=0.2,
    )
    assert len(res.candidate_chain_edges) == 2
    assert res.mean_candidate_set_size == pytest.approx(2.0 / 3.0)
    for edge_ev in res.pooled_edge_evidence.values():
        assert edge_ev.fractional_weight_sum == pytest.approx(0.5)
        assert edge_ev.distinct_epoch_fractional_weight == pytest.approx(0.5)


# ----------------------------------------------------------------------
# 4. Evaluator Metrics, Zero Denominators & False Identity Merges
# ----------------------------------------------------------------------


def test_pooled_topology_metrics_zero_denominators_and_edge_cases():
    gt = {(0, 1), (1, 2)}
    # Perfect
    perfect = evaluate_pooled_topology_target(gt, gt, node_count=4, target_name="physical_graph_edges")
    assert perfect.precision == 1.0
    assert perfect.recall == 1.0
    assert perfect.f1_score == 1.0
    assert perfect.jaccard == 1.0
    assert perfect.false_positive_rate == 0.0

    # No predictions -> precision & F1 undefined (None), recall=0.0, FPR=0.0
    empty_pred = evaluate_pooled_topology_target(set(), gt, node_count=4, target_name="physical_graph_edges")
    assert empty_pred.precision is None
    assert empty_pred.recall == 0.0
    assert empty_pred.f1_score is None
    assert empty_pred.jaccard == 0.0
    assert empty_pred.false_positive_rate == 0.0

    # No true edges -> recall & F1 undefined (None)
    no_truth = evaluate_pooled_topology_target({(0, 1)}, set(), node_count=4, target_name="physical_graph_edges")
    assert no_truth.precision == 0.0
    assert no_truth.recall is None
    assert no_truth.f1_score is None
    assert no_truth.false_positive_rate == pytest.approx(1 / 6)

    # Zero-denominator FPR: complete graph K_4 has 6/6 target edges -> 0 non-target pairs -> FPR=None
    k4_edges = {(u, v) for u in range(4) for v in range(u + 1, 4)}
    full_k4 = evaluate_pooled_topology_target(k4_edges, k4_edges, node_count=4, target_name="physical_graph_edges")
    assert full_k4.non_target_pair_count == 0
    assert full_k4.false_positive_rate is None


def test_false_identity_merge_diagnostics_detect_contamination_and_spurious_edges():
    # Node 0 falsely merged with Node 2 across epochs 0 and 1 via forced extra_pairwise_links;
    # Node 1 stays unmerged. True graph only has edge (0, 1), NOT (1, 2).
    ep0 = [_ev("id_0_e0", "m0", 5, 0.0), _ev("id_1_e0", "m0", 4, 1.0)]
    ep1 = [_ev("id_2_e1", "m1", 5, 0.0), _ev("id_1_e1", "m1", 4, 1.0)]
    pool = pool_ttl_causality_across_epochs(
        [(0, ep0), (1, ep1)],
        linkage_method="direct",
        mode="unique_candidate_only",
        min_epoch_support=1,
        extra_pairwise_links=((0, "id_0_e0", 1, "id_2_e1"), (0, "id_1_e0", 1, "id_1_e1")),
    )
    id_map = {
        0: {"id_0_e0": 0, "id_1_e0": 1},
        1: {"id_2_e1": 2, "id_1_e1": 1},
    }
    eval_bundle = evaluate_multi_epoch_ttl_pooling(
        pool,
        identity_to_node_by_epoch=id_map,
        first_arrival_tree_edges={(0, 1), (1, 2)},
        ground_truth_edges={(0, 1)},  # edge (1, 2) is NOT a true physical edge!
        node_count=3,
    )
    diag = eval_bundle.chain_diagnostics
    assert diag.total_chains == 2
    assert diag.contaminated_chains == 1
    assert diag.chain_misattribution_rate == pytest.approx(0.5)
    assert diag.mean_chain_purity == pytest.approx(0.75)
    assert diag.max_distinct_true_nodes_per_chain == 2
    # Contaminated merge projects spurious physical false positive edge (1, 2)!
    assert eval_bundle.physical_graph_metrics.true_positives == 1
    assert eval_bundle.physical_graph_metrics.false_positives == 1


# ----------------------------------------------------------------------
# 5. Determinism, Repeat-Run Parity & Isolated Runner Smoke Check
# ----------------------------------------------------------------------


def test_stage6_orchestrator_deterministic_repeat_and_isolated_runner(tmp_path: Path):
    kwargs = dict(
        node_counts=(8,),
        seeds=(11,),
        epochs=(0, 1),
        scenarios=("B0", "B3"),
        workload_regimes=("stationary", "varying_sources"),
        pooling_scopes=("single_epoch", "multi_epoch"),
        linkage_methods=("direct", "approximate_message_aware"),
        modes=("unique_candidate_only", "ambiguity_bounded"),
        min_epoch_supports=(1, 2),
        num_messages=3,
        timing_jitters=(0.0, 0.2),
    )
    run_a = run_multi_epoch_ttl_pooling_study(**kwargs)
    run_b = run_multi_epoch_ttl_pooling_study(**kwargs)
    assert len(run_a) == len(run_b) and len(run_a) > 0
    for ea, eb in zip(run_a, run_b):
        assert ea.observer_pooling.candidate_chain_edges == eb.observer_pooling.candidate_chain_edges
        assert ea.evaluator_metrics == eb.evaluator_metrics

    # Importing runner module must never write into results/stage6/
    import experiments.run_stage6_multi_epoch_ttl_pooling as runner_mod
    importlib.reload(runner_mod)
    assert not (_ROOT / "results" / "stage6").exists()

    # Guard refuses canonical Stage 1-4 directories
    for forbidden_dir in (_ROOT / "results", _ROOT / "results" / "stage4"):
        with pytest.raises(ValueError):
            run_and_save_stage6(
                output_dir=forbidden_dir,
                node_counts=(8,),
                seeds=(11,),
                epochs=(0, 1),
            )

    # Smoke save strictly into tmp_path
    out_dir = tmp_path / "stage6_smoke"
    runs_csv, summary_csv, cfg_json = run_and_save_stage6(
        output_dir=out_dir,
        node_counts=(8,),
        seeds=(11,),
        epochs=(0, 1),
        scenarios=("B0", "B3"),
        workload_regimes=("stationary",),
        pooling_scopes=("single_epoch", "multi_epoch"),
        linkage_methods=("direct",),
        modes=("unique_candidate_only",),
        min_epoch_supports=(1, 2),
        num_messages=2,
        timing_jitters=(0.0,),
    )
    assert runs_csv.is_file() and summary_csv.is_file() and cfg_json.is_file()
    cfg_data = json.loads(cfg_json.read_text(encoding="utf-8"))
    assert cfg_data["experiment_id"] == "stage6_multi_epoch_ttl_pooling"
    assert not (_ROOT / "results" / "stage6").exists()
