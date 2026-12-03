import networkx as nx
import pytest

from dconn.flooding import simulate_flood


def test_message_reaches_direct_neighbours():
    graph = nx.path_graph(4)

    result = simulate_flood(
        graph, source=0, message_id="msg-1", ttl=1
    )

    assert result.delivered_nodes == {0, 1}


def test_ttl_zero_stays_at_source():
    graph = nx.path_graph(5)

    result = simulate_flood(
        graph, source=0, message_id="msg-2", ttl=0
    )

    assert result.delivered_nodes == {0}
    assert len(result.transmissions) == 0


def test_message_reaches_all_nodes_with_sufficient_ttl():
    graph = nx.path_graph(5)

    result = simulate_flood(
        graph, source=0, message_id="msg-3", ttl=4
    )

    assert result.delivered_nodes == set(range(5))


def test_duplicate_messages_are_suppressed():
    graph = nx.complete_graph(4)

    result = simulate_flood(
        graph, source=0, message_id="msg-4", ttl=3
    )

    assert result.delivered_nodes == set(range(4))
    assert result.duplicate_drops > 0


def test_invalid_source():
    graph = nx.path_graph(3)

    with pytest.raises(ValueError):
        simulate_flood(
            graph, source=10, message_id="msg-5", ttl=2
        )


def test_negative_ttl():
    graph = nx.path_graph(3)

    with pytest.raises(ValueError):
        simulate_flood(
            graph, source=0, message_id="msg-6", ttl=-1
        )
