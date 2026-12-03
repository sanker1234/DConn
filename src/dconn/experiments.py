
from dataclasses import dataclass

from dconn.simulation import (
    generate_simulation_secrets,
    simulate_privacy_scenario,
)
from dconn.topology import generate_mesh_topology


@dataclass
class ExperimentRun:
    """Stores the result of one experimental configuration."""

    scenario: str
    node_count: int
    seed: int
    dynamic_identity_enabled: bool
    restricted_disclosure_enabled: bool
    result: object


SCENARIOS = {
    "B0": {
        "dynamic_identity_enabled": False,
        "restricted_disclosure_enabled": False,
    },
    "B1": {
        "dynamic_identity_enabled": True,
        "restricted_disclosure_enabled": False,
    },
    "B2": {
        "dynamic_identity_enabled": False,
        "restricted_disclosure_enabled": True,
    },
    "B3": {
        "dynamic_identity_enabled": True,
        "restricted_disclosure_enabled": True,
    },
}


def run_experiment_suite(
    node_counts=(10, 50, 100),
    seed: int = 42,
    epoch: int = 1,
    ttl: int = 10,
    transmission_delay: float = 1.0,
) -> list[ExperimentRun]:
    """
    Run B0, B1, B2 and B3 using identical topology conditions.

    Each network size uses one generated topology and one set
    of node secrets shared across all four configurations.

    Returns a list containing the results of every experiment.
    """

    if not node_counts:
        raise ValueError("At least one network size is required")

    if any(
        not isinstance(count, int)
        or isinstance(count, bool)
        or count < 2
        for count in node_counts
    ):
        raise ValueError("Every network size must be an integer >= 2")

    if len(set(node_counts)) != len(node_counts):
        raise ValueError("Network sizes must not contain duplicates")

    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Seed must be an integer")

    if not isinstance(epoch, int) or isinstance(epoch, bool):
        raise ValueError("Epoch must be an integer")

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if transmission_delay < 0:
        raise ValueError("Transmission delay cannot be negative")

    experiment_runs = []

    for node_count in node_counts:

        # Generate one topology for fair scenario comparison.
        graph = generate_mesh_topology(
            node_count=node_count,
            seed=seed,
        )

        # Use identical node secrets in all four scenarios.
        node_secrets = generate_simulation_secrets(
            graph,
            seed=seed,
        )

        for scenario_name, settings in SCENARIOS.items():

            result = simulate_privacy_scenario(
                graph=graph,
                source=0,
                message_id="dconn-experiment-message",
                ttl=ttl,
                epoch=epoch,
                node_secrets=node_secrets,
                dynamic_identity_enabled=settings[
                    "dynamic_identity_enabled"
                ],
                restricted_disclosure_enabled=settings[
                    "restricted_disclosure_enabled"
                ],
                transmission_delay=transmission_delay,
            )

            experiment_runs.append(
                ExperimentRun(
                    scenario=scenario_name,
                    node_count=node_count,
                    seed=seed,
                    dynamic_identity_enabled=settings[
                        "dynamic_identity_enabled"
                    ],
                    restricted_disclosure_enabled=settings[
                        "restricted_disclosure_enabled"
                    ],
                    result=result,
                )
            )

    return experiment_runs
