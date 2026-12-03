
from pathlib import Path

import pandas as pd

from dconn.experiments import (
    run_multi_epoch_suite,
    evaluate_multi_epoch_correlations,
)


# --------------------------------------------------
# EXPERIMENT CONFIGURATION
# --------------------------------------------------

SEEDS = (11, 22, 33, 44, 55)
NODE_COUNTS = (10, 50, 100)
TIMING_JITTERS = (0.0, 0.2)
EPOCHS = (0, 1, 2, 3, 4)

TTL = 10
TRANSMISSION_DELAY = 1.0
APPROXIMATE_TIMING_TOLERANCE = 0.45

OUTPUT_DIR = Path("results")


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def extract_metrics(metrics):
    """Extract precision, recall and F1 from a metrics object."""

    return {
        "precision": metrics.precision,
        "recall": metrics.recall,
        "f1_score": metrics.f1_score,
    }


def add_attack_result(
    rows,
    run,
    seed,
    jitter,
    transition,
    attack_name,
    metrics,
):
    """Add one attack result to the transition-level results."""

    values = extract_metrics(metrics)

    rows.append({
        "scenario": str(run.scenario),
        "node_count": run.node_count,
        "seed": seed,
        "timing_jitter": jitter,
        "previous_epoch": transition.previous_epoch,
        "current_epoch": transition.current_epoch,
        "attack": attack_name,
        **values,
    })


# --------------------------------------------------
# MAIN EXPERIMENT
# --------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    transition_rows = []

    total_runs = (
        len(SEEDS)
        * len(NODE_COUNTS)
        * len(TIMING_JITTERS)
    )

    completed_runs = 0

    print("=" * 65)
    print("DConn - Multi-Seed Identity Correlation Study")
    print("=" * 65)

    print(f"Seeds: {SEEDS}")
    print(f"Node counts: {NODE_COUNTS}")
    print(f"Timing jitter: {TIMING_JITTERS}")
    print(f"Epochs: {EPOCHS}")
    print(f"Approximate attack tolerance: "
          f"{APPROXIMATE_TIMING_TOLERANCE}")
    print()

    for jitter in TIMING_JITTERS:

        for node_count in NODE_COUNTS:

            for seed in SEEDS:

                completed_runs += 1

                print(
                    f"[{completed_runs}/{total_runs}] "
                    f"Nodes={node_count}, "
                    f"Seed={seed}, "
                    f"Jitter={jitter}"
                )

                # Run all four scenarios using the same
                # topology seed and comparable timing seeds.
                suite = run_multi_epoch_suite(
                    node_counts=(node_count,),
                    epochs=EPOCHS,
                    seed=seed,
                    ttl=TTL,
                    transmission_delay=TRANSMISSION_DELAY,
                    timing_jitter=jitter,
                    timing_seed=1000 + seed,
                )

                for run in suite:

                    transition_results = (
                        evaluate_multi_epoch_correlations(
                            run,
                            approximate_timing_tolerance=(
                                APPROXIMATE_TIMING_TOLERANCE
                            ),
                        )
                    )

                    for transition in transition_results:

                        # Attack 1: Direct identity matching
                        add_attack_result(
                            transition_rows,
                            run,
                            seed,
                            jitter,
                            transition,
                            "direct",
                            transition.direct_metrics,
                        )

                        # Attack 2: Exact traffic matching
                        add_attack_result(
                            transition_rows,
                            run,
                            seed,
                            jitter,
                            transition,
                            "exact_traffic",
                            transition.metrics,
                        )

                        # Attack 3: Approximate traffic matching
                        add_attack_result(
                            transition_rows,
                            run,
                            seed,
                            jitter,
                            transition,
                            "approximate_traffic",
                            transition.approximate_metrics,
                        )

    # --------------------------------------------------
    # SAVE TRANSITION-LEVEL RESULTS
    # --------------------------------------------------

    transition_df = pd.DataFrame(transition_rows)

    transition_path = (
        OUTPUT_DIR / "correlation_study_transitions.csv"
    )

    transition_df.to_csv(transition_path, index=False)

    # --------------------------------------------------
    # CALCULATE PER-SEED AVERAGES
    # --------------------------------------------------

    grouping_columns = [
        "scenario",
        "node_count",
        "seed",
        "timing_jitter",
        "attack",
    ]

    seed_means_df = (
        transition_df
        .groupby(grouping_columns, as_index=False)
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            transitions=("f1_score", "count"),
        )
    )

    seed_means_path = (
        OUTPUT_DIR / "correlation_study_seed_means.csv"
    )

    seed_means_df.to_csv(seed_means_path, index=False)

    # --------------------------------------------------
    # CALCULATE MEAN AND STANDARD DEVIATION ACROSS SEEDS
    # --------------------------------------------------

    summary_columns = [
        "scenario",
        "node_count",
        "timing_jitter",
        "attack",
    ]

    summary_df = (
        seed_means_df
        .groupby(summary_columns, as_index=False)
        .agg(
            precision_mean=("precision", "mean"),
            precision_std=("precision", "std"),
            recall_mean=("recall", "mean"),
            recall_std=("recall", "std"),
            f1_mean=("f1_score", "mean"),
            f1_std=("f1_score", "std"),
            seed_count=("seed", "nunique"),
        )
    )

    # A standard deviation is undefined for a single sample.
    summary_df = summary_df.fillna(0.0)

    summary_path = (
        OUTPUT_DIR / "correlation_study_summary.csv"
    )

    summary_df.to_csv(summary_path, index=False)

    # --------------------------------------------------
    # DISPLAY SUMMARY
    # --------------------------------------------------

    print()
    print("=" * 65)
    print("EXPERIMENT COMPLETED")
    print("=" * 65)

    print(f"Transition records: {len(transition_df)}")
    print(f"Per-seed records: {len(seed_means_df)}")
    print(f"Summary records: {len(summary_df)}")

    print()
    print("Generated files:")

    print(f"1. {transition_path}")
    print(f"2. {seed_means_path}")
    print(f"3. {summary_path}")

    print()
    print("SUMMARY")
    print(summary_df.to_string(index=False))


if __name__ == "__main__":
    main()
