"""Research data loading, analytics, and dconn simulation services."""

from dashboard.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
    derive_research_findings,
    prepare_transition_heatmap_data,
    summarize_identity_kpis,
)
from dashboard.services.data_loader import (
    DATASET_SPECS,
    DatasetBundle,
    DatasetStatus,
    ResearchMetadata,
    compute_research_metadata,
    discover_custom_runs,
    discover_figures,
    load_all_datasets,
    save_custom_experiment_run,
)
from dashboard.services.simulation_service import (
    LiveGraphSnapshot,
    LiveSimulationComparison,
    run_custom_correlation_study,
    run_live_graph_snapshot,
    run_live_scenario_comparison,
    run_timing_tolerance_sweep,
)

__all__ = [
    "DATASET_SPECS",
    "DatasetBundle",
    "DatasetStatus",
    "LiveGraphSnapshot",
    "LiveSimulationComparison",
    "ResearchMetadata",
    "build_scenario_comparison_matrix",
    "compute_graph_confusion_summary",
    "compute_research_metadata",
    "compute_timing_jitter_deltas",
    "derive_research_findings",
    "discover_custom_runs",
    "discover_figures",
    "load_all_datasets",
    "run_custom_correlation_study",
    "run_live_graph_snapshot",
    "run_live_scenario_comparison",
    "run_timing_tolerance_sweep",
    "save_custom_experiment_run",
]
