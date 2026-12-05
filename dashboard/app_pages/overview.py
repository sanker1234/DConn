"""OVERVIEW Workspace: System status, scenario summary, workspace routes, and collapsible diagnostics."""

from __future__ import annotations

import html
import pandas as pd
import streamlit as st

from dashboard.components.shell import (
    render_global_header,
    render_panel_toggles,
    render_status_line,
    render_workspace_grid,
)
from dashboard.components.ui_blocks import render_limitation_callout, render_section_header
from dashboard.components.utility_panel import render_utility_panel
from dashboard.services.analytics import derive_research_findings
from dashboard.services.cache import get_cached_bundle, get_cached_metadata
from dashboard.services.data_loader import discover_custom_runs
from dashboard.styles.theme_tokens import PALETTE, SCENARIO_METADATA

bundle = get_cached_bundle()
meta = get_cached_metadata()
custom_runs = discover_custom_runs()

# Level 1 — Global Application Header (no simulation controls)
ctx = render_global_header("OVERVIEW", bundle, meta)

# Level 3 — Contextual Overview Toolbar (panel visibility + workspace focus)
tb_left, tb_right = st.columns([1.8, 1.2], vertical_alignment="center")
with tb_left:
    render_status_line(
        [
            ("SCENARIO STATE", f"{ctx.scenario} ({SCENARIO_METADATA.get(ctx.scenario, {}).get('name', ctx.scenario)})"),
            ("PERSPECTIVE", ctx.perspective.upper()),
            ("SCALES", ",".join(str(n) for n in meta.node_counts) or "none"),
            ("SEEDS", str(len(meta.seeds))),
            ("EPOCHS", f"{len(meta.epochs)} ({len(meta.epoch_transitions)} trans)"),
            ("CUSTOM RUNS", str(len(custom_runs))),
        ]
    )
with tb_right:
    show_nav, show_insp, show_console = render_panel_toggles(prefix="ov")

# Level 4 — Main Working Area (expands cleanly when Navigator / Inspector are closed)
nav_col, main_col, insp_col = render_workspace_grid(
    show_nav=show_nav,
    show_inspector=show_insp,
)

if nav_col is not None:
    with nav_col:
        with st.container(border=True, key="shell_nav_dock"):
            st.html(
                '<div class="dconn-dock-strip">'
                '<span class="dconn-dock-label">Project Index</span>'
                '<span class="dconn-scope-badge dconn-scope-badge--obs">Read-Only</span>'
                "</div>"
                '<div class="dconn-tree-box">'
                '<div style="color:#DCE1EA;font-weight:600;">dconn/</div>'
                '<div style="padding-left:8px;">├─ topology.py</div>'
                '<div style="padding-left:8px;">├─ identity.py</div>'
                '<div style="padding-left:8px;">├─ neighbour_policy.py</div>'
                '<div style="padding-left:8px;">├─ flooding.py</div>'
                '<div style="padding-left:8px;">├─ observer.py</div>'
                '<div style="padding-left:8px;">└─ correlation.py</div>'
                "</div>"
                '<div class="dconn-tree-box">'
                '<div style="color:#DCE1EA;font-weight:600;">results/</div>'
                f'<div style="padding-left:8px;">├─ canonical_csv ({bundle.valid_count}/{bundle.total_count})</div>'
                f'<div style="padding-left:8px;">├─ figures ({meta.figure_count})</div>'
                f'<div style="padding-left:8px;">└─ custom_runs ({len(custom_runs)})</div>'
                "</div>"
            )

