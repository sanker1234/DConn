"""Centralized engineering palette, domain metadata, and 5-level workbench CSS for DConn."""

from __future__ import annotations

import streamlit as st

PALETTE: dict[str, str] = {
    "bg": "#0D0F14",
    "canvas": "#0D0F14",
    "surface": "#14171E",
    "panel": "#14171E",
    "surface_elevated": "#1B1F29",
    "stage": "#090B0F",
    "border": "#242936",
    "border_strong": "#363E50",
    "text": "#DCE1EA",
    "muted": "#8A93A4",
    "blue": "#4A80B8",
    "lavender": "#4A80B8",
    "teal": "#2E9E8B",
    "mint": "#2E9E8B",
    "violet": "#4A80B8",
    "amber": "#D49B4B",
    "sunset": "#D49B4B",
    "danger": "#D15B5B",
    "coral": "#D15B5B",
    "rose": "#7C8699",
    "steel": "#7C8699",
}

SCENARIO_METADATA: dict[str, dict[str, str | bool]] = {
    "B0": {
        "code": "B0",
        "name": "Baseline",
        "short_label": "B0: Stable IDs + Ordinary Announcements",
        "identity_mode": "Stable (`stable-node-<id>`)",
        "disclosure_mode": "Ordinary neighbour list disclosed",
        "dynamic_identity_enabled": False,
        "restricted_disclosure_enabled": False,
        "accent": "#7C8699",
        "summary": (
            "Nodes reuse static application identifiers across epochs and broadcast "
            "full neighbour lists in presence announcements."
        ),
    },
    "B1": {
        "code": "B1",
        "name": "Dynamic identity",
        "short_label": "B1: Dynamic IDs + Ordinary Announcements",
        "identity_mode": "Dynamic HMAC-SHA256 per epoch",
        "disclosure_mode": "Ordinary neighbour list disclosed",
        "dynamic_identity_enabled": True,
        "restricted_disclosure_enabled": False,
        "accent": "#4A80B8",
        "summary": (
            "Application identifiers rotate each epoch via HMAC-SHA256, but nodes "
            "still disclose neighbour lists in presence announcements."
        ),
    },
    "B2": {
        "code": "B2",
        "name": "Restricted disclosure",
        "short_label": "B2: Stable IDs + Restricted Disclosure",
        "identity_mode": "Stable (`stable-node-<id>`)",
        "disclosure_mode": "Minimum-disclosure announcement token",
        "dynamic_identity_enabled": False,
        "restricted_disclosure_enabled": True,
        "accent": "#D49B4B",
        "summary": (
            "Neighbour lists are omitted using minimum-disclosure tokens, while "
            "transmitting application identities remain static across epochs."
        ),
    },
    "B3": {
        "code": "B3",
        "name": "Combined protection",
        "short_label": "B3: Dynamic IDs + Restricted Disclosure",
        "identity_mode": "Dynamic HMAC-SHA256 per epoch",
        "disclosure_mode": "Minimum-disclosure announcement token",
        "dynamic_identity_enabled": True,
        "restricted_disclosure_enabled": True,
        "accent": "#2E9E8B",
        "summary": (
            "Combines per-epoch HMAC-SHA256 identity rotation with minimum-disclosure "
            "announcements that omit explicit neighbour lists."
        ),
    },
}

