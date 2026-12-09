"""API contract, numerical parity, determinism, and Observer security tests for Stage 3 TTL inference."""

from __future__ import annotations

import math
from typing import Any

from fastapi.testclient import TestClient
import pytest

from dconn.experiments import SCENARIOS, run_ttl_graph_inference_comparison
from dconn.metrics import (
    calculate_graph_reconstruction_metrics,
    evaluate_ttl_candidate_topology,
)
from dconn.observer import infer_edges_ttl_causality
from dconn.simulation import (
    generate_epoch_workload,
    generate_simulation_secrets,
    simulate_workload_scenario,
)
from dconn.topology import generate_mesh_topology
from dconn_api.app import create_app


FORBIDDEN_TTL_OBSERVER_KEYS = {
    "id",
    "true_id",
    "receiver",
    "receiver_slot",
    "delivered",
    "delivery_time",
    "delivery_times",
    "ground_truth_edges",
    "first_arrival_parent",
    "first_arrival_tree_edges",
    "true_first_arrival_parent",
    "identity_to_node",
    "degree",
    "inferred_neighbours",
    "candidate_neighbours",
    "edge_classifications",
    "first_arrival_target",
    "physical_target",
    "first_arrival_forwarding_metrics",
    "physical_graph_metrics",
    "announcement_only_metrics",
    "target_edges",
    "true_positives",
    "false_positives",
    "false_negatives",
    "precision",
    "recall",
    "f1_score",
    "jaccard",
}


