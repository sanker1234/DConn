import json
import networkx as nx
import pytest

from dconn.correlation import (
    compute_non_zero_interval_fraction,
    correlate_epochs_approximate,
    correlate_workload_epochs_approximate,
    correlate_workload_epochs_exact,
    extract_message_grouped_signatures,
)
from dconn.experiments import (
    evaluate_workload_multi_epoch_correlations,
    run_workload_multi_epoch_suite,
)
from dconn.simulation import (
    generate_epoch_sources,
    generate_simulation_secrets,
    simulate_workload_scenario,
)
from dconn.topology import generate_mesh_topology
from dconn_api.sanitizer import project_observer_identity_investigation
from dconn_api.schemas import IdentityInvestigationCreateRequest


def _ev(sender: str, message_id: str, time: float, ttl: int) -> dict:
    return {
        "sender": sender,
        "message_id": message_id,
        "time": time,
        "ttl": ttl,
    }


def test_message_grouped_signatures_prevent_cross_message_interleaving():
    # Overlapping concurrent floods: unrelated e0-m1/e1-m1 arrives mid-flood between
    # two hops of e0-m2/e1-m2 at different relative times across epochs.
    previous = [
        _ev("old-A", "e0-m2", 1.00, 7),
        _ev("old-A", "e0-m1", 2.00, 4),
        _ev("old-A", "e0-m2", 3.00, 6),
    ]
    current = [
        _ev("new-A", "e1-m2", 5.00, 7),
        _ev("new-A", "e1-m2", 7.10, 6),
        _ev("new-A", "e1-m1", 7.20, 4),
    ]

    # Flattened signature mixes both messages into shifted TTL sequences: (7, 4, 6) vs (7, 6, 4).
    assert correlate_epochs_approximate(previous, current, timing_tolerance=2.0) == set()

    # Message-aware signature keeps each message_id isolated and preserves exact bursts.
    sigs_prev = extract_message_grouped_signatures(previous)["old-A"]
    assert sigs_prev.burst_signatures == ((2, (7, 6)), (1, (4,)))
    assert sigs_prev.inner_intervals == ((2.0,), ())
    assert sigs_prev.onset_intervals == (1.0,)

    # Notice e1-m1 shifted onset from +1.0 to +2.2 (+1.2) while e1-m2 kept ~2.1 inner gap.
    assert correlate_workload_epochs_approximate(previous, current, timing_tolerance=0.5) == set()
    assert correlate_workload_epochs_approximate(previous, current, timing_tolerance=1.3) == {
        ("old-A", "new-A")
    }


def test_message_aware_approximate_tolerance_threshold_and_ambiguity():
    previous = [
        _ev("old-A", "e0-0", 1.0, 5),
        _ev("old-A", "e0-1", 11.0, 5),
        _ev("old-B", "e0-0", 2.0, 4),
        _ev("old-B", "e0-1", 13.0, 4),
    ]
    # Burst interval for old-A shifts from 10.0 to 10.3 (+0.30 drift).
    current = [
        _ev("new-A", "e1-0", 5.0, 5),
        _ev("new-A", "e1-1", 15.3, 5),
    ]

    assert correlate_workload_epochs_approximate(previous, current, timing_tolerance=0.2) == set()
    assert correlate_workload_epochs_approximate(previous, current, timing_tolerance=0.35) == {
        ("old-A", "new-A")
    }

    # Equal-TTL ambiguity: if another node has matching bursts inside wider tolerance, abstain.
    prev_ambig = [
        _ev("old-A", "m0", 1.0, 5),
        _ev("old-A", "m1", 11.0, 5),
        _ev("old-B", "m0", 1.0, 5),
        _ev("old-B", "m1", 11.4, 5),
    ]
    curr_ambig = [
        _ev("new-A", "n0", 3.0, 5),
        _ev("new-A", "n1", 13.1, 5),
    ]
    assert correlate_workload_epochs_approximate(prev_ambig, curr_ambig, timing_tolerance=0.5) == set()