with main_col:
    # Workspace Routes
    render_section_header("Workspaces", "Select a specialized engineering tool.")
    r1, r2, r3, r4, r5 = st.columns(5, gap="small")
    with r1:
        st.page_link("app_pages/scenario_comparison.py", label="SCENARIOS", icon=":material/compare_arrows:", width="stretch")
    with r2:
        st.page_link("app_pages/identity_privacy.py", label="IDENTITY LAB", icon=":material/fingerprint:", width="stretch")
    with r3:
        st.page_link("app_pages/graph_privacy.py", label="GRAPH LAB", icon=":material/hub:", width="stretch")
    with r4:
        st.page_link("app_pages/timing_analysis.py", label="TIMING LAB", icon=":material/schedule:", width="stretch")
    with r5:
        st.page_link("app_pages/research_results.py", label="RESULTS", icon=":material/table_chart:", width="stretch")

    # Scenario Configuration Matrix Summary
    render_section_header("Scenario summary", "B0-B3 experimental baseline and protection configurations.")
    sc_rows = []
    for code in meta.scenarios or ["B0", "B1", "B2", "B3"]:
        m = SCENARIO_METADATA.get(code, {})
        sc_rows.append(
            {
                "Code": code,
                "Profile": str(m.get("name", code)),
                "Identity mechanism": str(m.get("identity_mode", "")),
                "Neighbour disclosure": str(m.get("disclosure_mode", "")),
                "Active context": "ACTIVE" if code == ctx.scenario else "",
            }
        )
    st.dataframe(
        pd.DataFrame(sc_rows),
        hide_index=True,
        width="stretch",
        alt="B0 to B3 experimental scenario definitions and active context indicator",
    )

    # Split lower reference area: Empirical Highlights + Recent Experiment Activity
    col_find, col_act = st.columns([1.3, 1.0], gap="medium")

    with col_find:
        render_section_header("Empirical highlights", "Derived directly from validated results/*.csv summaries.")
        findings = derive_research_findings(bundle)
        if not findings:
            st.warning("No summary findings available.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Metric": f["metric"], "Finding": f["title"], "Summary": f["detail"]}
                        for f in findings
                    ]
                ),
                hide_index=True,
                width="stretch",
                alt="Canonical dataset empirical highlights",
            )

    with col_act:
        render_section_header("Recent experiment activity", "Canonical datasets and isolated custom runs.")
        if custom_runs:
            act_rows = [
                {
                    "Run": str(r.get("run_id", ""))[:16],
                    "Created (UTC)": str(r.get("created_utc", ""))[:19],
                    "Nodes": str(r.get("node_counts", "")),
                    "Seeds": str(r.get("seeds", "")),
                }
                for r in custom_runs[:6]
            ]
            st.dataframe(
                pd.DataFrame(act_rows),
                hide_index=True,
                width="stretch",
                alt="Recent custom simulation runs",
            )
        else:
            ds_rows = [
                {
                    "Dataset": s.label,
                    "Status": "VALID" if s.valid else "ERR",
                    "Rows": s.row_count,
                }
                for s in bundle.statuses.values()
            ]
            st.dataframe(
                pd.DataFrame(ds_rows),
                hide_index=True,
                width="stretch",
                column_config={"Rows": st.column_config.NumberColumn(format="%d")},
                alt="Canonical dataset validation status",
            )

    render_limitation_callout(
        "Model boundaries",
        [
            "Abstract BLE-like SimPy mesh flooding; simulation timings are abstract units, not physical Bluetooth radio latency.",
            "Interactive 2.5D mesh topology simulation, node/edge inspection, and trace replay live in GRAPH LAB.",
        ],
    )

if insp_col is not None:
    with insp_col:
        with st.container(border=True, key="shell_insp_dock"):
            sc_meta = SCENARIO_METADATA.get(ctx.scenario, {})
            accent = str(sc_meta.get("accent", PALETTE["blue"]))
            st.html(
                '<div class="dconn-dock-strip">'
                '<span class="dconn-dock-label">Context Inspector</span>'
                f'<span class="dconn-scope-badge dconn-scope-badge--obs">{html.escape(ctx.scenario)}</span>'
                "</div>"
                '<div class="dconn-inspector-section">'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Profile</span><span class="dconn-kv-val" style="color:{html.escape(accent)};">{html.escape(str(sc_meta.get("name", ctx.scenario)))}</span></div>'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Perspective</span><span class="dconn-kv-val">{html.escape(ctx.perspective)}</span></div>'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Default nodes</span><span class="dconn-kv-val">{ctx.node_count}</span></div>'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Default seed</span><span class="dconn-kv-val">{ctx.seed}</span></div>'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Default epoch</span><span class="dconn-kv-val">{ctx.epoch}</span></div>'
                f'<div class="dconn-kv-row"><span class="dconn-kv-key">Jitter</span><span class="dconn-kv-val">{ctx.timing_jitter:.2f} u</span></div>'
                "</div>"
                '<div class="dconn-inspector-note">Open GRAPH LAB to run trace replay, inspect live mesh nodes, or switch Observer vs Evaluator views.</div>'
            )

# Level 5 — Collapsible & Vertically Resizable Bottom Utility Panel
if show_console:
    diag_rows = [
        {
            "source": s.path.name,
            "level": "VALID" if s.valid else "ERR",
            "message": s.error or f"{s.row_count} rows · {len(s.columns)} columns verified",
        }
        for s in bundle.statuses.values()
    ]
    exp_rows = (
        [
            {
                "source": str(r.get("run_id", "custom")),
                "level": "OK",
                "message": f"nodes={r.get('node_counts')} seeds={r.get('seeds')} tol={r.get('approximate_timing_tolerance')}",
            }
            for r in custom_runs
        ]
        if custom_runs
        else [
            {
                "source": "custom_runs",
                "level": "INFO",
                "message": "No custom batch runs saved under results/processed/custom_runs/.",
            }
        ]
    )
    state_rows = [
        {
            "source": "wb_context",
            "level": "INFO",
            "message": f"scenario={ctx.scenario} nodes={ctx.node_count} seed={ctx.seed} epoch={ctx.epoch} perspective={ctx.perspective}",
        },
        {
            "source": "privacy_guard",
            "level": "OK",
            "message": "Observer payload sanitization active for browser topology components.",
        },
    ]
    render_utility_panel(
        [
            {"id": "diagnostics", "label": "Diagnostics", "rows": diag_rows},
            {"id": "output", "label": "Experiment Output", "rows": exp_rows},
            {"id": "state", "label": "System State", "rows": state_rows},
        ],
        key="ov_utility_panel",
        default_height=160,
    )
