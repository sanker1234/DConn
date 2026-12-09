"""Generate Stage 4 experimental figures cleanly inside results/stage4/figures/."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

STAGE4_DIR = Path("results") / "stage4"
FIGURES_DIR = STAGE4_DIR / "figures"

CORR_SUMMARY_PATH = STAGE4_DIR / "workload_correlation_summary.csv"
TTL_SUMMARY_PATH = STAGE4_DIR / "ttl_inference_summary.csv"

SCENARIOS = ["B0", "B1", "B2", "B3"]
NODE_COUNTS = [10, 50, 100]


def _save(filename: str) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = FIGURES_DIR / filename
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out_path}")


def plot_b0_to_b3_overview(corr_df: pd.DataFrame, ttl_df: pd.DataFrame) -> None:
    """Compare all evaluated attack categories across B0-B3 at N=50, jitter=0.2."""
    n_target = 50
    jitter = 0.2

    sub_corr = corr_df[
        (corr_df["workload_regime"] == "stationary")
        & (corr_df["node_count"] == n_target)
        & np.isclose(corr_df["timing_jitter"], jitter)
    ]
    sub_ttl = ttl_df[
        (ttl_df["node_count"] == n_target)
        & (ttl_df["num_messages"] == 6)
        & np.isclose(ttl_df["timing_jitter"], jitter)
    ]

    series = [
        ("Direct ID Match", []),
        ("Msg-Aware Approx (δ=0.45)", []),
        ("Announcement-Only Graph (Phys)", []),
        ("TTL Unique Cand. (First-Arrival)", []),
        ("TTL Unique Cand. (Physical)", []),
    ]

    for sc in SCENARIOS:
        d_row = sub_corr[(sub_corr["scenario"] == sc) & (sub_corr["attack"] == "direct")].iloc[0]
        a_row = sub_corr[
            (sub_corr["scenario"] == sc)
            & (sub_corr["attack"] == "approximate_message_aware")
            & np.isclose(sub_corr["timing_tolerance"], 0.45)
        ].iloc[0]
        ann_row = ttl_df[
            (ttl_df["node_count"] == n_target)
            & (ttl_df["scenario"] == sc)
            & (ttl_df["attack_method"] == "announcement_only")
        ].iloc[0]
        ttl_fwd = sub_ttl[
            (sub_ttl["scenario"] == sc)
            & (sub_ttl["attack_method"] == "ttl_causality")
            & (sub_ttl["inference_mode"] == "unique_candidate_only")
            & (sub_ttl["evaluation_target"] == "first_arrival_forwarding_edges")
        ].iloc[0]
        ttl_phys = sub_ttl[
            (sub_ttl["scenario"] == sc)
            & (sub_ttl["attack_method"] == "ttl_causality")
            & (sub_ttl["inference_mode"] == "unique_candidate_only")
            & (sub_ttl["evaluation_target"] == "physical_graph_edges")
        ].iloc[0]

        series[0][1].append((d_row["f1_mean"], d_row["f1_std"]))
        series[1][1].append((a_row["f1_mean"], a_row["f1_std"]))
        series[2][1].append((ann_row["f1_mean"], ann_row["f1_std"]))
        series[3][1].append((ttl_fwd["f1_mean"], ttl_fwd["f1_std"]))
        series[4][1].append((ttl_phys["f1_mean"], ttl_phys["f1_std"]))

    x = np.arange(len(SCENARIOS))
    width = 0.15

    plt.figure(figsize=(11.5, 5.8))
    for idx, (label, vals) in enumerate(series):
        means = [v[0] for v in vals]
        stds = [v[1] for v in vals]
        offset = (idx - (len(series) - 1) / 2.0) * width
        plt.bar(x + offset, means, width, yerr=stds, capsize=3, label=label)

    plt.xticks(x, SCENARIOS, fontsize=11)
    plt.yticks(np.arange(0.0, 1.05, 0.1))
    plt.ylim(0.0, 1.08)
    plt.xlabel("Privacy Configuration Scenario", fontsize=11)
    plt.ylabel("Mean F1-score (± 1 std across 5 seeds)", fontsize=11)
    plt.title(
        "Stage 4 Attack Effectiveness Across B0–B3 (N=50, M=6, Timing Jitter=0.2)",
        fontsize=13,
        pad=12,
    )
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend(loc="upper right", fontsize=9, frameon=True)
    plt.tight_layout()
    _save("attack_overview_b0_to_b3.png")


def plot_workload_correlation_by_size(corr_df: pd.DataFrame) -> None:
    """Compare stationary vs. varying-source correlation across network sizes (B3)."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), sharey=True)

    configs = [
        (axes[0], "stationary", "Stationary Multi-Message Schedule (B3)"),
        (axes[1], "varying_sources", "Varying-Source Schedule (B3)"),
    ]

    for ax, regime, title in configs:
        sub = corr_df[
            (corr_df["workload_regime"] == regime)
            & (corr_df["scenario"] == "B3")
        ]

        specs = [
            ("Direct (jitter=0.2; overlaps Msg-Aware j=0.2)", "direct", 0.2, None, "--"),
            ("Flat Exact (jitter=0.0; overlaps Msg-Aware j=0.0)", "exact_traffic", 0.0, None, ":"),
            ("Msg-Aware Exact (jitter=0.0; overlaps Flat j=0.0)", "exact_message_aware", 0.0, None, "-"),
            ("Msg-Aware Exact (jitter=0.2; overlaps Direct j=0.2)", "exact_message_aware", 0.2, None, "-"),
            ("Msg-Aware Approx δ=0.45 (jitter=0.2)", "approximate_message_aware", 0.2, 0.45, "-"),
        ]

        for label, attack, jitter, tol, ls in specs:
            mask = (sub["attack"] == attack) & np.isclose(sub["timing_jitter"], jitter)
            if tol is None:
                mask &= sub["timing_tolerance"].isna()
            else:
                mask &= np.isclose(sub["timing_tolerance"], tol)
            pts = sub[mask].sort_values("node_count")
            ax.errorbar(
                pts["node_count"],
                pts["f1_mean"],
                yerr=pts["f1_std"],
                marker="o",
                linestyle=ls,
                capsize=4,
                linewidth=2,
                label=label,
            )

        ax.set_title(title, fontsize=12)
        ax.set_xlabel("Network size (nodes)", fontsize=11)
        ax.set_xticks(NODE_COUNTS)
        ax.set_yticks(np.arange(0.0, 1.05, 0.1))
        ax.set_ylim(-0.04, 1.06)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(loc="upper right", fontsize=8.5, frameon=True)

    axes[0].set_ylabel("Mean F1-score (± 1 std)", fontsize=11)
    fig.suptitle(
        "Stage 4 Multi-Message Identity Correlation: Network Size & Regime Comparison",
        fontsize=13.5,
        y=1.02,
    )
    plt.tight_layout()
    _save("workload_correlation_by_size.png")


