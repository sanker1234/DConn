"""Stage 4 API integration tests for Graph Forensics and Timing & Data."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from dashboard.services.data_loader import load_all_datasets
from dashboard.services.simulation_service import run_timing_tolerance_sweep
from dconn_api.app import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


@pytest.mark.parametrize("scenario", ["B0", "B1", "B2", "B3"])
def test_graph_forensics_edge_classifications_and_observer_privacy(client: TestClient, scenario: str):
    run_id = client.post(
        "/api/v1/simulations",
        json={
            "scenario": scenario,
            "node_count": 16,
            "seed": 11,
            "epoch": 1,
            "ttl": 10,
            "extra_edge_probability": 0.15,
        },
    ).json()["run_id"]

    # Observer perspective must never return ground-truth edges, metrics, or TP/FP/FN
    obs = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "observer"}).json()
    assert obs["perspective"] == "observer"
    assert "ground_truth_edges" not in obs
    assert "edge_classifications" not in obs
    assert "metrics" not in obs
    if scenario in ("B0", "B1"):
        assert obs["telemetry"]["disclosure_mode"] == "ordinary_list"
        assert len(obs["inferred_edges"]) > 0
        assert all(isinstance(a.get("neighbours"), list) for a in obs["announcements"])
    else:
        assert obs["telemetry"]["disclosure_mode"] == "minimum_disclosure_token"
        assert obs["inferred_edges"] == []
        assert all("neighbours" not in a for a in obs["announcements"])

    # Evaluator overlay must report accurate TP / FN classifications across B0-B3
    ev = client.get(
        f"/api/v1/simulations/{run_id}",
        params={"perspective": "evaluator_overlay"},
    ).json()
    assert ev["perspective"] == "evaluator_overlay"
    statuses = {e["status"] for e in ev["edge_classifications"]}
    if scenario in ("B0", "B1"):
        assert "tp" in statuses
        assert ev["metrics"]["f1_score"] == pytest.approx(1.0)
    else:
        assert statuses == {"fn"}
        assert ev["metrics"]["f1_score"] == pytest.approx(0.0)


def test_timing_sweep_parity_and_unrounded_canonical_datasets(client: TestClient):
    tolerances = [0.0, 0.2, 0.45]
    direct_df = run_timing_tolerance_sweep(
        node_count=16,
        seed=11,
        timing_jitter=0.2,
        tolerances=tuple(tolerances),
        epochs=(0, 1, 2, 3),
        ttl=10,
        transmission_delay=1.0,
    )

    sweep_id = client.post(
        "/api/v1/timing/sweeps",
        json={
            "node_count": 16,
            "seed": 11,
            "timing_jitter": 0.2,
            "tolerances": tolerances,
            "epochs": [0, 1, 2, 3],
            "ttl": 10,
            "transmission_delay": 1.0,
        },
    ).json()["sweep_id"]

    api_rows = client.get(f"/api/v1/timing/sweeps/{sweep_id}").json()["rows"]
    assert len(api_rows) == len(direct_df)
    for api_r, eng_r in zip(api_rows, direct_df.to_dict(orient="records")):
        assert api_r["scenario"] == eng_r["scenario"]
        assert api_r["timing_tolerance"] == pytest.approx(eng_r["timing_tolerance"], rel=1e-12, abs=1e-12)
        assert api_r["exact_f1"] == pytest.approx(eng_r["exact_f1"], rel=1e-12, abs=1e-12)
        assert api_r["approximate_f1"] == pytest.approx(eng_r["approximate_f1"], rel=1e-12, abs=1e-12)

    # Canonical dataset filter preserves exact unrounded values from CSV
    bundle = load_all_datasets()
    csv_row = bundle.correlation_summary[
        (bundle.correlation_summary["scenario"] == "B3")
        & (bundle.correlation_summary["node_count"] == 50)
        & (bundle.correlation_summary["timing_jitter"] == 0.2)
        & (bundle.correlation_summary["attack"] == "approximate_traffic")
    ].iloc[0]

    api_ds = client.get(
        "/api/v1/datasets/correlation_summary",
        params={"scenario": "B3", "node_count": 50, "timing_jitter": 0.2, "attack": "approximate_traffic"},
    ).json()
    assert api_ds["filtered_rows"] == 1
    assert api_ds["rows"][0]["f1_mean"] == pytest.approx(float(csv_row["f1_mean"]), rel=1e-15, abs=1e-15)
