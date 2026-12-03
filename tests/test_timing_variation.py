
import networkx as nx
import pytest

from dconn.flooding import simulate_flood


def run_timed_flood(timing_seed, timing_jitter=0.2):
    graph = nx.path_graph(6)

    return simulate_flood(
        graph=graph,
        source=0,
        message_id="timing-test",
        ttl=5,
        transmission_delay=1.0,
        timing_jitter=timing_jitter,
        timing_seed=timing_seed,
    )


def test_same_seed_produces_same_timing():
    first = run_timed_flood(timing_seed=42)
    second = run_timed_flood(timing_seed=42)

    first_times = [
        event["time"] for event in first.transmissions
    ]

    second_times = [
        event["time"] for event in second.transmissions
    ]

    assert first_times == second_times


def test_different_seeds_can_produce_different_timing():
    first = run_timed_flood(timing_seed=42)
    second = run_timed_flood(timing_seed=99)

    first_times = [
        event["time"] for event in first.transmissions
    ]

    second_times = [
        event["time"] for event in second.transmissions
    ]

    assert first_times != second_times


def test_zero_jitter_preserves_original_timing():
    graph = nx.path_graph(6)

    original = simulate_flood(
        graph=graph,
        source=0,
        message_id="timing-test",
        ttl=5,
        transmission_delay=1.0,
    )

    zero_jitter = simulate_flood(
        graph=graph,
        source=0,
        message_id="timing-test",
        ttl=5,
        transmission_delay=1.0,
        timing_jitter=0.0,
        timing_seed=99,
    )

    assert original.transmissions == zero_jitter.transmissions
    assert original.delivery_times == zero_jitter.delivery_times


def test_timing_variation_does_not_change_delivery_set():
    first = run_timed_flood(timing_seed=42)
    second = run_timed_flood(timing_seed=99)

    assert first.delivered_nodes == second.delivered_nodes
    assert first.duplicate_drops == second.duplicate_drops


def test_jitter_cannot_exceed_base_delay():
    graph = nx.path_graph(3)

    with pytest.raises(ValueError):
        simulate_flood(
            graph=graph,
            source=0,
            message_id="timing-test",
            ttl=2,
            transmission_delay=1.0,
            timing_jitter=1.5,
        )


def test_negative_jitter_is_rejected():
    graph = nx.path_graph(3)

    with pytest.raises(ValueError):
        simulate_flood(
            graph=graph,
            source=0,
            message_id="timing-test",
            ttl=2,
            timing_jitter=-0.1,
        )
