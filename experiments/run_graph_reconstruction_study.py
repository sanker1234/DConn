
from pathlib import Path

import pandas as pd

from dconn.experiments import run_experiment_suite
from dconn.metrics import calculate_graph_reconstruction_metrics


# --------------------------------------------------
# EXPERIMENT CONFIGURATION
# --------------------------------------------------

SEEDS = (11, 22, 33, 44, 55)
NODE_COUNTS = (10, 50, 100)

EPOCH = 1
TTL = 10
TRANSMISSION_DELAY = 1.0

OUTPUT_DIR = Path("results")


# --------------------------------------------------
# METRIC EXTRACTION
# --------------------------------------------------

def evaluate_graph_reconstruction(run):
    """Evaluate announcement-based graph reconstruction."""

    result = run.result

    return calculate_graph_reconstruction_metrics(
        observer_result=result.observer_result,
        identity_to_node=result.identity_to_node,
        ground_truth_edges=result.ground_truth_edges,
    )


def build_result_row(run, seed, metrics):
    """Create one row for a scenario and network configuration."""

    return {
        "scenario": run.scenario,
        "node_count": run.node_count,
        "seed": seed,
        "epoch": EPOCH,
        "attack": "announcement_only",
        "true_positives": metrics["true_positives"],
        "false_positives": metrics["false_positives"],
        "false_negatives": metrics["false_negatives"],
        "precision": metrics["precision"],
        "recall": metrics["recall"],
        "f1_score": metrics["f1_score"],
        "jaccard": metrics["jaccard"],
        "inferred_edges": len(run.result.observer_result.inferred_edges),
        "ground_truth_edges": len(run.result.ground_truth_edges),
    }


# --------------------------------------------------
# MAIN EXPERIMENT
# --------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    result_rows = []

    total_runs = len(SEEDS) * len(NODE_COUNTS)
    completed_runs = 0

    print("=" * 65)
    print("DConn - Graph Reconstruction Study")
    print("=" * 65)

    print(f"Seeds: {SEEDS}")
    print(f"Node counts: {NODE_COUNTS}")
    print(f"Epoch: {EPOCH}")
    print("Attack: Announcement-based graph reconstruction")
    print()

    for node_count in NODE_COUNTS:

        for seed in SEEDS:

            completed_runs += 1

            print(
                f"[{completed_runs}/{total_runs}] "
                f"Nodes={node_count}, Seed={seed}"
            )

            # All four scenarios use the same topology
            # and simulation secrets for this seed.
            suite = run_experiment_suite(
                node_counts=(node_count,),
                seed=seed,
                epoch=EPOCH,
                ttl=TTL,
                transmission_delay=TRANSMISSION_DELAY,
            )

            for run in suite:

                metrics = evaluate_graph_reconstruction(run)

                result_rows.append(
                    build_result_row(run, seed, metrics)
                )

                print(
                    f"  {run.scenario}: "
                    f"F1={metrics['f1_score']:.4f}, "
                    f"Jaccard={metrics['jaccard']:.4f}"
                )

    # --------------------------------------------------
    # SAVE PER-SEED RESULTS
    # --------------------------------------------------

    results_df = pd.DataFrame(result_rows)

    results_path = (
        OUTPUT_DIR / "graph_reconstruction_study_runs.csv"
    )

    results_df.to_csv(results_path, index=False)

    # --------------------------------------------------
    # AGGREGATE RESULTS ACROSS SEEDS
    # --------------------------------------------------

    grouping_columns = [
        "scenario",
        "node_count",
        "attack",
    ]

    summary_df = (
        results_df
        .groupby(grouping_columns, as_index=False)
        .agg(
            precision_mean=("precision", "mean"),
            precision_std=("precision", "std"),
            recall_mean=("recall", "mean"),
            recall_std=("recall", "std"),
            f1_mean=("f1_score", "mean"),
            f1_std=("f1_score", "std"),
            jaccard_mean=("jaccard", "mean"),
            jaccard_std=("jaccard", "std"),
            seed_count=("seed", "nunique"),
        )
    )

    # Standard deviation is undefined for a single sample.
    summary_df = summary_df.fillna(0.0)

    summary_path = (
        OUTPUT_DIR / "graph_reconstruction_study_summary.csv"
    )

    summary_df.to_csv(summary_path, index=False)

    # --------------------------------------------------
    # FINAL REPORT
    # --------------------------------------------------

    print()
    print("=" * 65)
    print("GRAPH RECONSTRUCTION STUDY COMPLETED")
    print("=" * 65)

    print(f"Total simulation configurations: {len(results_df)}")
    print(f"Detailed results: {results_path}")
    print(f"Summary results: {summary_path}")

    print()
    print("AGGREGATED RESULTS")
    print(summary_df.to_string(index=False))


if __name__ == "__main__":
    main()