ATTACK_METADATA: dict[str, dict[str, str]] = {
    "direct": {
        "key": "direct",
        "label": "Direct identity matching",
        "short_label": "Direct ID",
        "accent": "#D15B5B",
        "mechanism": (
            "Links nodes across consecutive epochs whenever the exact visible "
            "application sender identifier persists unchanged."
        ),
        "limitation": (
            "Completely defeated by epoch-based application identity rotation (B1, B3), "
            "though physical-layer BLE address tracking is outside this simulation."
        ),
    },
    "exact_traffic": {
        "key": "exact_traffic",
        "label": "Exact traffic correlation",
        "short_label": "Exact traffic",
        "accent": "#D49B4B",
        "mechanism": (
            "Builds fingerprints from transmission count, TTL sequence, and exact "
            "timestamps rounded to 6 decimals; accepts only unique one-to-one matches."
        ),
        "limitation": (
            "Highly sensitive to timing jitter and larger networks where multiple nodes "
            "share identical Hop/TTL signatures."
        ),
    },
    "approximate_traffic": {
        "key": "approximate_traffic",
        "label": "Approximate traffic correlation",
        "short_label": "Approx. traffic",
        "accent": "#4A80B8",
        "mechanism": (
            "Ignores absolute start timestamps and matches transmission count, TTL "
            "sequence, and inter-transmission intervals within a timing tolerance."
        ),
        "limitation": (
            "Ignores absolute timestamps and compares intra-epoch intervals; in the current "
            "single-flood simulator, each node logs outgoing transmissions at one timestamp "
            "before hop delay, making intra-node intervals zero."
        ),
    },
    "announcement_only": {
        "key": "announcement_only",
        "label": "Announcement-based graph reconstruction",
        "short_label": "Announcement graph",
        "accent": "#2E9E8B",
        "mechanism": (
            "Extracts undirected edges directly from disclosed neighbour lists in "
            "presence announcements without inspecting flood traffic."
        ),
        "limitation": (
            "Does not perform traffic-based graph inference; restricted disclosure "
            "(B2, B3) yields zero inferred edges under this observer model."
        ),
    },
}


