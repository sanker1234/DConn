"""FastAPI REST contract and POST/GET lifecycle tests for dconn_api."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from dconn_api.app import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_health_metadata_and_readonly_datasets(client: TestClient):
    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    health = r_health.json()
    assert health["status"] == "ok"
    assert health["engine_ready"] is True
    assert health["datasets_valid"] == 5
    assert health["datasets_total"] == 5
    assert health["total_records"] > 0

    r_meta = client.get("/api/v1/metadata")
    assert r_meta.status_code == 200
    meta = r_meta.json()
    assert meta["scenarios"] == ["B0", "B1", "B2", "B3"]
    assert meta["node_counts"] == [10, 50, 100]

    r_ds = client.get("/api/v1/datasets/graph_reconstruction_study_summary")
    assert r_ds.status_code == 404  # dataset key is graph_summary

    r_ds_ok = client.get("/api/v1/datasets/graph_summary", params={"scenario": "B2", "node_count": 50})
    assert r_ds_ok.status_code == 200
    ds = r_ds_ok.json()
    assert ds["filename"] == "graph_reconstruction_study_summary.csv"
    assert ds["filtered_rows"] == 1
    assert ds["rows"][0]["f1_mean"] == 0.0

    r_an = client.get("/api/v1/analytics/summary", params={"node_count": 100, "timing_jitter": 0.0})
    assert r_an.status_code == 200
    an = r_an.json()
    assert len(an["scenario_matrix"]) == 4
    assert len(an["findings"]) >= 4


def test_simulation_post_get_lifecycle_and_validation(client: TestClient):
    # GET does not create simulations and unknown ID returns 404
    assert client.get("/api/v1/simulations").status_code == 405
    assert client.get("/api/v1/simulations/sim_nonexistent").status_code == 404

    # Invalid physics bounds and engine integer/float limits fail cleanly with 422
    bad = client.post(
        "/api/v1/simulations",
        json={"scenario": "B0", "node_count": 12, "transmission_delay": 0.5, "timing_jitter": 1.0},
    )
    assert bad.status_code == 422

    bad_epoch = client.post(
        "/api/v1/simulations",
        json={"scenario": "B0", "node_count": 12, "epoch": 2**64},
    )
    assert bad_epoch.status_code == 422

    # First POST creates (201), second identical POST hits cache (200)
    req_body = {"scenario": "B0", "node_count": 12, "seed": 11, "epoch": 1, "ttl": 10, "timing_jitter": 0.0}
    r1 = client.post("/api/v1/simulations", json=req_body)
    assert r1.status_code == 201
    created = r1.json()
    assert created["cached"] is False
    run_id = created["run_id"]

    r2 = client.post("/api/v1/simulations", json=req_body)
    assert r2.status_code == 200
    assert r2.json()["cached"] is True
    assert r2.json()["run_id"] == run_id

    # Retrieve observer, evaluator truth, evaluator overlay, and trace
    g_obs = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "observer"})
    assert g_obs.status_code == 200
    assert g_obs.json()["perspective"] == "observer"

    g_eval = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "evaluator_overlay"})
    assert g_eval.status_code == 200
    eval_data = g_eval.json()
    assert eval_data["perspective"] == "evaluator_overlay"
    assert len(eval_data["edge_classifications"]) > 0

    g_trace = client.get(f"/api/v1/simulations/{run_id}/trace", params={"perspective": "observer"})
    assert g_trace.status_code == 200
    assert g_trace.json()["total_events"] == len(eval_data["transmissions"])


def test_comparison_identity_and_timing_sweep_lifecycle(client: TestClient):
    r_cmp = client.post("/api/v1/comparisons", json={"node_count": 10, "seed": 11, "epoch": 1})
    assert r_cmp.status_code == 201
    cmp_id = r_cmp.json()["comparison_id"]

    g_cmp = client.get(f"/api/v1/comparisons/{cmp_id}", params={"perspective": "evaluator_truth"})
    assert g_cmp.status_code == 200
    assert set(g_cmp.json()["scenarios"].keys()) == {"B0", "B1", "B2", "B3"}

    r_inv = client.post(
        "/api/v1/identity/investigations",
        json={"scenario": "B1", "node_count": 10, "seed": 11, "epochs": [0, 1, 2], "timing_jitter": 0.0},
    )
    assert r_inv.status_code == 201
    inv_id = r_inv.json()["investigation_id"]
    g_inv = client.get(f"/api/v1/identity/investigations/{inv_id}", params={"perspective": "evaluator_truth"})
    assert g_inv.status_code == 200
    assert len(g_inv.json()["transitions"]) == 2

    r_swp = client.post(
        "/api/v1/timing/sweeps",
        json={"node_count": 10, "seed": 11, "timing_jitter": 0.2, "tolerances": [0.0, 0.45]},
    )
    assert r_swp.status_code == 201
    swp_id = r_swp.json()["sweep_id"]
    g_swp = client.get(f"/api/v1/timing/sweeps/{swp_id}")
    assert g_swp.status_code == 200
    assert len(g_swp.json()["rows"]) == 4  # (B0, B3) x 2 tolerances


def test_custom_study_isolation_and_path_traversal_guard(client: TestClient, tmp_path: Path, monkeypatch):
    import dconn_api.store as store_mod
    import dashboard.services.data_loader as dl_mod

    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    monkeypatch.setattr(dl_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    # Path traversal rejected cleanly
    assert client.get("/api/v1/studies/custom/..%2Fetc").status_code in (400, 404)

    r_start = client.post(
        "/api/v1/studies/custom",
        json={"node_counts": [10], "seeds": [11], "timing_jitters": [0.0], "epochs": [0, 1]},
    )
    assert r_start.status_code == 202
    job_id = r_start.json()["job_id"]

    deadline = time.time() + 10.0
    job_state = None
    while time.time() < deadline:
        polled = client.get(f"/api/v1/studies/jobs/{job_id}")
        assert polled.status_code == 200
        job_state = polled.json()
        if job_state["state"] in ("completed", "failed"):
            break
        time.sleep(0.05)

    assert job_state is not None and job_state["state"] == "completed"
    run_id = job_state["run_id"]
    assert run_id is not None
    assert (tmp_path / "processed" / "custom_runs" / run_id / "summary.csv").exists()

    listed = client.get("/api/v1/studies/custom")
    assert listed.status_code == 200
    assert any(item["run_id"] == run_id for item in listed.json())

    detail = client.get(f"/api/v1/studies/custom/{run_id}")
    assert detail.status_code == 200
    assert len(detail.json()["summary"]) > 0
