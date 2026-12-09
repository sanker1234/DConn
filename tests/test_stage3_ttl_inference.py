import json
import math
from types import SimpleNamespace

import networkx as nx
import pytest

from dconn.experiments import (
    evaluate_ttl_graph_inference,
    run_ttl_graph_inference_comparison,
)
from dconn.flooding import MessageScheduleItem
from dconn.metrics import evaluate_ttl_candidate_topology
from dconn.observer import infer_edges_ttl_causality
from dconn.simulation import generate_simulation_secrets, simulate_workload_scenario
from dconn_api.sanitizer import project_observer_identity_investigation
from dconn_api.schemas import IdentityInvestigationCreateRequest


def _tx(sender: str, message_id: str, ttl: int, time: float) -> dict:
    return {
        "sender": sender,
        "message_id": message_id,
        "ttl": ttl,
        "time": time,
    }


def test_no_candidates_self_exclusion_and_empty_trace():
    empty = infer_edges_ttl_causality([])
    assert empty.candidate_edges == set()
    assert empty.diagnostics.evaluated_child_events == 0
    assert empty.diagnostics.unique_candidate_fraction == 0.0

    # Child without ttl+1 parent, plus same-sender self-loop guard.
    events = [
        _tx("v", "m0", ttl=6, time=0.0),
        _tx("v", "m0", ttl=5, time=1.0),
        _tx("lonely", "m1", ttl=4, time=2.0),
    ]
    res = infer_edges_ttl_causality(events, mode="all_candidates")
    assert res.candidate_edges == set()
    assert res.diagnostics.evaluated_child_events == 3
    assert res.diagnostics.no_candidate_events == 3
    assert res.diagnostics.unique_candidate_events == 0
    assert res.diagnostics.ambiguous_events == 0
    assert res.diagnostics.mean_candidate_set_size == 0.0
    assert res.diagnostics.max_candidate_set_size == 0
    assert res.diagnostics.unique_candidate_fraction == 0.0


def test_ttl_and_timing_window_boundaries():
    # Exact window [0.7, 1.3] from delay=1.0, jitter=0.3 (uses raw decimal 2.0->3.3 & 2.0->2.7)
    events = [
        _tx("p", "m0", ttl=6, time=2.0),
        _tx("c_low_ok", "m0", ttl=5, time=2.7),       # +0.7 -> accepted
        _tx("c_high_ok", "m0", ttl=5, time=3.3),      # +1.3 -> accepted
        _tx("c_too_early", "m0", ttl=5, time=2.699999),  # +0.699999 -> rejected
        _tx("c_too_late", "m0", ttl=5, time=3.300001),   # +1.300001 -> rejected
        _tx("c_negative", "m0", ttl=5, time=1.0),     # -1.0 -> rejected
        _tx("wrong_same_ttl", "m0", ttl=6, time=3.0), # ttl_u != ttl_v + 1 -> rejected
        _tx("wrong_skip_ttl", "m0", ttl=4, time=3.0), # skipped ttl -> rejected
        _tx("wrong_higher_ttl", "m0", ttl=7, time=3.0),
    ]
    res = infer_edges_ttl_causality(
        events,
        mode="unique_candidate_only",
        transmission_delay=1.0,
        timing_jitter=0.3,
    )
    assert res.min_delay == 0.7
    assert res.max_delay == 1.3
    assert res.candidate_edges == {("c_low_ok", "p"), ("c_high_ok", "p")}


def test_overlapping_messages_do_not_cross_pair_by_ttl():
    # Even when ttl and delta match numerically, distinct message_id prevents mixing.
    events = [
        _tx("u", "msg-A", ttl=6, time=1.0),
        _tx("v", "msg-B", ttl=5, time=2.0),
    ]
    res = infer_edges_ttl_causality(events, mode="all_candidates")
    assert res.candidate_edges == set()
    assert res.diagnostics.no_candidate_events == 2


def test_unique_candidate_does_not_imply_proven_physical_edge():
    # Two disconnected nodes happen to transmit at consecutive TTLs within delay window.
    events = [
        _tx("n0", "m0", ttl=6, time=0.0),
        _tx("n1", "m0", ttl=5, time=1.0),
    ]
    res = infer_edges_ttl_causality(events, mode="unique_candidate_only")
    assert res.candidate_edges == {("n0", "n1")}
    assert res.diagnostics.unique_candidate_events == 1

    # Evaluating against an empty physical/forwarding topology confirms candidate
    # transitions are not treated as confirmed physical edges.
    dual = evaluate_ttl_candidate_topology(
        candidate_edges=res.candidate_edges,
        identity_to_node={"n0": 0, "n1": 1},
        first_arrival_tree_edges=set(),
        ground_truth_edges=set(),
    )
    assert dual.first_arrival_forwarding_metrics["false_positives"] == 1
    assert dual.physical_graph_metrics["false_positives"] == 1