def render_dconn_styles() -> None:
    """Inject 5-level engineering workbench CSS for Streamlit 1.68."""
    st.html(
        """
        <style>
        /* === Foundation === */
        .stApp {
            background-color: #0D0F14 !important;
            background-image: none !important;
            color: #DCE1EA !important;
        }

        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"] {
            background: transparent !important;
        }

        [data-testid="stMainBlockContainer"] {
            padding-top: 0.40rem !important;
            padding-bottom: 1.00rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
            max-width: 100% !important;
        }

        [data-testid="stHeader"] {
            background: #101319 !important;
            border-bottom: 1px solid #242936 !important;
            height: 2.15rem !important;
        }

        /* === Level 2: Pure Workspace Navigation Sidebar === */
        [data-testid="stSidebar"] {
            background: #101319 !important;
            border-right: 1px solid #242936 !important;
            min-width: 205px !important;
            max-width: 220px !important;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
            border-radius: 2px !important;
            padding: 0.34rem 0.60rem !important;
            margin: 1px 0 !important;
            border-left: 2px solid transparent !important;
            font-family: 'IBM Plex Mono', monospace !important;
            font-size: 0.76rem !important;
            letter-spacing: 0.04em !important;
            color: #8A93A4 !important;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {
            background: #161A22 !important;
            color: #DCE1EA !important;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {
            background: #182332 !important;
            border-left: 2px solid #4A80B8 !important;
            color: #DCE1EA !important;
            font-weight: 600 !important;
        }

        .dconn-rail-head {
            border-bottom: 1px solid #242936;
            padding: 4px 2px 7px 2px;
            margin-bottom: 6px;
        }

        .dconn-rail-title {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.80rem;
            font-weight: 600;
            letter-spacing: 0.06em;
            color: #DCE1EA;
        }

        .dconn-rail-sub {
            font-family: 'IBM Plex Sans', sans-serif;
            font-size: 0.70rem;
            color: #7D8799;
            margin-top: 1px;
        }

        /* === Level 1: Global Application Header === */
        .dconn-l1-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            background: #11141B;
            border: 1px solid #242936;
            border-radius: 2px;
            padding: 5px 10px;
            margin-bottom: 5px;
        }

        .dconn-l1-left {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .dconn-l1-app {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.76rem;
            font-weight: 600;
            letter-spacing: 0.05em;
            color: #DCE1EA;
        }

        .dconn-l1-proj {
            font-family: 'IBM Plex Sans', sans-serif;
            font-size: 0.73rem;
            color: #8A93A4;
        }

        .dconn-l1-sep {
            color: #363E50;
            font-family: 'IBM Plex Mono', monospace;
        }

        .dconn-l1-ws {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.71rem;
            font-weight: 600;
            color: #6FA6E0;
            background: rgba(74, 128, 184, 0.14);
            border: 1px solid rgba(74, 128, 184, 0.35);
            padding: 1px 6px;
            border-radius: 2px;
            letter-spacing: 0.04em;
        }

        .dconn-l1-status {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 10px;
            font-family: 'IBM Plex Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-size: 0.70rem;
            color: #8A93A4;
        }

        /* === Level 3: Contextual Toolbar & Status Bar === */
        .dconn-l3-bar-label {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.67rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #7D8799;
            margin-bottom: 2px;
        }

        .dconn-status-line {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 14px;
            background: #101319;
            border: 1px solid #242936;
            border-radius: 2px;
            padding: 4px 10px;
            margin-bottom: 8px;
            font-family: 'IBM Plex Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-size: 0.72rem;
            color: #8A93A4;
        }

        .dconn-status-kv strong {
            color: #DCE1EA;
            font-weight: 600;
        }

        /* Legacy compatibility (Stage 2-3 pages) */
        .dconn-wb-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            background: #12151C;
            border: 1px solid #242936;
            border-radius: 2px;
            padding: 5px 10px;
            margin-bottom: 6px;
        }
        .dconn-wb-title-block { display: flex; align-items: baseline; gap: 8px; }
        .dconn-wb-eyebrow { font-family: 'IBM Plex Mono', monospace; font-size: 0.68rem; text-transform: uppercase; color: #4A80B8; font-weight: 600; }
        .dconn-wb-title { font-size: 0.90rem; font-weight: 600; color: #DCE1EA; margin: 0; }
        .dconn-wb-pills { display: flex; flex-wrap: wrap; gap: 5px; }
        .dconn-wb-pill { font-family: 'IBM Plex Mono', monospace; font-size: 0.68rem; color: #A9B3C4; background: #0D0F14; border: 1px solid #242936; border-radius: 2px; padding: 1px 5px; }

        .dconn-telemetry-strip {
            display: flex;
            flex-wrap: wrap;
            background: #101319;
            border: 1px solid #242936;
            border-radius: 2px;
            margin-bottom: 6px;
        }
        .dconn-telem-cell { flex: 1 1 140px; padding: 4px 9px; border-right: 1px solid #242936; }
        .dconn-telem-cell:last-child { border-right: none; }
        .dconn-telem-label { font-family: 'IBM Plex Mono', monospace; font-size: 0.64rem; text-transform: uppercase; color: #7D8799; }
        .dconn-telem-value { font-family: 'IBM Plex Mono', monospace; font-variant-numeric: tabular-nums; font-size: 0.86rem; font-weight: 600; color: #DCE1EA; }
        .dconn-telem-note { font-size: 0.68rem; color: #6B7485; }

        /* === Level 4: Unboxed Technical Section Rules & Side Docks === */
        .dconn-sec-head {
            border-bottom: 1px solid #242936;
            padding-bottom: 3px;
            margin: 8px 0 6px 0;
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            gap: 12px;
        }

        .dconn-sec-title {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #C7D0DF;
            margin: 0;
        }

        .dconn-sec-desc {
            font-size: 0.72rem;
            color: #7D8799;
            margin: 0;
        }

        .dconn-dock-pane {
            background: #11141B;
            border: 1px solid #242936;
            border-radius: 2px;
            padding: 7px 9px;
        }

        .dconn-dock-strip {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            border-bottom: 1px solid #242936;
            padding-bottom: 4px;
            margin-bottom: 6px;
        }

        .dconn-dock-label {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.71rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #DCE1EA;
        }

        .dconn-inspector-section {
            border-top: 1px solid #242936;
            padding: 6px 0 3px 0;
            margin-top: 6px;
        }

        .dconn-section-bar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            margin-bottom: 4px;
        }

        .dconn-scope-badge {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.63rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            border-radius: 2px;
            padding: 1px 5px;
            display: inline-block;
        }

        .dconn-scope-badge--obs {
            color: #6FA6E0;
            background: rgba(74, 128, 184, 0.14);
            border: 1px solid rgba(74, 128, 184, 0.40);
        }

        .dconn-scope-badge--eval {
            color: #D49B4B;
            background: rgba(212, 155, 75, 0.14);
            border: 1px solid rgba(212, 155, 75, 0.40);
        }

        .dconn-kv-row {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 8px;
            padding: 2px 0;
            border-bottom: 1px solid rgba(255, 255, 255, 0.04);
            font-size: 0.74rem;
        }

        .dconn-kv-row:last-child { border-bottom: none; }
        .dconn-kv-key { color: #8A93A4; flex-shrink: 0; }
        .dconn-kv-val {
            font-family: 'IBM Plex Mono', monospace;
            font-variant-numeric: tabular-nums;
            color: #DCE1EA;
            text-align: right;
            word-break: break-word;
        }

        .dconn-inspector-note {
            font-size: 0.70rem;
            color: #7D8799;
            line-height: 1.35;
            margin-top: 4px;
        }

        .dconn-tree-box {
            background: #0E1117;
            border: 1px solid #242936;
            border-radius: 2px;
            padding: 5px 7px;
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.71rem;
            color: #9DA7B8;
            margin-bottom: 6px;
            line-height: 1.45;
        }

        /* Scenario & Constraint Rules */
        .dconn-scenario-card {
            border-left: 2px solid #242936;
            padding: 3px 9px;
        }
        .dconn-scenario-code {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.71rem;
            font-weight: 600;
            text-transform: uppercase;
            margin-bottom: 2px;
        }
        .dconn-scenario-body { font-size: 0.75rem; color: #8A93A4; line-height: 1.38; }

        .dconn-limitation-box {
            background: #101319;
            border: 1px solid #242936;
            border-left: 2px solid #D49B4B;
            border-radius: 2px;
            padding: 7px 11px;
            color: #B4BDCC;
            font-size: 0.76rem;
            line-height: 1.42;
        }

        .dconn-limitation-title {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.69rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #D49B4B;
            margin-bottom: 4px;
        }

        /* === Dock Panels & Compact Controls === */
        .st-key-ov_nav_dock > div,
        .st-key-ov_insp_panel > div,
        .st-key-gp_nav_dock > div,
        .st-key-gp_insp_panel > div,
        .st-key-shell_nav_dock > div,
        .st-key-shell_insp_dock > div {
            background: #11141B !important;
            border: 1px solid #242936 !important;
            border-radius: 2px !important;
            padding: 7px !important;
        }

        [data-baseweb="select"] > div,
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"] {
            background-color: #161A22 !important;
            border-color: #2C3342 !important;
            color: #DCE1EA !important;
            border-radius: 2px !important;
            min-height: 30px !important;
        }

        [data-baseweb="popover"] > div,
        ul[role="listbox"] {
            background-color: #161A22 !important;
            border: 1px solid #363E50 !important;
            color: #DCE1EA !important;
        }

        [data-testid="stSegmentedControl"] {
            background-color: #0D0F14 !important;
            border: 1px solid #242936 !important;
            border-radius: 2px !important;
            padding: 2px !important;
        }

        [data-testid="stSegmentedControl"] button[aria-checked="true"] {
            background-color: #1A283A !important;
            border: 1px solid #4A80B8 !important;
            color: #DCE1EA !important;
        }

        [data-testid="stTabs"] [role="tablist"] {
            border-bottom: 1px solid #242936 !important;
            gap: 2px !important;
        }

        [data-testid="stTabs"] button[role="tab"] {
            font-family: 'IBM Plex Mono', monospace !important;
            font-size: 0.73rem !important;
            text-transform: uppercase !important;
            letter-spacing: 0.04em !important;
            padding: 4px 10px !important;
            border-radius: 2px 2px 0 0 !important;
            color: #8A93A4 !important;
        }

        [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
            background: #161A22 !important;
            color: #DCE1EA !important;
            border-bottom: 2px solid #4A80B8 !important;
        }

        [data-testid="stDataFrame"] {
            border: 1px solid #242936 !important;
            border-radius: 2px !important;
            font-variant-numeric: tabular-nums !important;
        }

        .stButton > button,
        .stDownloadButton > button,
        [data-testid="stPageLink-NavLink"] {
            background: #161A22 !important;
            border: 1px solid #2C3342 !important;
            color: #DCE1EA !important;
            border-radius: 2px !important;
            font-family: 'IBM Plex Mono', monospace !important;
            font-size: 0.74rem !important;
            font-weight: 500 !important;
            padding: 0.24rem 0.58rem !important;
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover,
        [data-testid="stPageLink-NavLink"]:hover {
            border-color: #4A80B8 !important;
            background: #1D2432 !important;
        }
        </style>
        """
    )
