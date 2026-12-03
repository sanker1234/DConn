import pytest

from dconn.observer import observe_transmissions


def test_observer_records_visible_identities():
    events = [
        {"sender": 0, "receiver": 1, "time": 1.0},
        {"sender": 1, "receiver": 2, "time": 2.0},
    ]

    result = observe_transmissions(events)

    assert result.observed_identities == {"0", "1", "2"}


def test_observer_infers_communication_edges():
    events = [
        {"sender": 0, "receiver": 1, "time": 1.0},
        {"sender": 1, "receiver": 2, "time": 2.0},
    ]

    result = observe_transmissions(events)

    assert result.inferred_edges == {("0", "1"), ("1", "2")}


def test_observer_counts_transmissions():
    events = [
        {"sender": 0, "receiver": 1, "time": 1.0},
        {"sender": 1, "receiver": 2, "time": 2.0},
    ]

    result = observe_transmissions(events)

    assert result.observed_transmissions == 2


def test_duplicate_observations_do_not_duplicate_edges():
    events = [
        {"sender": 0, "receiver": 1, "time": 1.0},
        {"sender": 1, "receiver": 0, "time": 2.0},
    ]

    result = observe_transmissions(events)

    assert result.inferred_edges == {("0", "1")}
    assert result.observed_transmissions == 2


def test_missing_fields_are_rejected():
    events = [
        {"sender": 0, "receiver": 1}
    ]

    with pytest.raises(ValueError):
        observe_transmissions(events)


def test_none_identity_is_rejected():
    events = [
        {"sender": None, "receiver": 1, "time": 1.0}
    ]

    with pytest.raises(ValueError):
        observe_transmissions(events)
