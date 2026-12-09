"""Stage 4 multi-message workload correlation evaluation across B0-B3."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from dconn.experiments import (
    evaluate_workload_multi_epoch_correlations,
    run_workload_multi_epoch_suite,
)

SEEDS = (11, 22, 33, 44, 55)
NODE_COUNTS = (10, 50, 100)
EPOCHS = (0, 1, 2, 3, 4)
NUM_MESSAGES = 6
TTL = 10
TRANSMISSION_DELAY = 1.0
TIMING_JITTERS = (0.0, 0.2)
STATIONARY_TOLERANCES = (0.05, 0.25, 0.45)
VARYING_TOLERANCES = (0.45,)

OUTPUT_DIR = Path("results") / "stage4"


def _add_transition_row(
    rows: list[dict],
    *,
    regime: str,
    run,
    seed: int,
    jitter: float,
    tolerance: float | None,
    transition,
    attack_name: str,
    metrics,
) -> None:
    rows.append({
        "workload_regime": regime,
        "scenario": str(run.scenario),
        "node_count": int(run.node_count),
        "seed": int(seed),
        "timing_jitter": float(jitter),
        "timing_tolerance": (float("nan") if tolerance is None else float(tolerance)),
        "previous_epoch": int(transition.previous_epoch),
        "current_epoch": int(transition.current_epoch),
        "attack": attack_name,
        "precision": float(metrics.precision),
        "recall": float(metrics.recall),
        "f1_score": float(metrics.f1_score),
        "prev_non_zero_interval_fraction": float(
            transition.prev_non_zero_interval_fraction
        ),
        "curr_non_zero_interval_fraction": float(
            transition.curr_non_zero_interval_fraction
        ),
    })


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    transition_rows: list[dict] = []

    regimes = [
        ("stationary", True, STATIONARY_TOLERANCES),
        ("varying_sources", False, VARYING_TOLERANCES),
    ]

    print("=" * 72)
    print("DConn Stage 4 - Multi-Message Workload Correlation Evaluation")
    print("=" * 72)
    print(f"Seeds: {SEEDS}, Node counts: {NODE_COUNTS}, Epochs: {EPOCHS}")
    print(f"Messages/epoch: {NUM_MESSAGES}, TTL: {TTL}, Delay: {TRANSMISSION_DELAY}")

    for regime_name, stationary_flag, tolerances in regimes:
        for jitter in TIMING_JITTERS:
            for node_count in NODE_COUNTS:
                for seed in SEEDS:
                    runs = run_workload_multi_epoch_suite(
                        node_counts=(node_count,),
                        epochs=EPOCHS,
                        num_messages=NUM_MESSAGES,
                        seed=seed,
                        ttl=TTL,
                        transmission_delay=TRANSMISSION_DELAY,
                        timing_jitter=jitter,
                        injection_jitter=jitter,
                        timing_seed=1000 + seed,
                        workload_seed=2000 + seed,
                        stationary_schedule=stationary_flag,
                    )

                    # Evaluate tolerance-independent attacks once, and sweep
                    # timing tolerances for approximate attacks on the same runs.
                    for run in runs:
                        for tol_idx, tolerance in enumerate(tolerances):
                            transitions = evaluate_workload_multi_epoch_correlations(
                                run,
                                approximate_timing_tolerance=tolerance,
                            )
                            for tr in transitions:
                                if tol_idx == 0:
                                    _add_transition_row(
                                        transition_rows,
                                        regime=regime_name,
                                        run=run,
                                        seed=seed,
                                        jitter=jitter,
                                        tolerance=None,
                                        transition=tr,
                                        attack_name="direct",
                                        metrics=tr.direct_metrics,
                                    )
                                    _add_transition_row(
                                        transition_rows,
                                        regime=regime_name,
                                        run=run,
                                        seed=seed,
                                        jitter=jitter,
                                        tolerance=None,
                                        transition=tr,
                                        attack_name="exact_traffic",
                                        metrics=tr.exact_flat_metrics,
                                    )
                                    _add_transition_row(
                                        transition_rows,
                                        regime=regime_name,
                                        run=run,
                                        seed=seed,
                                        jitter=jitter,
                                        tolerance=None,
                                        transition=tr,
                                        attack_name="exact_message_aware",
                                        metrics=tr.exact_message_aware_metrics,
                                    )

                                _add_transition_row(
                                    transition_rows,
                                    regime=regime_name,
                                    run=run,
                                    seed=seed,
                                    jitter=jitter,
                                    tolerance=tolerance,
                                    transition=tr,
                                    attack_name="approximate_traffic",
                                    metrics=tr.approximate_flat_metrics,
                                )
                                _add_transition_row(
                                    transition_rows,
                                    regime=regime_name,
                                    run=run,
                                    seed=seed,
                                    jitter=jitter,
                                    tolerance=tolerance,
                                    transition=tr,
                                    attack_name="approximate_message_aware",
                                    metrics=tr.approximate_message_aware_metrics,
                                )

    transitions_df = pd.DataFrame(transition_rows)
    transitions_path = OUTPUT_DIR / "workload_correlation_transitions.csv"
    transitions_df.to_csv(transitions_path, index=False)

    seed_group_cols = [
        "workload_regime",
        "scenario",
        "node_count",
        "seed",
        "timing_jitter",
        "timing_tolerance",
        "attack",
    ]
    seed_means_df = (
        transitions_df
        .groupby(seed_group_cols, as_index=False, dropna=False)
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            prev_non_zero_interval_fraction=(
                "prev_non_zero_interval_fraction",
                "mean",
            ),
            curr_non_zero_interval_fraction=(
                "curr_non_zero_interval_fraction",
                "mean",
            ),
            transitions=("f1_score", "count"),
        )
    )
    seed_means_path = OUTPUT_DIR / "workload_correlation_seed_means.csv"
    seed_means_df.to_csv(seed_means_path, index=False)

    summary_group_cols = [
        "workload_regime",
        "scenario",
        "node_count",
        "timing_jitter",
        "timing_tolerance",
        "attack",
    ]
    summary_df = (
        seed_means_df
        .groupby(summary_group_cols, as_index=False, dropna=False)
        .agg(
            precision_mean=("precision", "mean"),
            precision_std=("precision", "std"),
            recall_mean=("recall", "mean"),
            recall_std=("recall", "std"),
            f1_mean=("f1_score", "mean"),
            f1_std=("f1_score", "std"),
            non_zero_sender_fraction_mean=(
                "prev_non_zero_interval_fraction",
                "mean",
            ),
            seed_count=("seed", "nunique"),
        )
    )
    std_cols = ["precision_std", "recall_std", "f1_std"]
    summary_df[std_cols] = summary_df[std_cols].fillna(0.0)

    summary_path = OUTPUT_DIR / "workload_correlation_summary.csv"
    summary_df.to_csv(summary_path, index=False)

    print(f"Saved transitions: {transitions_path} ({len(transitions_df)} rows)")
    print(f"Saved seed means:  {seed_means_path} ({len(seed_means_df)} rows)")
    print(f"Saved summary:     {summary_path} ({len(summary_df)} rows)")


if __name__ == "__main__":
    main()