def test_chain_and_diamond_ambiguity_modes_and_diagnostics():
    # Chain: 0 - 1 - 2 - 3 flooded from source=0. Node 3 is a degree-1 leaf and
    # emits no forwarding transmission, leaving edge (2, 3) unobservable.
    chain = nx.path_graph(4)
    chain_secrets = generate_simulation_secrets(chain, seed=1)
    chain_sim = simulate_workload_scenario(
        graph=chain,
        schedule=[MessageScheduleItem(message_id="c0", source=0, ttl=4, start_time=0.0)],
        epoch=1,
        node_secrets=chain_secrets,
    )
    chain_ttl = infer_edges_ttl_causality(chain_sim.observer_events, mode="unique_candidate_only")
    assert chain_ttl.diagnostics.evaluated_child_events == 3
    assert chain_ttl.diagnostics.no_candidate_events == 1  # source node 0
    assert chain_ttl.diagnostics.unique_candidate_events == 2
    assert chain_ttl.diagnostics.ambiguous_events == 0
    assert math.isclose(chain_ttl.diagnostics.unique_candidate_fraction, 2.0 / 3.0)
    assert math.isclose(chain_ttl.diagnostics.mean_candidate_set_size, 2.0 / 3.0)
    assert chain_ttl.diagnostics.max_candidate_set_size == 1

    chain_eval = evaluate_ttl_graph_inference(
        workload_result=chain_sim,
        scenario="B0",
        node_count=4,
        seed=1,
        epoch=1,
        mode="unique_candidate_only",
    )
    assert chain_eval.first_arrival_forwarding_metrics["true_positives"] == 2
    assert chain_eval.first_arrival_forwarding_metrics["false_negatives"] == 1
    assert chain_eval.physical_graph_metrics["false_negatives"] == 1

    # Adding a second flood originating at leaf node 3 makes edge (2, 3) observable.
    chain_two_sources = simulate_workload_scenario(
        graph=chain,
        schedule=[
            MessageScheduleItem(message_id="c0", source=0, ttl=4, start_time=0.0),
            MessageScheduleItem(message_id="c1", source=3, ttl=4, start_time=10.0),
        ],
        epoch=1,
        node_secrets=chain_secrets,
    )
    chain_two_eval = evaluate_ttl_graph_inference(
        workload_result=chain_two_sources,
        scenario="B0",
        node_count=4,
        seed=1,
        epoch=1,
        mode="unique_candidate_only",
    )
    assert chain_two_eval.first_arrival_forwarding_metrics["f1_score"] == 1.0
    assert chain_two_eval.physical_graph_metrics["f1_score"] == 1.0

    # Diamond: 0-1, 0-2, 1-3, 2-3 -> node 3 sees concurrent parents {1, 2} (ambiguity = 2).
    diamond = nx.Graph([(0, 1), (0, 2), (1, 3), (2, 3)])
    diamond_secrets = generate_simulation_secrets(diamond, seed=2)
    diamond_sim = simulate_workload_scenario(
        graph=diamond,
        schedule=[MessageScheduleItem(message_id="d0", source=0, ttl=3, start_time=0.0)],
        epoch=1,
        node_secrets=diamond_secrets,
    )

    obs_unique = infer_edges_ttl_causality(diamond_sim.observer_events, mode="unique_candidate_only")
    assert obs_unique.diagnostics.evaluated_child_events == 4
    assert obs_unique.diagnostics.no_candidate_events == 1
    assert obs_unique.diagnostics.unique_candidate_events == 2
    assert obs_unique.diagnostics.ambiguous_events == 1
    assert obs_unique.diagnostics.max_candidate_set_size == 2
    assert obs_unique.candidate_edges == {("stable-node-0", "stable-node-1"), ("stable-node-0", "stable-node-2")}

    obs_bounded_k1 = infer_edges_ttl_causality(
        diamond_sim.observer_events, mode="ambiguity_bounded", max_parent_candidates=1
    )
    assert obs_bounded_k1.candidate_edges == obs_unique.candidate_edges

    obs_bounded_k2 = infer_edges_ttl_causality(
        diamond_sim.observer_events, mode="ambiguity_bounded", max_parent_candidates=2
    )
    obs_all = infer_edges_ttl_causality(diamond_sim.observer_events, mode="all_candidates")
    assert obs_bounded_k2.candidate_edges == obs_all.candidate_edges
    assert len(obs_all.candidate_edges) == 4
    assert math.isclose(
        obs_all.candidate_edge_fractional_weight[("stable-node-1", "stable-node-3")],
        0.5,
    )


