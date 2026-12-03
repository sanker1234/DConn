import networkx as nx
import pytest

from dconn.topology import generate_mesh_topology


def test_correct_number_of_nodes():
    graph = generate_mesh_topology(10, seed=42)
    assert graph.number_of_nodes() == 10


def test_network_is_connected():
    graph = generate_mesh_topology(50, seed=42)
    assert nx.is_connected(graph)


def test_same_seed_produces_same_network():
    first = generate_mesh_topology(20, seed=42)
    second = generate_mesh_topology(20, seed=42)

    assert set(first.edges()) == set(second.edges())


def test_invalid_node_count():
    with pytest.raises(ValueError):
        generate_mesh_topology(1)


def test_invalid_probability():
    with pytest.raises(ValueError):
        generate_mesh_topology(10, extra_edge_probability=1.5)


def test_no_extra_edges_produces_path():
    graph = generate_mesh_topology(
        10,
        extra_edge_probability=0,
        seed=42,
    )

    assert graph.number_of_edges() == 9
    assert nx.is_connected(graph)
