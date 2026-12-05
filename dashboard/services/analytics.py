"""Data-backed aggregations and scientific observations derived from loaded CSVs."""

from __future__ import annotations

import pandas as pd

from dashboard.services.data_loader import DatasetBundle


def build_scenario_comparison_matrix(
    bundle: DatasetBundle,
    node_count: int | None = None,
    timing_jitter: float = 0.0,
) -> pd.DataFrame:
    """Build a unified B0-B3 comparison table across correlation and graph reconstruction attacks."""
    rows: list[dict[str, object]] = []

    corr = bundle.correlation_summary
    graph = bundle.graph_summary

    scenarios: list[str] = []
    if not corr.empty:
        scenarios.extend(corr["scenario"].unique().tolist())
    if not graph.empty:
        scenarios.extend(graph["scenario"].unique().tolist())
    scenarios = sorted(set(scenarios))

    for scenario in scenarios:
        row: dict[str, object] = {"scenario": scenario}

        if not corr.empty:
            c_sub = corr[corr["scenario"] == scenario]
            if node_count is not None:
                c_sub = c_sub[c_sub["node_count"] == node_count]
            c_jit = c_sub[c_sub["timing_jitter"].sub(timing_jitter).abs() < 1e-9]
            for attack in ("direct", "exact_traffic", "approximate_traffic"):
                a_sub = c_jit[c_jit["attack"] == attack]
                if not a_sub.empty:
                    row[f"{attack}_f1"] = float(a_sub["f1_mean"].mean())
                    row[f"{attack}_precision"] = float(a_sub["precision_mean"].mean())
                    row[f"{attack}_recall"] = float(a_sub["recall_mean"].mean())
                else:
                    row[f"{attack}_f1"] = None
                    row[f"{attack}_precision"] = None
                    row[f"{attack}_recall"] = None

        if not graph.empty:
            g_sub = graph[graph["scenario"] == scenario]
            if node_count is not None:
                g_sub = g_sub[g_sub["node_count"] == node_count]
            if not g_sub.empty:
                row["graph_f1"] = float(g_sub["f1_mean"].mean())
                row["graph_jaccard"] = float(g_sub["jaccard_mean"].mean())
                row["graph_precision"] = float(g_sub["precision_mean"].mean())
                row["graph_recall"] = float(g_sub["recall_mean"].mean())
            else:
                row["graph_f1"] = None
                row["graph_jaccard"] = None
                row["graph_precision"] = None
                row["graph_recall"] = None

        rows.append(row)

    return pd.DataFrame(rows)


def compute_timing_jitter_deltas(bundle: DatasetBundle) -> pd.DataFrame:
    """Compare correlation metrics across timing jitter levels per scenario, attack, and size."""
    corr = bundle.correlation_summary
    if corr.empty:
        return pd.DataFrame()

    grouped = (
        corr.groupby(["scenario", "attack", "node_count", "timing_jitter"], as_index=False)
        .agg(
            f1_mean=("f1_mean", "mean"),
            precision_mean=("precision_mean", "mean"),
            recall_mean=("recall_mean", "mean"),
        )
    )
    return grouped.sort_values(
        ["attack", "scenario", "node_count", "timing_jitter"]
    ).reset_index(drop=True)


def summarize_identity_kpis(
    filtered_summary: pd.DataFrame,
    attack: str,
) -> dict[str, object]:
    """Summarize filtered correlation KPIs without mixing static and dynamic direct-ID groups."""
    if filtered_summary.empty:
        return {"empty": True}

    std_series = filtered_summary["f1_std"].astype(float)
    std_min = float(std_series.min())
    std_max = float(std_series.max())
    config_count = int(len(filtered_summary))

    if attack == "direct":
        stable_df = filtered_summary[filtered_summary["scenario"].isin(["B0", "B2"])]
        dynamic_df = filtered_summary[filtered_summary["scenario"].isin(["B1", "B3"])]

        def _group_stats(df: pd.DataFrame) -> dict[str, float] | None:
            if df.empty:
                return None
            return {
                "precision": float(df["precision_mean"].mean()),
                "recall": float(df["recall_mean"].mean()),
                "f1": float(df["f1_mean"].mean()),
                "std_min": float(df["f1_std"].min()),
                "std_max": float(df["f1_std"].max()),
            }

        return {
            "empty": False,
            "mode": "direct",
            "stable": _group_stats(stable_df),
            "dynamic": _group_stats(dynamic_df),
            "std_min": std_min,
            "std_max": std_max,
            "config_count": config_count,
        }

    # For traffic attacks, verify whether scenarios in each node_count are identical.
    scenarios_identical = True
    for _, grp in filtered_summary.groupby("node_count"):
        if grp["f1_mean"].nunique() > 1 or grp["recall_mean"].nunique() > 1:
            scenarios_identical = False
            break

    # Deduplicate identical scenarios per node_count if equal, otherwise average across selected filters.
    base_df = (
        filtered_summary.drop_duplicates(subset=["node_count"])
        if scenarios_identical
        else filtered_summary
    )

    return {
        "empty": False,
        "mode": "traffic",
        "precision": float(base_df["precision_mean"].mean()),
        "recall": float(base_df["recall_mean"].mean()),
        "f1": float(base_df["f1_mean"].mean()),
        "scenarios_identical": scenarios_identical,
        "std_min": std_min,
        "std_max": std_max,
        "config_count": config_count,
    }


