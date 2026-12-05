"""5-Level Application Shell: Global Header, Context Toolbar, Panel Layout, and Durable State."""

from __future__ import annotations

import html
from dataclasses import dataclass

import streamlit as st

from dashboard.services.data_loader import DatasetBundle, ResearchMetadata
from dashboard.styles.theme_tokens import SCENARIO_METADATA

PERSPECTIVE_OPTIONS = [
    "Observer (Public)",
    "Evaluator (Ground Truth)",
    "Evaluator (Compare Overlay)",
]

_SHARED_DEFAULTS = (
    "scenario",
    "node_count",
    "seed",
    "epoch",
    "jitter",
    "perspective",
    "selected_node",
)

_PANEL_PREFIXES = ("ov", "graph")


@dataclass(frozen=True)
class WorkbenchContext:
    """Validated shared simulation and panel state across workspaces."""

    scenario: str
    node_count: int
    seed: int
    epoch: int
    timing_jitter: float
    perspective: str
    selected_node_id: int

    @property
    def is_observer_only(self) -> bool:
        return self.perspective == "Observer (Public)"

    @property
    def inspector_perspective(self) -> str:
        return "Observer (Public)" if self.is_observer_only else "Evaluator + Observer"

    @property
    def canvas_view_mode(self) -> str:
        return {
            "Observer (Public)": "observer",
            "Evaluator (Ground Truth)": "ground_truth",
            "Evaluator (Compare Overlay)": "overlay",
        }.get(self.perspective, "observer")


def _persist_backing(key_name: str) -> None:
    """Mirror widget-bound session key into durable underscore-prefixed storage."""
    if key_name in st.session_state and st.session_state[key_name] is not None:
        st.session_state[f"_{key_name}"] = st.session_state[key_name]


def _restore_backing(key_name: str, default: object) -> None:
    """Restore durable key when Streamlit removes unrendered widget keys on page switch."""
    bkey = f"_{key_name}"
    if key_name not in st.session_state:
        st.session_state[key_name] = st.session_state.get(bkey, default)


def init_shared_workbench_state(meta: ResearchMetadata) -> None:
    """Initialize, restore across page switches, and sanitize shared workbench state."""
    scenarios = meta.scenarios or ["B0", "B1", "B2", "B3"]
    seeds = meta.seeds or [11, 22, 33, 44, 55]
    epochs = meta.epochs or [0, 1, 2, 3, 4]
    jitters = [0.0, 0.45]

    for name in _SHARED_DEFAULTS:
        wkey = f"wb_{name}"
        bkey = f"_wb_{name}"
        if wkey not in st.session_state and bkey in st.session_state:
            st.session_state[wkey] = st.session_state[bkey]

    if st.session_state.get("wb_scenario") not in scenarios:
        st.session_state["wb_scenario"] = "B3" if "B3" in scenarios else scenarios[0]

    raw_nodes = st.session_state.get("wb_node_count", 18)
    try:
        clamped_nodes = max(8, min(36, int(raw_nodes)))
        if clamped_nodes % 2 != 0:
            clamped_nodes = max(8, min(36, clamped_nodes - 1))
    except (TypeError, ValueError):
        clamped_nodes = 18
    st.session_state["wb_node_count"] = clamped_nodes

    if st.session_state.get("wb_seed") not in seeds:
        st.session_state["wb_seed"] = seeds[0]

    if st.session_state.get("wb_epoch") not in epochs:
        st.session_state["wb_epoch"] = epochs[0]

    if "wb_jitter" not in st.session_state or st.session_state["wb_jitter"] not in jitters:
        st.session_state["wb_jitter"] = 0.0

    if st.session_state.get("wb_perspective") not in PERSPECTIVE_OPTIONS:
        st.session_state["wb_perspective"] = "Observer (Public)"

    raw_sel = st.session_state.get("wb_selected_node", 0)
    try:
        sel_id = int(raw_sel)
    except (TypeError, ValueError):
        sel_id = 0
    if sel_id < 0 or sel_id >= clamped_nodes:
        sel_id = 0
    st.session_state["wb_selected_node"] = sel_id
    st.session_state["ov_selected_node"] = sel_id

    for name in _SHARED_DEFAULTS:
        _persist_backing(f"wb_{name}")

    # Persistent collapsible panel states (collapsed on Overview, open on Graph Lab)
    for prefix in _PANEL_PREFIXES:
        default_open = prefix == "graph"
        for dock in ("nav", "insp", "console"):
            pkey = f"wb_{prefix}_show_{dock}"
            _restore_backing(pkey, default_open)
            _persist_backing(pkey)