def _walk_keys(obj: Any, prefix: str = "") -> list[tuple[str, Any]]:
    pairs: list[tuple[str, Any]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            pairs.append((path, v))
            pairs.extend(_walk_keys(v, path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            pairs.extend(_walk_keys(item, f"{prefix}[{idx}]"))
    return pairs


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_ttl_api_matches_established_stage3_experiment_schedule_and_results():
    """Verify API injection_jitter=timing_jitter matches run_ttl_graph_inference_comparison exactly."""
    from dconn_api.app import create_app

    app = create_app()
    local_client = TestClient(app)
    req_body = {
        "scenario": "B3",
        "node_count": 12,
        "seed": 11,
        "epoch": 1,
        "num_messages": 6,
        "ttl": 10,
        "transmission_delay": 1.0,
        "timing_jitter": 0.2,
        "delay_padding": 0.0,
        "extra_edge_probability": 0.15,
        "timing_seed": 1011,
        "workload_seed": 2011,
        "mode": "ambiguity_bounded",
        "max_parent_candidates": 2,
    }

    inf_id = local_client.post("/api/v1/ttl-inference", json=req_body).json()["inference_id"]
    api_eval = local_client.get(
        f"/api/v1/ttl-inference/{inf_id}",
        params={"perspective": "evaluator_overlay"},
    ).json()

    # Verify stored workload schedule matches direct Stage 3 generate_epoch_workload call
    stored = app.state.store.get_ttl_inference(inf_id)
    assert stored is not None
    graph = generate_mesh_topology(node_count=12, extra_edge_probability=0.15, seed=11)
    expected_schedule = generate_epoch_workload(
        graph=graph,
        num_messages=6,
        epoch=1,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.2,
        injection_jitter=0.2,
        workload_seed=2011,
        timing_seed=1011,
        stationary_schedule=True,
    )
    actual_schedule = stored.scenarios["B3"].workload_result.flood_result.schedule
    assert actual_schedule == expected_schedule

    # Also verify against run_ttl_graph_inference_comparison() end-to-end
    stage3_evals = run_ttl_graph_inference_comparison(
        node_counts=(12,),
        seed=11,
        epoch=1,
        num_messages=6,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.2,
        extra_edge_probability=0.15,
        modes=("ambiguity_bounded",),
        max_parent_candidates=2,
        delay_padding=0.0,
        timing_seed=1011,
        workload_seed=2011,
    )
    assert len(stage3_evals) == 4
    for ev in stage3_evals:
        sc_eval = api_eval["scenarios"][ev.scenario]
        assert len(sc_eval["candidate_edges"]) == ev.candidate_edge_count
        assert sc_eval["diagnostics"]["evaluated_child_events"] == ev.diagnostics.evaluated_child_events
        assert sc_eval["diagnostics"]["unique_candidate_fraction"] == pytest.approx(
            ev.diagnostics.unique_candidate_fraction, rel=1e-12, abs=1e-12
        )
        assert sc_eval["first_arrival_target"]["metrics"]["f1_score"] == pytest.approx(
            ev.first_arrival_forwarding_metrics["f1_score"], rel=1e-12, abs=1e-12
        )
        assert sc_eval["physical_target"]["metrics"]["f1_score"] == pytest.approx(
            ev.physical_graph_metrics["f1_score"], rel=1e-12, abs=1e-12
        )
        assert sc_eval["announcement_only_metrics"]["f1_score"] == pytest.approx(
            ev.announcement_only_physical_metrics["f1_score"], rel=1e-12, abs=1e-12
        )


def test_ttl_inference_post_get_lifecycle_determinism_and_404(client: TestClient):
    assert client.get("/api/v1/ttl-inference").status_code == 405
    assert client.get("/api/v1/ttl-inference/ttl_nonexistent").status_code == 404

    payload = {
        "scenario": "B3",
        "node_count": 14,
        "seed": 11,
        "epoch": 1,
        "num_messages": 4,
        "ttl": 8,
        "transmission_delay": 1.0,
        "timing_jitter": 0.2,
        "delay_padding": 0.0,
        "extra_edge_probability": 0.15,
        "timing_seed": 1011,
        "workload_seed": 2011,
        "mode": "ambiguity_bounded",
        "max_parent_candidates": 2,
    }
    r1 = client.post("/api/v1/ttl-inference", json=payload)
    assert r1.status_code == 201
    created1 = r1.json()
    assert created1["cached"] is False
    inf_id = created1["inference_id"]

    # Second POST hits deterministic cache
    r2 = client.post("/api/v1/ttl-inference", json=payload)
    assert r2.status_code == 200
    created2 = r2.json()
    assert created2["cached"] is True
    assert created2["inference_id"] == inf_id

    # Fresh app instance produces identical deterministic ID & payload
    fresh_client = TestClient(create_app())
    r_fresh = fresh_client.post("/api/v1/ttl-inference", json=payload)
    assert r_fresh.json()["inference_id"] == inf_id

    obs = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "observer"}).json()
    ev_truth = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "evaluator_truth"}).json()
    ev_overlay = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "evaluator_overlay"}).json()

    assert obs["perspective"] == "observer"
    assert ev_truth["perspective"] == "evaluator_truth"
    assert ev_overlay["perspective"] == "evaluator_overlay"
    assert set(obs["scenarios"].keys()) == {"B0", "B1", "B2", "B3"}
    assert set(ev_overlay["scenarios"].keys()) == {"B0", "B1", "B2", "B3"}


