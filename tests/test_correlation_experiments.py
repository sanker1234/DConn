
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


def test_correlation_metrics_are_in_valid_range():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    for run in runs:
        results = evaluate_multi_epoch_correlations(run)

        for result in results:
            assert 0.0 <= result.metrics.precision <= 1.0
            assert 0.0 <= result.metrics.recall <= 1.0
            assert 0.0 <= result.metrics.f1_score <= 1.0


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
