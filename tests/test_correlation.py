
import pytest

from dconn.correlation import (
    correlate_epochs,
    correlate_epochs_approximate,
    evaluate_correlations,
)


def make_event(sender, time, ttl=3):
    return {
        "sender": sender,
        "time": time,
        "ttl": ttl,
        "message_id": "test-message",
    }


def test_matching_traffic_signatures_are_correlated():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-A", 2.0, 2),
    ]

    current = [
        make_event("new-A", 1.0),
        make_event("new-A", 2.0, 2),
    ]

    assert correlate_epochs(previous, current) == {("old-A", "new-A")}


def test_different_traffic_signatures_are_not_correlated():
    previous = [make_event("old-A", 1.0)]
    current = [make_event("new-A", 5.0)]

    assert correlate_epochs(previous, current) == set()


def test_ambiguous_signatures_are_not_correlated():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-B", 1.0),
    ]

    current = [make_event("new-A", 1.0)]

    assert correlate_epochs(previous, current) == set()


def test_message_id_does_not_affect_correlation():
    previous = [{
        "sender": "old-A",
        "time": 1.0,
        "ttl": 3,
        "message_id": "message-1",
    }]

    current = [{
        "sender": "new-A",
        "time": 1.0,
        "ttl": 3,
        "message_id": "message-2",
    }]

    assert correlate_epochs(previous, current) == {("old-A", "new-A")}


def test_approximate_attack_matches_shifted_timestamps():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-A", 2.0, 2),
        make_event("old-A", 3.0, 1),
    ]

    current = [
        make_event("new-A", 5.0),
        make_event("new-A", 6.2, 2),
        make_event("new-A", 7.3, 1),
    ]

    predictions = correlate_epochs_approximate(
        previous, current, timing_tolerance=0.25
    )

    assert predictions == {("old-A", "new-A")}


def test_approximate_attack_rejects_different_ttl_sequence():
    previous = [
        make_event("old-A", 1.0, 3),
        make_event("old-A", 2.0, 2),
    ]

    current = [
        make_event("new-A", 5.0, 3),
        make_event("new-A", 6.0, 1),
    ]

    assert correlate_epochs_approximate(previous, current) == set()


def test_approximate_attack_rejects_intervals_outside_tolerance():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-A", 2.0),
    ]

    current = [
        make_event("new-A", 5.0),
        make_event("new-A", 3.0 + 5.0),
    ]

    assert correlate_epochs_approximate(
        previous, current, timing_tolerance=0.2
    ) == set()


def test_approximate_attack_rejects_ambiguous_matches():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-A", 2.0),
        make_event("old-B", 5.0),
        make_event("old-B", 6.0),
    ]

    current = [
        make_event("new-A", 10.0),
        make_event("new-A", 11.0),
    ]

    assert correlate_epochs_approximate(previous, current) == set()


@pytest.mark.parametrize("tolerance", [-1, float("nan"), float("inf"), True])
def test_approximate_attack_rejects_invalid_tolerance(tolerance):
    with pytest.raises(ValueError):
        correlate_epochs_approximate([], [], timing_tolerance=tolerance)


def test_perfect_correlation_metrics():
    previous = [make_event("old-A", 1.0)]
    current = [make_event("new-A", 1.0)]

    predictions = {("old-A", "new-A")}

    metrics = evaluate_correlations(
        predictions,
        previous,
        current,
        {"old-A": 1},
        {"new-A": 1},
    )

    assert metrics.true_positives == 1
    assert metrics.false_positives == 0
    assert metrics.false_negatives == 0
    assert metrics.precision == 1.0
    assert metrics.recall == 1.0
    assert metrics.f1_score == 1.0


def test_false_positive_is_counted():
    previous = [
        make_event("old-A", 1.0),
        make_event("old-C", 3.0),
    ]

    current = [
        make_event("new-B", 1.0),
        make_event("new-C", 4.0),
    ]

    predictions = {("old-A", "new-B")}

    metrics = evaluate_correlations(
        predictions,
        previous,
        current,
        {"old-A": 1, "old-C": 3},
        {"new-B": 2, "new-C": 3},
    )

    assert metrics.true_positives == 0
    assert metrics.false_positives == 1
    assert metrics.false_negatives == 1


def test_missing_event_field_is_rejected():
    events = [{"sender": "node-A", "time": 1.0}]

    with pytest.raises(ValueError):
        correlate_epochs(events, [])


def test_invalid_timestamp_is_rejected():
    events = [make_event("node-A", float("nan"))]

    with pytest.raises(ValueError):
        correlate_epochs(events, [])


def test_negative_ttl_is_rejected():
    events = [make_event("node-A", 1.0, -1)]

    with pytest.raises(ValueError):
        correlate_epochs(events, [])