def plot_tolerance_sensitivity(corr_df: pd.DataFrame) -> None:
    """Plot approximate message-aware correlation vs timing_tolerance (stationary, B3)."""
    sub = corr_df[
        (corr_df["workload_regime"] == "stationary")
        & (corr_df["scenario"] == "B3")
        & (corr_df["attack"] == "approximate_message_aware")
    ]

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0), sharey=True)
    for ax, jitter in zip(axes, (0.0, 0.2)):
        for n in NODE_COUNTS:
            pts = sub[
                (sub["node_count"] == n)
                & np.isclose(sub["timing_jitter"], jitter)
            ].sort_values("timing_tolerance")
            ax.errorbar(
                pts["timing_tolerance"],
                pts["f1_mean"],
                yerr=pts["f1_std"],
                marker="o",
                capsize=4,
                linewidth=2,
                label=f"N = {n}",
            )
        ax.set_title(f"Timing Jitter = {jitter}", fontsize=12)
        ax.set_xlabel("Timing Tolerance (δ)", fontsize=11)
        ax.set_xticks([0.05, 0.25, 0.45])
        ax.set_yticks(np.arange(0.0, 1.05, 0.1))
        ax.set_ylim(-0.04, 1.06)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(loc="best", fontsize=9.5, frameon=True)

    axes[0].set_ylabel("Mean F1-score (± 1 std)", fontsize=11)
    fig.suptitle(
        "Message-Aware Approximate Correlation Sensitivity to Timing Tolerance (B3, Stationary)",
        fontsize=13,
        y=1.02,
    )
    plt.tight_layout()
    _save("workload_tolerance_sensitivity.png")


