"""Comprehensive tests for Message Journey & Event Timeline across engine, API, and custom topologies."""

from __future__ import annotations

import json
import networkx as nx
import pytest
from fastapi.testclient import TestClient

from dconn.flooding import simulate_flood
from dconn.simulation import generate_simulation_secrets, simulate_privacy_scenario
from dconn.topology import generate_mesh_topology
from dconn_api.app import create_app


def _line_graph(length: int) -> nx.Graph:
    g = nx.Graph()
    g.add_nodes_from(range(length))
    for i in range(length - 1):
        g.add_edge(i, i + 1)
    return g


def _diamond_graph() -> nx.Graph:
    g = nx.Graph()
    g.add_nodes_from([0, 1, 2, 3])
    g.add_edges_from([(0, 1), (0, 2), (1, 3), (2, 3)])
    return g


def _disconnected_graph() -> nx.Graph:
    g = nx.Graph()
    g.add_nodes_from([0, 1, 2])
    g.add_edge(0, 1)
    return g


def test_engine_flood_journey_delivery_ttl_suppression_and_rng_parity() -> None:
    """Engine records destination delivery, TTL expiry, duplicate suppression, and branch provenance."""
    # 1 & 2 & 7 & 8: Reachable destination on 4-node line graph with TTL=3
    g_line = _line_graph(4)
    res_reached = simulate_flood(
        g_line,
        source=0,
        message_id="msg-line",
        ttl=3,
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=11,
        destination=3,
    )
    assert res_reached.destination == 3
    assert 3 in res_reached.delivered_nodes
    assert res_reached.delivery_times[3] == pytest.approx(3.0)
    assert set(res_reached.first_arrival_tree_edges) == {(0, 1), (1, 2), (2, 3)}
    assert res_reached.first_arrival_parent == {1: 0, 2: 1, 3: 2}

    # Chronological event ordering & TTL decrement
    events = res_reached.journey_events
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    times = [e["time"] for e in events]
    assert times == sorted(times)
    event_types = [e["event_type"] for e in events]
    assert "transmission" in event_types
    assert "reception" in event_types
    assert "forwarding" in event_types
    assert "delivery" in event_types
    dest_deliveries = [e for e in events if e["event_type"] == "delivery" and e["node"] == 3]
    assert len(dest_deliveries) == 1
    assert dest_deliveries[0]["is_destination"] is True
    tx_ttls = [e["ttl"] for e in events if e["event_type"] == "transmission"]
    assert tx_ttls == [2, 1, 0]

    # 3: Insufficient TTL prevents reaching node-3
    res_expired = simulate_flood(
        g_line,
        source=0,
        message_id="msg-expired",
        ttl=2,
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=11,
        destination=3,
    )
    assert res_expired.destination == 3
    assert 3 not in res_expired.delivered_nodes
    assert 3 not in res_expired.delivery_times
    assert all(e["node"] != 3 for e in res_expired.journey_events)

    # 4 & 5: Diamond graph produces multi-branch forwarding and duplicate suppression
    g_diamond = _diamond_graph()
    res_diamond = simulate_flood(
        g_diamond,
        source=0,
        message_id="msg-diamond",
        ttl=5,
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=11,
        destination=3,
    )
    assert 3 in res_diamond.delivered_nodes
    assert res_diamond.duplicate_drops > 0
    supp_events = [e for e in res_diamond.journey_events if e["event_type"] == "suppression"]
    assert len(supp_events) == res_diamond.duplicate_drops
    assert any(e["event_type"] == "forwarding" and e["node"] == 1 for e in res_diamond.journey_events)
    assert any(e["event_type"] == "forwarding" and e["node"] == 2 for e in res_diamond.journey_events)

    # 6: Disconnected destination reports unreachable without failing
    g_disc = _disconnected_graph()
    res_disc = simulate_flood(
        g_disc,
        source=0,
        message_id="msg-disc",
        ttl=5,
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=11,
        destination=2,
    )
    assert 2 not in res_disc.delivered_nodes
    assert res_disc.delivered_nodes == {0, 1}

    # 13: Providing destination keeps underlying RNG draws & flood outcomes identical across B0-B3
    mesh = generate_mesh_topology(node_count=12, extra_edge_probability=0.15, seed=11)
    secrets = generate_simulation_secrets(mesh, seed=11)
    for dyn, restr in ((False, False), (True, False), (False, True), (True, True)):
        base = simulate_privacy_scenario(
            graph=mesh,
            source=0,
            message_id="parity-msg",
            ttl=6,
            epoch=1,
            node_secrets=secrets,
            dynamic_identity_enabled=dyn,
            restricted_disclosure_enabled=restr,
            transmission_delay=1.0,
            timing_jitter=0.25,
            timing_seed=11,
            destination=None,
        )
        with_dst = simulate_privacy_scenario(
            graph=mesh,
            source=0,
            message_id="parity-msg",
            ttl=6,
            epoch=1,
            node_secrets=secrets,
            dynamic_identity_enabled=dyn,
            restricted_disclosure_enabled=restr,
            transmission_delay=1.0,
            timing_jitter=0.25,
            timing_seed=11,
            destination=5,
        )
        assert base.flood_result.delivered_nodes == with_dst.flood_result.delivered_nodes
        assert base.flood_result.duplicate_drops == with_dst.flood_result.duplicate_drops
        assert base.flood_result.delivery_times == with_dst.flood_result.delivery_times
        assert base.observer_events == with_dst.observer_events
        assert base.observer_result.inferred_edges == with_dst.observer_result.inferred_edges
        assert with_dst.flood_result.destination == 5