def prepare_transition_heatmap_data(
    transitions_df: pd.DataFrame,
    metric_col: str = "f1_score",
) -> pd.DataFrame:
    """Prepare epoch-transition heatmap rows without mixing scenarios that have differing outcomes."""
    if transitions_df.empty:
        return pd.DataFrame(columns=["transition", "row_label", "attack", metric_col])

    work = transitions_df.copy()
    work["transition"] = (
        work["previous_epoch"].astype(int).astype(str)
        + " -> "
        + work["current_epoch"].astype(int).astype(str)
    )

    per_scenario = (
        work.groupby(["attack", "scenario", "transition"], as_index=False)[metric_col]
        .mean()
    )

    rows: list[dict[str, object]] = []
    attack_order = [
        a for a in ("direct", "exact_traffic", "approximate_traffic")
        if a in per_scenario["attack"].values
    ]
    for a in sorted(per_scenario["attack"].unique()):
        if a not in attack_order:
            attack_order.append(a)

    short_names = {
        "direct": "Direct ID",
        "exact_traffic": "Exact traffic",
        "approximate_traffic": "Approx. traffic",
    }

    def _emit_group(sub: pd.DataFrame, label_prefix: str) -> None:
        scenarios_present = sorted(sub["scenario"].unique().tolist())
        if len(scenarios_present) <= 1:
            sc = scenarios_present[0]
            for r in sub.itertuples(index=False):
                rows.append(
                    {
                        "transition": r.transition,
                        "row_label": f"{label_prefix} ({sc})",
                        "attack": r.attack,
                        metric_col: float(getattr(r, metric_col)),
                    }
                )
            return

        pivoted = sub.pivot(index="transition", columns="scenario", values=metric_col)
        # Merge scenarios into one labeled row only when all transition values match closely.
        ref = pivoted.iloc[:, 0]
        all_equal = all(
            (pivoted[col].sub(ref).abs().fillna(1.0) <= 1e-9).all()
            for col in pivoted.columns[1:]
        )
        if all_equal:
            sc_label = ", ".join(scenarios_present)
            merged = (
                sub.groupby("transition", as_index=False)[metric_col]
                .mean()
            )
            for r in merged.itertuples(index=False):
                rows.append(
                    {
                        "transition": r.transition,
                        "row_label": f"{label_prefix} ({sc_label})",
                        "attack": sub["attack"].iloc[0],
                        metric_col: float(getattr(r, metric_col)),
                    }
                )
        else:
            for r in sub.sort_values(["scenario", "transition"]).itertuples(index=False):
                rows.append(
                    {
                        "transition": r.transition,
                        "row_label": f"{label_prefix} ({r.scenario})",
                        "attack": r.attack,
                        metric_col: float(getattr(r, metric_col)),
                    }
                )

    for attack in attack_order:
        a_sub = per_scenario[per_scenario["attack"] == attack]
        prefix = short_names.get(attack, attack)
        if attack == "direct":
            stable_sub = a_sub[a_sub["scenario"].isin(["B0", "B2"])]
            dynamic_sub = a_sub[a_sub["scenario"].isin(["B1", "B3"])]
            other_sub = a_sub[~a_sub["scenario"].isin(["B0", "B1", "B2", "B3"])]
            if not stable_sub.empty:
                _emit_group(stable_sub, f"{prefix} stable")
            if not dynamic_sub.empty:
                _emit_group(dynamic_sub, f"{prefix} dynamic")
            if not other_sub.empty:
                _emit_group(other_sub, prefix)
        else:
            _emit_group(a_sub, prefix)

    return pd.DataFrame(rows)


def compute_graph_confusion_summary(bundle: DatasetBundle) -> pd.DataFrame:
    """Summarize TP/FP/FN edge counts per scenario and node_count from graph_runs."""
    runs = bundle.graph_runs
    if runs.empty:
        return pd.DataFrame()

    summary = (
        runs.groupby(["scenario", "node_count"], as_index=False)
        .agg(
            mean_tp=("true_positives", "mean"),
            mean_fp=("false_positives", "mean"),
            mean_fn=("false_negatives", "mean"),
            mean_inferred=("inferred_edges", "mean"),
            mean_ground_truth=("ground_truth_edges", "mean"),
            f1_mean=("f1_score", "mean"),
            jaccard_mean=("jaccard", "mean"),
        )
    )
    return summary.sort_values(["node_count", "scenario"]).reset_index(drop=True)


