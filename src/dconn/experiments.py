
import math
from dataclasses import dataclass

from dconn.simulation import (
    generate_simulation_secrets,
    simulate_privacy_scenario,
)

from dconn.topology import generate_mesh_topology

from dconn.correlation import (
    correlate_direct_identities,
    correlate_epochs,
    correlate_epochs_approximate,
    evaluate_correlations,
    CorrelationMetrics,
)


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

    if not 0 <= epoch < 2**64:
        raise ValueError("Epoch must be between 0 and 2**64 - 1")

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
    timing_jitter: float = 0.0,
    timing_seed: int = 42,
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
        raise ValueError(
            "Every epoch must be an integer between 0 and 2**64 - 1"
        )

    if len(set(epochs)) != len(epochs):
        raise ValueError("Epochs must not contain duplicates")

    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("Seed must be an integer")

    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
        raise ValueError("TTL must be a non-negative integer")

    if (
        not isinstance(transmission_delay, (int, float))
        or isinstance(transmission_delay, bool)
        or not math.isfinite(transmission_delay)
        or transmission_delay < 0
    ):
        raise ValueError("Invalid transmission delay")

    if (
        not isinstance(timing_jitter, (int, float))
        or isinstance(timing_jitter, bool)
        or not math.isfinite(timing_jitter)
        or timing_jitter < 0
        or timing_jitter > transmission_delay
    ):
        raise ValueError("Invalid timing jitter")

    if not isinstance(timing_seed, int) or isinstance(timing_seed, bool):
        raise ValueError("Timing seed must be an integer")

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
                # All four scenarios use the same timing seed
                # for the same epoch, preserving fair comparison.
                epoch_timing_seed = timing_seed + epoch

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
                    timing_jitter=timing_jitter,
                    timing_seed=epoch_timing_seed,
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


@dataclass
class CorrelationEpochResult:
    """Stores results from three identity-correlation attacks."""

    scenario: str
    node_count: int
    previous_epoch: int
    current_epoch: int

    # Exact traffic-pattern attack.
    predicted_links: set[tuple[str, str]]
    metrics: CorrelationMetrics

    # Direct visible-identity attack.
    direct_predicted_links: set[tuple[str, str]]
    direct_metrics: CorrelationMetrics

    # Approximate traffic-pattern attack.
    approximate_predicted_links: set[tuple[str, str]]
    approximate_metrics: CorrelationMetrics


def evaluate_multi_epoch_correlations(
    run: MultiEpochRun,
    approximate_timing_tolerance: float = 0.45,
) -> list[CorrelationEpochResult]:
    """
    Evaluate three passive identity-correlation attacks between
    consecutive epochs.

    Attack 1: Direct matching of visible sender identities.
    Attack 2: Exact traffic-pattern fingerprint matching.
    Attack 3: Approximate traffic-pattern matching with timing tolerance.

    Evaluator-only mappings are used after predictions for scoring.
    """

    if len(run.epoch_results) < 2:
        raise ValueError("At least two epochs are required")

    if (
        not isinstance(approximate_timing_tolerance, (int, float))
        or isinstance(approximate_timing_tolerance, bool)
        or not math.isfinite(approximate_timing_tolerance)
        or approximate_timing_tolerance < 0
    ):
        raise ValueError("Invalid approximate timing tolerance")

    correlation_results = []

    for index in range(len(run.epoch_results) - 1):
        previous_epoch, previous_result = run.epoch_results[index]
        current_epoch, current_result = run.epoch_results[index + 1]

        previous_events = previous_result.observer_events
        current_events = current_result.observer_events

        # Attack 1: Direct visible-identity matching.
        direct_predicted_links = correlate_direct_identities(
            previous_events,
            current_events,
        )

        direct_metrics = evaluate_correlations(
            predicted_links=direct_predicted_links,
            previous_events=previous_events,
            current_events=current_events,
            previous_identity_to_node=previous_result.identity_to_node,
            current_identity_to_node=current_result.identity_to_node,
        )

        # Attack 2: Exact traffic-pattern matching.
        predicted_links = correlate_epochs(
            previous_events,
            current_events,
        )

        metrics = evaluate_correlations(
            predicted_links=predicted_links,
            previous_events=previous_events,
            current_events=current_events,
            previous_identity_to_node=previous_result.identity_to_node,
            current_identity_to_node=current_result.identity_to_node,
        )

        # Attack 3: Approximate traffic-pattern matching.
        approximate_predicted_links = correlate_epochs_approximate(
            previous_events,
            current_events,
            timing_tolerance=approximate_timing_tolerance,
        )

        approximate_metrics = evaluate_correlations(
            predicted_links=approximate_predicted_links,
            previous_events=previous_events,
            current_events=current_events,
            previous_identity_to_node=previous_result.identity_to_node,
            current_identity_to_node=current_result.identity_to_node,
        )

        correlation_results.append(
            CorrelationEpochResult(
                scenario=run.scenario,
                node_count=run.node_count,
                previous_epoch=previous_epoch,
                current_epoch=current_epoch,
                predicted_links=predicted_links,
                metrics=metrics,
                direct_predicted_links=direct_predicted_links,
                direct_metrics=direct_metrics,
                approximate_predicted_links=approximate_predicted_links,
                approximate_metrics=approximate_metrics,
            )
        )

    return correlation_results