def test_api_mesh_simulator_message_journey_and_observer_isolation() -> None:
    """Mesh simulator API handles message config and strictly strips private journey fields in Observer mode."""
    client = TestClient(create_app())
    secret_payload = "TOP_SECRET_COORDINATE_XYZ"

    create_res = client.post(
        "/api/v1/simulations",
        json={
            "scenario": "B3",
            "node_count": 12,
            "seed": 11,
            "epoch": 2,
            "ttl": 8,
            "transmission_delay": 1.0,
            "timing_jitter": 0.15,
            "extra_edge_probability": 0.2,
            "source_node_id": 2,
            "destination_node_id": 9,
            "message_id": "mission-9",
            "payload_label": secret_payload,
        },
    )
    assert create_res.status_code == 201
    run_id = create_res.json()["run_id"]

    # Evaluator Truth exposes complete message journey & truth forwarding edges
    ev_truth = client.get(f"/api/v1/simulations/{run_id}?perspective=evaluator_truth").json()
    assert ev_truth["source_id"] == 2
    assert ev_truth["destination_id"] == 9
    assert ev_truth["message_id"] == "mission-9"
    assert ev_truth["payload_label"] == secret_payload
    assert isinstance(ev_truth["first_arrival_tree_edges"], list)
    assert len(ev_truth["journey_events"]) > 0
    assert [e["seq"] for e in ev_truth["journey_events"]] == list(
        range(1, len(ev_truth["journey_events"]) + 1)
    )
    assert all(e["message_id"] == "mission-9" for e in ev_truth["journey_events"])

    # Compare Overlay exposes journey + attacker precision/recall/TP/FP/FN comparison
    ev_overlay = client.get(f"/api/v1/simulations/{run_id}?perspective=evaluator_overlay").json()
    assert ev_overlay["destination_id"] == 9
    assert ev_overlay["payload_label"] == secret_payload
    assert "edge_classifications" in ev_overlay
    assert "f1_score" in ev_overlay["metrics"]

    # Observer (Public) must NEVER see destination, payload, source_id, receiver, forwarding, or journey_events
    obs = client.get(f"/api/v1/simulations/{run_id}?perspective=observer").json()
    obs_dump = json.dumps(obs)
    assert secret_payload not in obs_dump
    for forbidden in (
        "source_id",
        "source_node_id",
        "destination_id",
        "destination_node_id",
        "destination_reached",
        "destination_delivery_time",
        "payload_label",
        "first_arrival_parent",
        "first_arrival_tree_edges",
        "journey_events",
    ):
        assert forbidden not in obs
        assert forbidden not in obs["config"]
    for tx in obs["transmissions"]:
        assert tx["message_id"] == "mission-9"
        assert "receiver" not in tx
        assert "delivery_time" not in tx

    # Observer trace endpoint must also enforce isolation and carry message_id
    obs_trace = client.get(f"/api/v1/simulations/{run_id}/trace?perspective=observer").json()
    assert secret_payload not in json.dumps(obs_trace)
    assert "journey_events" not in obs_trace
    assert len(obs_trace["transmissions"]) > 0
    assert all(ev["message_id"] == "mission-9" and "receiver" not in ev for ev in obs_trace["transmissions"])


