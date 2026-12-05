"""Apache ECharts interactive visualizations and Matplotlib PNG figure exporters."""

from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from dashboard.services.analytics import prepare_transition_heatmap_data
from dashboard.styles.theme_tokens import ATTACK_METADATA, PALETTE, SCENARIO_METADATA


def _scenario_color(scenario: str) -> str:
    meta = SCENARIO_METADATA.get(scenario)
    if meta:
        return str(meta["accent"])
    return PALETTE["lavender"]


def _chart_axis_style(*, extra_x: dict | None = None, extra_y: dict | None = None) -> tuple[dict, dict]:
    """Return consistent dark-surface ECharts axis styling."""
    x_axis = {
        "axisLine": {"lineStyle": {"color": "#3C4456"}},
        "axisTick": {"lineStyle": {"color": "#3C4456"}},
        "axisLabel": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Sans, sans-serif", "fontSize": 11},
        "nameTextStyle": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
        "splitLine": {"show": False},
    }
    if extra_x:
        x_axis.update(extra_x)

    y_axis = {
        "axisLine": {"show": False},
        "axisTick": {"show": False},
        "axisLabel": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
        "nameTextStyle": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
        "splitLine": {"lineStyle": {"color": "#272C38", "type": "dashed"}},
    }
    if extra_y:
        y_axis.update(extra_y)
    return x_axis, y_axis


def _chart_chrome(*, trigger: str = "axis", value_formatter: str | None = "%.4f", legend_extra: dict | None = None) -> dict:
    """Return consistent dark tooltip, legend, and background settings for ECharts."""
    tooltip: dict = {
        "trigger": trigger,
        "backgroundColor": "#151820",
        "borderColor": "#3C4456",
        "borderWidth": 1,
        "textStyle": {"color": PALETTE["text"], "fontFamily": "IBM Plex Sans, sans-serif", "fontSize": 12},
    }
    if value_formatter:
        tooltip["valueFormatter"] = value_formatter

    legend: dict = {
        "top": 4,
        "textStyle": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Sans, sans-serif", "fontSize": 12},
        "itemWidth": 14,
        "itemHeight": 9,
    }
    if legend_extra:
        legend.update(legend_extra)

    return {
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": "IBM Plex Sans, sans-serif", "color": PALETTE["text"]},
        "tooltip": tooltip,
        "legend": legend,
    }


def render_scenario_matrix_chart(
    matrix_df: pd.DataFrame,
    *,
    key: str = "scenario_comparison_bar",
    height: int = 380,
) -> None:
    """Render grouped B0-B3 attack vulnerability bar chart with consistent workbench chrome."""
    if matrix_df.empty:
        st.info("No rows match the selected scenario, node count, and jitter combination.")
        return

    chart_df = pd.DataFrame(
        {
            "scenario": matrix_df["scenario"],
            "Direct ID": matrix_df.get("direct_f1", 0.0),
            "Exact traffic": matrix_df.get("exact_traffic_f1", 0.0),
            "Approx. traffic": matrix_df.get("approximate_traffic_f1", 0.0),
            "Graph (Announcement)": matrix_df.get("graph_f1", 0.0),
        }
    )

    x_axis, y_axis = _chart_axis_style(
        extra_x={"type": "category"},
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": "Mean F1-score"},
    )
    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f"),
            "grid": {"top": 46, "left": 56, "right": 24, "bottom": 36},
            "dataset": {"source": chart_df},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": [
                {"type": "bar", "name": "Direct ID", "itemStyle": {"color": ATTACK_METADATA["direct"]["accent"]}},
                {"type": "bar", "name": "Exact traffic", "itemStyle": {"color": ATTACK_METADATA["exact_traffic"]["accent"]}},
                {"type": "bar", "name": "Approx. traffic", "itemStyle": {"color": ATTACK_METADATA["approximate_traffic"]["accent"]}},
                {"type": "bar", "name": "Graph (Announcement)", "itemStyle": {"color": ATTACK_METADATA["announcement_only"]["accent"]}},
            ],
        },
        height=height,
        key=key,
        alt="Grouped comparison of mean F1-score across Direct ID, Exact traffic, Approximate traffic, and Announcement graph reconstruction for B0 to B3",
    )


