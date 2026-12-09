import json
import math
from types import SimpleNamespace

import networkx as nx
import pytest

from dconn.flooding import (
    MessageScheduleItem,
    build_staggered_message_schedule,
    compute_non_overlapping_slot_stride,
    compute_worst_case_flood_horizon,
    simulate_flood,
    simulate_multi_message_flood,
)
from dconn.observer import observe_transmissions
from dconn_api.sanitizer import project_observer_identity_investigation
from dconn_api.schemas import IdentityInvestigationCreateRequest


def test_single_message_equivalence_with_simulate_flood():
    graph = nx.erdos_renyi_graph(12, 0.35, seed=7)
    if not nx.is_connected(graph):
        graph = nx.path_graph(12)

    for jitter in (0.0, 0.2):
        baseline = simulate_flood(
            graph=graph,
            source=0,
            message_id="msg-equiv",
            ttl=6,
            transmission_delay=1.0,
            timing_jitter=jitter,
            timing_seed=101,
        )
        multi = simulate_multi_message_flood(
            graph=graph,
            schedule=[
                MessageScheduleItem(
                    message_id="msg-equiv",
                    source=0,
                    ttl=6,
                    start_time=0.0,
                )
            ],
            transmission_delay=1.0,
            timing_jitter=jitter,
            timing_seed=101,
        )

        assert multi.transmissions == baseline.transmissions
        assert multi.delivered_nodes["msg-equiv"] == baseline.delivered_nodes
        assert multi.delivery_times["msg-equiv"] == baseline.delivery_times
        assert multi.duplicate_drops["msg-equiv"] == baseline.duplicate_drops
        assert multi.total_duplicate_drops == baseline.duplicate_drops


def test_multiple_messages_maintain_independent_seen_sets():
    graph = nx.path_graph(5)
    schedule = [
        MessageScheduleItem(message_id="m0", source=0, ttl=4, start_time=0.0),
        MessageScheduleItem(message_id="m1", source=0, ttl=4, start_time=1.5),
    ]

    result = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.0,
    )

    assert result.delivered_nodes["m0"] == {0, 1, 2, 3, 4}
    assert result.delivered_nodes["m1"] == {0, 1, 2, 3, 4}
    assert result.delivery_times["m0"] == {0: 0.0, 1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0}
    assert result.delivery_times["m1"] == {0: 1.5, 1: 2.5, 2: 3.5, 3: 4.5, 4: 5.5}


def test_deterministic_event_traces_and_provenance():
    graph = nx.cycle_graph(6)
    schedule = build_staggered_message_schedule(
        sources=[0, 3, 5],
        ttl=4,
        transmission_delay=1.0,
        timing_jitter=0.2,
        injection_jitter=0.2,
        injection_seed=88,
    )

    first = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.2,
        timing_seed=555,
    )
    second = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.2,
        timing_seed=555,
    )

    assert first.transmissions == second.transmissions
    assert first.delivery_times == second.delivery_times
    assert first.first_arrival_parent == second.first_arrival_parent
    assert first.first_arrival_tree_edges == second.first_arrival_tree_edges


