"""Numerical and trace parity regression tests between src/dconn/ and dconn_api."""

from __future__ import annotations

from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi.testclient import TestClient
import pytest

from dashboard.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
)
from dashboard.services.data_loader import load_all_datasets
from dconn.experiments import (
    SCENARIOS,
    evaluate_multi_epoch_correlations,
    run_multi_epoch_suite,
)
from dconn.metrics import (
    calculate_communication_overhead,
    calculate_delivery_ratio,
    calculate_graph_reconstruction_metrics,
    calculate_latency_statistics,
)
from dconn.simulation import generate_simulation_secrets, simulate_privacy_scenario
from dconn.topology import generate_mesh_topology
from dconn_api.app import create_app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


@pytest.mark.parametrize(
    "scenario,node_count,seed,timing_jitter",
    [
        ("B0", 10, 11, 0.0),
        ("B1", 18, 22, 0.0),
        ("B2", 18, 42, 0.2),
        ("B3", 50, 11, 0.2),
    ],
)
def test_simulation_api_numerical_and_trace_parity(
    client: TestClient,
    scenario: str,
    node_count: int,
    seed: int,
    timing_jitter: float,
):
    epoch = 2
    ttl = 10
    delay = 1.0

    # 1. Direct Python engine execution
    graph = generate_mesh_topology(node_count=node_count, extra_edge_probability=0.15, seed=seed)
    secrets = generate_simulation_secrets(graph, seed=seed)
    settings = SCENARIOS[scenario]
    direct_res = simulate_privacy_scenario(
        graph=graph,
        source=0,
        message_id=f"dconn-live-{scenario}-e{epoch}",
        ttl=ttl,
        epoch=epoch,
        node_secrets=secrets,
        dynamic_identity_enabled=settings["dynamic_identity_enabled"],
        restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
        transmission_delay=delay,
        timing_jitter=timing_jitter,
        timing_seed=1000 + seed + epoch,
    )
    direct_graph_m = calculate_graph_reconstruction_metrics(
        observer_result=direct_res.observer_result,
        identity_to_node=direct_res.identity_to_node,
        ground_truth_edges=direct_res.ground_truth_edges,
    )
    direct_deliv = calculate_delivery_ratio(graph, direct_res.flood_result, ttl=ttl)
    direct_lat = calculate_latency_statistics(direct_res.flood_result)
    direct_ovh = calculate_communication_overhead(direct_res.flood_result)

    # 2. FastAPI POST -> GET execution
    run_id = client.post(
        "/api/v1/simulations",
        json={
            "scenario": scenario,
            "node_count": node_count,
            "seed": seed,
            "epoch": epoch,
            "ttl": ttl,
            "transmission_delay": delay,
            "timing_jitter": timing_jitter,
            "extra_edge_probability": 0.15,
        },
    ).json()["run_id"]

    api_eval = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "evaluator_truth"}).json()

    assert api_eval["delivery_ratio"] == pytest.approx(direct_deliv, rel=1e-12, abs=1e-12)
    assert api_eval["duplicate_drops"] == direct_res.flood_result.duplicate_drops
    assert api_eval["overhead"]["transmissions"] == direct_ovh["transmissions"]

    for key in ("delivered_messages", "mean_latency", "median_latency", "p95_latency"):
        assert api_eval["latency_stats"][key] == pytest.approx(direct_lat[key], rel=1e-12, abs=1e-12)

    for key in ("true_positives", "false_positives", "false_negatives", "precision", "recall", "f1_score", "jaccard"):
        assert api_eval["metrics"][key] == pytest.approx(direct_graph_m[key], rel=1e-12, abs=1e-12)

    # Exact transmission trace parity (including unrounded float64 timing under jitter)
    assert len(api_eval["transmissions"]) == len(direct_res.flood_result.transmissions)
    for api_tx, eng_tx in zip(api_eval["transmissions"], direct_res.flood_result.transmissions):
        assert api_tx["sender"] == eng_tx["sender"]
        assert api_tx["receiver"] == eng_tx["receiver"]
        assert api_tx["ttl"] == eng_tx["ttl"]
        assert api_tx["time"] == pytest.approx(eng_tx["time"], rel=1e-12, abs=1e-12)
        assert api_tx["message_id"] == eng_tx["message_id"]

    # Observer event count & timestamps match observer_events identically
    api_obs = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "observer"}).json()
    assert len(api_obs["transmissions"]) == len(direct_res.observer_events)
    for obs_tx, eng_obs in zip(api_obs["transmissions"], direct_res.observer_events):
        assert obs_tx["sender_visible"] == eng_obs["sender"]
        assert obs_tx["ttl"] == eng_obs["ttl"]
        assert obs_tx["time"] == pytest.approx(eng_obs["time"], rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("scenario", ["B0", "B1", "B2", "B3"])
def test_identity_investigation_correlation_parity(client: TestClient, scenario: str):
    epochs = (0, 1, 2, 3)
    node_count = 16
    seed = 11
    jitter = 0.2
    tol = 0.45

    suite = run_multi_epoch_suite(
        node_counts=(node_count,),
        epochs=epochs,
        seed=seed,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=jitter,
        timing_seed=1000 + seed,
    )
    direct_run = next(r for r in suite if r.scenario == scenario)
    direct_corr = evaluate_multi_epoch_correlations(direct_run, approximate_timing_tolerance=tol)

    inv_id = client.post(
        "/api/v1/identity/investigations",
        json={
            "scenario": scenario,
            "node_count": node_count,
            "seed": seed,
            "epochs": list(epochs),
            "ttl": 10,
            "transmission_delay": 1.0,
            "timing_jitter": jitter,
            "timing_tolerance": tol,
        },
    ).json()["investigation_id"]

    api_inv = client.get(
        f"/api/v1/identity/investigations/{inv_id}",
        params={"perspective": "evaluator_truth"},
    ).json()

    assert len(api_inv["transitions"]) == len(direct_corr)
    for api_t, eng_t in zip(api_inv["transitions"], direct_corr):
        assert {tuple(p) for p in api_t["direct_predicted_links"]} == eng_t.direct_predicted_links
        assert {tuple(p) for p in api_t["exact_predicted_links"]} == eng_t.predicted_links
        assert {tuple(p) for p in api_t["approximate_predicted_links"]} == eng_t.approximate_predicted_links

        for field_name, eng_m in (
            ("direct_metrics", eng_t.direct_metrics),
            ("exact_metrics", eng_t.metrics),
            ("approximate_metrics", eng_t.approximate_metrics),
        ):
            assert api_t[field_name]["true_positives"] == eng_m.true_positives
            assert api_t[field_name]["false_positives"] == eng_m.false_positives
            assert api_t[field_name]["false_negatives"] == eng_m.false_negatives
            assert api_t[field_name]["precision"] == pytest.approx(eng_m.precision, rel=1e-12, abs=1e-12)
            assert api_t[field_name]["recall"] == pytest.approx(eng_m.recall, rel=1e-12, abs=1e-12)
            assert api_t[field_name]["f1_score"] == pytest.approx(eng_m.f1_score, rel=1e-12, abs=1e-12)


def test_canonical_analytics_parity(client: TestClient):
    bundle = load_all_datasets()
    direct_matrix = build_scenario_comparison_matrix(bundle, node_count=100, timing_jitter=0.0)
    direct_timing = compute_timing_jitter_deltas(bundle)
    direct_conf = compute_graph_confusion_summary(bundle)

    api_summary = client.get("/api/v1/analytics/summary", params={"node_count": 100, "timing_jitter": 0.0}).json()
    assert len(api_summary["scenario_matrix"]) == len(direct_matrix)
    assert len(api_summary["timing_deltas"]) == len(direct_timing)
    assert len(api_summary["confusion_summary"]) == len(direct_conf)

    for api_row, eng_row in zip(api_summary["scenario_matrix"], direct_matrix.to_dict(orient="records")):
        assert api_row["scenario"] == eng_row["scenario"]
        for metric_key in ("direct_f1", "exact_traffic_f1", "approximate_traffic_f1", "graph_f1", "graph_jaccard"):
            assert api_row[metric_key] == pytest.approx(eng_row[metric_key], rel=1e-12, abs=1e-12)
