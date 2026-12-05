"""B. Experimental Scenario Comparison (B0-B3) workbench page."""

from __future__ import annotations

import html
import pandas as pd
import streamlit as st

from dashboard.components.charts import render_scenario_matrix_chart
from dashboard.components.ui_blocks import (
    render_limitation_callout,
    render_scenario_cards,
    render_section_header,
    render_telemetry_strip,
    render_workbench_header,
)
from dashboard.services.analytics import build_scenario_comparison_matrix
from dashboard.services.cache import (
    get_cached_bundle,
    get_cached_metadata,
    get_cached_scenario_comparison,
)
from dashboard.styles.theme_tokens import ATTACK_METADATA, PALETTE, SCENARIO_METADATA

bundle = get_cached_bundle()
meta = get_cached_metadata()

if not meta.scenarios:
    st.error("No scenario data is available. Check that results CSV files are valid.")
    st.stop()

render_workbench_header(
    eyebrow="Scenario Comparison / B0-B3 Matrix",
    title="Protocol Configuration & Privacy Trade-off Analysis",
    subtitle=(
        "Isolate dynamic HMAC-SHA256 identity rotation from minimum-disclosure neighbour policies "
        "across canonical correlation datasets and live dconn simulations."
    ),
    pills=[
        f"Scenarios: {', '.join(meta.scenarios)}",
        f"Scales: {', '.join(str(n) for n in meta.node_counts)}N",
        f"Jitters: {', '.join(f'{j:g}u' for j in meta.timing_jitters)}",
    ],
)

# Flat engineering filter bar (no card wrapper)
f_col1, f_col2, f_col3 = st.columns([1.45, 0.95, 1.0])
with f_col1:
    selected_scenarios = st.pills(
        "Scenarios to compare",
        meta.scenarios,
        default=meta.scenarios,
        selection_mode="multi",
        key="sc_selected_scenarios",
    )
with f_col2:
    selected_node_count = st.selectbox(
        "Dataset network size (nodes)",
        meta.node_counts,
        index=len(meta.node_counts) - 1 if meta.node_counts else 0,
        key="sc_node_count",
    )
with f_col3:
    selected_jitter = st.segmented_control(
        "Dataset timing jitter (simulation units)",
        meta.timing_jitters or [0.0],
        default=(meta.timing_jitters[0] if meta.timing_jitters else 0.0),
        required=True,
        key="sc_jitter",
    )

active_scenarios = list(selected_scenarios) if selected_scenarios else list(meta.scenarios)

matrix_df = build_scenario_comparison_matrix(
    bundle,
    node_count=int(selected_node_count),
    timing_jitter=float(selected_jitter),
)
matrix_df = matrix_df[matrix_df["scenario"].isin(active_scenarios)].reset_index(drop=True)

if not matrix_df.empty:
    static_dir = matrix_df[matrix_df["scenario"].isin(["B0", "B2"])]["direct_f1"].dropna()
    dyn_dir = matrix_df[matrix_df["scenario"].isin(["B1", "B3"])]["direct_f1"].dropna()
    open_gr = matrix_df[matrix_df["scenario"].isin(["B0", "B1"])]["graph_f1"].dropna()
    rest_gr = matrix_df[matrix_df["scenario"].isin(["B2", "B3"])]["graph_f1"].dropna()
    exact_val = matrix_df["exact_traffic_f1"].dropna()
    approx_val = matrix_df["approximate_traffic_f1"].dropna()

    render_telemetry_strip(
        [
            (
                "Direct ID F1 (B0/B2 vs B1/B3)",
                f"{static_dir.mean():.3f} / {dyn_dir.mean():.3f}" if not static_dir.empty and not dyn_dir.empty else "Filtered",
                "Canonical dataset separation",
                PALETTE["danger"],
            ),
            (
                "Graph F1 (B0/B1 vs B2/B3)",
                f"{open_gr.mean():.3f} / {rest_gr.mean():.3f}" if not open_gr.empty and not rest_gr.empty else "Filtered",
                "Announcement disclosure impact",
                PALETTE["teal"],
            ),
            (
                "Exact traffic F1",
                f"{exact_val.mean():.4f}" if not exact_val.empty else "N/A",
                f"{selected_node_count} nodes · jitter {selected_jitter:g}u",
                PALETTE["amber"],
            ),
            (
                "Approx. traffic F1",
                f"{approx_val.mean():.4f}" if not approx_val.empty else "N/A",
                f"{selected_node_count} nodes · jitter {selected_jitter:g}u",
                PALETTE["blue"],
            ),
        ]
    )

