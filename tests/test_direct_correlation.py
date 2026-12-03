
from dconn.correlation import correlate_direct_identities
from dconn.experiments import (
    run_multi_epoch_suite,
    evaluate_multi_epoch_correlations,
)


def test_direct_matching_links_stable_identities():
    previous = [
        {"sender": "node-A", "time": 1.0, "ttl": 2},
        {"sender": "node-B", "time": 2.0, "ttl": 1},
    ]

    current = [
        {"sender": "node-A", "time": 5.0, "ttl": 3},
        {"sender": "node-B", "time": 6.0, "ttl": 2},
    ]

    assert correlate_direct_identities(previous, current) == {
        ("node-A", "node-A"),
        ("node-B", "node-B"),
    }


def test_direct_matching_does_not_link_rotating_identities():
    previous = [
        {"sender": "old-A", "time": 1.0, "ttl": 2},
    ]

    current = [
        {"sender": "new-A", "time": 1.0, "ttl": 2},
    ]

    assert correlate_direct_identities(previous, current) == set()


def test_direct_attack_distinguishes_stable_and_dynamic_scenarios():
    runs = run_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1),
        seed=42,
    )

    results = {
        run.scenario: evaluate_multi_epoch_correlations(run)[0]
        for run in runs
    }

    # Stable application identities should be directly linkable.
    assert results["B0"].direct_metrics.recall == 1.0
    assert results["B2"].direct_metrics.recall == 1.0

    # Rotating application identities should not match directly.
    assert results["B1"].direct_metrics.recall == 0.0
    assert results["B3"].direct_metrics.recall == 0.0


def test_traffic_attack_results_remain_available():
    runs = run_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1),
        seed=42,
    )

    for run in runs:
        result = evaluate_multi_epoch_correlations(run)[0]

        assert isinstance(result.predicted_links, set)
        assert 0.0 <= result.metrics.precision <= 1.0
        assert 0.0 <= result.metrics.recall <= 1.0
        assert 0.0 <= result.metrics.f1_score <= 1.0
