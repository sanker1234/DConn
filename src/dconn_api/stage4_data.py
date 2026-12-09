"""Read-only Stage 4 dataset and figure registry for DConn API."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import math
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STAGE4_RESULTS_DIR = PROJECT_ROOT / "results" / "stage4"
STAGE4_FIGURES_DIR = STAGE4_RESULTS_DIR / "figures"

INTEGER_COLUMNS: frozenset[str] = frozenset({
    "node_count",
    "seed",
    "epoch",
    "num_messages",
    "previous_epoch",
    "current_epoch",
    "transitions",
    "seed_count",
    "candidate_edge_count",
    "target_edge_count",
    "true_positives",
    "false_positives",
    "false_negatives",
    "evaluated_child_events",
    "no_candidate_events",
    "unique_candidate_events",
    "ambiguous_events",
    "max_candidate_set_size",
    "max_candidate_set_size_max",
})


@dataclass(frozen=True)
class Stage4DatasetSpec:
    key: str
    filename: str
    label: str
    domain: str
    description: str


@dataclass(frozen=True)
class Stage4FigureSpec:
    filename: str
    title: str
    description: str


STAGE4_DATASET_SPECS: dict[str, Stage4DatasetSpec] = {
    "workload_correlation_transitions": Stage4DatasetSpec(
        key="workload_correlation_transitions",
        filename="workload_correlation_transitions.csv",
        label="Stage 4 Workload Transitions",
        domain="workload_correlation",
        description="Per-epoch-transition multi-message correlation metrics across B0-B3 (6,720 rows).",
    ),
    "workload_correlation_seed_means": Stage4DatasetSpec(
        key="workload_correlation_seed_means",
        filename="workload_correlation_seed_means.csv",
        label="Stage 4 Workload Seed Means",
        domain="workload_correlation",
        description="Per-seed mean multi-message correlation performance across transitions (1,680 rows).",
    ),
    "workload_correlation_summary": Stage4DatasetSpec(
        key="workload_correlation_summary",
        filename="workload_correlation_summary.csv",
        label="Stage 4 Workload Summary",
        domain="workload_correlation",
        description="5-seed aggregated stationary vs varying_sources correlation summary (336 rows).",
    ),
    "ttl_inference_runs": Stage4DatasetSpec(
        key="ttl_inference_runs",
        filename="ttl_inference_runs.csv",
        label="Stage 4 TTL Inference Runs",
        domain="ttl_inference",
        description="Per-run TTL-causality & deduplicated announcement-only graph inference rows (1,500 rows).",
    ),
    "ttl_inference_seed_means": Stage4DatasetSpec(
        key="ttl_inference_seed_means",
        filename="ttl_inference_seed_means.csv",
        label="Stage 4 TTL Inference Seed Means",
        domain="ttl_inference",
        description="Per-seed TTL-causality & announcement-only evaluation table (1,500 rows).",
    ),
    "ttl_inference_summary": Stage4DatasetSpec(
        key="ttl_inference_summary",
        filename="ttl_inference_summary.csv",
        label="Stage 4 TTL Inference Summary",
        domain="ttl_inference",
        description="5-seed aggregated two-target TTL-causality vs announcement-only summary (300 rows).",
    ),
}


STAGE4_FIGURE_SPECS: dict[str, Stage4FigureSpec] = {
    "attack_overview_b0_to_b3.png": Stage4FigureSpec(
        filename="attack_overview_b0_to_b3.png",
        title="Attack Effectiveness Across B0-B3 Overview",
        description=(
            "Compares direct ID matching, approximate message-aware correlation, announcement-only "
            "graph reconstruction, and unique-candidate TTL inference across B0-B3 (N=50, M=6, jitter=0.2)."
        ),
    ),
    "workload_correlation_by_size.png": Stage4FigureSpec(
        filename="workload_correlation_by_size.png",
        title="Multi-Message Correlation by Network Size & Regime",
        description=(
            "Contrasts stationary vs varying_sources multi-message correlation in B3 across 10, 50, "
            "and 100 nodes, explicitly identifying overlapping zero-jitter and high-jitter curves."
        ),
    ),
    "workload_tolerance_sensitivity.png": Stage4FigureSpec(
        filename="workload_tolerance_sensitivity.png",
        title="Message-Aware Timing Tolerance Sensitivity",
        description=(
            "Shows approximate message-aware F1 sensitivity across tolerances delta in {0.05, 0.25, 0.45} "
            "for jitter=0.0 vs jitter=0.2 across network scales in B3."
        ),
    ),
    "ttl_inference_targets_comparison.png": Stage4FigureSpec(
        filename="ttl_inference_targets_comparison.png",
        title="TTL-Causality Inference Across Separate Targets",
        description=(
            "Evaluates unique_candidate_only, ambiguity_bounded (K=2), and all_candidates separately against "
            "first-arrival forwarding links (Target 1) and full physical graph edges (Target 2) in B3."
        ),
    ),
    "ttl_ambiguity_diagnostics.png": Stage4FigureSpec(
        filename="ttl_ambiguity_diagnostics.png",
        title="Observer-Side Wavefront Ambiguity Diagnostics",
        description=(
            "Tracks mean candidate parent set size |P(v)| and unique-candidate event fraction across N=10, 50, "
            "100 nodes for M=1 vs M=6 messages and jitter=0.0 vs jitter=0.2."
        ),
    ),
}


def _to_json_cell(value: Any, *, integer_hint: bool = False) -> Any:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (bool, str)):
        return value
    if isinstance(value, (int,)):
        return int(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if integer_hint and value.is_integer():
            return int(value)
        return float(value)
    if hasattr(value, "item"):
        return _to_json_cell(value.item(), integer_hint=integer_hint)
    return value


def dataframe_to_json_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Serialize a DataFrame into JSON-compliant records with NaN/NA mapped to None."""
    if df.empty:
        return []
    columns = list(df.columns)
    int_flags = [col in INTEGER_COLUMNS for col in columns]
    rows: list[dict[str, Any]] = []
    for row_tuple in df.itertuples(index=False, name=None):
        rows.append(
            {
                col: _to_json_cell(val, integer_hint=is_int)
                for col, is_int, val in zip(columns, int_flags, row_tuple)
            }
        )
    return rows


