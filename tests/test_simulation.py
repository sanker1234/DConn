
import networkx as nx
import pytest

from dconn.simulation import (
    generate_simulation_secrets,
    simulate_privacy_scenario,
)


def create_test_graph():
    return nx.path_graph(4)


def test_simulation_generates_transmissions():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    result = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets
    )

    assert len(result.observer_events) > 0


def test_observer_does_not_receive_internal_node_ids():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    result = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets,
        dynamic_identity_enabled=True,
    )

    for event in result.observer_events:
        assert isinstance(event["sender"], str)
        assert isinstance(event["receiver"], str)
        assert not event["sender"].startswith("stable-node-")


def test_dynamic_identity_changes_between_epochs():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    first = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets,
        dynamic_identity_enabled=True,
    )

    second = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 2, secrets,
        dynamic_identity_enabled=True,
    )

    assert first.observer_events[0]["sender"] != (
        second.observer_events[0]["sender"]
    )


def test_restricted_announcements_hide_neighbour_lists():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    result = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets,
        restricted_disclosure_enabled=True,
    )

    for announcement in result.announcements:
        assert "neighbours" not in announcement
        assert "node_id" not in announcement


def test_baseline_announcements_expose_neighbours():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    result = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets,
    )

    assert "neighbours" in result.announcements[0]


def test_ground_truth_is_separate_from_observer_events():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)

    result = simulate_privacy_scenario(
        graph, 0, "message-1", 3, 1, secrets,
        dynamic_identity_enabled=True,
        restricted_disclosure_enabled=True,
    )

    assert result.ground_truth_edges == {
        (0, 1), (1, 2), (2, 3)
    }

    for event in result.observer_events:
        assert event["sender"] not in graph.nodes
        assert event["receiver"] not in graph.nodes


def test_missing_node_secret_is_rejected():
    graph = create_test_graph()
    secrets = generate_simulation_secrets(graph)
    del secrets[0]

    with pytest.raises(ValueError):
        simulate_privacy_scenario(
            graph, 0, "message-1", 3, 1, secrets
        )
