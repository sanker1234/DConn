"""Dynamic CSV loading, schema validation, and custom run persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import json

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"
CUSTOM_RUNS_SUBDIR = Path("processed") / "custom_runs"

DATASET_SPECS: dict[str, dict[str, object]] = {
    "correlation_transitions": {
        "filename": "correlation_study_transitions.csv",
        "label": "Correlation transitions",
        "required_columns": {
            "scenario",
            "node_count",
            "seed",
            "timing_jitter",
            "previous_epoch",
            "current_epoch",
            "attack",
            "precision",
            "recall",
            "f1_score",
        },
        "numeric_columns": {
            "node_count",
            "seed",
            "timing_jitter",
            "previous_epoch",
            "current_epoch",
            "precision",
            "recall",
            "f1_score",
        },
    },
    "correlation_seed_means": {
        "filename": "correlation_study_seed_means.csv",
        "label": "Correlation per-seed means",
        "required_columns": {
            "scenario",
            "node_count",
            "seed",
            "timing_jitter",
            "attack",
            "precision",
            "recall",
            "f1_score",
            "transitions",
        },
        "numeric_columns": {
            "node_count",
            "seed",
            "timing_jitter",
            "precision",
            "recall",
            "f1_score",
            "transitions",
        },
    },
    "correlation_summary": {
        "filename": "correlation_study_summary.csv",
        "label": "Correlation summary",
        "required_columns": {
            "scenario",
            "node_count",
            "timing_jitter",
            "attack",
            "precision_mean",
            "precision_std",
            "recall_mean",
            "recall_std",
            "f1_mean",
            "f1_std",
            "seed_count",
        },
        "numeric_columns": {
            "node_count",
            "timing_jitter",
            "precision_mean",
            "precision_std",
            "recall_mean",
            "recall_std",
            "f1_mean",
            "f1_std",
            "seed_count",
        },
    },
    "graph_runs": {
        "filename": "graph_reconstruction_study_runs.csv",
        "label": "Graph reconstruction runs",
        "required_columns": {
            "scenario",
            "node_count",
            "seed",
            "epoch",
            "attack",
            "true_positives",
            "false_positives",
            "false_negatives",
            "precision",
            "recall",
            "f1_score",
            "jaccard",
            "inferred_edges",
            "ground_truth_edges",
        },
        "numeric_columns": {
            "node_count",
            "seed",
            "epoch",
            "true_positives",
            "false_positives",
            "false_negatives",
            "precision",
            "recall",
            "f1_score",
            "jaccard",
            "inferred_edges",
            "ground_truth_edges",
        },
    },
    "graph_summary": {
        "filename": "graph_reconstruction_study_summary.csv",
        "label": "Graph reconstruction summary",
        "required_columns": {
            "scenario",
            "node_count",
            "attack",
            "precision_mean",
            "precision_std",
            "recall_mean",
            "recall_std",
            "f1_mean",
            "f1_std",
            "jaccard_mean",
            "jaccard_std",
            "seed_count",
        },
        "numeric_columns": {
            "node_count",
            "precision_mean",
            "precision_std",
            "recall_mean",
            "recall_std",
            "f1_mean",
            "f1_std",
            "jaccard_mean",
            "jaccard_std",
            "seed_count",
        },
    },
}


@dataclass(frozen=True)
class DatasetStatus:
    """Validation and availability status for one dataset CSV."""

    key: str
    label: str
    path: Path
    exists: bool
    valid: bool
    row_count: int
    columns: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class DatasetBundle:
    """Container holding all validated research datasets and figure paths."""

    results_dir: Path
    correlation_transitions: pd.DataFrame
    correlation_seed_means: pd.DataFrame
    correlation_summary: pd.DataFrame
    graph_runs: pd.DataFrame
    graph_summary: pd.DataFrame
    statuses: dict[str, DatasetStatus]
    figures: list[Path]

    @property
    def all_valid(self) -> bool:
        return all(status.valid for status in self.statuses.values())

    @property
    def valid_count(self) -> int:
        return sum(1 for status in self.statuses.values() if status.valid)

    @property
    def total_count(self) -> int:
        return len(self.statuses)


@dataclass(frozen=True)
class ResearchMetadata:
    """Dynamically computed experiment inventory across loaded datasets."""

    node_counts: list[int]
    max_node_count: int | None
    scenarios: list[str]
    seeds: list[int]
    epochs: list[int]
    epoch_transitions: list[str]
    timing_jitters: list[float]
    correlation_attacks: list[str]
    graph_attacks: list[str]
    all_attacks: list[str]
    figure_count: int
    total_records: int
    correlation_record_count: int
    graph_record_count: int


def _load_single_csv(
    results_dir: Path,
    key: str,
) -> tuple[pd.DataFrame, DatasetStatus]:
    """Load and validate a single dataset against DATASET_SPECS."""
    spec = DATASET_SPECS[key]
    filename = str(spec["filename"])
    label = str(spec["label"])
    required_cols: set[str] = set(spec["required_columns"])  # type: ignore[arg-type]
    numeric_cols: set[str] = set(spec["numeric_columns"])  # type: ignore[arg-type]
    path = results_dir / filename

    if not path.exists():
        return pd.DataFrame(), DatasetStatus(
            key=key,
            label=label,
            path=path,
            exists=False,
            valid=False,
            row_count=0,
            error=f"File not found: {path.name}",
        )

    try:
        df = pd.read_csv(path)
    except Exception as exc:
        return pd.DataFrame(), DatasetStatus(
            key=key,
            label=label,
            path=path,
            exists=True,
            valid=False,
            row_count=0,
            error=f"Failed to parse CSV: {exc}",
        )

    missing = sorted(required_cols - set(df.columns))
    if missing:
        return pd.DataFrame(), DatasetStatus(
            key=key,
            label=label,
            path=path,
            exists=True,
            valid=False,
            row_count=len(df),
            columns=list(df.columns),
            missing_columns=missing,
            error=f"Missing required columns: {', '.join(missing)}",
        )

    if df.empty:
        return df, DatasetStatus(
            key=key,
            label=label,
            path=path,
            exists=True,
            valid=False,
            row_count=0,
            columns=list(df.columns),
            error="Dataset contains 0 rows.",
        )

    try:
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors="raise")
        df["scenario"] = df["scenario"].astype(str)
        df["attack"] = df["attack"].astype(str)
    except Exception as exc:
        return pd.DataFrame(), DatasetStatus(
            key=key,
            label=label,
            path=path,
            exists=True,
            valid=False,
            row_count=len(df),
            columns=list(df.columns),
            error=f"Invalid column types: {exc}",
        )

    return df, DatasetStatus(
        key=key,
        label=label,
        path=path,
        exists=True,
        valid=True,
        row_count=len(df),
        columns=list(df.columns),
    )


def discover_figures(results_dir: Path | None = None) -> list[Path]:
    """List generated figure images under results/figures/ sorted by name."""
    base = results_dir or DEFAULT_RESULTS_DIR
    figures_dir = base / "figures"
    if not figures_dir.exists():
        return []
    supported_suffixes = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
    return sorted(
        p for p in figures_dir.iterdir()
        if p.is_file() and p.suffix.lower() in supported_suffixes
    )


def load_all_datasets(results_dir: Path | None = None) -> DatasetBundle:
    """Load and validate all five canonical DConn CSV datasets."""
    base = results_dir or DEFAULT_RESULTS_DIR
    frames: dict[str, pd.DataFrame] = {}
    statuses: dict[str, DatasetStatus] = {}

    for key in DATASET_SPECS:
        df, status = _load_single_csv(base, key)
        frames[key] = df
        statuses[key] = status

    return DatasetBundle(
        results_dir=base,
        correlation_transitions=frames["correlation_transitions"],
        correlation_seed_means=frames["correlation_seed_means"],
        correlation_summary=frames["correlation_summary"],
        graph_runs=frames["graph_runs"],
        graph_summary=frames["graph_summary"],
        statuses=statuses,
        figures=discover_figures(base),
    )


def compute_research_metadata(bundle: DatasetBundle) -> ResearchMetadata:
    """Derive all study counts, dimensions, and labels strictly from loaded data."""
    node_set: set[int] = set()
    scenario_set: set[str] = set()
    seed_set: set[int] = set()
    epoch_set: set[int] = set()
    transition_labels: list[str] = []
    jitter_set: set[float] = set()
    corr_attacks: list[str] = []
    graph_attacks: list[str] = []

    for df in (
        bundle.correlation_summary,
        bundle.correlation_seed_means,
        bundle.correlation_transitions,
        bundle.graph_runs,
        bundle.graph_summary,
    ):
        if df.empty:
            continue
        if "node_count" in df.columns:
            node_set.update(int(x) for x in df["node_count"].dropna().unique())
        if "scenario" in df.columns:
            scenario_set.update(str(x) for x in df["scenario"].dropna().unique())
        if "seed" in df.columns:
            seed_set.update(int(x) for x in df["seed"].dropna().unique())
        if "timing_jitter" in df.columns:
            jitter_set.update(round(float(x), 6) for x in df["timing_jitter"].dropna().unique())

    if not bundle.correlation_transitions.empty:
        tdf = bundle.correlation_transitions
        epoch_set.update(int(x) for x in tdf["previous_epoch"].dropna().unique())
        epoch_set.update(int(x) for x in tdf["current_epoch"].dropna().unique())
        pairs = (
            tdf[["previous_epoch", "current_epoch"]]
            .drop_duplicates()
            .sort_values(["previous_epoch", "current_epoch"])
        )
        transition_labels = [
            f"{int(row.previous_epoch)} -> {int(row.current_epoch)}"
            for row in pairs.itertuples(index=False)
        ]

    if not bundle.graph_runs.empty and "epoch" in bundle.graph_runs.columns:
        epoch_set.update(int(x) for x in bundle.graph_runs["epoch"].dropna().unique())

    if not bundle.correlation_summary.empty:
        corr_attacks = list(
            dict.fromkeys(bundle.correlation_summary["attack"].dropna().astype(str).tolist())
        )
    elif not bundle.correlation_transitions.empty:
        corr_attacks = list(
            dict.fromkeys(bundle.correlation_transitions["attack"].dropna().astype(str).tolist())
        )

    if not bundle.graph_summary.empty:
        graph_attacks = list(
            dict.fromkeys(bundle.graph_summary["attack"].dropna().astype(str).tolist())
        )
    elif not bundle.graph_runs.empty:
        graph_attacks = list(
            dict.fromkeys(bundle.graph_runs["attack"].dropna().astype(str).tolist())
        )

    all_attacks = list(dict.fromkeys([*corr_attacks, *graph_attacks]))

    ordered_scenarios = sorted(scenario_set)
    node_counts = sorted(node_set)
    seeds = sorted(seed_set)
    epochs = sorted(epoch_set)
    jitters = sorted(jitter_set)

    corr_records = (
        len(bundle.correlation_transitions)
        + len(bundle.correlation_seed_means)
        + len(bundle.correlation_summary)
    )
    graph_records = len(bundle.graph_runs) + len(bundle.graph_summary)

    return ResearchMetadata(
        node_counts=node_counts,
        max_node_count=max(node_counts) if node_counts else None,
        scenarios=ordered_scenarios,
        seeds=seeds,
        epochs=epochs,
        epoch_transitions=transition_labels,
        timing_jitters=jitters,
        correlation_attacks=corr_attacks,
        graph_attacks=graph_attacks,
        all_attacks=all_attacks,
        figure_count=len(bundle.figures),
        total_records=corr_records + graph_records,
        correlation_record_count=corr_records,
        graph_record_count=graph_records,
    )


def save_custom_experiment_run(
    summary_df: pd.DataFrame,
    transitions_df: pd.DataFrame,
    config: dict[str, object],
    results_dir: Path | None = None,
) -> Path:
    """Save an interactive simulation run into results/processed/custom_runs/ without touching canonical CSVs."""
    base = results_dir or DEFAULT_RESULTS_DIR
    custom_dir = base / CUSTOM_RUNS_SUBDIR
    custom_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"custom_correlation_{timestamp}"
    run_dir = custom_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    summary_df.to_csv(run_dir / "summary.csv", index=False)
    transitions_df.to_csv(run_dir / "transitions.csv", index=False)
    with (run_dir / "metadata.json").open("w", encoding="utf-8") as handle:
        json.dump({"run_id": run_id, "created_utc": timestamp, **config}, handle, indent=2)

    return run_dir


def discover_custom_runs(results_dir: Path | None = None) -> list[dict[str, object]]:
    """Return metadata records for previously saved custom simulation runs."""
    base = results_dir or DEFAULT_RESULTS_DIR
    custom_dir = base / CUSTOM_RUNS_SUBDIR
    if not custom_dir.exists():
        return []

    runs: list[dict[str, object]] = []
    for entry in sorted(custom_dir.iterdir(), reverse=True):
        if not entry.is_dir():
            continue
        meta_path = entry / "metadata.json"
        summary_path = entry / "summary.csv"
        transitions_path = entry / "transitions.csv"
        if not (meta_path.exists() and summary_path.exists() and transitions_path.exists()):
            continue
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            metadata["path"] = entry
            runs.append(metadata)
        except Exception:
            continue
    return runs
