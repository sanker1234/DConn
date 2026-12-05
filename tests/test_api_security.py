"""Server-side Observer privacy isolation tests inspecting serialized JSON across B0-B3."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
import pytest

from dconn_api.app import create_app


FORBIDDEN_OBSERVER_KEYS = {
    "receiver",
    "receiver_slot",
    "delivered",
    "delivery_time",
    "delivery_times",
    "ground_truth_edges",
    "identity_to_node",
    "degree",
    "true_positives",
    "false_positives",
    "false_negatives",
    "precision",
    "recall",
    "f1_score",
    "jaccard",
    "delivery_ratio",
    "inferred_neighbours",
    "edge_classifications",
    "true_links",
    "latency_stats",
    "overhead",
    "duplicate_drops",
    "direct_metrics",
    "exact_metrics",
    "approximate_metrics",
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


@pytest.mark.parametrize("scenario", ["B0", "B1", "B2", "B3"])
def test_observer_simulation_and_trace_strip_all_evaluator_fields(client: TestClient, scenario: str):
    created = client.post(
        "/api/v1/simulations",
        json={"scenario": scenario, "node_count": 14, "seed": 22, "epoch": 1},
    ).json()
    run_id = created["run_id"]

    # Fetch evaluator first to obtain a guaranteed ground-truth edge, then attempt to pass it in observer mode
    eval_json = client.get(f"/api/v1/simulations/{run_id}", params={"perspective": "evaluator_truth"}).json()
    truth_edge = eval_json["ground_truth_edges"][0]

    obs_resp = client.get(
        f"/api/v1/simulations/{run_id}",
        params={"perspective": "observer", "selected_edge": f"{truth_edge[0]},{truth_edge[1]}"},
    )
    assert obs_resp.status_code == 200
    obs_json = obs_resp.json()

    leaf_keys = {path.split(".")[-1] for path, _ in _walk_keys(obs_json)}
    leaked = FORBIDDEN_OBSERVER_KEYS & leaf_keys
    assert not leaked, f"Leaked evaluator keys in Observer simulation ({scenario}): {leaked}"

    # Nodes must be sorted by visible_id rather than true internal node-0..N ordering
    vis_ids = [n["visible_id"] for n in obs_json["nodes"]]
    assert vis_ids == sorted(vis_ids)
    assert len(obs_json["announcements"]) == 14
    assert [a["identity"] for a in obs_json["announcements"]] == sorted(
        a["identity"] for a in obs_json["announcements"]
    )
    for node in obs_json["nodes"]:
        assert "id" not in node
        assert "neighbours" not in node
        ann = node.get("announcement")
        if scenario in ("B2", "B3"):
            # Must NEVER attach domain-separated announcement_id onto visible_id nodes via identity_to_node
            assert ann is None
            assert int(node["tx_count"]) > 0
            assert obs_json["inferred_edges"] == []
            assert obs_json["selected_edge"] is None
        else:
            assert ann is not None and isinstance(ann.get("neighbours"), list)

    for ann in obs_json["announcements"]:
        if scenario in ("B2", "B3"):
            assert "neighbours" not in ann
        else:
            assert isinstance(ann.get("neighbours"), list)

    # Trace endpoint also excludes receiver & evaluator metadata
    trace_resp = client.get(f"/api/v1/simulations/{run_id}/trace", params={"perspective": "observer"})
    assert trace_resp.status_code == 200
    trace_json = trace_resp.json()
    trace_keys = {path.split(".")[-1] for path, _ in _walk_keys(trace_json)}
    assert not (FORBIDDEN_OBSERVER_KEYS & trace_keys)
    assert all("receiver" not in tx for tx in trace_json["transmissions"])


def test_observer_comparison_and_identity_investigation_strip_truth(client: TestClient):
    cmp_id = client.post(
        "/api/v1/comparisons",
        json={"node_count": 12, "seed": 11, "epoch": 1},
    ).json()["comparison_id"]
    cmp_obs = client.get(f"/api/v1/comparisons/{cmp_id}", params={"perspective": "observer"}).json()
    cmp_keys = {path.split(".")[-1] for path, _ in _walk_keys(cmp_obs)}
    assert not (FORBIDDEN_OBSERVER_KEYS & cmp_keys)
    assert "summary" not in cmp_obs

    for scenario in ("B0", "B1", "B2", "B3"):
        inv_id = client.post(
            "/api/v1/identity/investigations",
            json={"scenario": scenario, "node_count": 12, "seed": 11, "epochs": [0, 1, 2]},
        ).json()["investigation_id"]
        inv_obs = client.get(
            f"/api/v1/identity/investigations/{inv_id}",
            params={"perspective": "observer"},
        ).json()
        inv_keys = {path.split(".")[-1] for path, _ in _walk_keys(inv_obs)}
        assert not (FORBIDDEN_OBSERVER_KEYS & inv_keys)
        assert inv_obs["perspective"] == "observer"
