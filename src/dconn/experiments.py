
import math
from dataclasses import dataclass

from dconn.simulation import (
    WorkloadSimulationResult,
    generate_epoch_workload,
    generate_simulation_secrets,
    simulate_privacy_scenario,
    simulate_workload_scenario,
)

from dconn.topology import generate_mesh_topology

from dconn.observer import (
    CrossEpochLinkageMethod,
    MultiEpochTTLPoolingResult,
    TTLCausalDiagnostics,
    TTLInferenceMode,
    infer_edges_ttl_causality,
    pool_ttl_causality_across_epochs,
)

from dconn.metrics import (
    MultiEpochTTLEvaluationBundle,
    OracleMultiEpochTTLEvaluation,
    calculate_graph_reconstruction_metrics,
    evaluate_multi_epoch_ttl_pooling,
    evaluate_oracle_multi_epoch_ttl_upper_bound,
    evaluate_ttl_candidate_topology,
)

from dconn.correlation import (
    compute_non_zero_interval_fraction,
    correlate_direct_identities,
    correlate_epochs,
    correlate_epochs_approximate,
    correlate_workload_epochs_approximate,
    correlate_workload_epochs_exact,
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


@dataclass
class WorkloadMultiEpochRun:
    """Stores multi-message observations across multiple identity epochs."""

    scenario: str
    node_count: int
    seed: int
    stationary_schedule: bool
    epoch_results: list[tuple[int, object]]


@dataclass
class WorkloadCorrelationEpochResult:
    """
    Stores baseline and message-aware correlation metrics for a transition.

    `stationary_schedule` and `workload_regime` (`"stationary"` vs
    `"varying_sources"`) keep stationary and source-varying evaluations cleanly
    separated. Note that `varying_sources` changes originating source selection
    only while keeping `num_messages` and `ttl` fixed, and positional burst
    matching after stripping `message_id` can accidentally match unrelated bursts.
    """

    scenario: str
    node_count: int
    stationary_schedule: bool
    workload_regime: str
    previous_epoch: int
    current_epoch: int
    prev_non_zero_interval_fraction: float
    curr_non_zero_interval_fraction: float

    direct_predicted_links: set[tuple[str, str]]
    direct_metrics: CorrelationMetrics

    # Baseline flattened correlation attacks (preserved for comparison).
    exact_flat_predicted_links: set[tuple[str, str]]
    exact_flat_metrics: CorrelationMetrics
    approximate_flat_predicted_links: set[tuple[str, str]]
    approximate_flat_metrics: CorrelationMetrics

    # Message-aware correlation attacks (Stage 2).
    exact_message_aware_predicted_links: set[tuple[str, str]]
    exact_message_aware_metrics: CorrelationMetrics
    approximate_message_aware_predicted_links: set[tuple[str, str]]
    approximate_message_aware_metrics: CorrelationMetrics


def run_workload_multi_epoch_suite(
    node_counts=(10, 50, 100),
    epochs=(0, 1, 2, 3, 4),
    num_messages: int = 6,
    seed: int = 42,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    injection_jitter: float | None = None,
    slot_stride: float | None = None,
    timing_seed: int = 1000,
    workload_seed: int = 2000,
    stationary_schedule: bool = True,
    guard: float = 1.0,
) -> list[WorkloadMultiEpochRun]:
    """
    Execute multi-message `B0-B3` workload scenarios across multiple epochs.

    All four scenarios share identical topology, secrets, message schedules,
    and epoch timing seeds for each `(node_count, seed)`.
    When `stationary_schedule=False`, only originating message source selection
    varies across epochs (`workload_seed + epoch`); `num_messages` and `ttl`
    remain fixed. Stationary and varying runs are tagged via `stationary_schedule`.
    """

    if not node_counts:
        raise ValueError("At least one network size is required")

    if not epochs:
        raise ValueError("At least one epoch is required")

    if any(
        not isinstance(count, int) or isinstance(count, bool) or count < 2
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

    if not isinstance(timing_seed, int) or isinstance(timing_seed, bool):
        raise ValueError("Timing seed must be an integer")

    if not isinstance(workload_seed, int) or isinstance(workload_seed, bool):
        raise ValueError("Workload seed must be an integer")

    resolved_injection_jitter = (
        float(timing_jitter) if injection_jitter is None else float(injection_jitter)
    )

    runs: list[WorkloadMultiEpochRun] = []

    for node_count in node_counts:
        graph = generate_mesh_topology(node_count=node_count, seed=seed)
        node_secrets = generate_simulation_secrets(graph, seed=seed)

        schedules_by_epoch = {
            epoch: generate_epoch_workload(
                graph=graph,
                num_messages=num_messages,
                epoch=epoch,
                ttl=ttl,
                transmission_delay=transmission_delay,
                timing_jitter=timing_jitter,
                slot_stride=slot_stride,
                injection_jitter=resolved_injection_jitter,
                workload_seed=workload_seed,
                timing_seed=timing_seed,
                stationary_schedule=stationary_schedule,
                guard=guard,
            )
            for epoch in epochs
        }

        for scenario_name, settings in SCENARIOS.items():
            epoch_results = []
            for epoch in epochs:
                result = simulate_workload_scenario(
                    graph=graph,
                    schedule=schedules_by_epoch[epoch],
                    epoch=epoch,
                    node_secrets=node_secrets,
                    dynamic_identity_enabled=settings["dynamic_identity_enabled"],
                    restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
                    transmission_delay=transmission_delay,
                    timing_jitter=timing_jitter,
                    timing_seed=timing_seed + epoch,
                )
                epoch_results.append((epoch, result))

            runs.append(
                WorkloadMultiEpochRun(
                    scenario=scenario_name,
                    node_count=node_count,
                    seed=seed,
                    stationary_schedule=stationary_schedule,
                    epoch_results=epoch_results,
                )
            )

    return runs


def evaluate_workload_multi_epoch_correlations(
    run: WorkloadMultiEpochRun,
    approximate_timing_tolerance: float = 0.45,
) -> list[WorkloadCorrelationEpochResult]:
    """
    Evaluate direct, baseline flattened, and Stage 2 message-aware correlation
    attacks between consecutive epochs on a `WorkloadMultiEpochRun`.

    Preserves `stationary_schedule` and `workload_regime` (`"stationary"` vs
    `"varying_sources"`) on every transition result so regimes remain separate.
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

    results: list[WorkloadCorrelationEpochResult] = []

    for index in range(len(run.epoch_results) - 1):
        prev_epoch, prev_res = run.epoch_results[index]
        curr_epoch, curr_res = run.epoch_results[index + 1]

        prev_events = prev_res.observer_events
        curr_events = curr_res.observer_events

        def _score(links: set[tuple[str, str]]) -> CorrelationMetrics:
            return evaluate_correlations(
                predicted_links=links,
                previous_events=prev_events,
                current_events=curr_events,
                previous_identity_to_node=prev_res.identity_to_node,
                current_identity_to_node=curr_res.identity_to_node,
            )

        direct_links = correlate_direct_identities(prev_events, curr_events)
        exact_flat_links = correlate_epochs(prev_events, curr_events)
        approx_flat_links = correlate_epochs_approximate(
            prev_events,
            curr_events,
            timing_tolerance=approximate_timing_tolerance,
        )
        exact_msg_links = correlate_workload_epochs_exact(prev_events, curr_events)
        approx_msg_links = correlate_workload_epochs_approximate(
            prev_events,
            curr_events,
            timing_tolerance=approximate_timing_tolerance,
        )

        workload_regime = (
            "stationary" if run.stationary_schedule else "varying_sources"
        )

        results.append(
            WorkloadCorrelationEpochResult(
                scenario=run.scenario,
                node_count=run.node_count,
                stationary_schedule=run.stationary_schedule,
                workload_regime=workload_regime,
                previous_epoch=prev_epoch,
                current_epoch=curr_epoch,
                prev_non_zero_interval_fraction=compute_non_zero_interval_fraction(prev_events),
                curr_non_zero_interval_fraction=compute_non_zero_interval_fraction(curr_events),
                direct_predicted_links=direct_links,
                direct_metrics=_score(direct_links),
                exact_flat_predicted_links=exact_flat_links,
                exact_flat_metrics=_score(exact_flat_links),
                approximate_flat_predicted_links=approx_flat_links,
                approximate_flat_metrics=_score(approx_flat_links),
                exact_message_aware_predicted_links=exact_msg_links,
                exact_message_aware_metrics=_score(exact_msg_links),
                approximate_message_aware_predicted_links=approx_msg_links,
                approximate_message_aware_metrics=_score(approx_msg_links),
            )
        )

    return results


@dataclass
class TTLGraphInferenceEvaluation:
    """
    Stores observer-side TTL diagnostics alongside strictly separated
    evaluator scores against first-arrival forwarding links and physical edges.
    """

    scenario: str
    node_count: int
    seed: int
    epoch: int
    num_messages: int
    mode: TTLInferenceMode
    max_parent_candidates: int | None
    min_delay: float
    max_delay: float
    diagnostics: TTLCausalDiagnostics
    candidate_edge_count: int
    announcement_only_physical_metrics: dict
    first_arrival_forwarding_metrics: dict
    physical_graph_metrics: dict


def evaluate_ttl_graph_inference(
    workload_result: WorkloadSimulationResult,
    scenario: str,
    node_count: int,
    seed: int,
    epoch: int,
    mode: TTLInferenceMode = "unique_candidate_only",
    max_parent_candidates: int | None = None,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    delay_padding: float = 0.0,
    min_delay: float | None = None,
    max_delay: float | None = None,
) -> TTLGraphInferenceEvaluation:
    """
    Run passive TTL-causality topology inference solely on `workload_result.observer_events`,
    then score candidate links separately against evaluator-only first-arrival
    forwarding links and full physical graph edges.
    """

    ttl_result = infer_edges_ttl_causality(
        transmissions=workload_result.observer_events,
        mode=mode,
        max_parent_candidates=max_parent_candidates,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        delay_padding=delay_padding,
        min_delay=min_delay,
        max_delay=max_delay,
    )

    announcement_metrics = calculate_graph_reconstruction_metrics(
        observer_result=workload_result.observer_result,
        identity_to_node=workload_result.identity_to_node,
        ground_truth_edges=workload_result.ground_truth_edges,
    )

    dual_eval = evaluate_ttl_candidate_topology(
        candidate_edges=ttl_result.candidate_edges,
        identity_to_node=workload_result.identity_to_node,
        first_arrival_tree_edges=workload_result.first_arrival_tree_edges,
        ground_truth_edges=workload_result.ground_truth_edges,
    )

    return TTLGraphInferenceEvaluation(
        scenario=scenario,
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        num_messages=len(workload_result.flood_result.schedule),
        mode=ttl_result.mode,
        max_parent_candidates=ttl_result.max_parent_candidates,
        min_delay=ttl_result.min_delay,
        max_delay=ttl_result.max_delay,
        diagnostics=ttl_result.diagnostics,
        candidate_edge_count=len(ttl_result.candidate_edges),
        announcement_only_physical_metrics=announcement_metrics,
        first_arrival_forwarding_metrics=dual_eval.first_arrival_forwarding_metrics,
        physical_graph_metrics=dual_eval.physical_graph_metrics,
    )


def run_ttl_graph_inference_comparison(
    node_counts=(10, 50, 100),
    seed: int = 42,
    epoch: int = 1,
    num_messages: int = 6,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    extra_edge_probability: float = 0.15,
    modes: tuple[TTLInferenceMode, ...] = (
        "unique_candidate_only",
        "ambiguity_bounded",
        "all_candidates",
    ),
    max_parent_candidates: int = 2,
    delay_padding: float = 0.0,
    timing_seed: int = 1000,
    workload_seed: int = 2000,
) -> list[TTLGraphInferenceEvaluation]:
    """
    Execute controlled `B0-B3` workload runs and evaluate passive TTL-causality
    inference modes alongside announcement-only reconstruction across matched
    topologies, node secrets, schedules, and timing seeds.
    """

    if not node_counts:
        raise ValueError("At least one network size is required")

    if any(
        not isinstance(count, int) or isinstance(count, bool) or count < 2
        for count in node_counts
    ):
        raise ValueError("Every network size must be an integer >= 2")

    if len(set(node_counts)) != len(node_counts):
        raise ValueError("Network sizes must not contain duplicates")

    if not modes:
        raise ValueError("At least one inference mode is required")

    evaluations: list[TTLGraphInferenceEvaluation] = []

    for node_count in node_counts:
        graph = generate_mesh_topology(
            node_count=node_count,
            extra_edge_probability=extra_edge_probability,
            seed=seed,
        )
        node_secrets = generate_simulation_secrets(graph, seed=seed)
        schedule = generate_epoch_workload(
            graph=graph,
            num_messages=num_messages,
            epoch=epoch,
            ttl=ttl,
            transmission_delay=transmission_delay,
            timing_jitter=timing_jitter,
            injection_jitter=timing_jitter,
            workload_seed=workload_seed,
            timing_seed=timing_seed,
            stationary_schedule=True,
        )

        for scenario_name, settings in SCENARIOS.items():
            workload_result = simulate_workload_scenario(
                graph=graph,
                schedule=schedule,
                epoch=epoch,
                node_secrets=node_secrets,
                dynamic_identity_enabled=settings["dynamic_identity_enabled"],
                restricted_disclosure_enabled=settings["restricted_disclosure_enabled"],
                transmission_delay=transmission_delay,
                timing_jitter=timing_jitter,
                timing_seed=timing_seed + epoch,
            )

            for mode in modes:
                cap = max_parent_candidates if mode == "ambiguity_bounded" else None
                evaluations.append(
                    evaluate_ttl_graph_inference(
                        workload_result=workload_result,
                        scenario=scenario_name,
                        node_count=node_count,
                        seed=seed,
                        epoch=epoch,
                        mode=mode,
                        max_parent_candidates=cap,
                        transmission_delay=transmission_delay,
                        timing_jitter=timing_jitter,
                        delay_padding=delay_padding,
                    )
                )

    return evaluations


# ---------------------------------------------------------------------------
# Stage 6 Additive Multi-Epoch TTL-Causality Topology Pooling Orchestrator
# ---------------------------------------------------------------------------


@dataclass
class MultiEpochTTLPoolingEvaluation:
    """
    Combines observer-only multi-epoch TTL pooling output with strictly
    separated evaluator metrics and optional evaluator-only ``oracle_upper_bound``.
    """

    workload_regime: str
    pooling_scope: str
    scenario: str
    node_count: int
    seed: int
    epochs: tuple[int, ...]
    num_messages: int
    ttl: int
    transmission_delay: float
    timing_jitter: float
    extra_edge_probability: float
    linkage_method: CrossEpochLinkageMethod
    approximate_timing_tolerance: float
    mode: TTLInferenceMode
    max_parent_candidates: int | None
    delay_padding: float
    min_epoch_support: int
    observer_pooling: MultiEpochTTLPoolingResult
    evaluator_metrics: MultiEpochTTLEvaluationBundle
    oracle_upper_bound: OracleMultiEpochTTLEvaluation | None = None


def run_multi_epoch_ttl_pooling_study(
    *,
    node_counts: tuple[int, ...] = (10, 50, 100),
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55),
    epochs: tuple[int, ...] = (0, 1, 2, 3, 4),
    scenarios: tuple[str, ...] = ("B0", "B1", "B2", "B3"),
    workload_regimes: tuple[str, ...] = ("stationary", "varying_sources"),
    pooling_scopes: tuple[str, ...] = ("single_epoch", "multi_epoch"),
    linkage_methods: tuple[CrossEpochLinkageMethod, ...] = (
        "direct",
        "approximate_message_aware",
    ),
    modes: tuple[TTLInferenceMode, ...] = (
        "unique_candidate_only",
        "ambiguity_bounded",
        "all_candidates",
    ),
    min_epoch_supports: tuple[int, ...] = (1, 2),
    num_messages: int = 6,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    extra_edge_probability: float = 0.15,
    timing_jitters: tuple[float, ...] = (0.0, 0.2),
    max_parent_candidates: int = 2,
    delay_padding: float = 0.0,
    approximate_timing_tolerance: float = 0.45,
    timing_seed_base: int = 1000,
    workload_seed_base: int = 2000,
    baseline_epoch: int | None = 1,
    include_oracle_upper_bound: bool = True,
) -> list[MultiEpochTTLPoolingEvaluation]:
    """
    Execute Stage 6 multi-epoch TTL-causality topology pooling across `B0-B3`,
    preserving strict isolation between sanitized observer pooling and evaluator
    ground-truth metrics (including optional evaluator-only `oracle_upper_bound`).
    """
    if not node_counts or any(isinstance(n, bool) or not isinstance(n, int) or n < 2 for n in node_counts):
        raise ValueError("node_counts must be a non-empty tuple of integers >= 2")
    if len(set(node_counts)) != len(node_counts):
        raise ValueError("node_counts must not contain duplicates")
    if not seeds:
        raise ValueError("seeds must not be empty")
    if not epochs or len(set(epochs)) != len(epochs):
        raise ValueError("epochs must be unique and non-empty")
    ordered_epochs = tuple(sorted(int(e) for e in epochs))

    for sc in scenarios:
        if sc not in SCENARIOS:
            raise ValueError(f"Unknown scenario: {sc}")
    for reg in workload_regimes:
        if reg not in ("stationary", "varying_sources"):
            raise ValueError(f"Invalid workload_regime: {reg}")
    for scope in pooling_scopes:
        if scope not in ("single_epoch", "multi_epoch"):
            raise ValueError(f"Invalid pooling_scope: {scope}")
    if "multi_epoch" in pooling_scopes and len(ordered_epochs) < 1:
        raise ValueError("multi_epoch scope requires at least one epoch")

    single_ep = (
        int(baseline_epoch)
        if baseline_epoch is not None and int(baseline_epoch) in ordered_epochs
        else ordered_epochs[0]
    )

    evaluations: list[MultiEpochTTLPoolingEvaluation] = []

    for regime in workload_regimes:
        stationary_flag = regime == "stationary"
        for jitter in timing_jitters:
            for node_count in node_counts:
                for seed in seeds:
                    timing_seed = timing_seed_base + seed
                    workload_seed = workload_seed_base + seed

                    graph = generate_mesh_topology(
                        node_count=node_count,
                        extra_edge_probability=extra_edge_probability,
                        seed=seed,
                    )
                    node_secrets = generate_simulation_secrets(graph, seed=seed)
                    schedules_by_epoch = {
                        ep: generate_epoch_workload(
                            graph=graph,
                            num_messages=num_messages,
                            epoch=ep,
                            ttl=ttl,
                            transmission_delay=transmission_delay,
                            timing_jitter=jitter,
                            injection_jitter=jitter,
                            workload_seed=workload_seed,
                            timing_seed=timing_seed,
                            stationary_schedule=stationary_flag,
                        )
                        for ep in ordered_epochs
                    }

                    for sc_name in scenarios:
                        settings = SCENARIOS[sc_name]
                        sanitized_events_by_ep: dict[int, list[dict]] = {}
                        eval_id_to_node_by_ep: dict[int, dict[str, int]] = {}
                        eval_first_arrival_by_ep: dict[int, set[tuple[int, int]]] = {}
                        ground_truth_edges: set[tuple[int, int]] = set()

                        for ep in ordered_epochs:
                            sim_res = simulate_workload_scenario(
                                graph=graph,
                                schedule=schedules_by_epoch[ep],
                                epoch=ep,
                                node_secrets=node_secrets,
                                dynamic_identity_enabled=bool(settings["dynamic_identity_enabled"]),
                                restricted_disclosure_enabled=bool(settings["restricted_disclosure_enabled"]),
                                transmission_delay=transmission_delay,
                                timing_jitter=jitter,
                                timing_seed=timing_seed + ep,
                            )
                            # Observer stream receives ONLY sanitized transmission dicts.
                            sanitized_events_by_ep[ep] = [
                                {
                                    "sender": str(ev["sender"]),
                                    "message_id": str(ev["message_id"]),
                                    "ttl": int(ev["ttl"]),
                                    "time": float(ev["time"]),
                                }
                                for ev in sim_res.observer_events
                            ]
                            eval_id_to_node_by_ep[ep] = dict(sim_res.identity_to_node)
                            eval_first_arrival_by_ep[ep] = set(sim_res.first_arrival_tree_edges)
                            ground_truth_edges = set(sim_res.ground_truth_edges)

                        for scope in pooling_scopes:
                            if scope == "single_epoch":
                                scope_epochs = (single_ep,)
                                scope_linkages: tuple[CrossEpochLinkageMethod, ...] = ("direct",)
                                scope_supports = (1,)
                            else:
                                scope_epochs = ordered_epochs
                                scope_linkages = linkage_methods
                                scope_supports = min_epoch_supports

                            scope_stream = [
                                (ep, sanitized_events_by_ep[ep]) for ep in scope_epochs
                            ]
                            scope_id_maps = {ep: eval_id_to_node_by_ep[ep] for ep in scope_epochs}
                            scope_first_arrival: set[tuple[int, int]] = set()
                            for ep in scope_epochs:
                                scope_first_arrival.update(eval_first_arrival_by_ep[ep])

                            for linkage_method in scope_linkages:
                                for mode in modes:
                                    cap = max_parent_candidates if mode == "ambiguity_bounded" else None
                                    for min_sup in scope_supports:
                                        # Strict observer-only call: zero evaluator info passed.
                                        observer_pooling = pool_ttl_causality_across_epochs(
                                            scope_stream,
                                            linkage_method=linkage_method,
                                            timing_tolerance=approximate_timing_tolerance,
                                            mode=mode,
                                            max_parent_candidates=cap,
                                            transmission_delay=transmission_delay,
                                            timing_jitter=jitter,
                                            delay_padding=delay_padding,
                                            min_epoch_support=min_sup,
                                        )

                                        # Post-hoc evaluator scoring strictly after observer output.
                                        eval_bundle = evaluate_multi_epoch_ttl_pooling(
                                            observer_pooling,
                                            identity_to_node_by_epoch=scope_id_maps,
                                            first_arrival_tree_edges=scope_first_arrival,
                                            ground_truth_edges=ground_truth_edges,
                                            node_count=node_count,
                                        )

                                        oracle_diag = (
                                            evaluate_oracle_multi_epoch_ttl_upper_bound(
                                                per_epoch_results=observer_pooling.per_epoch_results,
                                                identity_to_node_by_epoch=scope_id_maps,
                                                first_arrival_tree_edges=scope_first_arrival,
                                                ground_truth_edges=ground_truth_edges,
                                                node_count=node_count,
                                                min_epoch_support=min_sup,
                                            )
                                            if include_oracle_upper_bound and scope == "multi_epoch"
                                            else None
                                        )

                                        evaluations.append(
                                            MultiEpochTTLPoolingEvaluation(
                                                workload_regime=regime,
                                                pooling_scope=scope,
                                                scenario=sc_name,
                                                node_count=node_count,
                                                seed=seed,
                                                epochs=scope_epochs,
                                                num_messages=num_messages,
                                                ttl=ttl,
                                                transmission_delay=transmission_delay,
                                                timing_jitter=jitter,
                                                extra_edge_probability=extra_edge_probability,
                                                linkage_method=linkage_method,
                                                approximate_timing_tolerance=approximate_timing_tolerance,
                                                mode=mode,
                                                max_parent_candidates=cap,
                                                delay_padding=delay_padding,
                                                min_epoch_support=min_sup,
                                                observer_pooling=observer_pooling,
                                                evaluator_metrics=eval_bundle,
                                                oracle_upper_bound=oracle_diag,
                                            )
                                        )

    return evaluations
