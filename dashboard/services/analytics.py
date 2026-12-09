"""Compatibility facade re-exporting shared research analytics from dconn_api.services."""

from dconn_api.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
    derive_research_findings,
    prepare_transition_heatmap_data,
    summarize_identity_kpis,
)

__all__ = [
    "build_scenario_comparison_matrix",
    "compute_graph_confusion_summary",
    "compute_timing_jitter_deltas",
    "derive_research_findings",
    "prepare_transition_heatmap_data",
    "summarize_identity_kpis",
]