def test_first_arrival_provenance_chain_diamond_and_triangle():
    # 1. Chain: 0 - 1 - 2 - 3
    chain = nx.path_graph(4)
    chain_res = simulate_multi_message_flood(
        graph=chain,
        schedule=[MessageScheduleItem(message_id="c", source=0, ttl=4, start_time=0.0)],
    )
    assert chain_res.first_arrival_parent["c"] == {1: 0, 2: 1, 3: 2}
    assert chain_res.first_arrival_tree_edges == {(0, 1), (1, 2), (2, 3)}
    assert chain_res.duplicate_drops["c"] == 0

    # 2. Diamond: 0-1, 0-2, 1-3, 2-3 (node 1 delivers node 3 first by sorted order)
    diamond = nx.Graph([(0, 1), (0, 2), (1, 3), (2, 3)])
    diamond_res = simulate_multi_message_flood(
        graph=diamond,
        schedule=[MessageScheduleItem(message_id="d", source=0, ttl=3, start_time=0.0)],
    )
    assert diamond_res.first_arrival_parent["d"] == {1: 0, 2: 0, 3: 1}
    assert diamond_res.first_arrival_tree_edges == {(0, 1), (0, 2), (1, 3)}
    assert (2, 3) not in diamond_res.first_arrival_tree_edges
    # 2->3 is dropped at node 3, and node 3's forwarding to 2 is dropped at node 2.
    assert diamond_res.duplicate_drops["d"] == 2

    # 3. Triangle: 0-1-2-0 (1<->2 drops duplicates in both directions)
    triangle = nx.cycle_graph(3)
    triangle_res = simulate_multi_message_flood(
        graph=triangle,
        schedule=[MessageScheduleItem(message_id="t", source=0, ttl=3, start_time=0.0)],
    )
    assert triangle_res.first_arrival_parent["t"] == {1: 0, 2: 0}
    assert triangle_res.first_arrival_tree_edges == {(0, 1), (0, 2)}
    assert (1, 2) not in triangle_res.first_arrival_tree_edges
    assert triangle_res.duplicate_drops["t"] == 2


def test_duplicate_drops_excluded_under_jitter_conservation():
    graph = nx.complete_graph(5)
    schedule = build_staggered_message_schedule(
        sources=[0, 2, 4],
        ttl=4,
        transmission_delay=1.0,
        timing_jitter=0.25,
    )
    res = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.25,
        timing_seed=19,
    )

    total_acceptances = sum(len(parents) for parents in res.first_arrival_parent.values())
    assert total_acceptances + res.total_duplicate_drops == len(res.transmissions)
    for item in res.schedule:
        assert item.source not in res.first_arrival_parent[item.message_id]
        for child, parent in res.first_arrival_parent[item.message_id].items():
            assert tuple(sorted((parent, child))) in res.first_arrival_tree_edges


def test_ttl_termination_in_multi_message_flood():
    graph = nx.path_graph(6)
    schedule = [
        MessageScheduleItem(message_id="zero", source=0, ttl=0, start_time=0.0),
        MessageScheduleItem(message_id="two", source=0, ttl=2, start_time=1.0),
    ]
    res = simulate_multi_message_flood(graph=graph, schedule=schedule)

    assert res.delivered_nodes["zero"] == {0}
    assert res.delivery_times["zero"] == {0: 0.0}
    assert res.first_arrival_parent["zero"] == {}
    assert [e for e in res.transmissions if e["message_id"] == "zero"] == []

    assert res.delivered_nodes["two"] == {0, 1, 2}
    assert res.first_arrival_parent["two"] == {1: 0, 2: 1}


def test_staggered_schedule_produces_nonzero_intra_node_intervals():
    graph = nx.path_graph(5)
    schedule = build_staggered_message_schedule(
        sources=[0, 4, 2],
        ttl=5,
        transmission_delay=1.0,
        timing_jitter=0.2,
        injection_jitter=0.2,
        injection_seed=12,
    )
    res = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.2,
        timing_seed=34,
    )

    times_by_sender: dict[int, list[float]] = {}
    for ev in res.transmissions:
        times_by_sender.setdefault(ev["sender"], []).append(ev["time"])

    non_zero_senders = 0
    for timestamps in times_by_sender.values():
        ordered = sorted(timestamps)
        if any((ordered[i] - ordered[i - 1]) > 0.0 for i in range(1, len(ordered))):
            non_zero_senders += 1

    assert non_zero_senders >= 3


