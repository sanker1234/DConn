from pathlib import Path
import pandas as pd

from dconn.experiments import (
    evaluate_workload_multi_epoch_correlations,
    run_ttl_graph_inference_comparison,
    run_workload_multi_epoch_suite,
)

STAGE4_DIR = Path("results") / "stage4"
CANONICAL_FILES = [
    Path("results/correlation_study_transitions.csv"),
    Path("results/correlation_study_seed_means.csv"),
    Path("results/correlation_study_summary.csv"),
    Path("results/graph_reconstruction_study_runs.csv"),
    Path("results/graph_reconstruction_study_summary.csv"),
]


def test_stage4_generated_csv_schemas_row_counts_and_regimes():
    expected_csvs = [
        STAGE4_DIR / "workload_correlation_transitions.csv",
        STAGE4_DIR / "workload_correlation_seed_means.csv",
        STAGE4_DIR / "workload_correlation_summary.csv",
        STAGE4_DIR / "ttl_inference_runs.csv",
        STAGE4_DIR / "ttl_inference_seed_means.csv",
        STAGE4_DIR / "ttl_inference_summary.csv",
    ]
    for path in expected_csvs:
        assert path.exists(), f"Missing Stage 4 CSV: {path}"

    corr_tr = pd.read_csv(STAGE4_DIR / "workload_correlation_transitions.csv")
    corr_sm = pd.read_csv(STAGE4_DIR / "workload_correlation_seed_means.csv")
    corr_sum = pd.read_csv(STAGE4_DIR / "workload_correlation_summary.csv")

    assert len(corr_tr) == 6720
    assert len(corr_sm) == 1680
    assert len(corr_sum) == 336
    assert set(corr_sum["workload_regime"].unique()) == {"stationary", "varying_sources"}
    assert set(corr_sum["scenario"].unique()) == {"B0", "B1", "B2", "B3"}
    assert set(corr_sum["node_count"].unique()) == {10, 50, 100}
    assert set(corr_sum["seed_count"].unique()) == {5}
    assert not corr_sum[["precision_mean", "recall_mean", "f1_mean", "f1_std"]].isna().any().any()

    ttl_runs = pd.read_csv(STAGE4_DIR / "ttl_inference_runs.csv")
    ttl_sm = pd.read_csv(STAGE4_DIR / "ttl_inference_seed_means.csv")
    ttl_sum = pd.read_csv(STAGE4_DIR / "ttl_inference_summary.csv")

    assert len(ttl_runs) == 1500
    assert len(ttl_sm) == 1500
    assert len(ttl_sum) == 300
    assert len(ttl_runs[ttl_runs["attack_method"] == "announcement_only"]) == 60
    assert len(ttl_runs[ttl_runs["attack_method"] == "ttl_causality"]) == 1440
    assert len(ttl_sum[ttl_sum["attack_method"] == "announcement_only"]) == 12
    assert len(ttl_sum[ttl_sum["attack_method"] == "ttl_causality"]) == 288
    assert set(ttl_sum["evaluation_target"].unique()) == {
        "first_arrival_forwarding_edges",
        "physical_graph_edges",
    }
    assert set(ttl_sum["attack_method"].unique()) == {"announcement_only", "ttl_causality"}
    assert set(ttl_sum["seed_count"].unique()) == {5}
    assert not ttl_sum[["precision_mean", "recall_mean", "f1_mean", "jaccard_mean"]].isna().any().any()


def test_stage4_generated_figures_and_canonical_preservation():
    expected_figs = [
        STAGE4_DIR / "figures" / "attack_overview_b0_to_b3.png",
        STAGE4_DIR / "figures" / "workload_correlation_by_size.png",
        STAGE4_DIR / "figures" / "workload_tolerance_sensitivity.png",
        STAGE4_DIR / "figures" / "ttl_inference_targets_comparison.png",
        STAGE4_DIR / "figures" / "ttl_ambiguity_diagnostics.png",
    ]
    for fig in expected_figs:
        assert fig.exists(), f"Missing Stage 4 figure: {fig}"
        assert fig.stat().st_size > 10_000

    for canonical in CANONICAL_FILES:
        assert canonical.exists()


def test_stage4_deterministic_reproducibility_matches_persisted_rows():
    corr_tr = pd.read_csv(STAGE4_DIR / "workload_correlation_transitions.csv")
    ttl_runs = pd.read_csv(STAGE4_DIR / "ttl_inference_runs.csv")

    # Re-run seed=11, N=10, jitter=0.2, stationary, tolerance=0.45 and check exact equality.
    runs = run_workload_multi_epoch_suite(
        node_counts=(10,),
        epochs=(0, 1, 2, 3, 4),
        num_messages=6,
        seed=11,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.2,
        injection_jitter=0.2,
        timing_seed=1011,
        workload_seed=2011,
        stationary_schedule=True,
    )
    b3_run = next(r for r in runs if r.scenario == "B3")
    transitions = evaluate_workload_multi_epoch_correlations(
        b3_run,
        approximate_timing_tolerance=0.45,
    )
    csv_match = corr_tr[
        (corr_tr["workload_regime"] == "stationary")
        & (corr_tr["scenario"] == "B3")
        & (corr_tr["node_count"] == 10)
        & (corr_tr["seed"] == 11)
        & (corr_tr["timing_jitter"] == 0.2)
        & (corr_tr["timing_tolerance"] == 0.45)
        & (corr_tr["attack"] == "approximate_message_aware")
    ].sort_values("previous_epoch")

    assert len(csv_match) == 4
    for tr, (_, row) in zip(transitions, csv_match.iterrows()):
        assert abs(tr.approximate_message_aware_metrics.f1_score - float(row["f1_score"])) < 1e-12

    # Re-run TTL inference for seed=11, N=10, M=6, jitter=0.2, B3 and verify both targets.
    ttl_evals = run_ttl_graph_inference_comparison(
        node_counts=(10,),
        seed=11,
        epoch=1,
        num_messages=6,
        ttl=10,
        transmission_delay=1.0,
        timing_jitter=0.2,
        extra_edge_probability=0.15,
        modes=("unique_candidate_only",),
        delay_padding=0.0,
        timing_seed=1011,
        workload_seed=2011,
    )
    b3_ttl = next(e for e in ttl_evals if e.scenario == "B3")
    for target_name, metrics_dict in (
        ("first_arrival_forwarding_edges", b3_ttl.first_arrival_forwarding_metrics),
        ("physical_graph_edges", b3_ttl.physical_graph_metrics),
    ):
        row = ttl_runs[
            (ttl_runs["scenario"] == "B3")
            & (ttl_runs["node_count"] == 10)
            & (ttl_runs["seed"] == 11)
            & (ttl_runs["num_messages"] == 6)
            & (ttl_runs["timing_jitter"] == 0.2)
            & (ttl_runs["inference_mode"] == "unique_candidate_only")
            & (ttl_runs["evaluation_target"] == target_name)
        ].iloc[0]
        assert abs(metrics_dict["f1_score"] - float(row["f1_score"])) < 1e-12
        assert abs(metrics_dict["jaccard"] - float(row["jaccard"])) < 1e-12