# 1. Scenario configuration
render_section_header(
    "1. Scenario configuration",
    "Controlled 2x2 protocol matrix separating per-epoch HMAC-SHA256 identity rotation from minimum-disclosure neighbour announcements.",
)
render_scenario_cards(active_scenarios)

cfg_rows_html = "".join(
    f"""
    <tr style="border-bottom:1px solid #242936;">
        <td style="padding:4px 8px;font-family:'IBM Plex Mono',monospace;font-weight:600;color:{html.escape(str(SCENARIO_METADATA[sc]['accent']))};">{html.escape(sc)}</td>
        <td style="padding:4px 8px;color:#DCE1EA;">{html.escape(str(SCENARIO_METADATA[sc]['name']))}</td>
        <td style="padding:4px 8px;font-family:'IBM Plex Mono',monospace;color:#A9B3C4;">{html.escape(str(SCENARIO_METADATA[sc]['identity_mode']))}</td>
        <td style="padding:4px 8px;color:#A9B3C4;">{html.escape(str(SCENARIO_METADATA[sc]['disclosure_mode']))}</td>
    </tr>
    """
    for sc in active_scenarios
    if sc in SCENARIO_METADATA
)
st.html(
    f"""
    <table style="width:100%;border-collapse:collapse;font-size:0.78rem;margin:6px 0 10px 0;background:#101319;border:1px solid #242936;">
        <thead>
            <tr style="background:#161A22;border-bottom:1px solid #242936;color:#8A93A4;font-family:'IBM Plex Mono',monospace;font-size:0.70rem;text-transform:uppercase;">
                <th style="text-align:left;padding:4px 8px;">Code</th>
                <th style="text-align:left;padding:4px 8px;">Profile</th>
                <th style="text-align:left;padding:4px 8px;">Application Identity</th>
                <th style="text-align:left;padding:4px 8px;">Announcement Policy</th>
            </tr>
        </thead>
        <tbody>{cfg_rows_html}</tbody>
    </table>
    """
)

# 2. Comparative performance (Live dconn simulation on shared topology)
render_section_header(
    "2. Comparative network performance (live simulation)",
    "Executes dconn.experiments.run_experiment_suite on a single shared mesh topology to measure flood delivery, latency (simulation units), transmissions, and duplicate drops.",
)

sim_c1, sim_c2, sim_c3, sim_c4 = st.columns(4)
with sim_c1:
    live_nodes = st.slider("Simulated nodes", 6, 40, 16, step=2, key="sc_live_nodes")
with sim_c2:
    live_seed = st.number_input("Seed", min_value=1, max_value=9999, value=42, step=1, key="sc_live_seed")
with sim_c3:
    live_epoch = st.number_input("Epoch", min_value=0, max_value=1000, value=1, step=1, key="sc_live_epoch")
with sim_c4:
    live_ttl = st.slider("Flood TTL", 1, 15, 10, key="sc_live_ttl")

live_comp = get_cached_scenario_comparison(
    node_count=int(live_nodes),
    seed=int(live_seed),
    epoch=int(live_epoch),
    ttl=int(live_ttl),
    transmission_delay=1.0,
    timing_jitter=0.0,
)

