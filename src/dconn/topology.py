import random
import networkx as nx


def generate_mesh_topology(
    node_count: int,
    extra_edge_probability: float = 0.15,
    seed: int = 42,
) -> nx.Graph:
    """
    Generate a connected, undirected mesh network.

    Each node represents a virtual device.
    Each edge represents a communication link.

    A path guarantees connectivity. Additional random
    edges create alternative communication paths.
    """

    if node_count < 2:
        raise ValueError("node_count must be at least 2")

    if not 0.0 <= extra_edge_probability <= 1.0:
        raise ValueError("extra_edge_probability must be between 0 and 1")

    rng = random.Random(seed)
    graph = nx.Graph()

    # Create virtual devices with random display positions.
    for node_id in range(node_count):
        graph.add_node(
            node_id,
            x=rng.random(),
            y=rng.random(),
        )

    # Connect devices in a path to guarantee connectivity.
    for node_id in range(node_count - 1):
        graph.add_edge(node_id, node_id + 1)

    # Add extra links to create a mesh structure.
    for first in range(node_count):
        for second in range(first + 2, node_count):
            if rng.random() < extra_edge_probability:
                graph.add_edge(first, second)

    return graph