def render_correlation_by_size_chart(
    summary_df: pd.DataFrame,
    *,
    metric_col: str = "f1_mean",
    metric_label: str = "Mean F1-score",
    title: str = "Correlation score across network size",
    key: str = "corr_by_size",
    height: int = 380,
) -> None:
    """Render multi-scenario correlation metric curves against node count via ECharts."""
    if summary_df.empty:
        st.info("No correlation records match the selected filters.")
        return

    grouped = (
        summary_df.groupby(["node_count", "scenario"], as_index=False)[metric_col]
        .mean()
        .sort_values(["node_count", "scenario"])
    )
    wide = grouped.pivot(index="node_count", columns="scenario", values=metric_col).reset_index()
    wide["node_count"] = wide["node_count"].astype(str)

    scenarios = [c for c in wide.columns if c != "node_count"]
    series = [
        {
            "type": "line",
            "name": f"{sc} ({SCENARIO_METADATA.get(sc, {}).get('name', sc)})",
            "smooth": False,
            "symbolSize": 9,
            "lineStyle": {"width": 2.5},
            "itemStyle": {"color": _scenario_color(sc)},
            "encode": {"x": "node_count", "y": sc},
        }
        for sc in scenarios
    ]

    x_axis, y_axis = _chart_axis_style(
        extra_x={
            "type": "category",
            "name": "Network size (nodes)",
            "nameLocation": "middle",
            "nameGap": 26,
        },
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": metric_label},
    )

    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f"),
            "grid": {"top": 48, "left": 56, "right": 24, "bottom": 42},
            "dataset": {"source": wide},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": series,
        },
        height=height,
        key=key,
        alt=f"{title}: {metric_label} across network sizes for scenarios {', '.join(scenarios)}",
    )


def render_seed_variance_chart(
    seed_means_df: pd.DataFrame,
    *,
    metric_col: str = "f1_score",
    key: str = "seed_variance_chart",
    height: int = 360,
) -> None:
    """Render per-seed correlation scores grouped by seed and scenario."""
    if seed_means_df.empty:
        st.info("No per-seed records match the selected filters.")
        return

    grouped = (
        seed_means_df.groupby(["seed", "scenario"], as_index=False)[metric_col]
        .mean()
        .sort_values(["seed", "scenario"])
    )
    wide = grouped.pivot(index="seed", columns="scenario", values=metric_col).reset_index()
    wide["seed"] = "Seed " + wide["seed"].astype(str)

    scenarios = [c for c in wide.columns if c != "seed"]
    series = [
        {
            "type": "bar",
            "name": sc,
            "itemStyle": {"color": _scenario_color(sc)},
            "encode": {"x": "seed", "y": sc},
        }
        for sc in scenarios
    ]

    x_axis, y_axis = _chart_axis_style(
        extra_x={"type": "category"},
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": "Mean score"},
    )

    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f"),
            "grid": {"top": 46, "left": 52, "right": 20, "bottom": 36},
            "dataset": {"source": wide},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": series,
        },
        height=height,
        key=key,
        alt="Per-seed correlation score variation across scenarios",
    )