def sanitize_json_value(value: Any) -> Any:
    """Recursively normalize arbitrary dict/list/scalar payloads for RFC 8259 JSON compliance."""
    if isinstance(value, dict):
        return {str(k): sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json_value(item) for item in value]
    return _to_json_cell(value, integer_hint=False)


_STAGE4_CACHE_MAX_ENTRIES = 16
_stage4_cache_lock = Lock()
# Cache key: (resolved_path_str, dataset_key, st_mtime_ns, st_size) -> DataFrame
_stage4_csv_cache: OrderedDict[tuple[str, str, int, int], pd.DataFrame] = OrderedDict()


def clear_stage4_dataset_cache() -> None:
    """Clear the cached Stage 4 CSV entries (primarily for tests)."""
    with _stage4_cache_lock:
        _stage4_csv_cache.clear()


def load_stage4_dataset_df(
    dataset_key: str,
    *,
    stage4_dir: Path | None = None,
) -> tuple[Stage4DatasetSpec, pd.DataFrame]:
    """Load one whitelisted Stage 4 CSV dataset with mtime/size-keyed read caching."""
    if dataset_key not in STAGE4_DATASET_SPECS:
        raise KeyError(dataset_key)
    spec = STAGE4_DATASET_SPECS[dataset_key]
    base_dir = stage4_dir if stage4_dir is not None else STAGE4_RESULTS_DIR
    csv_path = base_dir / spec.filename
    if not csv_path.is_file():
        raise FileNotFoundError(str(csv_path))

    resolved_path_str = str(csv_path.resolve())
    stat = csv_path.stat()
    cache_key = (resolved_path_str, dataset_key, int(stat.st_mtime_ns), int(stat.st_size))

    with _stage4_cache_lock:
        cached = _stage4_csv_cache.get(cache_key)
        if cached is not None:
            _stage4_csv_cache.move_to_end(cache_key)
            return spec, cached.copy(deep=True)

    df = pd.read_csv(csv_path)

    with _stage4_cache_lock:
        stale_keys = [
            k for k in _stage4_csv_cache if k[0] == resolved_path_str and k[1] == dataset_key and k != cache_key
        ]
        for sk in stale_keys:
            del _stage4_csv_cache[sk]
        _stage4_csv_cache[cache_key] = df.copy(deep=True)
        _stage4_csv_cache.move_to_end(cache_key)
        while len(_stage4_csv_cache) > _STAGE4_CACHE_MAX_ENTRIES:
            _stage4_csv_cache.popitem(last=False)

    return spec, df.copy(deep=True)


def extract_available_filters(df: pd.DataFrame) -> dict[str, list[Any]]:
    """Collect sorted distinct non-null filter choices from a Stage 4 DataFrame."""
    filter_cols = (
        "workload_regime",
        "scenario",
        "node_count",
        "attack",
        "attack_method",
        "inference_mode",
        "evaluation_target",
        "timing_jitter",
        "num_messages",
        "seed",
    )
    available: dict[str, list[Any]] = {}
    for col in filter_cols:
        if col not in df.columns:
            continue
        series = df[col].dropna()
        vals = sorted({_to_json_cell(v, integer_hint=col in INTEGER_COLUMNS) for v in series})
        available[col] = [v for v in vals if v is not None]
    return available


