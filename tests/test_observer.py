
import pytest

from dconn.observer import observe_transmissions


def test_observer_records_visible_identities():
    events = [
        {"sender": "A", "time": 1.0},
        {"sender": "B", "time": 2.0},
    ]

    announcements = [
        {"identity": "A", "neighbours": ["B"]},
    ]

    result = observe_transmissions(events, announcements)

    assert result.observed_identities == {"A", "B"}


def test_observer_infers_edges_from_disclosed_neighbours():
    events = []

    announcements = [
        {"identity": "A", "neighbours": ["B"]},
        {"identity": "B", "neighbours": ["C"]},
    ]

    result = observe_transmissions(events, announcements)

    assert result.inferred_edges == {
        ("A", "B"),
        ("B", "C"),
    }


def test_observer_counts_transmissions():
    events = [
        {"sender": "A", "time": 1.0},
        {"sender": "B", "time": 2.0},
    ]

    result = observe_transmissions(events)

    assert result.observed_transmissions == 2


def test_duplicate_disclosures_do_not_duplicate_edges():
    announcements = [
        {"identity": "A", "neighbours": ["B"]},
        {"identity": "B", "neighbours": ["A"]},
    ]

    result = observe_transmissions([], announcements)

    assert result.inferred_edges == {("A", "B")}


def test_missing_transmission_fields_are_rejected():
    events = [
        {"sender": "A"}
    ]

    with pytest.raises(ValueError):
        observe_transmissions(events)


def test_none_transmission_identity_is_rejected():
    events = [
        {"sender": None, "time": 1.0}
    ]

    with pytest.raises(ValueError):
        observe_transmissions(events)


def test_missing_announcement_identity_is_rejected():
    announcements = [
        {"neighbours": ["B"]}
    ]

    with pytest.raises(ValueError):
        observe_transmissions([], announcements)


def test_invalid_neighbour_list_is_rejected():
    announcements = [
        {"identity": "A", "neighbours": "B"}
    ]

    with pytest.raises(ValueError):
        observe_transmissions([], announcements)


def test_restricted_announcement_does_not_reveal_edges():
    announcements = [
        {
            "identity": "temporary-A",
            "announcement_id": "temporary-A",
            "epoch": 1,
            "protocol_version": 1,
        },
        {
            "identity": "temporary-B",
            "announcement_id": "temporary-B",
            "epoch": 1,
            "protocol_version": 1,
        },
    ]

    result = observe_transmissions([], announcements)

    assert result.inferred_edges == set()
    assert result.observed_announcements == 2
