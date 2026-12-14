"""Tests for the additive Custom Topology save/load, validation, and simulation endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from dconn.experiments import SCENARIOS
from dconn.metrics import calculate_graph_reconstruction_metrics
from dconn.simulation import generate_simulation_secrets, simulate_privacy_scenario
from dconn.topology import generate_mesh_topology
from dconn_api.app import create_app
from tests.test_api_security import FORBIDDEN_OBSERVER_KEYS, _walk_keys


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def _sample_nodes() -> list[dict[str, Any]]:
    return [
        {"id": 0, "label": "Gateway", "x": 0.15, "y": 0.25},
        {"id": 1, "label": "Relay-A", "x": 0.45, "y": 0.25},
        {"id": 2, "label": "Relay-B", "x": 0.55, "y": 0.70},
        {"id": 3, "label": "Leaf-C", "x": 0.82, "y": 0.48},
    ]


def _sample_edges() -> list[dict[str, int]]:
    return [
        {"u": 0, "v": 1},
        {"u": 1, "v": 2},
        {"u": 2, "v": 3},
    ]


def test_custom_topology_save_list_load_and_delete(client: TestClient, tmp_path: Path, monkeypatch):
    import dconn_api.services.data_loader as dl_mod

    monkeypatch.setattr(dl_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    # Empty initially
    r_empty = client.get("/api/v1/custom-topologies")
    assert r_empty.status_code == 200
    assert r_empty.json()["topologies"] == []

    # Save custom topology
    r_save = client.post(
        "/api/v1/custom-topologies",
        json={
            "name": "Lab Ring Topology",
            "nodes": _sample_nodes(),
            "edges": _sample_edges(),
            "source_node_id": 1,
        },
    )
    assert r_save.status_code == 201
    saved = r_save.json()
    topo_id = saved["topology_id"]
    assert topo_id.startswith("topo_")
    assert saved["name"] == "Lab Ring Topology"
    assert saved["node_count"] == 4
    assert saved["edge_count"] == 3
    assert saved["source_node_id"] == 1

    # Stored separately from canonical results and custom_runs
    topo_file = tmp_path / "processed" / "custom_topologies" / f"{topo_id}.json"
    assert topo_file.is_file()
    assert not (tmp_path / "processed" / "custom_runs").exists()

    # List and load by ID
    r_list = client.get("/api/v1/custom-topologies")
    assert r_list.status_code == 200
    assert [t["topology_id"] for t in r_list.json()["topologies"]] == [topo_id]

    r_load = client.get(f"/api/v1/custom-topologies/{topo_id}")
    assert r_load.status_code == 200
    assert r_load.json()["nodes"][0]["label"] == "Gateway"
    assert len(r_load.json()["edges"]) == 3

    # Delete and confirm gone
    r_del = client.delete(f"/api/v1/custom-topologies/{topo_id}")
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True
    assert client.get(f"/api/v1/custom-topologies/{topo_id}").status_code == 404
    assert client.delete(f"/api/v1/custom-topologies/{topo_id}").status_code == 404


def test_custom_topology_validation_rejects_invalid_graphs(client: TestClient, tmp_path: Path, monkeypatch):
    import dconn_api.services.data_loader as dl_mod

    monkeypatch.setattr(dl_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    # Fewer than 2 nodes
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "One Node",
                "nodes": [{"id": 0, "label": "N0", "x": 0.5, "y": 0.5}],
                "edges": [],
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Blank name
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "   ",
                "nodes": _sample_nodes(),
                "edges": _sample_edges(),
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Self-connection
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "Self Loop",
                "nodes": _sample_nodes(),
                "edges": [{"u": 1, "v": 1}],
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Duplicate undirected edge (0,1) and (1,0)
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "Duplicate Edge",
                "nodes": _sample_nodes(),
                "edges": [{"u": 0, "v": 1}, {"u": 1, "v": 0}],
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Unknown node in edge
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "Unknown Endpoint",
                "nodes": _sample_nodes(),
                "edges": [{"u": 0, "v": 99}],
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Duplicate node IDs
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "Duplicate Node ID",
                "nodes": [
                    {"id": 0, "label": "A", "x": 0.2, "y": 0.2},
                    {"id": 0, "label": "B", "x": 0.8, "y": 0.8},
                ],
                "edges": [],
                "source_node_id": 0,
            },
        ).status_code
        == 422
    )

    # Missing source node
    assert (
        client.post(
            "/api/v1/custom-topologies",
            json={
                "name": "Missing Source",
                "nodes": _sample_nodes(),
                "edges": _sample_edges(),
                "source_node_id": 99,
            },
        ).status_code
        == 422
    )

    # Simulation rejects 0 edges or timing_jitter > transmission_delay
    assert (
        client.post(
            "/api/v1/custom-topologies/simulations",
            json={
                "nodes": _sample_nodes(),
                "edges": [],
                "source_node_id": 0,
                "scenario": "B0",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/custom-topologies/simulations",
            json={
                "nodes": _sample_nodes(),
                "edges": _sample_edges(),
                "source_node_id": 0,
                "scenario": "B0",
                "transmission_delay": 0.5,
                "timing_jitter": 0.8,
            },
        ).status_code
        == 422
    )

    # Path traversal rejected on topology ID
    assert client.get("/api/v1/custom-topologies/..etc").status_code == 422
    assert client.delete("/api/v1/custom-topologies/..etc").status_code == 422


@pytest.mark.parametrize("scenario", ["B0", "B1", "B2", "B3"])
def test_custom_topology_simulation_and_observer_isolation(client: TestClient, scenario: str):
    # Use a non-zero custom source node (id=2) and exact custom edges
    r_sim = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "topology_name": "4-Node Line",
            "nodes": _sample_nodes(),
            "edges": _sample_edges(),
            "source_node_id": 2,
            "scenario": scenario,
            "seed": 11,
            "epoch": 1,
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert r_sim.status_code == 201
    run_id = r_sim.json()["run_id"]
    assert run_id.startswith("csim_")

    # Evaluator Truth checks exact custom topology ground truth & source_id
    eval_data = client.get(
        f"/api/v1/simulations/{run_id}", params={"perspective": "evaluator_truth"}
    ).json()
    assert eval_data["source_id"] == 2
    assert [tuple(e) for e in eval_data["ground_truth_edges"]] == [(0, 1), (1, 2), (2, 3)]
    assert eval_data["delivery_ratio"] == 1.0
    assert eval_data["transmissions"][0]["sender"] == 2

    # Observer (Public) must strictly exclude source_id, true IDs, receiver, ground_truth_edges
    obs_data = client.get(
        f"/api/v1/simulations/{run_id}", params={"perspective": "observer"}
    ).json()
    obs_keys = {path.split(".")[-1] for path, _ in _walk_keys(obs_data)}
    assert "source_id" not in obs_keys
    assert not (FORBIDDEN_OBSERVER_KEYS & obs_keys)
    if scenario in ("B2", "B3"):
        assert obs_data["inferred_edges"] == []
        assert all(n.get("announcement") is None for n in obs_data["nodes"])
    else:
        assert len(obs_data["inferred_edges"]) == 3


def test_default_simulation_path_unchanged_by_custom_topology(client: TestClient):
    """Existing /api/v1/simulations continues using generate_mesh_topology identically."""
    r_default = client.post(
        "/api/v1/simulations",
        json={
            "scenario": "B0",
            "node_count": 12,
            "seed": 22,
            "epoch": 1,
            "ttl": 8,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
            "extra_edge_probability": 0.15,
        },
    )
    assert r_default.status_code == 201
    run_id = r_default.json()["run_id"]
    eval_data = client.get(
        f"/api/v1/simulations/{run_id}", params={"perspective": "evaluator_truth"}
    ).json()

    graph = generate_mesh_topology(node_count=12, extra_edge_probability=0.15, seed=22)
    secrets = generate_simulation_secrets(graph, seed=22)
    settings = SCENARIOS["B0"]
    direct = simulate_privacy_scenario(
        graph=graph,
        source=0,
        message_id="dconn-live-B0-e1",
        ttl=8,
        epoch=1,
        node_secrets=secrets,
        dynamic_identity_enabled=settings["dynamic_identity_enabled"],
        restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=1000 + 22 + 1,
    )
    direct_metrics = calculate_graph_reconstruction_metrics(
        observer_result=direct.observer_result,
        identity_to_node=direct.identity_to_node,
        ground_truth_edges=direct.ground_truth_edges,
    )

    assert eval_data["source_id"] == 0
    assert [tuple(e) for e in eval_data["ground_truth_edges"]] == sorted(
        tuple(sorted(e)) for e in graph.edges()
    )
    assert eval_data["metrics"] == direct_metrics


def test_custom_simulation_registry_scoping_and_analysis_integrations(client: TestClient):
    """Verify custom run registry, B0-B3 comparisons, Identity multi-epoch, TTL inference, and Timing sweeps."""
    sim_resp = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "topology_name": "Line-4 Source-2",
            "nodes": _sample_nodes(),
            "edges": _sample_edges(),
            "source_node_id": 2,
            "scenario": "B1",
            "seed": 19,
            "epoch": 2,
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.2,
        },
    )
    assert sim_resp.status_code in (200, 201)
    custom_run_id = sim_resp.json()["run_id"]

    # 1. Run Registry Observer vs Evaluator Isolation
    eval_list = client.get(
        "/api/v1/custom-topologies/simulations",
        params={"perspective": "evaluator_truth"},
    ).json()
    eval_entry = next(r for r in eval_list["runs"] if r["run_id"] == custom_run_id)
    assert eval_entry["topology_name"] == "Line-4 Source-2"
    assert eval_entry["node_count"] == 4
    assert eval_entry["edge_count"] == 3
    assert eval_entry["source_node_id"] == 2
    assert eval_entry["scenario"] == "B1"

    obs_list = client.get(
        "/api/v1/custom-topologies/simulations",
        params={"perspective": "observer"},
    ).json()
    obs_entry = next(r for r in obs_list["runs"] if r["run_id"] == custom_run_id)
    assert obs_entry["topology_name"] == "Line-4 Source-2"
    assert obs_entry["node_count"] == 4
    assert obs_entry["scenario"] == "B1"
    assert "edge_count" not in obs_entry
    assert "source_node_id" not in obs_entry
    assert not (FORBIDDEN_OBSERVER_KEYS & {p.split(".")[-1] for p, _ in _walk_keys(obs_list)})

    # 2. Experiments & Graph Forensics B0-B3 comparison on the exact custom topology
    cmp_resp = client.post(
        "/api/v1/custom-topologies/comparisons",
        json={
            "custom_run_id": custom_run_id,
            "seed": 19,
            "epoch": 2,
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert cmp_resp.status_code in (200, 201)
    cmp_id = cmp_resp.json()["comparison_id"]
    assert cmp_id.startswith("ccmp_")

    cmp_eval = client.get(
        f"/api/v1/comparisons/{cmp_id}", params={"perspective": "evaluator_overlay"}
    ).json()
    assert set(cmp_eval["scenarios"].keys()) == {"B0", "B1", "B2", "B3"}
    for sc in ("B0", "B1", "B2", "B3"):
        sc_snap = cmp_eval["scenarios"][sc]
        assert sc_snap["source_id"] == 2
        assert [tuple(e) for e in sc_snap["ground_truth_edges"]] == [(0, 1), (1, 2), (2, 3)]

    cmp_obs = client.get(
        f"/api/v1/comparisons/{cmp_id}", params={"perspective": "observer"}
    ).json()
    assert not (FORBIDDEN_OBSERVER_KEYS & {p.split(".")[-1] for p, _ in _walk_keys(cmp_obs)})

    # Unknown custom_run_id returns 404
    assert (
        client.post(
            "/api/v1/custom-topologies/comparisons",
            json={"custom_run_id": "csim_missing"},
        ).status_code
        == 404
    )

    # 3. Identity Lab multi-epoch investigation (rejects single epoch, supports >= 2 epochs)
    assert (
        client.post(
            "/api/v1/custom-topologies/investigations",
            json={"custom_run_id": custom_run_id, "epochs": [0]},
        ).status_code
        == 422
    )
    inv_resp = client.post(
        "/api/v1/custom-topologies/investigations",
        json={
            "custom_run_id": custom_run_id,
            "scenario": "B1",
            "seed": 19,
            "epochs": [0, 1, 2],
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
            "timing_tolerance": 0.45,
        },
    )
    assert inv_resp.status_code in (200, 201)
    inv_id = inv_resp.json()["investigation_id"]
    assert inv_id.startswith("cinv_")

    inv_eval = client.get(
        f"/api/v1/identity/investigations/{inv_id}", params={"perspective": "evaluator_truth"}
    ).json()
    assert len(inv_eval["epochs"]) == 3
    assert len(inv_eval["transitions"]) == 2

    inv_obs = client.get(
        f"/api/v1/identity/investigations/{inv_id}", params={"perspective": "observer"}
    ).json()
    assert not (FORBIDDEN_OBSERVER_KEYS & {p.split(".")[-1] for p, _ in _walk_keys(inv_obs)})

    # 4. Graph Forensics Stage 3 TTL-Causality inference on custom graph
    ttl_resp = client.post(
        "/api/v1/custom-topologies/ttl-inference",
        json={
            "custom_run_id": custom_run_id,
            "scenario": "B3",
            "seed": 19,
            "epoch": 2,
            "num_messages": 4,
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.2,
            "delay_padding": 0.0,
            "mode": "unique_candidate_only",
        },
    )
    assert ttl_resp.status_code in (200, 201)
    ttl_id = ttl_resp.json()["inference_id"]
    assert ttl_id.startswith("cttl_")

    ttl_eval = client.get(
        f"/api/v1/ttl-inference/{ttl_id}", params={"perspective": "evaluator_overlay"}
    ).json()
    assert [tuple(e) for e in ttl_eval["scenarios"]["B3"]["physical_target"]["target_edges"]] == [
        (0, 1),
        (1, 2),
        (2, 3),
    ]
    ttl_obs = client.get(
        f"/api/v1/ttl-inference/{ttl_id}", params={"perspective": "observer"}
    ).json()
    ttl_obs_keys = {p.split(".")[-1] for p, _ in _walk_keys(ttl_obs)}
    assert "target_edges" not in ttl_obs_keys
    assert "true_first_arrival_parent" not in ttl_obs_keys
    assert not (FORBIDDEN_OBSERVER_KEYS & ttl_obs_keys)

    # 5. Timing & Data custom timing-tolerance sweep
    swp_resp = client.post(
        "/api/v1/custom-topologies/timing-sweeps",
        json={
            "custom_run_id": custom_run_id,
            "seed": 19,
            "timing_jitter": 0.2,
            "tolerances": [0.0, 0.45],
            "epochs": [0, 1, 2],
            "ttl": 6,
            "transmission_delay": 1.0,
        },
    )
    assert swp_resp.status_code in (200, 201)
    swp_id = swp_resp.json()["sweep_id"]
    assert swp_id.startswith("cswp_")
    swp_data = client.get(f"/api/v1/timing/sweeps/{swp_id}").json()
    assert len(swp_data["rows"]) == 4