def get_workbench_context(meta: ResearchMetadata) -> WorkbenchContext:
    """Return validated shared context without rendering simulation widgets."""
    init_shared_workbench_state(meta)
    return WorkbenchContext(
        scenario=str(st.session_state["wb_scenario"]),
        node_count=int(st.session_state["wb_node_count"]),
        seed=int(st.session_state["wb_seed"]),
        epoch=int(st.session_state["wb_epoch"]),
        timing_jitter=float(st.session_state["wb_jitter"]),
        perspective=str(st.session_state["wb_perspective"]),
        selected_node_id=int(st.session_state["wb_selected_node"]),
    )


def render_global_header(
    workspace_code: str,
    bundle: DatasetBundle,
    meta: ResearchMetadata,
) -> WorkbenchContext:
    """Level 1 — Global Application Header (identity, workspace, app status; zero sim controls)."""
    ctx = get_workbench_context(meta)
    ds_state = "READY" if bundle.all_valid else "WARN"
    ds_color = "#2E9E8B" if bundle.all_valid else "#D49B4B"

    st.html(
        f"""
        <header class="dconn-l1-header">
            <div class="dconn-l1-left">
                <span class="dconn-l1-app">DCONN</span>
                <span class="dconn-l1-proj">Dynamic-Identity BLE Mesh Privacy Workbench</span>
                <span class="dconn-l1-sep">/</span>
                <span class="dconn-l1-ws">{html.escape(workspace_code)}</span>
            </div>
            <div class="dconn-l1-status">
                <span>DATA: <strong style="color:{ds_color};">{ds_state}</strong> ({bundle.valid_count}/{bundle.total_count} CSV · {meta.total_records:,} rows)</span>
                <span class="dconn-l1-sep">|</span>
                <span>TIME: SIM UNITS</span>
            </div>
        </header>
        """
    )
    return ctx


def render_panel_toggles(
    prefix: str = "ov",
    *,
    console_label: str = "Utility Console",
) -> tuple[bool, bool, bool]:
    """Level 3/4 panel visibility controls remembered across workspace navigation."""
    nav_key = f"wb_{prefix}_show_nav"
    insp_key = f"wb_{prefix}_show_insp"
    con_key = f"wb_{prefix}_show_console"

    default_open = prefix == "graph"
    _restore_backing(nav_key, default_open)
    _restore_backing(insp_key, default_open)
    _restore_backing(con_key, default_open)

    t1, t2, t3 = st.columns(3)
    with t1:
        st.toggle(
            "Navigator",
            key=nav_key,
            on_change=lambda: _persist_backing(nav_key),
        )
    with t2:
        st.toggle(
            "Inspector",
            key=insp_key,
            on_change=lambda: _persist_backing(insp_key),
        )
    with t3:
        st.toggle(
            console_label,
            key=con_key,
            on_change=lambda: _persist_backing(con_key),
        )

    _persist_backing(nav_key)
    _persist_backing(insp_key)
    _persist_backing(con_key)
    return (
        bool(st.session_state[nav_key]),
        bool(st.session_state[insp_key]),
        bool(st.session_state[con_key]),
    )