@pytest.mark.parametrize(
    "bad_body",
    [
        {"mode": "invalid_mode"},
        {"mode": "unique_candidate_only", "max_parent_candidates": 2},
        {"mode": "ambiguity_bounded", "max_parent_candidates": 0},
        {"mode": "all_candidates", "max_parent_candidates": 2},
        {"transmission_delay": 0.5, "timing_jitter": 0.8},
        {"delay_padding": -0.1},
        {"node_count": 1},
        {"node_count": 101},
        {"num_messages": 0},
        {"num_messages": 13},
        {"unexpected_extra_field": 42},
    ],
)
def test_ttl_inference_validation_rejects_invalid_configs(client: TestClient, bad_body: dict):
    resp = client.post("/api/v1/ttl-inference", json=bad_body)
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "mode,max_k",
    [
        ("unique_candidate_only", None),
        ("ambiguity_bounded", 2),
        ("all_candidates", None),
    ],
)
def test_ttl_inference_numerical_parity_with_engine(
    client: TestClient,
    mode: str,
    max_k: int | None,
):
    req_body = {
        "scenario": "B3",
        "node_count": 12,
        "seed": 22,
        "epoch": 1,
        "num_messages": 4,
        "ttl": 8,
        "transmission_delay": 1.0,
        "timing_jitter": 0.2,
        "delay_padding": 0.05,
        "extra_edge_probability": 0.15,
        "timing_seed": 1022,
        "workload_seed": 2022,
        "mode": mode,
        "max_parent_candidates": max_k,
    }
    inf_id = client.post("/api/v1/ttl-inference", json=req_body).json()["inference_id"]
    api_obs = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "observer"}).json()
    api_eval = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "evaluator_overlay"}).json()

    # Compute ground truth directly via src/dconn/
    graph = generate_mesh_topology(node_count=12, extra_edge_probability=0.15, seed=22)
    secrets = generate_simulation_secrets(graph, seed=22)
    schedule = generate_epoch_workload(
        graph=graph,
        num_messages=4,
        epoch=1,
        ttl=8,
        transmission_delay=1.0,
        timing_jitter=0.2,
        injection_jitter=0.2,
        workload_seed=2022,
        timing_seed=1022,
        stationary_schedule=True,
    )

    for sc_name, settings in SCENARIOS.items():
        wr = simulate_workload_scenario(
            graph=graph,
            schedule=schedule,
            epoch=1,
            node_secrets=secrets,
            dynamic_identity_enabled=bool(settings["dynamic_identity_enabled"]),
            restricted_disclosure_enabled=bool(settings["restricted_disclosure_enabled"]),
            transmission_delay=1.0,
            timing_jitter=0.2,
            timing_seed=1022 + 1,
        )
        eng_ttl = infer_edges_ttl_causality(
            transmissions=wr.observer_events,
            mode=mode,  # type: ignore[arg-type]
            max_parent_candidates=max_k,
            transmission_delay=1.0,
            timing_jitter=0.2,
            delay_padding=0.05,
        )
        eng_ann = calculate_graph_reconstruction_metrics(
            observer_result=wr.observer_result,
            identity_to_node=wr.identity_to_node,
            ground_truth_edges=wr.ground_truth_edges,
        )
        eng_dual = evaluate_ttl_candidate_topology(
            candidate_edges=eng_ttl.candidate_edges,
            identity_to_node=wr.identity_to_node,
            first_arrival_tree_edges=wr.first_arrival_tree_edges,
            ground_truth_edges=wr.ground_truth_edges,
        )

        sc_obs = api_obs["scenarios"][sc_name]
        sc_eval = api_eval["scenarios"][sc_name]

        # 1. All seven TTL diagnostics match identically
        d_api = sc_obs["diagnostics"]
        d_eng = eng_ttl.diagnostics
        assert d_api["evaluated_child_events"] == d_eng.evaluated_child_events
        assert d_api["no_candidate_events"] == d_eng.no_candidate_events
        assert d_api["unique_candidate_events"] == d_eng.unique_candidate_events
        assert d_api["ambiguous_events"] == d_eng.ambiguous_events
        assert d_api["mean_candidate_set_size"] == pytest.approx(d_eng.mean_candidate_set_size, rel=1e-12, abs=1e-12)
        assert d_api["max_candidate_set_size"] == d_eng.max_candidate_set_size
        assert d_api["unique_candidate_fraction"] == pytest.approx(d_eng.unique_candidate_fraction, rel=1e-12, abs=1e-12)

        # 2. Candidate observations, counts, support, and fractional weights match
        assert len(sc_obs["candidate_edges"]) == len(eng_ttl.candidate_edges)
        assert len(sc_obs["candidate_observations"]) == len(eng_ttl.candidate_observations)
        for obs_api, obs_eng in zip(sc_obs["candidate_observations"], eng_ttl.candidate_observations):
            assert obs_api["message_id"] == obs_eng.message_id
            assert obs_api["child_visible"] == obs_eng.child_identity
            assert obs_api["child_ttl"] == obs_eng.child_ttl
            assert obs_api["candidate_parents"] == list(obs_eng.candidate_parents)
            assert obs_api["candidate_count"] == len(obs_eng.candidate_parents)

        api_edge_map = {
            tuple(sorted((e["u_visible"], e["v_visible"]))): (e["support"], e["fractional_weight"], e["supporting_observation_indices"])
            for e in sc_obs["candidate_edges"]
        }
        assert set(api_edge_map.keys()) == eng_ttl.candidate_edges
        for edge_vis, (sup, fw, obs_idxs) in api_edge_map.items():
            assert sup == eng_ttl.candidate_edge_support[edge_vis]
            assert fw == pytest.approx(eng_ttl.candidate_edge_fractional_weight[edge_vis], rel=1e-12, abs=1e-12)
            assert len(obs_idxs) == sup

        # 3. Separate Target 1 & Target 2 metrics + announcement-only metrics match
        for target_key, eng_target_m in (
            ("first_arrival_target", eng_dual.first_arrival_forwarding_metrics),
            ("physical_target", eng_dual.physical_graph_metrics),
        ):
            m_api = sc_eval[target_key]["metrics"]
            for field in ("true_positives", "false_positives", "false_negatives", "inferred_edge_count", "target_edge_count"):
                assert m_api[field] == eng_target_m[field]
            for ffield in ("precision", "recall", "f1_score", "jaccard"):
                assert m_api[ffield] == pytest.approx(eng_target_m[ffield], rel=1e-12, abs=1e-12)

        assert sc_eval["announcement_only_metrics"]["f1_score"] == pytest.approx(
            eng_ann["f1_score"], rel=1e-12, abs=1e-12
        )