def test_exact_decimal_timing_tolerance_boundaries():
    # In raw IEEE-754 float, abs(10.3 - 10.0) == 0.3000000000000007 > 0.3 and
    # abs(1.3 - 1.0) == 0.30000000000000004 > 0.3. Verify 6-dp rounded tolerance
    # accepts exact decimal equality while rejecting differences beyond 0.3.
    previous = [
        _ev("old-A", "e0-0", 1.0, 5),
        _ev("old-A", "e0-0", 2.0, 4),
        _ev("old-A", "e0-1", 11.0, 5),
    ]
    current_exact_03 = [
        _ev("new-A", "e1-0", 5.0, 5),
        _ev("new-A", "e1-0", 6.3, 4),
        _ev("new-A", "e1-1", 15.3, 5),
    ]
    current_beyond_03 = [
        _ev("new-A", "e1-0", 5.0, 5),
        _ev("new-A", "e1-0", 6.3, 4),
        _ev("new-A", "e1-1", 15.300001, 5),
    ]

    assert correlate_workload_epochs_approximate(previous, current_exact_03, timing_tolerance=0.3) == {
        ("old-A", "new-A")
    }
    assert correlate_workload_epochs_approximate(previous, current_exact_03, timing_tolerance=0.299999) == set()
    assert correlate_workload_epochs_approximate(previous, current_beyond_03, timing_tolerance=0.3) == set()

    # Exact zero tolerance requires microsecond-identical intervals.
    current_zero_match = [
        _ev("new-A", "e1-0", 5.0, 5),
        _ev("new-A", "e1-0", 6.0, 4),
        _ev("new-A", "e1-1", 15.0, 5),
    ]
    current_micro_shift = [
        _ev("new-A", "e1-0", 5.0, 5),
        _ev("new-A", "e1-0", 6.0, 4),
        _ev("new-A", "e1-1", 15.000001, 5),
    ]
    assert correlate_workload_epochs_approximate(previous, current_zero_match, timing_tolerance=0.0) == {
        ("old-A", "new-A")
    }
    assert correlate_workload_epochs_approximate(previous, current_micro_shift, timing_tolerance=0.0) == set()


def test_message_aware_exact_ignores_message_id_labels_and_rejects_shifts():
    previous = [
        _ev("old-A", "alpha", 1.0, 4),
        _ev("old-A", "beta", 12.0, 3),
    ]
    current_same = [
        _ev("new-A", "gamma", 1.0, 4),
        _ev("new-A", "delta", 12.0, 3),
    ]
    current_shifted = [
        _ev("new-A", "gamma", 1.1, 4),
        _ev("new-A", "delta", 12.1, 3),
    ]

    assert correlate_workload_epochs_exact(previous, current_same) == {("old-A", "new-A")}
    assert correlate_workload_epochs_exact(previous, current_shifted) == set()


def test_non_zero_interval_fraction_and_validation():
    zero_only = [
        _ev("a", "m0", 1.0, 3),
        _ev("a", "m0", 1.0, 2),
        _ev("b", "m0", 2.0, 2),
    ]
    assert compute_non_zero_interval_fraction(zero_only) == 0.0

    mixed = zero_only + [_ev("a", "m1", 10.0, 3)]
    assert compute_non_zero_interval_fraction(mixed) == 0.5
    assert compute_non_zero_interval_fraction([]) == 0.0

    with pytest.raises(ValueError, match="missing required fields"):
        extract_message_grouped_signatures([{"sender": "a", "time": 1.0, "ttl": 2}])

    for bad_tol in (-0.1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            correlate_workload_epochs_approximate([], [], timing_tolerance=bad_tol)


def test_stationary_vs_varying_sources_and_observer_isolation():
    graph = generate_mesh_topology(node_count=12, seed=11)

    stationary = [
        generate_epoch_sources(graph, num_messages=4, epoch=e, workload_seed=500, stationary_schedule=True)
        for e in range(4)
    ]
    assert all(s == stationary[0] for s in stationary)

    varying = [
        generate_epoch_sources(graph, num_messages=4, epoch=e, workload_seed=500, stationary_schedule=False)
        for e in range(4)
    ]
    assert len({tuple(s) for s in varying}) > 1

    # End-to-end workload run + real API observer sanitizer check
    runs = run_workload_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1),
        num_messages=4,
        seed=11,
        ttl=6,
        timing_jitter=0.2,
        stationary_schedule=True,
    )
    b1_run = next(r for r in runs if r.scenario == "B1")
    for _, res in b1_run.epoch_results:
        assert all("receiver" not in ev for ev in res.observer_events)
        assert len(res.first_arrival_tree_edges) > 0

    corr_results = evaluate_workload_multi_epoch_correlations(b1_run, approximate_timing_tolerance=0.5)
    # Build duck-typed transition adapter matching existing sanitizer fields cleanly
    from types import SimpleNamespace

    api_transitions = [
        SimpleNamespace(
            previous_epoch=c.previous_epoch,
            current_epoch=c.current_epoch,
            direct_predicted_links=c.direct_predicted_links,
            predicted_links=c.exact_message_aware_predicted_links,
            approximate_predicted_links=c.approximate_message_aware_predicted_links,
        )
        for c in corr_results
    ]
    obs_resp = project_observer_identity_investigation(
        investigation_id="stage2-sanitizer-check",
        config=IdentityInvestigationCreateRequest(
            scenario="B1",
            node_count=10,
            seed=11,
            epochs=[0, 1],
            ttl=6,
            timing_jitter=0.2,
            timing_tolerance=0.5,
        ),
        multi_run=b1_run,
        corr_results=api_transitions,
    )
    serialized = json.dumps(obs_resp.model_dump())
    assert "receiver" not in serialized
    assert "first_arrival_parent" not in serialized
    assert "first_arrival_tree_edges" not in serialized
    assert any(any(gap > 0.0 for gap in sig.intervals) for sig in obs_resp.epochs[0].signatures)


