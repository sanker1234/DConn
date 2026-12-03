
import math

import pytest

from dconn.experiments import (
    run_multi_epoch_suite,
    evaluate_multi_epoch_correlations,
)


def test_correlation_evaluation_for_all_scenarios():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2, 3),
    )

    assert len(runs) == 4

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)

        assert len(results) == 2
        assert all(result.scenario == run.scenario for result in results)


def test_all_four_scenarios_are_evaluated():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    scenario_results = {}

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)
        scenario_results[run.scenario] = results

    assert set(scenario_results) == {"B0", "B1", "B2", "B3"}


def test_all_three_attacks_return_results():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)

        for result in results:
            assert isinstance(result.direct_predicted_links, set)
            assert isinstance(result.predicted_links, set)
            assert isinstance(result.approximate_predicted_links, set)

            assert result.direct_metrics is not None
            assert result.metrics is not None
            assert result.approximate_metrics is not None


def test_all_three_attack_metrics_are_in_valid_range():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)

        for result in results:
            metric_groups = (
                result.direct_metrics,
                result.metrics,
                result.approximate_metrics,
            )

            for metrics in metric_groups:
                assert 0.0 <= metrics.precision <= 1.0
                assert 0.0 <= metrics.recall <= 1.0
                assert 0.0 <= metrics.f1_score <= 1.0


def test_epoch_transition_is_recorded_correctly():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2, 3),
    )

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)

        assert results[0].previous_epoch == 1
        assert results[0].current_epoch == 2

        assert results[1].previous_epoch == 2
        assert results[1].current_epoch == 3


def test_single_epoch_cannot_be_evaluated():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1,),
    )

    with pytest.raises(ValueError):
        evaluate_multi_epoch_correlations(runs[0])


def test_multiple_network_sizes():
    runs = run_multi_epoch_suite(
        node_counts=(5, 8),
        epochs=(1, 2),
    )

    assert len(runs) == 8

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)
        assert len(results) == 1


def test_approximate_attack_accepts_custom_timing_tolerance():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
        timing_jitter=0.2,
    )

    for run in runs:
        results = evaluate_multi_epoch_correlations(
            run,
            approximate_timing_tolerance=0.5,
        )

        assert len(results) == 1
        assert results[0].approximate_metrics is not None


@pytest.mark.parametrize(
    "tolerance",
    [
        -0.1,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "0.5",
    ],
)
def test_invalid_approximate_timing_tolerance_is_rejected(tolerance):
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    with pytest.raises(ValueError):
        evaluate_multi_epoch_correlations(
            runs[0],
            approximate_timing_tolerance=tolerance,
        )


def test_zero_approximate_timing_tolerance_is_accepted():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    results = evaluate_multi_epoch_correlations(
        runs[0],
        approximate_timing_tolerance=0.0,
    )

    assert len(results) == 1