def render_workspace_grid(
    *,
    show_nav: bool,
    show_inspector: bool,
) -> tuple[object | None, object, object | None]:
    """Level 4 responsive 3-pane grid that genuinely expands main area when panels close."""
    if show_nav and show_inspector:
        c_nav, c_main, c_insp = st.columns([0.62, 2.48, 0.90], gap="small")
        return c_nav, c_main, c_insp
    if show_nav:
        c_nav, c_main = st.columns([0.62, 3.38], gap="small")
        return c_nav, c_main, None
    if show_inspector:
        c_main, c_insp = st.columns([3.10, 0.90], gap="small")
        return None, c_main, c_insp
    return None, st.container(), None


def render_shell_topbar(
    workspace_code: str,
    meta: ResearchMetadata,
    bundle: DatasetBundle,
    *,
    show_sim_controls: bool = False,
    show_perspective: bool = False,
) -> WorkbenchContext:
    """Render Level 1 Header plus Level 3 simulation controls when a workspace requests them."""
    ctx = render_global_header(workspace_code, bundle, meta)

    scenarios = meta.scenarios or ["B0", "B1", "B2", "B3"]
    seeds = meta.seeds or [11, 22, 33, 44, 55]
    epochs = meta.epochs or [0, 1, 2, 3, 4]
    jitters = [0.0, 0.45]

    if show_sim_controls or show_perspective:
        if show_sim_controls and show_perspective:
            c1, c2, c3, c4, c5, c6 = st.columns([1.2, 1.15, 0.72, 0.72, 1.0, 1.95])
            with c1:
                st.selectbox(
                    "Scenario",
                    scenarios,
                    format_func=lambda sc: f"{sc} ({SCENARIO_METADATA.get(sc, {}).get('name', sc)})",
                    key="wb_scenario",
                    on_change=lambda: _persist_backing("wb_scenario"),
                )
            with c2:
                st.slider(
                    "Nodes",
                    min_value=8,
                    max_value=36,
                    step=2,
                    key="wb_node_count",
                    on_change=lambda: _persist_backing("wb_node_count"),
                )
            with c3:
                st.selectbox(
                    "Seed",
                    seeds,
                    key="wb_seed",
                    on_change=lambda: _persist_backing("wb_seed"),
                )
            with c4:
                st.selectbox(
                    "Epoch",
                    epochs,
                    key="wb_epoch",
                    on_change=lambda: _persist_backing("wb_epoch"),
                )
            with c5:
                st.selectbox(
                    "Jitter",
                    jitters,
                    format_func=lambda v: f"{v:.2f} u",
                    key="wb_jitter",
                    on_change=lambda: _persist_backing("wb_jitter"),
                )
            with c6:
                chosen = st.segmented_control(
                    "Perspective",
                    PERSPECTIVE_OPTIONS,
                    required=True,
                    key="wb_perspective",
                    on_change=lambda: _persist_backing("wb_perspective"),
                )
                if chosen is None:
                    st.session_state["wb_perspective"] = "Observer (Public)"
                    _persist_backing("wb_perspective")
        elif show_perspective:
            chosen = st.segmented_control(
                "Perspective",
                PERSPECTIVE_OPTIONS,
                required=True,
                key="wb_perspective",
                on_change=lambda: _persist_backing("wb_perspective"),
            )
            if chosen is None:
                st.session_state["wb_perspective"] = "Observer (Public)"
                _persist_backing("wb_perspective")

    for name in _SHARED_DEFAULTS:
        _persist_backing(f"wb_{name}")

    return WorkbenchContext(
        scenario=str(st.session_state["wb_scenario"]),
        node_count=int(st.session_state["wb_node_count"]),
        seed=int(st.session_state["wb_seed"]),
        epoch=int(st.session_state["wb_epoch"]),
        timing_jitter=float(st.session_state["wb_jitter"]),
        perspective=str(st.session_state["wb_perspective"]),
        selected_node_id=int(st.session_state["wb_selected_node"]),
    )


def render_status_line(items: list[tuple[str, str]]) -> None:
    """Render a compact monospace status readout strip."""
    spans = "".join(
        f'<span class="dconn-status-kv">{html.escape(k)}: <strong>{html.escape(v)}</strong></span>'
        for k, v in items
    )
    st.html(f'<div class="dconn-status-line">{spans}</div>')