def test_workload_correlation_suite_determinism_and_tolerance_sensitivity():
    runs_a = run_workload_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1, 2),
        num_messages=5,
        seed=22,
        ttl=8,
        timing_jitter=0.25,
        stationary_schedule=True,
    )
    runs_b = run_workload_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1, 2),
        num_messages=5,
        seed=22,
        ttl=8,
        timing_jitter=0.25,
        stationary_schedule=True,
    )

    for ra, rb in zip(runs_a, runs_b):
        assert ra.scenario == rb.scenario
        assert [res.observer_events for _, res in ra.epoch_results] == [
            res.observer_events for _, res in rb.epoch_results
        ]

    b3_run = next(r for r in runs_a if r.scenario == "B3")
    tight = evaluate_workload_multi_epoch_correlations(b3_run, approximate_timing_tolerance=0.01)
    wide = evaluate_workload_multi_epoch_correlations(b3_run, approximate_timing_tolerance=1.5)

    for res_tight, res_wide in zip(tight, wide):
        assert res_tight.stationary_schedule is True
        assert res_tight.workload_regime == "stationary"
        assert res_tight.prev_non_zero_interval_fraction > 0.0
        assert res_tight.curr_non_zero_interval_fraction > 0.0
        assert res_tight.direct_metrics.f1_score == 0.0
        assert 0.0 <= res_tight.approximate_message_aware_metrics.f1_score <= 1.0
        assert 0.0 <= res_wide.approximate_message_aware_metrics.f1_score <= 1.0
        assert 0.0 <= res_tight.exact_message_aware_metrics.f1_score <= 1.0

    # Varying-sources regime stays tagged distinctly and keeps num_messages/ttl fixed.
    varying_runs = run_workload_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1),
        num_messages=4,
        seed=22,
        ttl=8,
        timing_jitter=0.0,
        stationary_schedule=False,
    )
    b1_varying = next(r for r in varying_runs if r.scenario == "B1")
    assert b1_varying.stationary_schedule is False
    assert all(len(res.flood_result.schedule) == 4 for _, res in b1_varying.epoch_results)
    assert all(item.ttl == 8 for _, res in b1_varying.epoch_results for item in res.flood_result.schedule)
    varying_corr = evaluate_workload_multi_epoch_correlations(b1_varying)
    assert varying_corr[0].stationary_schedule is False
    assert varying_corr[0].workload_regime == "varying_sources"

    # Also verify simulate_workload_scenario secret validation
    graph = generate_mesh_topology(node_count=5, seed=11)
    bad_secrets = generate_simulation_secrets(graph, seed=11)
    bad_secrets.pop(0)
    with pytest.raises(ValueError, match="secret"):
        simulate_workload_scenario(
            graph=graph,
            schedule=[],
            epoch=0,
            node_secrets=bad_secrets,
        )