def render_transition_heatmap(
    transitions_df: pd.DataFrame,
    *,
    metric_col: str = "f1_score",
    key: str = "transition_heatmap",
    height: int = 360,
) -> None:
    """Render epoch-transition heatmap preserving scenario distinctions when outcomes differ."""
    if transitions_df.empty:
        st.info("No transition records available for the selected filters.")
        return

    agg = prepare_transition_heatmap_data(transitions_df, metric_col=metric_col)
    if agg.empty:
        st.info("No transition records available for the selected filters.")
        return

    x_labels = sorted(agg["transition"].unique().tolist())
    y_labels = list(dict.fromkeys(agg["row_label"].tolist()))

    x_idx = {label: i for i, label in enumerate(x_labels)}
    y_idx = {label: i for i, label in enumerate(y_labels)}

    points = [
        [x_idx[row["transition"]], y_idx[row["row_label"]], round(float(row[metric_col]), 4)]
        for _, row in agg.iterrows()
    ]

    x_axis, y_axis = _chart_axis_style(
        extra_x={"type": "category", "data": x_labels, "name": "Epoch transition", "nameLocation": "middle", "nameGap": 26},
        extra_y={"type": "category", "data": y_labels, "splitLine": {"show": False}},
    )
    chrome = _chart_chrome(trigger="item", value_formatter=None)

    st.echarts_chart(
        {
            "backgroundColor": chrome["backgroundColor"],
            "textStyle": chrome["textStyle"],
            "tooltip": {**chrome["tooltip"], "position": "top"},
            "grid": {"top": 24, "left": 195, "right": 70, "bottom": 42},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "visualMap": {
                "min": 0,
                "max": 1,
                "calculable": True,
                "orient": "vertical",
                "right": 4,
                "top": "center",
                "textStyle": {"color": PALETTE["muted"], "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10},
                "inRange": {
                    "color": ["#11141B", "#264054", "#2AA198", "#D49B4B", "#D16969"],
                },
            },
            "series": [
                {
                    "type": "heatmap",
                    "data": points,
                    "label": {"show": True, "color": PALETTE["text"], "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
                }
            ],
        },
        height=height,
        key=key,
        alt="Epoch transition heatmap separating static and dynamic direct-ID scenarios from shared traffic attacks",
    )


def render_graph_reconstruction_chart(
    graph_summary_df: pd.DataFrame,
    *,
    metric_col: str = "f1_mean",
    metric_label: str = "Mean F1-score",
    key: str = "graph_recon_chart",
    height: int = 370,
) -> None:
    """Render announcement-based graph reconstruction F1 or Jaccard by scenario & size."""
    if graph_summary_df.empty:
        st.info("No graph reconstruction records match the selected filters.")
        return

    grouped = (
        graph_summary_df.groupby(["node_count", "scenario"], as_index=False)[metric_col]
        .mean()
        .sort_values(["node_count", "scenario"])
    )
    wide = grouped.pivot(index="node_count", columns="scenario", values=metric_col).reset_index()
    wide["node_count"] = wide["node_count"].astype(str) + " nodes"

    scenarios = [c for c in wide.columns if c != "node_count"]
    series = [
        {
            "type": "bar",
            "name": f"{sc} ({SCENARIO_METADATA.get(sc, {}).get('name', sc)})",
            "itemStyle": {"color": _scenario_color(sc)},
            "encode": {"x": "node_count", "y": sc},
        }
        for sc in scenarios
    ]

    x_axis, y_axis = _chart_axis_style(
        extra_x={"type": "category"},
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": metric_label},
    )

    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f"),
            "grid": {"top": 46, "left": 54, "right": 20, "bottom": 36},
            "dataset": {"source": wide},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": series,
        },
        height=height,
        key=key,
        alt=f"Announcement-based graph reconstruction {metric_label} across B0-B3 scenarios",
    )