def list_stage4_dataset_catalog(
    *,
    stage4_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Return metadata and available filter values for all six Stage 4 datasets."""
    items: list[dict[str, Any]] = []
    for key, spec in STAGE4_DATASET_SPECS.items():
        _, df = load_stage4_dataset_df(key, stage4_dir=stage4_dir)
        items.append(
            {
                "dataset_key": spec.key,
                "filename": spec.filename,
                "label": spec.label,
                "domain": spec.domain,
                "description": spec.description,
                "row_count": int(len(df)),
                "columns": list(df.columns),
                "available_filters": extract_available_filters(df),
            }
        )
    return items


def query_stage4_dataset(
    dataset_key: str,
    *,
    scenario: str | None = None,
    node_count: int | None = None,
    workload_regime: str | None = None,
    attack: str | None = None,
    attack_method: str | None = None,
    inference_mode: str | None = None,
    evaluation_target: str | None = None,
    timing_jitter: float | None = None,
    num_messages: int | None = None,
    seed: int | None = None,
    stage4_dir: Path | None = None,
) -> dict[str, Any]:
    """Filter a Stage 4 dataset and serialize null-safe JSON records."""
    spec, df = load_stage4_dataset_df(dataset_key, stage4_dir=stage4_dir)
    total_rows = int(len(df))
    available_filters = extract_available_filters(df)

    filtered = df
    if scenario is not None and "scenario" in filtered.columns:
        filtered = filtered[filtered["scenario"] == scenario]
    if node_count is not None and "node_count" in filtered.columns:
        filtered = filtered[filtered["node_count"] == node_count]
    if workload_regime is not None and "workload_regime" in filtered.columns:
        filtered = filtered[filtered["workload_regime"] == workload_regime]
    if attack is not None:
        if "attack" in filtered.columns:
            filtered = filtered[filtered["attack"] == attack]
        elif "attack_method" in filtered.columns and attack_method is None:
            filtered = filtered[filtered["attack_method"] == attack]
    if attack_method is not None and "attack_method" in filtered.columns:
        filtered = filtered[filtered["attack_method"] == attack_method]
    if inference_mode is not None and "inference_mode" in filtered.columns:
        filtered = filtered[filtered["inference_mode"] == inference_mode]
    if evaluation_target is not None and "evaluation_target" in filtered.columns:
        filtered = filtered[filtered["evaluation_target"] == evaluation_target]
    if timing_jitter is not None and "timing_jitter" in filtered.columns:
        filtered = filtered[filtered["timing_jitter"].sub(timing_jitter).abs() < 1e-9]
    if num_messages is not None and "num_messages" in filtered.columns:
        filtered = filtered[filtered["num_messages"] == num_messages]
    if seed is not None and "seed" in filtered.columns:
        filtered = filtered[filtered["seed"] == seed]

    rows = dataframe_to_json_records(filtered)
    return {
        "dataset_key": spec.key,
        "domain": spec.domain,
        "filename": spec.filename,
        "label": spec.label,
        "columns": list(df.columns),
        "total_rows": total_rows,
        "filtered_rows": len(rows),
        "available_filters": available_filters,
        "rows": rows,
    }


def list_stage4_figures(*, figures_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return metadata for the five whitelisted Stage 4 PNG figures."""
    base = (figures_dir if figures_dir is not None else STAGE4_FIGURES_DIR).resolve()
    items: list[dict[str, Any]] = []
    for spec in STAGE4_FIGURE_SPECS.values():
        path = base / spec.filename
        if not path.is_file():
            raise FileNotFoundError(str(path))
        items.append(
            {
                "filename": spec.filename,
                "title": spec.title,
                "description": spec.description,
                "url": f"/api/v1/stage4/figures/{spec.filename}",
                "size_bytes": int(path.stat().st_size),
            }
        )
    return items


def resolve_stage4_figure_path(
    filename: str,
    *,
    figures_dir: Path | None = None,
) -> Path:
    """Strictly resolve a whitelisted Stage 4 PNG path and block traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Invalid Stage 4 figure filename")
    if filename not in STAGE4_FIGURE_SPECS:
        raise KeyError(filename)

    base = (figures_dir if figures_dir is not None else STAGE4_FIGURES_DIR).resolve()
    candidate = (base / filename).resolve()
    if candidate.parent != base or not candidate.is_file():
        raise FileNotFoundError(filename)
    return candidate