def test_api_custom_topology_message_journey_and_isolation() -> None:
    """Custom Topology simulation honors source, destination, auto/custom message_id, TTL expiry, and isolation."""
    client = TestClient(create_app())

    nodes = [
        {"id": 0, "x": 0.1, "y": 0.5, "label": "Alpha"},
        {"id": 1, "x": 0.4, "y": 0.5, "label": "Relay1"},
        {"id": 2, "x": 0.7, "y": 0.5, "label": "Relay2"},
        {"id": 3, "x": 0.9, "y": 0.5, "label": "Target"},
    ]
    edges = [{"u": 0, "v": 1}, {"u": 1, "v": 2}, {"u": 2, "v": 3}]

    # Case A: Reached with auto message ID (omitted message_id) and TTL=4
    res_ok = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "topology_name": "4-Hop Line",
            "nodes": nodes,
            "edges": edges,
            "source_node_id": 0,
            "destination_node_id": 3,
            "payload_label": "CUSTOM_SECRET_PAYLOAD",
            "scenario": "B1",
            "seed": 11,
            "epoch": 1,
            "ttl": 4,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert res_ok.status_code == 201
    run_id_ok = res_ok.json()["run_id"]

    ev = client.get(f"/api/v1/simulations/{run_id_ok}?perspective=evaluator_truth").json()
    assert ev["source_id"] == 0
    assert ev["destination_id"] == 3
    assert ev["destination_reached"] is True
    assert ev["destination_delivery_time"] == pytest.approx(3.0)
    assert ev["message_id"] == "dconn-live-B1-e1"
    assert ev["payload_label"] == "CUSTOM_SECRET_PAYLOAD"
    assert [tuple(pair) for pair in ev["first_arrival_tree_edges"]] == [(0, 1), (1, 2), (2, 3)]

    # Custom topology summary list strips destination/source/payload in Observer mode
    obs_list = client.get("/api/v1/custom-topologies/simulations?perspective=observer").json()["runs"]
    assert "CUSTOM_SECRET_PAYLOAD" not in json.dumps(obs_list)
    for row in obs_list:
        assert "destination_node_id" not in row
        assert "source_node_id" not in row
        assert "payload_label" not in row

    ev_list = client.get("/api/v1/custom-topologies/simulations?perspective=evaluator_truth").json()["runs"]
    matching = [r for r in ev_list if r["run_id"] == run_id_ok]
    assert len(matching) == 1
    assert matching[0]["destination_node_id"] == 3
    assert matching[0]["payload_label"] == "CUSTOM_SECRET_PAYLOAD"

    # Case B: Insufficient TTL=2 on same custom graph -> destination not reached
    res_miss = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "topology_name": "4-Hop Line Short TTL",
            "nodes": nodes,
            "edges": edges,
            "source_node_id": 0,
            "destination_node_id": 3,
            "message_id": "short-ttl",
            "scenario": "B0",
            "seed": 11,
            "epoch": 1,
            "ttl": 2,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert res_miss.status_code == 201
    run_id_miss = res_miss.json()["run_id"]
    ev_miss = client.get(f"/api/v1/simulations/{run_id_miss}?perspective=evaluator_truth").json()
    assert ev_miss["destination_id"] == 3
    assert ev_miss["destination_reached"] is False
    assert ev_miss["destination_delivery_time"] is None
    assert ev_miss["message_id"] == "short-ttl"
    assert all(item["node"] != 3 for item in ev_miss["journey_events"])

    # Invalid destination outside custom graph returns 422
    bad_dst = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "nodes": nodes,
            "edges": edges,
            "source_node_id": 0,
            "destination_node_id": 99,
            "scenario": "B0",
            "seed": 11,
            "epoch": 1,
            "ttl": 4,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert bad_dst.status_code == 422