def render_timing_comparison_chart(
    timing_df: pd.DataFrame,
    *,
    key: str = "timing_comparison_chart",
    height: int = 380,
) -> None:
    """Compare Exact vs Approximate traffic correlation across jitter and network size."""
    if timing_df.empty:
        st.info("No timing records available.")
        return

    filtered = timing_df[timing_df["attack"].isin(["exact_traffic", "approximate_traffic"])].copy()
    if filtered.empty:
        st.info("No traffic-correlation timing records available.")
        return

    if "scenario" in filtered.columns:
        # Collapse scenarios into one curve per (attack, jitter) only when all scenarios match identically.
        scenarios_equal = True
        for _, grp in filtered.groupby(["attack", "node_count", "timing_jitter"]):
            if (grp["f1_mean"].max() - grp["f1_mean"].min()) > 1e-9:
                scenarios_equal = False
                break
        if scenarios_equal:
            sc_list = sorted(filtered["scenario"].unique().tolist())
            sc_tag = f"{sc_list[0]}-{sc_list[-1]}" if len(sc_list) > 1 else sc_list[0]
            filtered = (
                filtered.drop_duplicates(subset=["attack", "node_count", "timing_jitter"])
                .copy()
            )
            filtered["series_label"] = (
                filtered["attack"].map(lambda a: ATTACK_METADATA.get(a, {}).get("short_label", a))
                + f" ({sc_tag}, jitter="
                + filtered["timing_jitter"].astype(str)
                + ")"
            )
        else:
            filtered["series_label"] = (
                filtered["attack"].map(lambda a: ATTACK_METADATA.get(a, {}).get("short_label", a))
                + " "
                + filtered["scenario"].astype(str)
                + " (jitter="
                + filtered["timing_jitter"].astype(str)
                + ")"
            )
    else:
        filtered["series_label"] = (
            filtered["attack"].map(lambda a: ATTACK_METADATA.get(a, {}).get("short_label", a))
            + " (jitter="
            + filtered["timing_jitter"].astype(str)
            + ")"
        )
    wide = filtered.pivot(
        index="node_count",
        columns="series_label",
        values="f1_mean",
    ).reset_index()
    wide["node_count"] = wide["node_count"].astype(str)

    series_cols = [c for c in wide.columns if c != "node_count"]
    palette_cycle = [PALETTE["amber"], PALETTE["coral"], PALETTE["lavender"], PALETTE["mint"]]
    series = [
        {
            "type": "line",
            "name": col,
            "symbolSize": 9,
            "lineStyle": {
                "width": 2.5,
                "type": "dashed" if "jitter=0.2" in col or "jitter=0.20" in col else "solid",
            },
            "itemStyle": {"color": palette_cycle[i % len(palette_cycle)]},
            "encode": {"x": "node_count", "y": col},
        }
        for i, col in enumerate(series_cols)
    ]

    x_axis, y_axis = _chart_axis_style(
        extra_x={
            "type": "category",
            "name": "Network size (nodes)",
            "nameLocation": "middle",
            "nameGap": 26,
        },
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": "Mean F1-score"},
    )

    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f", legend_extra={"type": "scroll"}),
            "grid": {"top": 48, "left": 56, "right": 24, "bottom": 42},
            "dataset": {"source": wide},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": series,
        },
        height=height,
        key=key,
        alt="Comparison of exact and approximate traffic correlation under timing jitter",
    )


def render_tolerance_sweep_chart(
    sweep_df: pd.DataFrame,
    *,
    scenario: str = "B3",
    key: str = "tolerance_sweep_chart",
    height: int = 370,
) -> None:
    """Plot live timing_tolerance sweep for exact vs approximate correlation via ECharts."""
    sub = sweep_df[sweep_df["scenario"] == scenario].copy()
    if sub.empty:
        st.info("No timing tolerance sweep results available.")
        return

    sub["tol_label"] = sub["timing_tolerance"].map(lambda v: f"{float(v):.2f}")
    x_axis, y_axis = _chart_axis_style(
        extra_x={
            "type": "category",
            "name": "Timing tolerance (simulation units)",
            "nameLocation": "middle",
            "nameGap": 28,
        },
        extra_y={"type": "value", "min": 0, "max": 1.05, "name": "Mean F1-score"},
    )

    st.echarts_chart(
        {
            **_chart_chrome(trigger="axis", value_formatter="%.4f"),
            "grid": {"top": 46, "left": 56, "right": 24, "bottom": 44},
            "dataset": {"source": sub},
            "xAxis": x_axis,
            "yAxis": y_axis,
            "series": [
                {
                    "type": "line",
                    "name": "Approximate traffic F1",
                    "symbolSize": 9,
                    "lineStyle": {"width": 3},
                    "itemStyle": {"color": PALETTE["lavender"]},
                    "encode": {"x": "tol_label", "y": "approximate_f1"},
                },
                {
                    "type": "line",
                    "name": "Exact traffic F1",
                    "symbolSize": 7,
                    "lineStyle": {"width": 2, "type": "dashed"},
                    "itemStyle": {"color": PALETTE["amber"]},
                    "encode": {"x": "tol_label", "y": "exact_f1"},
                },
                {
                    "type": "line",
                    "name": "Direct ID F1",
                    "symbolSize": 7,
                    "lineStyle": {"width": 2, "type": "dotted"},
                    "itemStyle": {"color": PALETTE["coral"]},
                    "encode": {"x": "tol_label", "y": "direct_f1"},
                },
            ],
        },
        height=height,
        key=key,
        alt=f"Live timing tolerance sweep for scenario {scenario}",
    )


