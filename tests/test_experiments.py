
import pytest

from dconn.experiments import run_experiment_suite


def test_runner_executes_all_four_scenarios():
    results = run_experiment_suite(
        node_counts=(5,),
        seed=42,
    )

    assert len(results) == 4

    assert {run.scenario for run in results} == {
        "B0", "B1", "B2", "B3"
    }


def test_runner_uses_same_topology_for_all_scenarios():
    results = run_experiment_suite(
        node_counts=(5,),
        seed=42,
    )

    ground_truths = [
        run.result.ground_truth_edges
        for run in results
    ]

    assert all(
        edges == ground_truths[0]
        for edges in ground_truths
    )


def test_runner_supports_multiple_network_sizes():
    results = run_experiment_suite(
        node_counts=(5, 8),
        seed=42,
    )

    assert len(results) == 8

    assert {run.node_count for run in results} == {5, 8}


def test_scenario_settings_are_correct():
    results = run_experiment_suite(
        node_counts=(5,),
    )

    settings = {
        run.scenario: (
            run.dynamic_identity_enabled,
            run.restricted_disclosure_enabled,
        )
        for run in results
    }

    assert settings == {
        "B0": (False, False),
        "B1": (True, False),
        "B2": (False, True),
        "B3": (True, True),
    }


def test_empty_network_size_list_is_rejected():
    with pytest.raises(ValueError):
        run_experiment_suite(node_counts=())


def test_invalid_network_size_is_rejected():
    with pytest.raises(ValueError):
        run_experiment_suite(node_counts=(1,))


def test_duplicate_network_sizes_are_rejected():
    with pytest.raises(ValueError):
        run_experiment_suite(node_counts=(5, 5))


def test_negative_ttl_is_rejected():
    with pytest.raises(ValueError):
        run_experiment_suite(
            node_counts=(5,),
            ttl=-1,
        )