def derive_research_findings(bundle: DatasetBundle) -> list[dict[str, str]]:
    """Generate concise, strictly factual findings from the loaded CSV results."""
    findings: list[dict[str, str]] = []
    corr = bundle.correlation_summary
    graph = bundle.graph_summary

    if not corr.empty:
        direct = corr[corr["attack"] == "direct"]
        static_direct = direct[direct["scenario"].isin(["B0", "B2"])]
        dynamic_direct = direct[direct["scenario"].isin(["B1", "B3"])]

        if not static_direct.empty and not dynamic_direct.empty:
            static_f1 = float(static_direct["f1_mean"].mean())
            dynamic_f1 = float(dynamic_direct["f1_mean"].mean())
            findings.append(
                {
                    "title": "Dynamic identities eliminate direct identifier linkability",
                    "metric": f"{static_f1:.3f} -> {dynamic_f1:.3f} F1",
                    "detail": (
                        f"Direct visible-identity matching drops from mean F1 {static_f1:.4f} "
                        f"(B0, B2) to {dynamic_f1:.4f} (B1, B3) across all tested network sizes."
                    ),
                }
            )

        exact = corr[corr["attack"] == "exact_traffic"]
        approx = corr[corr["attack"] == "approximate_traffic"]
        if not exact.empty:
            jitters = sorted(exact["timing_jitter"].unique())
            if len(jitters) >= 2:
                low_j, high_j = jitters[0], jitters[-1]
                exact_low = float(exact[exact["timing_jitter"] == low_j]["f1_mean"].mean())
                exact_high = float(exact[exact["timing_jitter"] == high_j]["f1_mean"].mean())
                findings.append(
                    {
                        "title": "Timing jitter sharply degrades exact traffic correlation",
                        "metric": f"{exact_low:.3f} -> {exact_high:.3f} F1",
                        "detail": (
                            f"Raising timing jitter from {low_j:g} to {high_j:g} cuts mean "
                            f"exact traffic correlation F1 from {exact_low:.4f} to {exact_high:.4f}."
                        ),
                    }
                )

            node_sizes = sorted(exact["node_count"].unique())
            if len(node_sizes) >= 2:
                min_n, max_n = int(node_sizes[0]), int(node_sizes[-1])
                low_j = sorted(exact["timing_jitter"].unique())[0]
                f1_small = float(
                    exact[(exact["node_count"] == min_n) & (exact["timing_jitter"] == low_j)]["f1_mean"].mean()
                )
                f1_large = float(
                    exact[(exact["node_count"] == max_n) & (exact["timing_jitter"] == low_j)]["f1_mean"].mean()
                )
                findings.append(
                    {
                        "title": "Larger mesh scale dilutes unique traffic fingerprints",
                        "metric": f"{f1_small:.3f} ({min_n}N) -> {f1_large:.3f} ({max_n}N)",
                        "detail": (
                            f"At jitter={low_j:g}, exact traffic correlation F1 decreases from "
                            f"{f1_small:.4f} at {min_n} nodes to {f1_large:.4f} at {max_n} nodes "
                            f"due to signature collisions."
                        ),
                    }
                )

        if not approx.empty and not exact.empty:
            max_j = sorted(approx["timing_jitter"].unique())[-1]
            approx_high = float(approx[approx["timing_jitter"] == max_j]["f1_mean"].mean())
            exact_high = float(exact[exact["timing_jitter"] == max_j]["f1_mean"].mean())
            findings.append(
                {
                    "title": "Approximate attack drops absolute start times and matches zero-jitter F1",
                    "metric": f"{approx_high:.3f} vs {exact_high:.3f} F1",
                    "detail": (
                        f"At jitter={max_j:g}, approximate correlation retains mean F1 {approx_high:.4f} "
                        f"vs {exact_high:.4f} for exact matching across B0-B3. In the current flooding "
                        f"model, each node logs all forwarding transmissions at one timestamp before delay, "
                        f"so intra-node intervals are zero and start-time removal alone preserves matches."
                    ),
                }
            )

    if not graph.empty:
        disclosed = graph[graph["scenario"].isin(["B0", "B1"])]
        restricted = graph[graph["scenario"].isin(["B2", "B3"])]
        if not disclosed.empty and not restricted.empty:
            d_jac = float(disclosed["jaccard_mean"].mean())
            r_jac = float(restricted["jaccard_mean"].mean())
            findings.append(
                {
                    "title": "Restricted disclosure blocks announcement-based graph recovery",
                    "metric": f"{d_jac:.3f} -> {r_jac:.3f} Jaccard",
                    "detail": (
                        f"Scenarios with ordinary neighbour lists (B0, B1) leak the full graph "
                        f"(mean Jaccard {d_jac:.4f}), whereas restricted disclosure (B2, B3) "
                        f"reduces announcement-based Jaccard to {r_jac:.4f}."
                    ),
                }
            )

    return findings
