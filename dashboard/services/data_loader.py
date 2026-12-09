"""Compatibility facade re-exporting dataset loading from dconn_api.services."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

from dconn_api.services import data_loader as _shared

PROJECT_ROOT = _shared.PROJECT_ROOT
DEFAULT_RESULTS_DIR = _shared.DEFAULT_RESULTS_DIR
CUSTOM_RUNS_SUBDIR = _shared.CUSTOM_RUNS_SUBDIR
DATASET_SPECS = _shared.DATASET_SPECS
DatasetStatus = _shared.DatasetStatus
DatasetBundle = _shared.DatasetBundle
ResearchMetadata = _shared.ResearchMetadata
compute_research_metadata = _shared.compute_research_metadata
clear_dataset_cache = _shared.clear_dataset_cache


def discover_figures(results_dir: Path | None = None) -> list[Path]:
    return _shared.discover_figures(results_dir=results_dir or DEFAULT_RESULTS_DIR)


def load_all_datasets(results_dir: Path | None = None) -> DatasetBundle:
    return _shared.load_all_datasets(results_dir=results_dir or DEFAULT_RESULTS_DIR)


def save_custom_experiment_run(
    summary_df: pd.DataFrame,
    transitions_df: pd.DataFrame,
    config: dict[str, object],
    results_dir: Path | None = None,
) -> Path:
    return _shared.save_custom_experiment_run(
        summary_df=summary_df,
        transitions_df=transitions_df,
        config=config,
        results_dir=results_dir or DEFAULT_RESULTS_DIR,
    )


def discover_custom_runs(results_dir: Path | None = None) -> list[dict[str, object]]:
    return _shared.discover_custom_runs(results_dir=results_dir or DEFAULT_RESULTS_DIR)


__all__ = [
    "CUSTOM_RUNS_SUBDIR",
    "DATASET_SPECS",
    "DEFAULT_RESULTS_DIR",
    "DatasetBundle",
    "DatasetStatus",
    "ResearchMetadata",
    "clear_dataset_cache",
    "compute_research_metadata",
    "discover_custom_runs",
    "discover_figures",
    "load_all_datasets",
    "save_custom_experiment_run",
]