def test_dual_evaluation_targets_remain_strictly_separate():
    # Triangle 0-1-2-0: edge {1, 2} drops duplicates and is absent from first_arrival_tree_edges.
    triangle = nx.cycle_graph(3)
    secrets = generate_simulation_secrets(triangle, seed=3)
    sim = simulate_workload_scenario(
        graph=triangle,
        schedule=[MessageScheduleItem(message_id="t0", source=0, ttl=3, start_time=0.0)],
        epoch=1,
        node_secrets=secrets,
        dynamic_identity_enabled=True,
        restricted_disclosure_enabled=True,
    )
    assert len(sim.first_arrival_tree_edges) == 2
    assert len(sim.ground_truth_edges) == 3

    eval_res = evaluate_ttl_graph_inference(
        workload_result=sim,
        scenario="B3",
        node_count=3,
        seed=3,
        epoch=1,
        mode="unique_candidate_only",
    )
    fwd = eval_res.first_arrival_forwarding_metrics
    phys = eval_res.physical_graph_metrics

    assert fwd["target"] == "first_arrival_forwarding_edges"
    assert phys["target"] == "physical_graph_edges"
    assert fwd["target_edge_count"] == 2
    assert phys["target_edge_count"] == 3
    assert fwd["false_negatives"] == 0
    assert phys["false_negatives"] == 1
    assert eval_res.announcement_only_physical_metrics["f1_score"] == 0.0


def test_observer_isolation_api_compatibility_and_validation():
    for bad_call in (
        lambda: infer_edges_ttl_causality([], mode="invalid_mode"),
        lambda: infer_edges_ttl_causality([], mode="unique_candidate_only", max_parent_candidates=2),
        lambda: infer_edges_ttl_causality([], mode="ambiguity_bounded", max_parent_candidates=0),
        lambda: infer_edges_ttl_causality([], mode="all_candidates", max_parent_candidates=2),
        lambda: infer_edges_ttl_causality([], min_delay=2.0, max_delay=1.0),
        lambda: infer_edges_ttl_causality([{"sender": "a", "ttl": 2, "time": 1.0}]),
    ):
        with pytest.raises(ValueError):
            bad_call()

    # Pass sanitized observer events through real API sanitizer -> TTL inference.
    evaluations = run_ttl_graph_inference_comparison(
        node_counts=(10,),
        seed=11,
        epoch=1,
        num_messages=4,
        ttl=8,
        timing_jitter=0.2,
    )
    assert len(evaluations) == 12  # 4 scenarios x 3 modes
    for ev in evaluations:
        assert ev.first_arrival_forwarding_metrics["target"] == "first_arrival_forwarding_edges"
        assert ev.physical_graph_metrics["target"] == "physical_graph_edges"
        assert 0.0 <= ev.diagnostics.unique_candidate_fraction <= 1.0
        assert (
            ev.diagnostics.no_candidate_events
            + ev.diagnostics.unique_candidate_events
            + ev.diagnostics.ambiguous_events
            == ev.diagnostics.evaluated_child_events
        )
        if ev.scenario in ("B0", "B1"):
            assert ev.announcement_only_physical_metrics["f1_score"] == 1.0
        else:
            assert ev.announcement_only_physical_metrics["f1_score"] == 0.0

    # End-to-end API sanitizer compatibility check on B3 multi-message run.
    graph = nx.path_graph(6)
    secrets = generate_simulation_secrets(graph, seed=11)
    sim_e0 = simulate_workload_scenario(
        graph=graph,
        schedule=[MessageScheduleItem(message_id="m0", source=0, ttl=5, start_time=0.0)],
        epoch=0,
        node_secrets=secrets,
        dynamic_identity_enabled=True,
        restricted_disclosure_enabled=True,
    )
    sim_e1 = simulate_workload_scenario(
        graph=graph,
        schedule=[MessageScheduleItem(message_id="m1", source=0, ttl=5, start_time=0.0)],
        epoch=1,
        node_secrets=secrets,
        dynamic_identity_enabled=True,
        restricted_disclosure_enabled=True,
    )
    obs_resp = project_observer_identity_investigation(
        investigation_id="stage3-ttl-sanitizer",
        config=IdentityInvestigationCreateRequest(
            scenario="B3",
            node_count=6,
            seed=11,
            epochs=[0, 1],
            ttl=5,
        ),
        multi_run=SimpleNamespace(epoch_results=[(0, sim_e0), (1, sim_e1)]),
        corr_results=[],
    )
    payload_text = json.dumps(obs_resp.model_dump())
    for forbidden in (
        "receiver",
        "first_arrival_parent",
        "first_arrival_tree_edges",
        "ground_truth_edges",
        "identity_to_node",
    ):
        assert forbidden not in payload_text

    ttl_from_sanitized = infer_edges_ttl_causality(
        obs_resp.epochs[0].observed_events,
        mode="unique_candidate_only",
    )
    # Leaf node 5 never forwards under single source 0, leaving 4 observable links (0..4).
    assert len(ttl_from_sanitized.candidate_edges) == 4
