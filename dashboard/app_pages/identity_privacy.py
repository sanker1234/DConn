"""C. Identity Privacy Lab workbench page."""

from __future__ import annotations

import html
import streamlit as st

from dashboard.components.charts import (
    render_correlation_by_size_chart,
    render_seed_variance_chart,
    render_transition_heatmap,
)
from dashboard.components.ui_blocks import (
    render_limitation_callout,
    render_section_header,
    render_telemetry_strip,
    render_workbench_header,
)
from dashboard.services.analytics import summarize_identity_kpis
from dashboard.services.cache import get_cached_bundle, get_cached_metadata
from dashboard.styles.theme_tokens import ATTACK_METADATA, PALETTE

bundle = get_cached_bundle()
meta = get_cached_metadata()

if bundle.correlation_summary.empty:
    st.error("Correlation summary dataset is missing or invalid.")
    st.stop()

render_workbench_header(
    eyebrow="Identity Privacy Lab / Cross-Epoch Correlation",
    title="Passive Identity Linkability Across Epochs, Scales, and Seeds",
    subtitle=(
        "Measure how direct visible-ID matching, exact timestamp fingerprinting, and approximate "
        "interval correlation behave across B0-B3, network sizes, timing jitter, and random seeds."
    ),
    pills=[
        f"Scales: {', '.join(str(n) for n in meta.node_counts)}",
        f"Seeds: {len(meta.seeds)}",
        f"Epochs: {len(meta.epochs)}",
    ],
)

with st.container(border=True, key="wb_id_filters"):
    c1, c2, c3, c4 = st.columns([1.2, 1.1, 1.1, 0.9])
    with c1:
        sel_scenarios = st.pills(
            "Scenarios",
            meta.scenarios,
            default=meta.scenarios,
            selection_mode="multi",
            key="id_scenarios",
        )
    with c2:
        corr_attacks = meta.correlation_attacks or ["direct", "exact_traffic", "approximate_traffic"]
        sel_attack = st.selectbox(
            "Attack model",
            corr_attacks,
            format_func=lambda a: ATTACK_METADATA.get(a, {}).get("label", a),
            index=(corr_attacks.index("exact_traffic") if "exact_traffic" in corr_attacks else 0),
            key="id_attack",
        )
    with c3:
        sel_sizes = st.pills(
            "Network sizes (nodes)",
            meta.node_counts,
            default=meta.node_counts,
            selection_mode="multi",
            key="id_sizes",
        )
    with c4:
        sel_jitter = st.segmented_control(
            "Timing jitter (simulation units)",
            meta.timing_jitters or [0.0],
            default=(meta.timing_jitters[0] if meta.timing_jitters else 0.0),
            required=True,
            key="id_jitter",
        )

    metric_choice = st.segmented_control(
        "Evaluation metric",
        ["f1_mean", "precision_mean", "recall_mean"],
        format_func=lambda m: {"f1_mean": "F1-score", "precision_mean": "Precision", "recall_mean": "Recall"}[m],
        default="f1_mean",
        required=True,
        key="id_metric",
    )

active_scenarios = list(sel_scenarios) if sel_scenarios else list(meta.scenarios)
active_sizes = list(sel_sizes) if sel_sizes else list(meta.node_counts)

filtered_summary = bundle.correlation_summary[
    (bundle.correlation_summary["scenario"].isin(active_scenarios))
    & (bundle.correlation_summary["attack"] == sel_attack)
    & (bundle.correlation_summary["node_count"].isin(active_sizes))
    & ((bundle.correlation_summary["timing_jitter"] - float(sel_jitter)).abs() < 1e-9)
].copy()

filtered_seeds = bundle.correlation_seed_means[
    (bundle.correlation_seed_means["scenario"].isin(active_scenarios))
    & (bundle.correlation_seed_means["attack"] == sel_attack)
    & (bundle.correlation_seed_means["node_count"].isin(active_sizes))
    & ((bundle.correlation_seed_means["timing_jitter"] - float(sel_jitter)).abs() < 1e-9)
].copy()

filtered_transitions = bundle.correlation_transitions[
    (bundle.correlation_transitions["scenario"].isin(active_scenarios))
    & (bundle.correlation_transitions["node_count"].isin(active_sizes))
    & ((bundle.correlation_transitions["timing_jitter"] - float(sel_jitter)).abs() < 1e-9)
].copy()

if filtered_summary.empty:
    st.warning("No summary records match the current filter selection.")
