
import pytest

from dconn.experiments import run_multi_epoch_suite


def test_multi_epoch_runner_executes_all_scenarios():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2, 3),
    )

    assert len(runs) == 4
    assert {run.scenario for run in runs} == {
        "B0", "B1", "B2", "B3"
    }


def test_each_scenario_contains_all_epochs():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2, 3),
    )

    for run in runs:
        assert [epoch for epoch, result in run.epoch_results] == [
            1, 2, 3
        ]


def test_stable_identity_remains_same_across_epochs():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    for run in runs:
        if run.scenario in ("B0", "B2"):
            first = run.epoch_results[0][1]
            second = run.epoch_results[1][1]

            assert first.observer_events[0]["sender"] == (
                second.observer_events[0]["sender"]
            )


def test_dynamic_identity_changes_across_epochs():
    runs = run_multi_epoch_suite(
        node_counts=(5,),
        epochs=(1, 2),
    )

    for run in runs:
        if run.scenario in ("B1", "B3"):
            first = run.epoch_results[0][1]
            second = run.epoch_results[1][1]

            assert first.observer_events[0]["sender"] != (
                second.observer_events[0]["sender"]
            )


def test_multiple_network_sizes():
    runs = run_multi_epoch_suite(
        node_counts=(5, 8),
        epochs=(1, 2),
    )

    assert len(runs) == 8


def test_empty_epochs_are_rejected():
    with pytest.raises(ValueError):
        run_multi_epoch_suite(
            node_counts=(5,),
            epochs=(),
        )


def test_duplicate_epochs_are_rejected():
    with pytest.raises(ValueError):
        run_multi_epoch_suite(
            node_counts=(5,),
            epochs=(1, 1),
        )


def test_invalid_epoch_is_rejected():
    with pytest.raises(ValueError):
        run_multi_epoch_suite(
            node_counts=(5,),
            epochs=(-1, 2),
        )
