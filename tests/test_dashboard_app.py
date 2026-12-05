"""AppTest integration tests verifying all six DConn dashboard pages."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.mark.parametrize(
    "page_path",
    [
        "app_pages/overview.py",
        "app_pages/scenario_comparison.py",
        "app_pages/identity_privacy.py",
        "app_pages/graph_privacy.py",
        "app_pages/timing_analysis.py",
        "app_pages/research_results.py",
    ],
)
def test_dashboard_page_renders_without_exception(page_path: str):
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    assert not at.exception

    if page_path != "app_pages/overview.py":
        at.switch_page(page_path).run()
        assert not at.exception


def test_identity_privacy_filters_update_charts():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    at.switch_page("app_pages/identity_privacy.py").run()
    assert not at.exception

    at.selectbox(key="id_attack").select("direct").run()
    assert not at.exception
    assert len(at.echarts_chart) >= 1

    # Confirm static vs dynamic Direct-ID separation is rendered instead of a combined 0.5000 KPI.
    html_blocks = " ".join(el.value for el in at.html)
    assert "Stable-ID F1 (B0, B2)" in html_blocks
    assert "Dynamic-ID F1 (B1, B3)" in html_blocks
    assert "not pooled" in html_blocks


def test_timing_analysis_displays_simulation_timing_limitation():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    at.switch_page("app_pages/timing_analysis.py").run()
    assert not at.exception

    html_blocks = " ".join(el.value for el in at.html)
    assert "Configured transmission delay vs timing jitter" in html_blocks
    assert "Recorded transmission timestamps" in html_blocks
    assert "Inter-transmission intervals used by the attacker" in html_blocks
    assert "NOT evidence that the attack absorbs multi-burst timing jitter" in html_blocks


def test_research_results_tabs_switch_cleanly():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    at.switch_page("app_pages/research_results.py").run()
    assert not at.exception
    assert len(at.dataframe) >= 1


def test_overview_five_level_hierarchy_and_collapsible_panels():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    assert not at.exception

    # Level 1 & Level 2: clean global header + workspace navigation (no mixed object/dataset trees in sidebar)
    html_blocks = " ".join(el.value for el in at.html)
    assert "DCONN" in html_blocks
    assert "OVERVIEW" in html_blocks
    assert "SIMULATION OBJECTS" not in html_blocks
    assert "DATASETS (READ-ONLY)" not in html_blocks

    # Level 3: Overview excludes heavy simulation knobs
    assert all(getattr(w, "key", None) != "wb_scenario" for w in at.get("selectbox"))

    # Level 4 & Level 5: Supporting Navigator, Inspector, and Bottom Utility Console start collapsed
    assert not at.session_state["wb_ov_show_nav"]
    assert not at.session_state["wb_ov_show_insp"]
    assert not at.session_state["wb_ov_show_console"]
    assert "Project Index" not in html_blocks
    assert "Context Inspector" not in html_blocks

    # Workspace route links are rendered cleanly
    assert len(at.get("page_link")) == 5

    # Toggling Navigator, Inspector, and Utility Console mounts them cleanly
    nav_t = next(w for w in at.get("toggle") if getattr(w, "key", None) == "wb_ov_show_nav")
    nav_t.set_value(True).run()
    insp_t = next(w for w in at.get("toggle") if getattr(w, "key", None) == "wb_ov_show_insp")
    insp_t.set_value(True).run()
    con_t = next(w for w in at.get("toggle") if getattr(w, "key", None) == "wb_ov_show_console")
    con_t.set_value(True).run()
    assert not at.exception

    expanded_html = " ".join(el.value for el in at.html)
    assert "Project Index" in expanded_html
    assert "Context Inspector" in expanded_html

    # Panel states persist when switching to another workspace and returning to Overview
    at.switch_page("app_pages/graph_privacy.py").run()
    assert not at.exception
    at.switch_page("app_pages/overview.py").run()
    assert not at.exception
    assert at.session_state["wb_ov_show_nav"] is True
    assert at.session_state["wb_ov_show_insp"] is True
    assert at.session_state["wb_ov_show_console"] is True


def test_shared_workbench_state_sanitizes_out_of_range_values():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    assert not at.exception

    at.session_state["wb_scenario"] = "INVALID_SCENARIO"
    at.session_state["wb_node_count"] = 999
    at.session_state["wb_selected_node"] = 999
    at.session_state["wb_perspective"] = "BOGUS"

    at.run()
    assert not at.exception
    assert at.session_state["wb_scenario"] == "B3"
    assert at.session_state["wb_node_count"] == 36
    assert at.session_state["wb_selected_node"] == 0
    assert at.session_state["wb_perspective"] == "Observer (Public)"


def test_graph_lab_simulator_hierarchy_and_privacy_isolation():
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    at.switch_page("app_pages/graph_privacy.py").run()
    assert not at.exception

    # Default perspective is Observer (Public) and Graph Lab panels start open
    assert at.session_state["wb_perspective"] == "Observer (Public)"
    assert at.session_state["wb_graph_show_nav"] is True
    assert at.session_state["wb_graph_show_insp"] is True
    assert at.session_state["wb_graph_show_console"] is True

    # Shared Level 3 simulation controls + collapsible toggles exist
    assert any(getattr(w, "key", None) == "wb_scenario" for w in at.get("selectbox"))
    assert any(getattr(w, "key", None) == "wb_node_count" for w in at.get("slider"))

    obs_html = " ".join(el.value for el in at.html)
    assert "Contextual Inspector" in obs_html
    assert "Object Navigator" in obs_html
    assert "OBSERVER (PUBLIC)" in obs_html
    assert "TRUTH EDGES" not in obs_html
    assert "Evaluator truth" not in obs_html

    # Edge inspection in Observer mode stays strictly isolated
    target_ctrl = next(w for w in at.get("segmented_control") if getattr(w, "key", None) == "gp_insp_target_kind")
    target_ctrl.set_value("edge").run()
    assert not at.exception
    edge_obs_html = " ".join(el.value for el in at.html)
    assert "Evaluator truth" not in edge_obs_html

    # Switch Perspective explicitly to Evaluator (Compare Overlay)
    persp_ctrl = next(w for w in at.get("segmented_control") if getattr(w, "key", None) == "wb_perspective")
    persp_ctrl.set_value("Evaluator (Compare Overlay)").run()
    assert not at.exception
    eval_html = " ".join(el.value for el in at.html)
    assert "TRUTH EDGES" in eval_html
    assert "Evaluator truth" in eval_html

    # Switching back to Observer (Public) clears evaluator-only exposure
    persp_ctrl = next(w for w in at.get("segmented_control") if getattr(w, "key", None) == "wb_perspective")
    persp_ctrl.set_value("Observer (Public)").run()
    assert not at.exception
    back_obs_html = " ".join(el.value for el in at.html)
    assert "TRUTH EDGES" not in back_obs_html
    assert "Evaluator truth" not in back_obs_html

    # Collapsible Navigator / Inspector / Event Console toggle cleanly
    for t_key in ("wb_graph_show_nav", "wb_graph_show_insp", "wb_graph_show_console"):
        tog = next(w for w in at.get("toggle") if getattr(w, "key", None) == t_key)
        tog.set_value(False).run()
        assert not at.exception

    collapsed_html = " ".join(el.value for el in at.html)
    assert "Object Navigator" not in collapsed_html
    assert "Contextual Inspector" not in collapsed_html

    # Analytics charts and confusion table remain accessible below the simulator
    assert len(at.echarts_chart) >= 2
    assert len(at.dataframe) >= 1
