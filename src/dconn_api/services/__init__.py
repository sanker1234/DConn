"""Shared backend data loading, analytics, simulation, provenance, and reproducibility services."""

from __future__ import annotations

import importlib
from typing import Any

from dconn_api.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
    derive_research_findings,
    prepare_transition_heatmap_data,
    summarize_identity_kpis,
)
from dconn_api.services.data_loader import (
    CUSTOM_RUNS_SUBDIR,
    DATASET_SPECS,
    DEFAULT_RESULTS_DIR,
    DatasetBundle,
    DatasetStatus,
    ResearchMetadata,
    compute_research_metadata,
    discover_custom_runs,
    discover_figures,
    load_all_datasets,
    save_custom_experiment_run,
)
from dconn_api.services.simulation_service import (
    LiveGraphSnapshot,
    LiveSimulationComparison,
    run_custom_correlation_study,
    run_live_graph_snapshot,
    run_live_scenario_comparison,
    run_timing_tolerance_sweep,
)

# Lazily resolve CLI-enabled modules via PEP 562 so `python -m dconn_api.services.provenance`
# and `python -m dconn_api.services.reproducibility` execute cleanly without runpy warnings.
_PROVENANCE_EXPORTS: frozenset[str] = frozenset(
    {
        "CANONICAL_EXPERIMENT_REGISTRY",
        "GENERATED_JSON_FILE_MODE",
        "PROVENANCE_SCHEMA_VERSION",
        "REQUIRED_MANIFEST_FIELDS",
        "RETROSPECTIVE_GENERATION_MODE",
        "CanonicalExperimentSpec",
        "build_experiment_manifest",
        "build_provenance_index",
        "collect_environment_provenance",
        "collect_git_provenance",
        "compute_file_sha256",
        "dumps_canonical_json",
        "ensure_safe_provenance_dir",
        "generate_provenance_manifests",
        "get_experiment_spec",
        "inspect_artifact",
        "inspect_csv_artifact",
        "inspect_png_artifact",
        "list_experiment_specs",
        "normalize_canonical_json_value",
        "validate_provenance_directory",
    }
)

_REPRODUCIBILITY_EXPORTS: frozenset[str] = frozenset(
    {
        "DEFAULT_ABS_TOL",
        "DEFAULT_REL_TOL",
        "SUPPORTED_REPRODUCTION_FAMILIES",
        "compare_csv_tables",
        "run_repeatability_check",
        "verify_reproducibility",
    }
)


def __getattr__(name: str) -> Any:
    if name in _PROVENANCE_EXPORTS:
        mod = importlib.import_module("dconn_api.services.provenance")
        return getattr(mod, name)
    if name in _REPRODUCIBILITY_EXPORTS:
        mod = importlib.import_module("dconn_api.services.reproducibility")
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(__all__)


__all__ = [
    "CANONICAL_EXPERIMENT_REGISTRY",
    "CUSTOM_RUNS_SUBDIR",
    "CanonicalExperimentSpec",
    "DATASET_SPECS",
    "DEFAULT_ABS_TOL",
    "DEFAULT_REL_TOL",
    "DEFAULT_RESULTS_DIR",
    "DatasetBundle",
    "DatasetStatus",
    "GENERATED_JSON_FILE_MODE",
    "LiveGraphSnapshot",
    "LiveSimulationComparison",
    "PROVENANCE_SCHEMA_VERSION",
    "REQUIRED_MANIFEST_FIELDS",
    "RETROSPECTIVE_GENERATION_MODE",
    "ResearchMetadata",
    "SUPPORTED_REPRODUCTION_FAMILIES",
    "build_experiment_manifest",
    "build_provenance_index",
    "build_scenario_comparison_matrix",
    "collect_environment_provenance",
    "collect_git_provenance",
    "compare_csv_tables",
    "compute_file_sha256",
    "compute_graph_confusion_summary",
    "compute_research_metadata",
    "compute_timing_jitter_deltas",
    "derive_research_findings",
    "discover_custom_runs",
    "discover_figures",
    "dumps_canonical_json",
    "ensure_safe_provenance_dir",
    "generate_provenance_manifests",
    "get_experiment_spec",
    "inspect_artifact",
    "inspect_csv_artifact",
    "inspect_png_artifact",
    "list_experiment_specs",
    "load_all_datasets",
    "normalize_canonical_json_value",
    "prepare_transition_heatmap_data",
    "run_custom_correlation_study",
    "run_live_graph_snapshot",
    "run_live_scenario_comparison",
    "run_repeatability_check",
    "run_timing_tolerance_sweep",
    "save_custom_experiment_run",
    "summarize_identity_kpis",
    "validate_provenance_directory",
    "verify_reproducibility",
]
