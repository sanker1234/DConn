
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

RESULTS_DIR = Path("results")
FIGURES_DIR = RESULTS_DIR / "figures"

CORRELATION_FILE = RESULTS_DIR / "correlation_study_summary.csv"
GRAPH_FILE = RESULTS_DIR / "graph_reconstruction_study_summary.csv"

SCENARIO_ORDER = ["B0", "B1", "B2", "B3"]
NODE_ORDER = [10, 50, 100]


# --------------------------------------------------
# LOAD AND VALIDATE DATA
# --------------------------------------------------

def load_data():

    if not CORRELATION_FILE.exists():
        raise FileNotFoundError(CORRELATION_FILE)

    if not GRAPH_FILE.exists():
        raise FileNotFoundError(GRAPH_FILE)

    correlation = pd.read_csv(CORRELATION_FILE)
    graph = pd.read_csv(GRAPH_FILE)

    required_correlation = {
        "scenario",
        "node_count",
        "timing_jitter",
        "attack",
        "f1_mean",
        "f1_std",
        "precision_mean",
        "recall_mean",
    }

    required_graph = {
        "scenario",
        "node_count",
        "f1_mean",
        "f1_std",
        "jaccard_mean",
        "jaccard_std",
    }

    if not required_correlation.issubset(correlation.columns):
        raise ValueError("Correlation CSV is missing required columns")

    if not required_graph.issubset(graph.columns):
        raise ValueError("Graph CSV is missing required columns")

    return correlation, graph


# --------------------------------------------------
# COMMON CHART FORMATTING
# --------------------------------------------------

def format_chart(title, ylabel):

    plt.title(title, fontsize=15, pad=14)
    plt.xlabel("Network size (number of nodes)", fontsize=12)
    plt.ylabel(ylabel, fontsize=12)

    plt.xticks(NODE_ORDER)
    plt.yticks(np.arange(0, 1.01, 0.1))
    plt.ylim(-0.05, 1.05)

    plt.grid(
        True,
        linestyle="--",
        alpha=0.4,
    )

    plt.legend(
        loc="best",
        frameon=True,
        fontsize=10,
    )

    plt.tight_layout()


def save_figure(filename):

    path = FIGURES_DIR / filename

    plt.savefig(
        path,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close()

    print(f"Saved: {path}")


# --------------------------------------------------
# PLOT SCENARIO GROUP
# --------------------------------------------------

def plot_scenario_group(
    subset,
    scenarios,
    mean_column,
    std_column,
    label,
):

    available = subset[
        subset["scenario"].isin(scenarios)
    ]

    scenario_data = {}

    for scenario in scenarios:

        data = (
            available[available["scenario"] == scenario]
            .sort_values("node_count")
            .reset_index(drop=True)
        )

        if not data.empty:
            scenario_data[scenario] = data

    if not scenario_data:
        return

    # Check whether all scenarios in this group
    # have exactly matching plotted results.

    reference = next(iter(scenario_data.values()))

    identical = len(scenario_data) > 1

    for data in scenario_data.values():

        same_nodes = data["node_count"].tolist() == (
            reference["node_count"].tolist()
        )

        same_means = np.allclose(
            data[mean_column].to_numpy(),
            reference[mean_column].to_numpy(),
        )

        same_stds = np.allclose(
            data[std_column].to_numpy(),
            reference[std_column].to_numpy(),
        )

        if not (same_nodes and same_means and same_stds):
            identical = False
            break

    if identical:

        plt.errorbar(
            reference["node_count"],
            reference[mean_column],
            yerr=reference[std_column],
            marker="o",
            capsize=5,
            linewidth=2.5,
            markersize=7,
            label=label,
        )

    else:

        # If results differ, show each scenario separately.
        for scenario, data in scenario_data.items():

            plt.errorbar(
                data["node_count"],
                data[mean_column],
                yerr=data[std_column],
                marker="o",
                capsize=4,
                linewidth=2,
                label=scenario,
            )


# --------------------------------------------------
# IDENTITY CORRELATION CHARTS
# --------------------------------------------------

def plot_correlation(correlation):

    attacks = [
        ("direct", "Direct Identity Correlation"),
        ("exact_traffic", "Exact Traffic Correlation"),
        ("approximate_traffic", "Approximate Traffic Correlation"),
    ]

    for attack, title in attacks:

        jitters = (
            [0.0]
            if attack == "direct"
            else [0.0, 0.2]
        )

        for jitter in jitters:

            subset = correlation[
                (correlation["attack"] == attack)
                & np.isclose(
                    correlation["timing_jitter"],
                    jitter,
                )
            ]

            plt.figure(figsize=(10, 6))

            if attack == "direct":

                plot_scenario_group(
                    subset,
                    ["B0", "B2"],
                    "f1_mean",
                    "f1_std",
                    "Stable IDs (B0, B2)",
                )

                plot_scenario_group(
                    subset,
                    ["B1", "B3"],
                    "f1_mean",
                    "f1_std",
                    "Dynamic IDs (B1, B3)",
                )

            else:

                plot_scenario_group(
                    subset,
                    SCENARIO_ORDER,
                    "f1_mean",
                    "f1_std",
                    "All scenarios (B0-B3; overlapping)",
                )

            suffix = (
                "_jitter_0"
                if jitter == 0.0
                else "_jitter_0_2"
            )

            format_chart(
                f"{title} (Timing jitter = {jitter})",
                "Mean F1-score",
            )

            save_figure(
                f"{attack}{suffix}.png"
            )


# --------------------------------------------------
# GRAPH RECONSTRUCTION CHARTS
# --------------------------------------------------

def plot_graph_reconstruction(graph):

    metrics = [
        (
            "f1_mean",
            "f1_std",
            "F1-score",
            "graph_f1.png",
        ),
        (
            "jaccard_mean",
            "jaccard_std",
            "Jaccard similarity",
            "graph_jaccard.png",
        ),
    ]

    for mean_column, std_column, label, filename in metrics:

        plt.figure(figsize=(10, 6))

        plot_scenario_group(
            graph,
            ["B0", "B1"],
            mean_column,
            std_column,
            "Neighbour lists disclosed (B0, B1)",
        )

        plot_scenario_group(
            graph,
            ["B2", "B3"],
            mean_column,
            std_column,
            "Neighbour lists restricted (B2, B3)",
        )

        format_chart(
            f"Announcement-Based Graph Reconstruction: {label}",
            f"Mean {label}",
        )

        save_figure(filename)


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    FIGURES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    correlation, graph = load_data()

    print("=" * 65)
    print("DConn - Research Results Visualization")
    print("=" * 65)

    print(f"Correlation records: {len(correlation)}")
    print(f"Graph reconstruction records: {len(graph)}")

    print("\nGenerating identity correlation charts...")

    plot_correlation(correlation)

    print("\nGenerating graph reconstruction charts...")

    plot_graph_reconstruction(graph)

    print("\n" + "=" * 65)
    print("VISUALIZATION GENERATION COMPLETED")
    print("=" * 65)

    print(f"Output directory: {FIGURES_DIR}")
    print("Total charts generated: 7")


if __name__ == "__main__":
    main()
