"""Graph Lab: Primary 2.5D Mesh Simulator, Contextual Node/Edge Inspector, Event Console & Graph Analysis."""

from __future__ import annotations

import streamlit as st

from dashboard.components.charts import render_graph_reconstruction_chart
from dashboard.components.inspector import render_contextual_inspector, render_object_navigator
from dashboard.components.mesh_canvas import render_mesh_canvas
from dashboard.components.shell import (
    render_panel_toggles,
    render_shell_topbar,
    render_status_line,
    render_workspace_grid,
)
from dashboard.components.ui_blocks import (
    render_limitation_callout,
    render_section_header,
    render_telemetry_strip,
)
from dashboard.services.analytics import compute_graph_confusion_summary
from dashboard.services.cache import (
    get_cached_bundle,
    get_cached_graph_snapshot,
    get_cached_metadata,
)
from dashboard.styles.theme_tokens import PALETTE, SCENARIO_METADATA

bundle = get_cached_bundle()
meta = get_cached_metadata()

if bundle.graph_summary.empty or bundle.graph_runs.empty:
    st.error("Graph reconstruction datasets are missing or invalid.")
    st.stop()

# 1. Compact Graph Lab header & shared experiment controls
ctx = render_shell_topbar(
    "GRAPH LAB",
    meta,
    bundle,
    show_sim_controls=True,
    show_perspective=True,
)

snapshot = get_cached_graph_snapshot(
    scenario=ctx.scenario,
    node_count=ctx.node_count,
    seed=ctx.seed,
    epoch=ctx.epoch,
    ttl=10,
    transmission_delay=1.0,
    timing_jitter=ctx.timing_jitter,
    extra_edge_probability=0.15,
)

# Validate selection target against active snapshot & perspective
inf_edges_set = {tuple(sorted((int(u), int(v)))) for u, v in snapshot.inferred_edges}
gt_edges_set = {tuple(sorted((int(u), int(v)))) for u, v in snapshot.ground_truth_edges}
valid_edges = inf_edges_set if ctx.is_observer_only else (inf_edges_set | gt_edges_set)

active_node_id = int(ctx.selected_node_id)
raw_kind = str(st.session_state.get("wb_selection_kind", st.session_state.get("_wb_selection_kind", "node")))
raw_edge = st.session_state.get("wb_selected_edge", st.session_state.get("_wb_selected_edge"))
active_edge: tuple[int, int] | None = None
if isinstance(raw_edge, (list, tuple)) and len(raw_edge) == 2:
    cand = (min(int(raw_edge[0]), int(raw_edge[1])), max(int(raw_edge[0]), int(raw_edge[1])))
    if cand in valid_edges:
        active_edge = cand

if raw_kind == "edge" and active_edge is None and ctx.is_observer_only:
    # Switching from Evaluator to Observer must never carry over a ground-truth-only edge
    active_kind = "node"
elif raw_kind == "edge":
    active_kind = "edge"
else:
    active_kind = "node"

st.session_state["wb_selection_kind"] = active_kind
st.session_state["_wb_selection_kind"] = active_kind
st.session_state["wb_selected_edge"] = active_edge
st.session_state["_wb_selected_edge"] = active_edge

# Compact perspective-isolated status line + collapsible panel toggles
tb_left, tb_right = st.columns([2.15, 1.15], vertical_alignment="center")
with tb_left:
    if ctx.is_observer_only:
        disc_mode = (
            "MIN-DISCLOSURE TOKEN"
            if SCENARIO_METADATA.get(ctx.scenario, {}).get("restricted_disclosure_enabled")
            else "ORDINARY LIST"
        )
        render_status_line(
            [
                ("SCENARIO", ctx.scenario),
                ("PERSPECTIVE", "OBSERVER (PUBLIC)"),
                ("OBSERVED NODES", str(len(snapshot.nodes))),
                ("INFERRED LINKS", str(len(snapshot.inferred_edges))),
                ("OBSERVED TXS", str(len(snapshot.transmissions))),
                ("DISCLOSURE", disc_mode),
            ]
        )
    else:
        m = snapshot.metrics
        render_status_line(
            [
                ("SCENARIO", ctx.scenario),
                ("PERSPECTIVE", ctx.perspective.upper()),
                ("TRUTH EDGES", str(len(snapshot.ground_truth_edges))),
                ("INFERRED", str(len(snapshot.inferred_edges))),
                ("TP/FP/FN", f"{int(m['true_positives'])}/{int(m['false_positives'])}/{int(m['false_negatives'])}"),
                ("JACCARD", f"{float(m['jaccard']):.4f}"),
                ("DELIVERY", f"{snapshot.delivery_ratio:.1%}"),
            ]
        )