def plot_ttl_targets_comparison(ttl_df: pd.DataFrame) -> None:
    """Compare TTL-causality F1 separately against first-arrival and physical targets (B3)."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), sharey=True)

    targets = [
        (axes[0], "first_arrival_forwarding_edges", "Target 1: First-Arrival Forwarding Links"),
        (axes[1], "physical_graph_edges", "Target 2: Full Physical Graph Edges"),
    ]

    for ax, target_name, title in targets:
        sub = ttl_df[
            (ttl_df["scenario"] == "B3")
            & (ttl_df["num_messages"] == 6)
            & (ttl_df["attack_method"] == "ttl_causality")
            & (ttl_df["evaluation_target"] == target_name)
        ]

        modes = [
            ("unique_candidate_only (jitter=0.0)", "unique_candidate_only", 0.0, "-"),
            ("unique_candidate_only (jitter=0.2)", "unique_candidate_only", 0.2, "--"),
            ("ambiguity_bounded K=2 (jitter=0.2)", "ambiguity_bounded", 0.2, "-"),
            ("all_candidates (jitter=0.0)", "all_candidates", 0.0, ":"),
            ("all_candidates (jitter=0.2)", "all_candidates", 0.2, "-."),
        ]

        for label, mode, jitter, ls in modes:
            pts = sub[
                (sub["inference_mode"] == mode)
                & np.isclose(sub["timing_jitter"], jitter)
            ].sort_values("node_count")
            ax.errorbar(
                pts["node_count"],
                pts["f1_mean"],
                yerr=pts["f1_std"],
                marker="o",
                linestyle=ls,
                capsize=4,
                linewidth=2,
                label=label,
            )

        ax.set_title(title, fontsize=11.5)
        ax.set_xlabel("Network size (nodes)", fontsize=11)
        ax.set_xticks(NODE_COUNTS)
        ax.set_yticks(np.arange(0.0, 1.05, 0.1))
        ax.set_ylim(-0.04, 1.06)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(loc="upper right", fontsize=8.5, frameon=True)

    axes[0].set_ylabel("Mean F1-score (± 1 std)", fontsize=11)
    fig.suptitle(
        "Stage 4 TTL-Causality Candidate Inference Across Separate Evaluation Targets (B3, M=6)",
        fontsize=13,
        y=1.02,
    )
    plt.tight_layout()
    _save("ttl_inference_targets_comparison.png")


def plot_ttl_ambiguity_diagnostics(ttl_df: pd.DataFrame) -> None:
    """Plot observer-side ambiguity diagnostics (candidate set size and unique fraction)."""
    sub = ttl_df[
        (ttl_df["scenario"] == "B3")
        & (ttl_df["attack_method"] == "ttl_causality")
        & (ttl_df["inference_mode"] == "unique_candidate_only")
        & (ttl_df["evaluation_target"] == "first_arrival_forwarding_edges")
    ]

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))
    for num_msg, ls in ((1, "--"), (6, "-")):
        for jitter, marker in ((0.0, "o"), (0.2, "s")):
            pts = sub[
                (sub["num_messages"] == num_msg)
                & np.isclose(sub["timing_jitter"], jitter)
            ].sort_values("node_count")
            lbl = f"M={num_msg}, jitter={jitter}"
            axes[0].plot(
                pts["node_count"],
                pts["mean_candidate_set_size_mean"],
                marker=marker,
                linestyle=ls,
                linewidth=2,
                label=lbl,
            )
            axes[1].plot(
                pts["node_count"],
                pts["unique_candidate_fraction_mean"],
                marker=marker,
                linestyle=ls,
                linewidth=2,
                label=lbl,
            )

    axes[0].set_title("Mean Candidate Parent Set Size |P(v)|", fontsize=12)
    axes[0].set_xlabel("Network size (nodes)", fontsize=11)
    axes[0].set_ylabel("Mean candidates per event", fontsize=11)
    axes[0].set_xticks(NODE_COUNTS)
    axes[0].grid(True, linestyle="--", alpha=0.4)
    axes[0].legend(loc="upper left", fontsize=9, frameon=True)

    axes[1].set_title("Fraction of Events with Unique Candidate (|P(v)| = 1)", fontsize=12)
    axes[1].set_xlabel("Network size (nodes)", fontsize=11)
    axes[1].set_ylabel("Unique-candidate fraction", fontsize=11)
    axes[1].set_xticks(NODE_COUNTS)
    axes[1].set_ylim(-0.04, 1.04)
    axes[1].grid(True, linestyle="--", alpha=0.4)
    axes[1].legend(loc="upper right", fontsize=9, frameon=True)

    fig.suptitle(
        "Stage 4 Observer-Side Wavefront Ambiguity Diagnostics (B3)",
        fontsize=13,
        y=1.02,
    )
    plt.tight_layout()
    _save("ttl_ambiguity_diagnostics.png")


def main() -> None:
    corr_df = pd.read_csv(CORR_SUMMARY_PATH)
    ttl_df = pd.read_csv(TTL_SUMMARY_PATH)

    plot_b0_to_b3_overview(corr_df, ttl_df)
    plot_workload_correlation_by_size(corr_df)
    plot_tolerance_sensitivity(corr_df)
    plot_ttl_targets_comparison(ttl_df)
    plot_ttl_ambiguity_diagnostics(ttl_df)


if __name__ == "__main__":
    main()