@pytest.mark.parametrize(
    "mode,max_k",
    [
        ("unique_candidate_only", None),
        ("ambiguity_bounded", 2),
        ("all_candidates", None),
    ],
)
def test_ttl_observer_security_isolation_across_b0_to_b3_and_modes(
    client: TestClient,
    mode: str,
    max_k: int | None,
):
    inf_id = client.post(
        "/api/v1/ttl-inference",
        json={
            "scenario": "B3",
            "node_count": 14,
            "seed": 11,
            "epoch": 1,
            "num_messages": 2,
            "ttl": 8,
            "transmission_delay": 1.0,
            "timing_jitter": 0.2,
            "timing_seed": 1011,
            "workload_seed": 2011,
            "mode": mode,
            "max_parent_candidates": max_k,
        },
    ).json()["inference_id"]

    # Attempt passing a physical-only edge via selected_edge in Observer mode
    eval_resp = client.get(f"/api/v1/ttl-inference/{inf_id}", params={"perspective": "evaluator_overlay"}).json()
    phys_only_edge = eval_resp["scenarios"]["B3"]["physical_target"]["target_edges"][0]

    obs_resp = client.get(
        f"/api/v1/ttl-inference/{inf_id}",
        params={"perspective": "observer", "selected_edge": f"{phys_only_edge[0]},{phys_only_edge[1]}"},
    )
    assert obs_resp.status_code == 200
    obs_json = obs_resp.json()

    # Recursive key-walk check against all forbidden evaluator keys
    leaf_keys = {path.split(".")[-1].split("[")[0] for path, _ in _walk_keys(obs_json)}
    leaked = FORBIDDEN_TTL_OBSERVER_KEYS & leaf_keys
    assert not leaked, f"Leaked evaluator keys in Observer TTL payload ({mode}): {leaked}"

    for sc_name in ("B0", "B1", "B2", "B3"):
        sc_obs = obs_json["scenarios"][sc_name]
        vis_ids = [n["visible_id"] for n in sc_obs["nodes"]]
        assert vis_ids == sorted(vis_ids)

        # Observer diagnostics, candidate edges, support, and fractional weights remain accessible
        assert "diagnostics" in sc_obs
        for edge in sc_obs["candidate_edges"]:
            assert edge["support"] >= 1
            assert 0.0 < edge["fractional_weight"] and math.isfinite(edge["fractional_weight"])

        if sc_name in ("B2", "B3"):
            assert sc_obs["disclosure_mode"] == "minimum_disclosure_token"
            assert sc_obs["announcement_inferred_edges"] == []
            # Silent (un-transmitted) nodes must never be linked or leaked in B2/B3 Observer nodes
            for node in sc_obs["nodes"]:
                assert "neighbours" not in node
                assert node["tx_count"] > 0
                assert node["announcement"] is None
            for ann in sc_obs["announcements"]:
                assert "neighbours" not in ann
        else:
            assert sc_obs["disclosure_mode"] == "ordinary_list"
            for node in sc_obs["nodes"]:
                assert "neighbours" not in node
            assert all(isinstance(ann.get("neighbours"), list) for ann in sc_obs["announcements"])
