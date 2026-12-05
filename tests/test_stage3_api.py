"""Stage 3 API integration tests for Experiment Manager and Identity Investigation Lab."""

from __future__ import annotations

from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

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
from dconn.topology import generate_mesh_topology
from dconn_api.app import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_b0_to_b3_comparison_numerical_parity_and_observer_isolation(client: TestClient):
    node_count = 14
    seed = 11
    epoch = 1
    ttl = 10
    delay = 1.0

    # 1. Direct Python engine calculation across B0-B3
    graph = generate_mesh_topology(node_count=node_count, seed=seed)
    direct_runs = {
        run.scenario: run.result
        for run in run_experiment_suite(
            node_counts=(node_count,),
            seed=seed,
            epoch=epoch,
            ttl=ttl,
            transmission_delay=delay,
        )
    }

    # 2. API POST/GET lifecycle
    comp_id = client.post(
        "/api/v1/comparisons",
        json={
            "node_count": node_count,
            "seed": seed,
            "epoch": epoch,
            "ttl": ttl,
            "transmission_delay": delay,
            "timing_jitter": 0.0,
        },
    ).json()["comparison_id"]

    # Observer response must contain zero evaluator metrics or ground truth
    obs_cmp = client.get(f"/api/v1/comparisons/{comp_id}", params={"perspective": "observer"}).json()
    assert obs_cmp["perspective"] == "observer"
    assert "summary" not in obs_cmp
    for sc in ("B0", "B1", "B2", "B3"):
        sc_obs = obs_cmp["scenarios"][sc]
        assert "delivery_ratio" not in sc_obs
        assert "latency_stats" not in sc_obs
        assert "metrics" not in sc_obs
        assert "ground_truth_edges" not in sc_obs
        if sc in ("B2", "B3"):
            assert sc_obs["telemetry"]["disclosure_mode"] == "minimum_disclosure_token"
            assert sc_obs["inferred_edges"] == []
        else:
            assert sc_obs["telemetry"]["disclosure_mode"] == "ordinary_list"

    # Evaluator response must match dconn metrics to float precision
    eval_cmp = client.get(
        f"/api/v1/comparisons/{comp_id}",
        params={"perspective": "evaluator_truth"},
    ).json()
    for sc in ("B0", "B1", "B2", "B3"):
        res = direct_runs[sc]
        exp_deliv = calculate_delivery_ratio(graph, res.flood_result, ttl=ttl)
        exp_lat = calculate_latency_statistics(res.flood_result)
        exp_ovh = calculate_communication_overhead(res.flood_result)
        exp_gm = calculate_graph_reconstruction_metrics(
            observer_result=res.observer_result,
            identity_to_node=res.identity_to_node,
            ground_truth_edges=res.ground_truth_edges,
        )
        got = eval_cmp["scenarios"][sc]
        assert got["delivery_ratio"] == pytest.approx(exp_deliv, rel=1e-12, abs=1e-12)
        assert got["latency_stats"]["mean_latency"] == pytest.approx(exp_lat["mean_latency"], rel=1e-12, abs=1e-12)
        assert got["overhead"]["transmissions"] == exp_ovh["transmissions"]
        assert got["metrics"]["precision"] == pytest.approx(exp_gm["precision"], rel=1e-12, abs=1e-12)
        assert got["metrics"]["recall"] == pytest.approx(exp_gm["recall"], rel=1e-12, abs=1e-12)
        assert got["metrics"]["f1_score"] == pytest.approx(exp_gm["f1_score"], rel=1e-12, abs=1e-12)
        assert got["metrics"]["jaccard"] == pytest.approx(exp_gm["jaccard"], rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("scenario", list(SCENARIOS.keys()))
def test_cross_epoch_identity_investigation_b0_to_b3(client: TestClient, scenario: str):
    epochs = [0, 1, 2, 3]
    node_count = 14
    seed = 11
    jitter = 0.2
    tol = 0.45

    inv_id = client.post(
        "/api/v1/identity/investigations",
        json={
            "scenario": scenario,
            "node_count": node_count,
            "seed": seed,
            "epochs": epochs,
            "ttl": 10,
            "transmission_delay": 1.0,
            "timing_jitter": jitter,
            "timing_tolerance": tol,
        },
    ).json()["investigation_id"]

    # Observer payload omits all ground-truth node bindings and evaluation metrics
    obs = client.get(
        f"/api/v1/identity/investigations/{inv_id}",
        params={"perspective": "observer"},
    ).json()
    assert obs["perspective"] == "observer"
    assert [ep["epoch"] for ep in obs["epochs"]] == epochs
    for ep in obs["epochs"]:
        assert "identity_to_node" not in ep
        assert len(ep["signatures"]) > 0
    for tr in obs["transitions"]:
        assert "true_links" not in tr
        assert "direct_metrics" not in tr
        assert "exact_metrics" not in tr
        assert "approximate_metrics" not in tr

    # Evaluator payload matches engine correlations identically
    ev = client.get(
        f"/api/v1/identity/investigations/{inv_id}",
        params={"perspective": "evaluator_truth"},
    ).json()
    suite = run_multi_epoch_suite(
        node_counts=(node_count,),
        epochs=tuple(epochs),
        seed=seed,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=jitter,
        timing_seed=1000 + seed,
    )
    eng_run = next(r for r in suite if r.scenario == scenario)
    eng_corr = evaluate_multi_epoch_correlations(eng_run, approximate_timing_tolerance=tol)

    for api_t, eng_t in zip(ev["transitions"], eng_corr):
        if scenario in ("B0", "B2"):
            assert api_t["direct_metrics"]["f1_score"] == pytest.approx(1.0)
        else:
            assert api_t["direct_metrics"]["f1_score"] == pytest.approx(0.0)
        assert api_t["exact_metrics"]["f1_score"] == pytest.approx(eng_t.metrics.f1_score, rel=1e-12, abs=1e-12)
        assert api_t["approximate_metrics"]["f1_score"] == pytest.approx(
            eng_t.approximate_metrics.f1_score, rel=1e-12, abs=1e-12
        )


def test_custom_study_isolated_execution_and_retrieval(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
):
    import dconn_api.store as store_mod
    import dashboard.services.data_loader as dl_mod

    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    monkeypatch.setattr(dl_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    resp = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10],
            "seeds": [11, 22],
            "timing_jitters": [0.0, 0.2],
            "epochs": [0, 1, 2],
            "ttl": 10,
            "transmission_delay": 1.0,
            "approximate_timing_tolerance": 0.45,
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    deadline = time.time() + 15.0
    job_data = None
    while time.time() < deadline:
        polled = client.get(f"/api/v1/studies/jobs/{job_id}")
        assert polled.status_code == 200
        job_data = polled.json()
        if job_data["state"] in ("completed", "failed"):
            break
        time.sleep(0.05)

    assert job_data is not None and job_data["state"] == "completed"
    run_id = job_data["run_id"]
    assert run_id is not None

    detail = client.get(f"/api/v1/studies/custom/{run_id}")
    assert detail.status_code == 200
    payload = detail.json()
    # 4 scenarios x 1 node_count x 2 timing_jitters x 3 attacks = 24 summary rows
    assert len(payload["summary"]) == 24
    # 4 scenarios x 1 node_count x 2 seeds x 2 jitters x 2 transitions x 3 attacks = 96 rows
    assert len(payload["transitions"]) == 96