def export_correlation_png(
    summary_df: pd.DataFrame,
    *,
    attack: str,
    timing_jitter: float,
) -> bytes:
    """Render a high-DPI dark-themed PNG export of filtered correlation results."""
    import matplotlib.pyplot as plt

    sub = summary_df[
        (summary_df["attack"] == attack)
        & ((summary_df["timing_jitter"] - timing_jitter).abs() < 1e-9)
    ].sort_values(["scenario", "node_count"])

    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=220)
    fig.patch.set_facecolor(PALETTE["bg"])
    ax.set_facecolor(PALETTE["surface"])

    for scenario in sorted(sub["scenario"].unique()):
        s_df = sub[sub["scenario"] == scenario]
        ax.errorbar(
            s_df["node_count"],
            s_df["f1_mean"],
            yerr=s_df["f1_std"],
            marker="o",
            capsize=4,
            linewidth=2.2,
            label=scenario,
            color=_scenario_color(scenario),
        )

    title_label = ATTACK_METADATA.get(attack, {}).get("label", attack)
    ax.set_title(f"{title_label} (jitter = {timing_jitter:g})", color=PALETTE["text"], pad=12)
    ax.set_xlabel("Network size (nodes)", color=PALETTE["muted"])
    ax.set_ylabel("Mean F1-score", color=PALETTE["muted"])
    ax.set_ylim(-0.05, 1.05)
    ax.tick_params(colors=PALETTE["muted"])
    for spine in ax.spines.values():
        spine.set_color(PALETTE["border"])
    ax.grid(True, linestyle="--", alpha=0.25, color=PALETTE["muted"])
    ax.legend(facecolor=PALETTE["surface_elevated"], edgecolor=PALETTE["border"], labelcolor=PALETTE["text"])
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()


def export_graph_png(graph_summary_df: pd.DataFrame, *, metric: str = "f1_mean") -> bytes:
    """Render a high-DPI dark-themed PNG export of graph reconstruction results."""
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=220)
    fig.patch.set_facecolor(PALETTE["bg"])
    ax.set_facecolor(PALETTE["surface"])

    for scenario in sorted(graph_summary_df["scenario"].unique()):
        s_df = graph_summary_df[graph_summary_df["scenario"] == scenario].sort_values("node_count")
        std_col = "f1_std" if metric == "f1_mean" else "jaccard_std"
        ax.errorbar(
            s_df["node_count"],
            s_df[metric],
            yerr=s_df[std_col],
            marker="o",
            capsize=4,
            linewidth=2.2,
            label=scenario,
            color=_scenario_color(scenario),
        )

    metric_label = "Mean F1-score" if metric == "f1_mean" else "Mean Jaccard similarity"
    ax.set_title(f"Announcement-Based Graph Reconstruction ({metric_label})", color=PALETTE["text"], pad=12)
    ax.set_xlabel("Network size (nodes)", color=PALETTE["muted"])
    ax.set_ylabel(metric_label, color=PALETTE["muted"])
    ax.set_ylim(-0.05, 1.05)
    ax.tick_params(colors=PALETTE["muted"])
    for spine in ax.spines.values():
        spine.set_color(PALETTE["border"])
    ax.grid(True, linestyle="--", alpha=0.25, color=PALETTE["muted"])
    ax.legend(facecolor=PALETTE["surface_elevated"], edgecolor=PALETTE["border"], labelcolor=PALETTE["text"])
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