perf_rows = []
for sc in active_scenarios:
    snap = live_comp.snapshots.get(sc)
    if snap is None:
        continue
    mean_lat = snap.latency_stats.get("mean_latency")
    p95_lat = snap.latency_stats.get("p95_latency")
    perf_rows.append(
        {
            "Scenario": sc,
            "Delivery ratio": snap.delivery_ratio,
            "Mean latency (u)": float(mean_lat) if mean_lat is not None else None,
            "p95 latency (u)": float(p95_lat) if p95_lat is not None else None,
            "Transmissions": int(snap.overhead.get("transmissions", len(snap.transmissions))),
            "Duplicate drops": int(snap.duplicate_drops),
            "Truth edges (Eval)": len(snap.ground_truth_edges),
            "Inferred edges (Obs)": len(snap.inferred_edges),
        }
    )

if perf_rows:
    st.dataframe(
        pd.DataFrame(perf_rows),
        hide_index=True,
        width="stretch",
        column_config={
            "Delivery ratio": st.column_config.ProgressColumn("Delivery ratio", min_value=0.0, max_value=1.0),
            "Mean latency (u)": st.column_config.NumberColumn("Mean latency (sim units)", format="%.3f"),
            "p95 latency (u)": st.column_config.NumberColumn("p95 latency (sim units)", format="%.3f"),
        },
        alt="Live B0 to B3 flood delivery, simulation-unit latency, transmissions, and overhead comparison",
    )

# 3. Privacy attack evaluation
render_section_header(
    "3. Privacy attack evaluation",
    "Evaluated passive adversarial models operating strictly on observer-visible logs and public presence announcements.",
)

attack_order = ["direct", "exact_traffic", "approximate_traffic", "announcement_only"]
atk_cols = st.columns(4)
for col, atk_key in zip(atk_cols, attack_order):
    a_meta = ATTACK_METADATA.get(atk_key, {})
    accent = html.escape(str(a_meta.get("accent", PALETTE["blue"])))
    with col:
        st.html(
            f"""
            <div class="dconn-scenario-card" style="border-left-color: {accent};">
                <div class="dconn-scenario-code" style="color: {accent};">{html.escape(str(a_meta.get('short_label', atk_key)))}</div>
                <div class="dconn-scenario-body" style="color:#C7D0DF;margin-bottom:4px;">{html.escape(str(a_meta.get('mechanism', '')))}</div>
                <div class="dconn-scenario-body" style="font-size:0.73rem;">{html.escape(str(a_meta.get('limitation', '')))}</div>
            </div>
            """
        )

# 4. Attack vulnerability comparison
render_section_header(
    "4. Attack vulnerability comparison",
    f"Canonical CSV mean F1-score at {selected_node_count} nodes and timing jitter {selected_jitter:g} simulation units.",
)

if matrix_df.empty:
    st.info("No rows match the selected scenario, node count, and jitter combination.")
else:
    render_scenario_matrix_chart(matrix_df, key="scenario_comparison_bar", height=350)

# 5. Scenario metrics table
render_section_header(
    "5. Scenario metrics table",
    f"Exact aggregated precision, recall, F1, and Jaccard values from canonical CSVs ({selected_node_count} nodes, jitter {selected_jitter:g} simulation units).",
)