def test_flood_horizon_and_non_overlapping_slot_separation():
    horizon = compute_worst_case_flood_horizon(ttl=10, transmission_delay=1.0, timing_jitter=0.4)
    assert math.isclose(horizon, 14.0)

    stride = compute_non_overlapping_slot_stride(
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.4,
        injection_jitter=0.4,
        guard=1.0,
    )
    assert math.isclose(stride, 15.8)

    graph = nx.path_graph(12)
    schedule = build_staggered_message_schedule(
        sources=[0, 5, 11, 2],
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.4,
        injection_jitter=0.4,
        injection_seed=77,
        guard=1.0,
    )
    res = simulate_multi_message_flood(
        graph=graph,
        schedule=schedule,
        transmission_delay=1.0,
        timing_jitter=0.4,
        timing_seed=99,
    )

    for idx in range(len(schedule) - 1):
        curr_id = schedule[idx].message_id
        next_id = schedule[idx + 1].message_id
        curr_max_delivery = max(res.delivery_times[curr_id].values())
        next_start = res.delivery_times[next_id][schedule[idx + 1].source]
        assert curr_max_delivery < next_start


def test_multi_message_validation_and_observer_separation():
    graph = nx.path_graph(4)

    with pytest.raises(ValueError, match="Duplicate message_id"):
        simulate_multi_message_flood(
            graph=graph,
            schedule=[
                MessageScheduleItem(message_id="dup", source=0, ttl=2, start_time=0.0),
                MessageScheduleItem(message_id="dup", source=1, ttl=2, start_time=5.0),
            ],
        )

    with pytest.raises(ValueError, match="start_time"):
        simulate_multi_message_flood(
            graph=graph,
            schedule=[MessageScheduleItem(message_id="neg", source=0, ttl=2, start_time=-1.0)],
        )

    # Pass actual multi-message transmissions (including receiver and evaluator-only
    # provenance) through the real API observer sanitizer.
    res_e0 = simulate_multi_message_flood(
        graph=graph,
        schedule=[
            MessageScheduleItem(message_id="m0", source=0, ttl=3, start_time=0.0),
            MessageScheduleItem(message_id="m1", source=3, ttl=3, start_time=5.0),
        ],
    )
    res_e1 = simulate_multi_message_flood(
        graph=graph,
        schedule=[
            MessageScheduleItem(message_id="m2", source=0, ttl=3, start_time=0.0),
            MessageScheduleItem(message_id="m3", source=3, ttl=3, start_time=5.0),
        ],
    )
    assert all("receiver" in ev for ev in res_e0.transmissions)
    assert len(res_e0.first_arrival_tree_edges) > 0

    multi_run = SimpleNamespace(
        epoch_results=[
            (
                0,
                SimpleNamespace(
                    observer_events=res_e0.transmissions,
                    first_arrival_parent=res_e0.first_arrival_parent,
                    first_arrival_tree_edges=res_e0.first_arrival_tree_edges,
                ),
            ),
            (
                1,
                SimpleNamespace(
                    observer_events=res_e1.transmissions,
                    first_arrival_parent=res_e1.first_arrival_parent,
                    first_arrival_tree_edges=res_e1.first_arrival_tree_edges,
                ),
            ),
        ]
    )

    sanitized_response = project_observer_identity_investigation(
        investigation_id="stage1-sanitizer-check",
        config=IdentityInvestigationCreateRequest(
            scenario="B1",
            node_count=4,
            seed=11,
            epochs=[0, 1],
            ttl=3,
        ),
        multi_run=multi_run,
        corr_results=[],
    )
    payload_text = json.dumps(sanitized_response.model_dump())

    assert "receiver" not in payload_text
    assert "first_arrival_parent" not in payload_text
    assert "first_arrival_tree_edges" not in payload_text
    assert len(sanitized_response.epochs) == 2

    sanitized_e0_events = sanitized_response.epochs[0].observed_events
    assert len(sanitized_e0_events) == len(res_e0.transmissions)
    for raw_ev, safe_ev in zip(res_e0.transmissions, sanitized_e0_events):
        assert set(safe_ev.keys()) == {"sender", "message_id", "ttl", "time"}
        assert safe_ev["sender"] == str(raw_ev["sender"])
        assert safe_ev["message_id"] == raw_ev["message_id"]
        assert safe_ev["ttl"] == raw_ev["ttl"]
        assert safe_ev["time"] == raw_ev["time"]

    obs = observe_transmissions(sanitized_e0_events, [])
    assert obs.observed_transmissions == len(res_e0.transmissions)
    assert obs.inferred_edges == set()