def test_journey_focus_first_arrival_parent_node1_to_node10_and_overlay() -> None:
    """Custom graph with source=1 and destination=10 yields exact first_arrival_parent chain, branch records, and isolation."""
    client = TestClient(create_app())
    nodes = [
        {"id": 1, "x": 0.1, "y": 0.5, "label": "N1"},
        {"id": 4, "x": 0.4, "y": 0.3, "label": "N4"},
        {"id": 7, "x": 0.7, "y": 0.3, "label": "N7"},
        {"id": 10, "x": 0.9, "y": 0.5, "label": "N10"},
        {"id": 12, "x": 0.5, "y": 0.8, "label": "BranchSide"},
    ]
    # Primary 3-hop chain 1-4-7-10 plus side branch 1-12 and longer/redundant branch 12-10
    # Add intermediate node 13 so 1-12-13-10 has 3 hops too, or make 1-4-7-10 win at deterministic delay=1.0
    # vs 1-12-13-14-10 (4 hops) so first_arrival_parent unambiguously picks 1->4->7->10.
    nodes.extend([
        {"id": 13, "x": 0.7, "y": 0.8, "label": "BranchMid"},
        {"id": 14, "x": 0.85, "y": 0.8, "label": "BranchLate"},
    ])
    edges = [
        {"u": 1, "v": 4},
        {"u": 4, "v": 7},
        {"u": 7, "v": 10},
        {"u": 1, "v": 12},
        {"u": 12, "v": 13},
        {"u": 13, "v": 14},
        {"u": 14, "v": 10},
    ]

    res = client.post(
        "/api/v1/custom-topologies/simulations",
        json={
            "topology_name": "Branch-1-to-10",
            "nodes": nodes,
            "edges": edges,
            "source_node_id": 1,
            "destination_node_id": 10,
            "message_id": "jf-1-10",
            "scenario": "B2",
            "seed": 11,
            "epoch": 1,
            "ttl": 6,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
        },
    )
    assert res.status_code == 201
    run_id = res.json()["run_id"]

    ev = client.get(f"/api/v1/simulations/{run_id}?perspective=evaluator_truth").json()
    assert ev["source_id"] == 1
    assert ev["destination_id"] == 10
    assert ev["destination_reached"] is True
    assert ev["destination_delivery_time"] == pytest.approx(3.0)
    parents = {int(k): int(v) for k, v in ev["first_arrival_parent"].items()}
    assert parents[10] == 7
    assert parents[7] == 4
    assert parents[4] == 1
    # Full flooding still records side branch edges in first_arrival_tree_edges
    tree_edges = {tuple(sorted(pair)) for pair in ev["first_arrival_tree_edges"]}
    assert (1, 4) in tree_edges and (4, 7) in tree_edges and (7, 10) in tree_edges
    assert (1, 12) in tree_edges and (12, 13) in tree_edges

    overlay = client.get(f"/api/v1/simulations/{run_id}?perspective=evaluator_overlay").json()
    assert overlay["destination_reached"] is True
    assert overlay["first_arrival_parent"] == ev["first_arrival_parent"]
    assert "edge_classifications" in overlay

    obs = client.get(f"/api/v1/simulations/{run_id}?perspective=observer").json()
    for hidden in (
        "source_id",
        "destination_id",
        "destination_reached",
        "destination_delivery_time",
        "first_arrival_parent",
        "first_arrival_tree_edges",
        "journey_events",
    ):
        assert hidden not in obs
    assert all("receiver" not in tx for tx in obs["transmissions"])