if not matrix_df.empty:
    display_rows = []
    for row in matrix_df.itertuples(index=False):
        s_meta = SCENARIO_METADATA.get(row.scenario, {})
        display_rows.append(
            {
                "Scenario": row.scenario,
                "Dynamic ID": bool(s_meta.get("dynamic_identity_enabled", False)),
                "Restricted disclosure": bool(s_meta.get("restricted_disclosure_enabled", False)),
                "Direct ID F1": getattr(row, "direct_f1", None),
                "Exact traffic Prec": getattr(row, "exact_traffic_precision", None),
                "Exact traffic Rec": getattr(row, "exact_traffic_recall", None),
                "Exact traffic F1": getattr(row, "exact_traffic_f1", None),
                "Approx. traffic F1": getattr(row, "approximate_traffic_f1", None),
                "Graph F1": getattr(row, "graph_f1", None),
                "Graph Jaccard": getattr(row, "graph_jaccard", None),
            }
        )

    st.dataframe(
        pd.DataFrame(display_rows),
        hide_index=True,
        width="stretch",
        column_config={
            "Direct ID F1": st.column_config.NumberColumn(format="%.4f"),
            "Exact traffic Prec": st.column_config.NumberColumn(format="%.4f"),
            "Exact traffic Rec": st.column_config.NumberColumn(format="%.4f"),
            "Exact traffic F1": st.column_config.NumberColumn(format="%.4f"),
            "Approx. traffic F1": st.column_config.NumberColumn(format="%.4f"),
            "Graph F1": st.column_config.NumberColumn(format="%.4f"),
            "Graph Jaccard": st.column_config.NumberColumn(format="%.4f"),
        },
        alt="Scenario comparison matrix showing protection flags and exact mean F1/Jaccard scores",
    )

# 6. Interactive B0-B3 simulation inspector
render_section_header(
    "6. Interactive B0-B3 simulation inspector",
    f"Inspect live simulation outputs on the shared {live_nodes}-node topology (seed {live_seed}, epoch {live_epoch}, TTL {live_ttl}), separating observer-visible signals from evaluator truth.",
)

live_filtered = live_comp.summary_df[live_comp.summary_df["scenario"].isin(active_scenarios)]

insp_left, insp_right = st.columns([1.2, 1.0], gap="medium")

with insp_left:
    st.html(
        '<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">'
        '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator</span>'
        '<span style="font-size:0.78rem;color:#8A93A4;">Run summary scored against hidden ground truth</span>'
        "</div>"
    )
    st.dataframe(
        live_filtered,
        hide_index=True,
        width="stretch",
        column_config={
            "delivery_ratio": st.column_config.ProgressColumn("Delivery ratio", min_value=0.0, max_value=1.0),
            "mean_latency": st.column_config.NumberColumn("Mean latency (simulation units)", format="%.3f"),
            "graph_f1": st.column_config.NumberColumn("Graph F1", format="%.4f"),
            "graph_jaccard": st.column_config.NumberColumn("Graph Jaccard", format="%.4f"),
        },
        alt="Live simulation comparison across B0 to B3 on identical topology",
    )

with insp_right:
    inspect_sc = st.segmented_control(
        "Inspect observer-visible announcement payload",
        active_scenarios,
        default=active_scenarios[0],
        required=True,
        key="sc_payload_inspect",
    )
    if inspect_sc and inspect_sc in live_comp.snapshots:
        snap = live_comp.snapshots[inspect_sc]
        st.html(
            '<div style="display:flex;align-items:center;gap:8px;margin:2px 0 4px 0;">'
            '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer-visible</span>'
            f'<span style="font-size:0.78rem;color:#8A93A4;">Public presence announcements for {inspect_sc} '
            f'(first {min(3, len(snap.announcements_preview))} of {snap.node_count} nodes · {len(snap.inferred_edges)} inferred edges)</span>'
            "</div>"
        )
        st.json(snap.announcements_preview[:3])

st.space("small")
render_limitation_callout(
    "What B0-B3 comparison demonstrates",
    [
        "Identity rotation (B1, B3) neutralizes direct visible-ID correlation but leaves traffic-pattern correlation unchanged across B0-B3.",
        "Restricted neighbour disclosure (B2, B3) prevents announcement-based graph reconstruction without sacrificing flood delivery ratio.",
        "Timing metrics (mean latency, p95 latency, jitter) are measured in abstract simulation units, not physical Bluetooth radio seconds.",
        "Only B3 combines both protections; traffic correlation and lower-layer radio tracking remain open threats.",
    ],
)