else:
    kpi = summarize_identity_kpis(filtered_summary, str(sel_attack))
    if kpi.get("mode") == "direct":
        stable = kpi["stable"]
        dynamic = kpi["dynamic"]

        stable_val = f"{stable['f1']:.4f}" if stable else "Not selected"
        stable_note = (
            f"Prec {stable['precision']:.4f} · Rec {stable['recall']:.4f}"
            if stable
            else "Select B0 or B2 to view"
        )
        dynamic_val = f"{dynamic['f1']:.4f}" if dynamic else "Not selected"
        dynamic_note = (
            f"Prec {dynamic['precision']:.4f} · Rec {dynamic['recall']:.4f}"
            if dynamic
            else "Select B1 or B3 to view"
        )
        if stable and dynamic:
            comp_val = f"{stable['f1']:.2f} -> {dynamic['f1']:.2f}"
            comp_note = "Static vs dynamic direct-ID F1"
        elif stable:
            comp_val = f"{stable['f1']:.4f}"
            comp_note = "Static-ID scenarios only"
        else:
            comp_val = f"{dynamic['f1']:.4f}"
            comp_note = "Dynamic-ID scenarios only"

        std_val = (
            f"{kpi['std_min']:.4f}"
            if abs(kpi["std_max"] - kpi["std_min"]) < 1e-9
            else f"{kpi['std_min']:.4f} - {kpi['std_max']:.4f}"
        )
        std_note = f"Per-config seed std range ({kpi['config_count']} configs, not pooled)"

        render_telemetry_strip(
            [
                ("Stable-ID F1 (B0, B2)", stable_val, stable_note, PALETTE["danger"]),
                ("Dynamic-ID F1 (B1, B3)", dynamic_val, dynamic_note, PALETTE["teal"]),
                ("Direct-ID separation", comp_val, comp_note, PALETTE["blue"]),
                ("Seed variability (f1_std)", std_val, std_note, PALETTE["amber"]),
            ]
        )
    else:
        std_val = (
            f"{kpi['std_min']:.4f}"
            if abs(kpi["std_max"] - kpi["std_min"]) < 1e-9
            else f"{kpi['std_min']:.4f} - {kpi['std_max']:.4f}"
        )
        scale_note = (
            "Across selected sizes (B0-B3 identical)"
            if kpi["scenarios_identical"]
            else "Across selected filters"
        )
        render_telemetry_strip(
            [
                ("Mean precision", f"{kpi['precision']:.4f}", scale_note, PALETTE["teal"]),
                ("Mean recall", f"{kpi['recall']:.4f}", "Fraction of true links recovered", PALETTE["amber"]),
                ("Mean F1-score", f"{kpi['f1']:.4f}", f"Attack: {ATTACK_METADATA.get(sel_attack, {}).get('short_label', sel_attack)}", PALETTE["blue"]),
                ("Config seed std range", std_val, f"Min-max f1_std across {len(meta.seeds)} seeds (not pooled)", PALETTE["danger"]),
            ]
        )

attack_info = ATTACK_METADATA.get(sel_attack, {})
if attack_info:
    st.html(
        f"""
        <div class="dconn-inspector-shell" style="margin-bottom: 10px; border-left: 3px solid {html.escape(str(attack_info.get('accent', '#5C8FD6')))};">
            <div style="font-size:0.86rem;font-weight:600;color:#E6E9EF;margin-bottom:3px;">
                Active evaluator model: {html.escape(str(attack_info.get('label', sel_attack)))}
            </div>
            <div style="font-size:0.80rem;color:#96A0B2;line-height:1.45;">
                <strong style="color:#C7D0DF;">Mechanism:</strong> {html.escape(str(attack_info.get('mechanism', '')))}
                &nbsp;·&nbsp;
                <strong style="color:#C7D0DF;">Limitation:</strong> {html.escape(str(attack_info.get('limitation', '')))}
            </div>
        </div>
        """
    )

metric_label_map = {"f1_mean": "Mean F1-score", "precision_mean": "Mean precision", "recall_mean": "Mean recall"}
seed_metric_map = {"f1_mean": "f1_score", "precision_mean": "precision", "recall_mean": "recall"}

col_chart, col_seed = st.columns(2, gap="medium")

with col_chart:
    with st.container(border=True, key="wb_id_size_panel"):
        render_section_header(
            "Correlation scaling by network size",
            "Exact and approximate traffic attacks produce identical curves across B0-B3 because traffic timing does not depend on identity rotation.",
        )
        render_correlation_by_size_chart(
            filtered_summary,
            metric_col=str(metric_choice),
            metric_label=metric_label_map[str(metric_choice)],
            key="id_size_chart",
        )

with col_seed:
    with st.container(border=True, key="wb_id_seed_panel"):
        render_section_header(
            "Variation across random seeds",
            "Mean correlation across epoch transitions per topology seed (averaged over selected node sizes).",
        )
        render_seed_variance_chart(
            filtered_seeds,
            metric_col=seed_metric_map[str(metric_choice)],
            key="id_seed_chart",
        )

st.space("small")

heat_col, table_col = st.columns([1.08, 1.0], gap="medium")

with heat_col:
    with st.container(border=True, key="wb_id_heat_panel"):
        render_section_header(
            "Epoch-transition breakdown",
            "Separates stable-ID (B0, B2) from dynamic-ID (B1, B3) for Direct ID while keeping identical B0-B3 traffic rows unified.",
        )
        render_transition_heatmap(
            filtered_transitions,
            metric_col=seed_metric_map[str(metric_choice)],
            key="id_transition_heatmap",
        )

with table_col:
    with st.container(border=True, key="wb_id_table_panel"):
        render_section_header(
            "Precision, recall, and F1 summary table",
            "Exact aggregated metrics from correlation_study_summary.csv.",
        )
        st.dataframe(
            filtered_summary.sort_values(["node_count", "scenario"]),
            hide_index=True,
            width="stretch",
            height=340,
            column_config={
                "precision_mean": st.column_config.NumberColumn("Precision", format="%.4f"),
                "precision_std": st.column_config.NumberColumn("Prec. std", format="%.4f"),
                "recall_mean": st.column_config.NumberColumn("Recall", format="%.4f"),
                "recall_std": st.column_config.NumberColumn("Rec. std", format="%.4f"),
                "f1_mean": st.column_config.NumberColumn("F1 mean", format="%.4f"),
                "f1_std": st.column_config.NumberColumn("F1 std", format="%.4f"),
            },
            alt="Filtered identity correlation summary statistics",
        )

st.space("small")
render_limitation_callout(
    "Identity correlation interpretation",
    [
        "Dynamic identity rotation (B1, B3) drives direct visible-ID correlation to 0.0000 across all tested conditions.",
        "However, traffic-pattern correlation remains identical across B0, B1, B2, and B3 because flooding schedules and TTL hop counts are unaffected by application identifiers.",
        "Higher-layer application identity rotation does not prevent lower-layer Bluetooth address tracking in real hardware deployments.",
    ],
)
