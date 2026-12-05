"""E. Timing Analysis workbench page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    render_timing_comparison_chart,
    render_tolerance_sweep_chart,
)
from dashboard.components.ui_blocks import (
    render_limitation_callout,
    render_section_header,
    render_telemetry_strip,
    render_workbench_header,
)
from dashboard.services.analytics import compute_timing_jitter_deltas
from dashboard.services.cache import (
    get_cached_bundle,
    get_cached_metadata,
    get_cached_tolerance_sweep,
)
from dashboard.styles.theme_tokens import PALETTE

bundle = get_cached_bundle()
meta = get_cached_metadata()

if bundle.correlation_summary.empty:
    st.error("Correlation summary dataset is missing or invalid.")
    st.stop()

timing_df = compute_timing_jitter_deltas(bundle)

exact_rows = timing_df[timing_df["attack"] == "exact_traffic"]
approx_rows = timing_df[timing_df["attack"] == "approximate_traffic"]
jitters = sorted(timing_df["timing_jitter"].unique()) if not timing_df.empty else []

low_j = jitters[0] if jitters else 0.0
high_j = jitters[-1] if jitters else 0.0

exact_low = f"{exact_rows[exact_rows['timing_jitter'] == low_j]['f1_mean'].mean():.4f}" if not exact_rows.empty else "N/A"
exact_high = f"{exact_rows[exact_rows['timing_jitter'] == high_j]['f1_mean'].mean():.4f}" if not exact_rows.empty else "N/A"
approx_high = f"{approx_rows[approx_rows['timing_jitter'] == high_j]['f1_mean'].mean():.4f}" if not approx_rows.empty else "N/A"

render_workbench_header(
    eyebrow="Timing Analysis / Jitter vs Correlation Tolerance",
    title="Transmission Timing Patterns & Traffic Correlation Analysis",
    subtitle=(
        "Examine how reproducible timing jitter degrades exact timestamp fingerprinting, why approximate "
        "matching preserves zero-jitter recall under the single-burst flooding timestamp model, and how network scale causes collisions."
    ),
    pills=[
        f"Jitters: {', '.join(f'{j:g}u' for j in jitters) or 'None'}",
        "Base delay: 1.0 simulation unit",
        "Tolerance ref: 0.45 simulation units",
    ],
)

render_telemetry_strip(
    [
        (f"Exact F1 (jitter={low_j:g})", exact_low, "Mean across tested scales", PALETTE["amber"]),
        (f"Exact F1 (jitter={high_j:g})", exact_high, "Exact timestamp matching", PALETTE["danger"]),
        (f"Approx. F1 (jitter={high_j:g})", approx_high, "Interval matching (0.45 simulation units)", PALETTE["blue"]),
        ("Jitter levels", f"{len(jitters):02d}", ", ".join(f"{j:g}" for j in jitters) or "None", PALETTE["teal"]),
    ]
)

c_left, c_right = st.columns([1.22, 1.0], gap="medium")

with c_left:
    with st.container(border=True, key="wb_ta_chart_panel"):
        render_section_header(
            "Exact vs approximate traffic correlation across jitter and scale",
            "Averaged across scenarios (B0-B3 yield identical traffic-pattern scores).",
        )
        render_timing_comparison_chart(timing_df, key="timing_main_chart")

with c_right:
    with st.container(border=True, key="wb_ta_table_panel"):
        render_section_header(
            "Network-size and jitter breakdown",
            "Mean precision, recall, and F1 from correlation_study_summary.csv (grouped without mixing differing scenarios).",
        )
        traffic_only = timing_df[timing_df["attack"].isin(["exact_traffic", "approximate_traffic"])].copy()
        if not traffic_only.empty and "scenario" in traffic_only.columns:
            collapsed_rows = []
            for (atk, nc, jit), grp in traffic_only.groupby(["attack", "node_count", "timing_jitter"]):
                if (grp["f1_mean"].max() - grp["f1_mean"].min()) <= 1e-9:
                    sc_list = sorted(grp["scenario"].unique().tolist())
                    collapsed_rows.append(
                        {
                            "scenarios": f"{sc_list[0]}-{sc_list[-1]}" if len(sc_list) > 1 else sc_list[0],
                            "attack": atk,
                            "node_count": nc,
                            "timing_jitter": jit,
                            "precision_mean": float(grp["precision_mean"].iloc[0]),
                            "recall_mean": float(grp["recall_mean"].iloc[0]),
                            "f1_mean": float(grp["f1_mean"].iloc[0]),
                        }
                    )
                else:
                    for r in grp.itertuples(index=False):
                        collapsed_rows.append(
                            {
                                "scenarios": r.scenario,
                                "attack": r.attack,
                                "node_count": r.node_count,
                                "timing_jitter": r.timing_jitter,
                                "precision_mean": r.precision_mean,
                                "recall_mean": r.recall_mean,
                                "f1_mean": r.f1_mean,
                            }
                        )
            traffic_display = pd.DataFrame(collapsed_rows)
        else:
            traffic_display = traffic_only

        st.dataframe(
            traffic_display,
            hide_index=True,
            width="stretch",
            height=360,
            column_config={
                "timing_jitter": st.column_config.NumberColumn("Jitter", format="%.2f"),
                "precision_mean": st.column_config.NumberColumn("Precision", format="%.4f"),
                "recall_mean": st.column_config.NumberColumn("Recall", format="%.4f"),
                "f1_mean": st.column_config.NumberColumn("F1 mean", format="%.4f"),
            },
            alt="Timing jitter comparison table for exact and approximate traffic attacks",
        )

st.space("small")

with st.container(border=True, key="wb_ta_sweep_panel"):
    render_section_header(
        "Interactive timing tolerance exploration",
        "Executes dconn.experiments.run_multi_epoch_suite and evaluate_multi_epoch_correlations across timing tolerances.",
    )

    tc1, tc2, tc3, tc4 = st.columns(4)
    with tc1:
        sweep_nodes = st.slider("Network size (nodes)", 10, 60, 24, step=2, key="ta_sweep_nodes")
    with tc2:
        sweep_seed = st.selectbox("Seed", meta.seeds or [11, 22, 33, 44, 55], key="ta_sweep_seed")
    with tc3:
        sweep_jitter = st.slider("Timing jitter (simulation units)", 0.0, 0.5, 0.2, step=0.05, key="ta_sweep_jitter")
    with tc4:
        sweep_scenario = st.segmented_control(
            "Scenario focus",
            ["B3", "B0"],
            default="B3",
            required=True,
            key="ta_sweep_scenario",
        )

    tolerance_grid = (0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8)
    sweep_df = get_cached_tolerance_sweep(
        node_count=int(sweep_nodes),
        seed=int(sweep_seed),
        timing_jitter=float(sweep_jitter),
        tolerances=tolerance_grid,
    )

    chart_s_col, table_s_col = st.columns([1.3, 1.0], gap="medium")

    with chart_s_col:
        render_tolerance_sweep_chart(
            sweep_df,
            scenario=str(sweep_scenario),
            key="ta_tolerance_chart",
        )

    with table_s_col:
        sub_sweep = sweep_df[sweep_df["scenario"] == str(sweep_scenario)].copy()
        st.dataframe(
            sub_sweep,
            hide_index=True,
            width="stretch",
            height=340,
            column_config={
                "timing_tolerance": st.column_config.NumberColumn("Timing tolerance (simulation units)", format="%.2f"),
                "direct_f1": st.column_config.NumberColumn("Direct F1", format="%.4f"),
                "exact_f1": st.column_config.NumberColumn("Exact F1", format="%.4f"),
                "approximate_f1": st.column_config.NumberColumn("Approx. F1", format="%.4f"),
                "approximate_precision": st.column_config.NumberColumn("Approx. Prec", format="%.4f"),
                "approximate_recall": st.column_config.NumberColumn("Approx. Rec", format="%.4f"),
            },
            alt="Live timing tolerance sweep metrics",
        )

st.space("small")

render_limitation_callout(
    "Simulation timing model and traffic-correlation limitations",
    [
        "Configured transmission delay vs timing jitter: Transmission delay (1.0 simulation unit) sets the base hop propagation timeout, while timing jitter (simulation units) adds reproducible uniform variation [-jitter, +jitter] to each hop delay before downstream delivery.",
        "Recorded transmission timestamps: in the current flooding simulator (dconn.flooding), a node processes each message once and records all outgoing forwarding transmissions at the same simulation timestamp (env.now) before the hop forwarding delay is applied.",
        "Inter-transmission intervals used by the attacker: because all outgoing transmissions from a node within a single-message flood epoch share one recorded timestamp, intra-node inter-transmission intervals (timestamps[i] - timestamps[i-1]) equal zero regardless of timing jitter.",
        "Why approximate correlation matches zero-jitter F1 at jitter 0.2: approximate matching ignores absolute start timestamps and compares intra-epoch intervals. Under the current single-timestamp burst model, unchanged performance at jitter 0.2 reflects start-time removal and zero intra-node intervals, NOT evidence that the attack absorbs multi-burst timing jitter in general.",
        "Both exact and approximate traffic attacks require unique one-to-one fingerprint matches; as network size grows, signature collisions reduce recall across all scenarios.",
    ],
)
