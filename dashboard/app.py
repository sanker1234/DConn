"""DConn Engineering Workbench entrypoint (Level 2 Workspace Navigation)."""

from __future__ import annotations

from pathlib import Path
import sys

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from dashboard.components.shell import init_shared_workbench_state
from dashboard.services.cache import get_cached_metadata
from dashboard.styles.theme_tokens import render_dconn_styles

st.set_page_config(
    page_icon=":material/hub:",
    layout="wide",
    initial_sidebar_state="expanded",
)

render_dconn_styles()

metadata = get_cached_metadata()
init_shared_workbench_state(metadata)

pages = [
    st.Page(
        "app_pages/overview.py",
        title="OVERVIEW",
        icon=":material/terminal:",
        url_path="overview",
        default=True,
    ),
    st.Page(
        "app_pages/scenario_comparison.py",
        title="SCENARIOS",
        icon=":material/compare_arrows:",
        url_path="scenarios",
    ),
    st.Page(
        "app_pages/identity_privacy.py",
        title="IDENTITY LAB",
        icon=":material/fingerprint:",
        url_path="identity-privacy",
    ),
    st.Page(
        "app_pages/graph_privacy.py",
        title="GRAPH LAB",
        icon=":material/hub:",
        url_path="graph-privacy",
    ),
    st.Page(
        "app_pages/timing_analysis.py",
        title="TIMING LAB",
        icon=":material/schedule:",
        url_path="timing-analysis",
    ),
    st.Page(
        "app_pages/research_results.py",
        title="RESULTS",
        icon=":material/table_chart:",
        url_path="results",
    ),
]

current_page = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.html(
        """
        <div class="dconn-rail-head">
            <div class="dconn-rail-title">DCONN</div>
            <div class="dconn-rail-sub">Mesh Privacy Workbench</div>
        </div>
        """
    )

current_page.run()