with tb_right:
    show_nav, show_insp, show_console = render_panel_toggles(
        prefix="graph",
        console_label="Event Console",
    )

# 2. Primary Interactive Workspace: Navigator | 2.5D Mesh Simulator + Event Console | Contextual Inspector
nav_col, main_col, insp_col = render_workspace_grid(
    show_nav=show_nav,
    show_inspector=show_insp,
)

with main_col:
    picked_node = render_mesh_canvas(
        snapshot,
        key="gp_mesh_canvas",
        title=f"{ctx.scenario} ({SCENARIO_METADATA.get(ctx.scenario, {}).get('name', ctx.scenario)}) · {ctx.node_count} nodes · Seed {ctx.seed} · E{ctx.epoch}",
        badge="TRACE REPLAY",
        initial_view_mode=ctx.canvas_view_mode,
        force_view_mode=ctx.canvas_view_mode,
        height=430,
        selected_node_id=active_node_id,
        selected_edge=active_edge,
        selection_kind=active_kind,
        show_event_dock=show_console,
        event_dock_height=148,
    )
    sel_state = st.session_state.get("gp_mesh_canvas_selection")
    last_applied_seq = st.session_state.get("_gp_last_applied_canvas_seq")
    if isinstance(sel_state, dict) and sel_state.get("seq") != last_applied_seq:
        st.session_state["_gp_last_applied_canvas_seq"] = sel_state.get("seq")
        if sel_state.get("kind") == "edge" and sel_state.get("edge"):
            picked_edge = tuple(sel_state["edge"])
            if picked_edge in valid_edges:
                active_kind = "edge"
                active_edge = picked_edge
                st.session_state["wb_selection_kind"] = "edge"
                st.session_state["_wb_selection_kind"] = "edge"
                st.session_state["wb_selected_edge"] = active_edge
                st.session_state["_wb_selected_edge"] = active_edge
        else:
            active_kind = "node"
            active_node_id = int(sel_state.get("node_id", picked_node))
            active_edge = None
            st.session_state["wb_selection_kind"] = "node"
            st.session_state["_wb_selection_kind"] = "node"
            st.session_state["wb_selected_node"] = active_node_id
            st.session_state["_wb_selected_node"] = active_node_id
            st.session_state["wb_selected_edge"] = None
            st.session_state["_wb_selected_edge"] = None

if nav_col is not None:
    with nav_col:
        render_object_navigator(
            snapshot,
            active_node_id,
            perspective=ctx.perspective,
            key_prefix="gp_nav",
        )

if insp_col is not None:
    with insp_col:
        render_contextual_inspector(
            snapshot,
            active_node_id,
            active_edge,
            active_kind,
            perspective=ctx.perspective,
            key_prefix="gp_insp",
        )

# 3. Graph Reconstruction Analysis (below the simulator)
render_section_header(
    "Graph Reconstruction Analysis",
    "Canonical announcement-based topology inference benchmarks across B0-B3.",
)

f1_col, f2_col = st.columns([1.4, 1.0], vertical_alignment="center")
with f1_col:
    sel_scenarios = st.pills(
        "Benchmark scenarios",
        meta.scenarios,
        default=meta.scenarios,
        selection_mode="multi",
        key="gp_scenarios",
    )
with f2_col:
    sel_sizes = st.pills(
        "Network sizes (nodes)",
        meta.node_counts,
        default=meta.node_counts,
        selection_mode="multi",
        key="gp_sizes",
    )

active_scenarios = list(sel_scenarios) if sel_scenarios else list(meta.scenarios)
active_sizes = list(sel_sizes) if sel_sizes else list(meta.node_counts)

g_sum = bundle.graph_summary[
    bundle.graph_summary["scenario"].isin(active_scenarios)
    & bundle.graph_summary["node_count"].isin(active_sizes)
].copy()

disclosed_sub = g_sum[g_sum["scenario"].isin(["B0", "B1"])]
restricted_sub = g_sum[g_sum["scenario"].isin(["B2", "B3"])]

