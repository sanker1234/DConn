
import networkx as nx
import pytest

from dconn.flooding import FloodResult
from dconn.observer import ObserverResult

from dconn.metrics import (
    calculate_delivery_ratio,
    calculate_latency_statistics,
    calculate_communication_overhead,
    calculate_graph_reconstruction_metrics,
    calculate_direct_identifier_reuse,
)


def test_delivery_ratio():
    graph = nx.path_graph(4)

    result = FloodResult(
        message_id="test",
        source=0,
        delivered_nodes={0, 1, 2},
        delivery_times={0: 0.0, 1: 1.0, 2: 2.0},
    )

    ratio = calculate_delivery_ratio(graph, result, ttl=2)

    assert ratio == 1.0


def test_delivery_ratio_with_failed_delivery():
    graph = nx.path_graph(4)

    result = FloodResult(
        message_id="test",
        source=0,
        delivered_nodes={0, 1},
        delivery_times={0: 0.0, 1: 1.0},
    )

    ratio = calculate_delivery_ratio(graph, result, ttl=2)

    assert ratio == pytest.approx(2 / 3)


def test_latency_statistics():
    result = FloodResult(
        message_id="test",
        source=0,
        delivery_times={
            0: 0.0,
            1: 1.0,
            2: 2.0,
            3: 3.0,
            4: 4.0,
        },
    )

    metrics = calculate_latency_statistics(result)

    assert metrics["delivered_messages"] == 4
    assert metrics["mean_latency"] == 2.5
    assert metrics["median_latency"] == 2.5
    assert metrics["p95_latency"] == 4.0


def test_latency_without_receivers():
    result = FloodResult(
        message_id="test",
        source=0,
        delivery_times={0: 0.0},
    )

    metrics = calculate_latency_statistics(result)

    assert metrics["delivered_messages"] == 0
    assert metrics["mean_latency"] is None
    assert metrics["median_latency"] is None
    assert metrics["p95_latency"] is None


def test_communication_overhead():
    result = FloodResult(
        message_id="test",
        source=0,
        transmissions=[
            {"sender": 0, "receiver": 1},
            {"sender": 1, "receiver": 2},
            {"sender": 2, "receiver": 3},
        ],
    )

    metrics = calculate_communication_overhead(
        result,
        packet_size_bytes=100,
    )

    assert metrics["transmissions"] == 3
    assert metrics["estimated_bytes"] == 300


def test_communication_overhead_without_packet_size():
    result = FloodResult(
        message_id="test",
        source=0,
        transmissions=[
            {"sender": 0, "receiver": 1},
        ],
    )

    metrics = calculate_communication_overhead(result)

    assert metrics["transmissions"] == 1
    assert metrics["estimated_bytes"] is None


def test_graph_reconstruction_perfect():
    observer = ObserverResult(
        inferred_edges={
            ("A", "B"),
            ("B", "C"),
        }
    )

    identity_mapping = {
        "A": 0,
        "B": 1,
        "C": 2,
    }

    ground_truth = {
        (0, 1),
        (1, 2),
    }

    metrics = calculate_graph_reconstruction_metrics(
        observer,
        identity_mapping,
        ground_truth,
    )

    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["f1_score"] == 1.0
    assert metrics["jaccard"] == 1.0


def test_graph_reconstruction_partial():
    observer = ObserverResult(
        inferred_edges={
            ("A", "B"),
            ("A", "C"),
        }
    )

    identity_mapping = {
        "A": 0,
        "B": 1,
        "C": 2,
    }

    ground_truth = {
        (0, 1),
        (1, 2),
    }

    metrics = calculate_graph_reconstruction_metrics(
        observer,
        identity_mapping,
        ground_truth,
    )

    assert metrics["true_positives"] == 1
    assert metrics["false_positives"] == 1
    assert metrics["false_negatives"] == 1
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["f1_score"] == 0.5
    assert metrics["jaccard"] == pytest.approx(1 / 3)


def test_identifier_reuse():
    previous = {
        "ID-A": 0,
        "ID-B": 1,
    }

    current = {
        "ID-A": 0,
        "ID-C": 1,
    }

    metrics = calculate_direct_identifier_reuse(
        previous,
        current,
    )

    assert metrics["common_nodes"] == 2
    assert metrics["reused_identifiers"] == 1
    assert metrics["reuse_rate"] == 0.5


def test_invalid_ttl():
    graph = nx.path_graph(3)

    result = FloodResult(
        message_id="test",
        source=0,
    )

    with pytest.raises(ValueError):
        calculate_delivery_ratio(graph, result, ttl=-1)


def test_unknown_observed_identity():
    observer = ObserverResult(
        inferred_edges={("A", "UNKNOWN")}
    )

    with pytest.raises(ValueError):
        calculate_graph_reconstruction_metrics(
            observer,
            {"A": 0},
            {(0, 1)},
        )
