"""Reusable Streamlit components (CCv2 mesh canvas, ECharts builders, UI blocks)."""

from dashboard.components.charts import (
    export_correlation_png,
    export_graph_png,
    render_correlation_by_size_chart,
    render_graph_reconstruction_chart,
    render_scenario_matrix_chart,
    render_seed_variance_chart,
    render_timing_comparison_chart,
    render_tolerance_sweep_chart,
    render_transition_heatmap,
)
from dashboard.components.inspector import (
    render_contextual_inspector,
    render_event_log,
    render_node_inspector,
    render_object_navigator,
)
from dashboard.components.mesh_canvas import build_mesh_canvas_payload, render_mesh_canvas
from dashboard.components.shell import (
    WorkbenchContext,
    get_workbench_context,
    init_shared_workbench_state,
    render_global_header,
    render_panel_toggles,
    render_shell_topbar,
    render_status_line,
    render_workspace_grid,
)
from dashboard.components.utility_panel import render_utility_panel
from dashboard.components.ui_blocks import (
    render_hero,
    render_kpi_grid,
    render_limitation_callout,
    render_scenario_cards,
    render_section_header,
    render_telemetry_strip,
    render_workbench_header,
)

__all__ = [
    "WorkbenchContext",
    "build_mesh_canvas_payload",
    "export_correlation_png",
    "export_graph_png",
    "get_workbench_context",
    "init_shared_workbench_state",
    "render_contextual_inspector",
    "render_correlation_by_size_chart",
    "render_event_log",
    "render_graph_reconstruction_chart",
    "render_global_header",
    "render_hero",
    "render_kpi_grid",
    "render_limitation_callout",
    "render_mesh_canvas",
    "render_node_inspector",
    "render_object_navigator",
    "render_panel_toggles",
    "render_scenario_cards",
    "render_scenario_matrix_chart",
    "render_section_header",
    "render_seed_variance_chart",
    "render_shell_topbar",
    "render_status_line",
    "render_telemetry_strip",
    "render_timing_comparison_chart",
    "render_tolerance_sweep_chart",
    "render_transition_heatmap",
    "render_utility_panel",
    "render_workbench_header",
    "render_workspace_grid",
]
