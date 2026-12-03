
from dataclasses import dataclass

from dconn.simulation import (
    generate_simulation_secrets,
    simulate_privacy_scenario,
)
from dconn.topology import generate_mesh_topology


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


@dataclass
class ExperimentRun:
    """Stores one experimental configuration."""

    scenario: str
    node_count: int
    seed: int
    dynamic_identity_enabled: bool
    restricted_disclosure_enabled: bool
    result: object


def run_experiment_suite(
    node_counts=(10, 50, 100),
    seed: int = 42,
    epoch: int = 1,
    ttl: int = 10,
    transmission_delay: float = 1.0,
) -> list[ExperimentRun]:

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

        graph = generate_mesh_topology(
            node_count=node_count,
            seed=seed,
        )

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


@dataclass
class MultiEpochRun:
    """Stores observations from multiple identity epochs."""

    scenario: str
    node_count: int
    seed: int
    epoch_results: list[tuple[int, object]]


def run_multi_epoch_suite(
    node_counts=(10, 50, 100),
    epochs=(0, 1, 2, 3, 4),
    seed: int = 42,
    ttl: int = 10,
    transmission_delay: float = 1.0,
) -> list[MultiEpochRun]:

    if not node_counts:
        raise ValueError("At least one network size is required")

    if not epochs:
        raise ValueError("At least one epoch is required")

    if any(
        not isinstance(count, int)
        or isinstance(count, bool)
        or count < 2
        for count in node_counts
    ):
        raise ValueError("Every network size must be an integer >= 2")

    if len(set(node_counts)) != len(node_counts):
        raise ValueError("Network sizes must not contain duplicates")

    if any(
        not isinstance(epoch, int)
        or isinstance(epoch, bool)
        or not 0 <= epoch < 2**64
        for epoch in epochs
    ):
        raise ValueError("Every epoch must be an integer between 0 and 2**64 - 1")

    if len(set(epochs)) != len(epochs):
        raise ValueError("Epochs must not contain duplicates")

    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Seed must be an integer")

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if transmission_delay < 0:
        raise ValueError("Transmission delay cannot be negative")

    multi_epoch_runs = []

    for node_count in node_counts:

        graph = generate_mesh_topology(
            node_count=node_count,
            seed=seed,
        )

        node_secrets = generate_simulation_secrets(
            graph,
            seed=seed,
        )

        for scenario_name, settings in SCENARIOS.items():

            epoch_results = []

            for epoch in epochs:

                result = simulate_privacy_scenario(
                    graph=graph,
                    source=0,
                    message_id=f"dconn-message-epoch-{epoch}",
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

                epoch_results.append((epoch, result))

            multi_epoch_runs.append(
                MultiEpochRun(
                    scenario=scenario_name,
                    node_count=node_count,
                    seed=seed,
                    epoch_results=epoch_results,
                )
            )

    return multi_epoch_runs