disclosed_f1 = f"{disclosed_sub['f1_mean'].mean():.4f}" if not disclosed_sub.empty else "N/A"
restricted_f1 = f"{restricted_sub['f1_mean'].mean():.4f}" if not restricted_sub.empty else "N/A"
disclosed_jac = f"{disclosed_sub['jaccard_mean'].mean():.4f}" if not disclosed_sub.empty else "N/A"
restricted_jac = f"{restricted_sub['jaccard_mean'].mean():.4f}" if not restricted_sub.empty else "N/A"

render_telemetry_strip(
    [
        ("Disclosed F1 (B0, B1)", disclosed_f1, "Ordinary neighbour lists", PALETTE["danger"]),
        ("Restricted F1 (B2, B3)", restricted_f1, "Minimum-disclosure tokens", PALETTE["teal"]),
        ("Disclosed Jaccard", disclosed_jac, "Edge set overlap (B0, B1)", PALETTE["amber"]),
        ("Restricted Jaccard", restricted_jac, "Edge set overlap (B2, B3)", PALETTE["blue"]),
    ]
)

tab_charts, tab_conf, tab_method = st.tabs(
    ["F1 & Jaccard Charts", "Confusion Matrix Summary", "Threat Model & Limitations"]
)

with tab_charts:
    c_f1, c_jac = st.columns(2, gap="medium")
    with c_f1:
        render_section_header(
            "Graph reconstruction F1-score",
            "1.0000 when neighbour lists are disclosed (B0, B1); 0.0000 when restricted (B2, B3).",
        )
        render_graph_reconstruction_chart(
            g_sum,
            metric_col="f1_mean",
            metric_label="Mean F1-score",
            key="gp_f1_chart",
            height=330,
        )
    with c_jac:
        render_section_header(
            "Jaccard edge-set similarity",
            "Ratio of correctly inferred edges to the union of actual and inferred edges.",
        )
        render_graph_reconstruction_chart(
            g_sum,
            metric_col="jaccard_mean",
            metric_label="Mean Jaccard similarity",
            key="gp_jaccard_chart",
            height=330,
        )

with tab_conf:
    confusion_df = compute_graph_confusion_summary(bundle)
    if not confusion_df.empty:
        confusion_filtered = confusion_df[
            confusion_df["scenario"].isin(active_scenarios)
            & confusion_df["node_count"].isin(active_sizes)
        ]
        st.dataframe(
            confusion_filtered,
            hide_index=True,
            width="stretch",
            column_config={
                "mean_tp": st.column_config.NumberColumn("Mean TP", format="%.1f"),
                "mean_fp": st.column_config.NumberColumn("Mean FP", format="%.1f"),
                "mean_fn": st.column_config.NumberColumn("Mean FN", format="%.1f"),
                "mean_inferred": st.column_config.NumberColumn("Mean inferred", format="%.1f"),
                "mean_ground_truth": st.column_config.NumberColumn("Mean actual edges", format="%.1f"),
                "f1_mean": st.column_config.NumberColumn("Mean F1", format="%.4f"),
                "jaccard_mean": st.column_config.NumberColumn("Mean Jaccard", format="%.4f"),
            },
            alt="Confusion matrix edge counts across scenarios and network sizes",
        )

with tab_method:
    st.html(
        """
        <div class="dconn-inspector-shell" style="margin-bottom: 8px; border-left: 3px solid #2AA198;">
            <div style="font-size:0.84rem;font-weight:600;color:#E6E9EF;margin-bottom:2px;">
                Threat model boundary: announcement-only reconstruction
            </div>
            <div style="font-size:0.79rem;color:#96A0B2;line-height:1.45;">
                The graph reconstruction attack implemented in <code>dconn.observer</code> relies strictly on
                neighbour lists explicitly disclosed in presence announcements. It does NOT perform traffic-based
                topology inference from packet timings or flood paths.
            </div>
        </div>
        """
    )
    render_limitation_callout(
        "Graph reconstruction limitations",
        [
            "In B1, rotating application identities does NOT protect the graph: because announcements include neighbour identities for that epoch, the observer still recovers 100% of edges inside each epoch.",
            "In B2 and B3, restricted neighbour disclosure reduces announcement-based F1 and Jaccard to 0.0000.",
            "This defense addresses announcement-based graph reconstruction only; a more advanced observer analyzing multi-hop flood timing or RSSI/radio adjacency could still infer links.",
        ],
    )
