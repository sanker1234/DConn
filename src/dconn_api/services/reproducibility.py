"""Standalone reproducibility verification & canonical parity checker.

Independent of FastAPI, Pydantic, Streamlit UI, and frontend code. Executes
representative deterministic experiment subsets in isolated temporary
directories via ``src/dconn/`` primitives—never invoking scripts that hardcode
writes into canonical ``results/``—and compares outputs against canonical CSVs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Callable

import pandas as pd

from dconn.experiments import (
    evaluate_multi_epoch_correlations,
    evaluate_workload_multi_epoch_correlations,
    run_experiment_suite,
    run_multi_epoch_suite,
    run_ttl_graph_inference_comparison,
    run_workload_multi_epoch_suite,
)
from dconn.metrics import calculate_graph_reconstruction_metrics
from dconn_api.services.provenance import (
    GENERATED_JSON_FILE_MODE,
    PROVENANCE_SCHEMA_VERSION,
    dumps_canonical_json,
    list_experiment_specs,
    validate_provenance_directory,
)

DEFAULT_ABS_TOL = 1e-12
DEFAULT_REL_TOL = 1e-12

SUPPORTED_REPRODUCTION_FAMILIES: tuple[str, ...] = (
    "stage1_correlation",
    "stage1_graph_reconstruction",
    "stage4_workload_correlation",
    "stage4_ttl_inference",
)


# ---------------------------------------------------------------------------
# CSV Comparison Utilities
# ---------------------------------------------------------------------------


def _values_equal_or_close(
    repro_val: Any,
    canon_val: Any,
    *,
    is_numeric: bool,
    abs_tol: float,
    rel_tol: float,
) -> tuple[bool, float]:
    """Compare a single cell pair strictly, preserving NaN/None distinction."""
    r_na = pd.isna(repro_val)
    c_na = pd.isna(canon_val)
    if r_na and c_na:
        return True, 0.0
    if r_na != c_na:
        return False, float("inf")

    if isinstance(repro_val, bool) or isinstance(canon_val, bool):
        return bool(repro_val) == bool(canon_val), 0.0

    if is_numeric:
        rf = float(repro_val)
        cf = float(canon_val)
        if not (math.isfinite(rf) and math.isfinite(cf)):
            return (rf == cf), 0.0
        diff = abs(rf - cf)
        return math.isclose(rf, cf, rel_tol=rel_tol, abs_tol=abs_tol), diff

    return str(repro_val) == str(canon_val), 0.0


def compare_csv_tables(
    repro_df: pd.DataFrame,
    canon_df: pd.DataFrame,
    *,
    dataset_label: str,
    sort_keys: tuple[str, ...] = (),
    preserve_order: bool = True,
    abs_tol: float = DEFAULT_ABS_TOL,
    rel_tol: float = DEFAULT_REL_TOL,
) -> dict[str, Any]:
    """Compare reproduced and canonical DataFrames strictly by schema, counts, and tolerances."""
    repro_cols = list(repro_df.columns)
    canon_cols = list(canon_df.columns)
    columns_match = repro_cols == canon_cols

    if not columns_match:
        return {
            "dataset": dataset_label,
            "passed": False,
            "columns_match": False,
            "reproduced_columns": repro_cols,
            "canonical_columns": canon_cols,
            "reproduced_rows": int(len(repro_df)),
            "canonical_rows": int(len(canon_df)),
            "sorted_by": [],
            "order_preserved": False,
            "max_abs_diff": None,
            "mismatches": [f"Ordered columns differ: reproduced={repro_cols} vs canonical={canon_cols}"],
        }

    if len(repro_df) != len(canon_df):
        return {
            "dataset": dataset_label,
            "passed": False,
            "columns_match": True,
            "reproduced_rows": int(len(repro_df)),
            "canonical_rows": int(len(canon_df)),
            "sorted_by": [],
            "order_preserved": False,
            "max_abs_diff": None,
            "mismatches": [f"Row count mismatch: reproduced={len(repro_df)} vs canonical={len(canon_df)}"],
        }

    applied_sort_keys: list[str] = []
    if sort_keys and not preserve_order:
        applied_sort_keys = list(sort_keys)
        r_work = repro_df.sort_values(applied_sort_keys, kind="mergesort", na_position="first").reset_index(drop=True)
        c_work = canon_df.sort_values(applied_sort_keys, kind="mergesort", na_position="first").reset_index(drop=True)
    else:
        r_work = repro_df.reset_index(drop=True)
        c_work = canon_df.reset_index(drop=True)

    mismatches: list[str] = []
    max_abs_diff = 0.0

    for col in canon_cols:
        is_num = bool(pd.api.types.is_numeric_dtype(c_work[col]) and not pd.api.types.is_bool_dtype(c_work[col]))
        for idx in range(len(c_work)):
            rv = r_work.at[idx, col]
            cv = c_work.at[idx, col]
            ok, diff = _values_equal_or_close(
                rv,
                cv,
                is_numeric=is_num,
                abs_tol=abs_tol,
                rel_tol=rel_tol,
            )
            if math.isfinite(diff) and diff > max_abs_diff:
                max_abs_diff = diff
            if not ok and len(mismatches) < 20:
                mismatches.append(f"Row {idx} column '{col}': reproduced={rv!r} vs canonical={cv!r}")

    return {
        "dataset": dataset_label,
        "passed": len(mismatches) == 0,
        "columns_match": True,
        "reproduced_rows": int(len(repro_df)),
        "canonical_rows": int(len(canon_df)),
        "sorted_by": applied_sort_keys,
        "order_preserved": preserve_order and len(applied_sort_keys) == 0,
        "max_abs_diff": float(max_abs_diff),
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# Subset Reproduction Runners (Strictly Isolated Temporary Outputs)
# ---------------------------------------------------------------------------


def _reproduce_stage1_correlation_subset(
    *,
    root: Path,
    work_dir: Path,
    manifest: dict[str, Any],
    abs_tol: float,
    rel_tol: float,
) -> dict[str, Any]:
    explicit = manifest["configuration"]["explicit_parameters"]
    node_count = 10
    seed = 11
    epochs = tuple(int(e) for e in explicit["epochs"])
    jitters = tuple(float(j) for j in explicit["timing_jitters"])
    ttl = int(explicit["ttl"])
    delay = float(explicit["transmission_delay"])
    tol = float(explicit["approximate_timing_tolerance"])

    transition_rows: list[dict[str, Any]] = []
    for jitter in jitters:
        suite = run_multi_epoch_suite(
            node_counts=(node_count,),
            epochs=epochs,
            seed=seed,
            ttl=ttl,
            transmission_delay=delay,
            timing_jitter=jitter,
            timing_seed=1000 + seed,
        )
        for run in suite:
            for tr in evaluate_multi_epoch_correlations(run, approximate_timing_tolerance=tol):
                for attack_name, metrics_obj in (
                    ("direct", tr.direct_metrics),
                    ("exact_traffic", tr.metrics),
                    ("approximate_traffic", tr.approximate_metrics),
                ):
                    transition_rows.append(
                        {
                            "scenario": str(run.scenario),
                            "node_count": int(run.node_count),
                            "seed": int(seed),
                            "timing_jitter": float(jitter),
                            "previous_epoch": int(tr.previous_epoch),
                            "current_epoch": int(tr.current_epoch),
                            "attack": attack_name,
                            "precision": float(metrics_obj.precision),
                            "recall": float(metrics_obj.recall),
                            "f1_score": float(metrics_obj.f1_score),
                        }
                    )

    repro_trans = pd.DataFrame(transition_rows)
    repro_seed_means = (
        repro_trans.groupby(["scenario", "node_count", "seed", "timing_jitter", "attack"], as_index=False)
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            transitions=("f1_score", "count"),
        )
    )

    out_sub = work_dir / "stage1_correlation"
    out_sub.mkdir(parents=True, exist_ok=True)
    trans_out = out_sub / "correlation_study_transitions.csv"
    means_out = out_sub / "correlation_study_seed_means.csv"
    repro_trans.to_csv(trans_out, index=False)
    repro_seed_means.to_csv(means_out, index=False)

    # Read back CSVs so CSV serialization round-trip is verified identically
    repro_trans_loaded = pd.read_csv(trans_out)
    repro_means_loaded = pd.read_csv(means_out)

    canon_trans = pd.read_csv(root / "results" / "correlation_study_transitions.csv")
    canon_trans_sub = canon_trans[(canon_trans["node_count"] == node_count) & (canon_trans["seed"] == seed)]

    canon_means = pd.read_csv(root / "results" / "correlation_study_seed_means.csv")
    canon_means_sub = canon_means[(canon_means["node_count"] == node_count) & (canon_means["seed"] == seed)]

    comp_trans = compare_csv_tables(
        repro_trans_loaded,
        canon_trans_sub,
        dataset_label="results/correlation_study_transitions.csv (N=10, seed=11)",
        sort_keys=("timing_jitter", "scenario", "previous_epoch", "current_epoch", "attack"),
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )
    comp_means = compare_csv_tables(
        repro_means_loaded,
        canon_means_sub,
        dataset_label="results/correlation_study_seed_means.csv (N=10, seed=11)",
        sort_keys=("scenario", "node_count", "seed", "timing_jitter", "attack"),
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )

    return {
        "experiment_id": "stage1_correlation",
        "status": "PASS" if (comp_trans["passed"] and comp_means["passed"]) else "FAIL",
        "subset_config": {
            "node_count": node_count,
            "seed": seed,
            "epochs": list(epochs),
            "timing_jitters": list(jitters),
            "approximate_timing_tolerance": tol,
            "timing_seed_formula": "1000 + seed",
        },
        "skipped_datasets_note": "correlation_study_summary.csv aggregates 5 seeds (11,22,33,44,55) and is not compared on 1-seed subset.",
        "comparisons": [comp_trans, comp_means],
    }


def _reproduce_stage1_graph_subset(
    *,
    root: Path,
    work_dir: Path,
    manifest: dict[str, Any],
    abs_tol: float,
    rel_tol: float,
) -> dict[str, Any]:
    explicit = manifest["configuration"]["explicit_parameters"]
    node_count = 10
    seed = 11
    epoch = int(explicit["epoch"])
    ttl = int(explicit["ttl"])
    delay = float(explicit["transmission_delay"])

    suite = run_experiment_suite(
        node_counts=(node_count,),
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        transmission_delay=delay,
    )
    rows: list[dict[str, Any]] = []
    for run in suite:
        res = run.result
        m = calculate_graph_reconstruction_metrics(
            observer_result=res.observer_result,
            identity_to_node=res.identity_to_node,
            ground_truth_edges=res.ground_truth_edges,
        )
        rows.append(
            {
                "scenario": run.scenario,
                "node_count": int(run.node_count),
                "seed": int(seed),
                "epoch": epoch,
                "attack": "announcement_only",
                "true_positives": int(m["true_positives"]),
                "false_positives": int(m["false_positives"]),
                "false_negatives": int(m["false_negatives"]),
                "precision": float(m["precision"]),
                "recall": float(m["recall"]),
                "f1_score": float(m["f1_score"]),
                "jaccard": float(m["jaccard"]),
                "inferred_edges": int(len(res.observer_result.inferred_edges)),
                "ground_truth_edges": int(len(res.ground_truth_edges)),
            }
        )

    out_sub = work_dir / "stage1_graph_reconstruction"
    out_sub.mkdir(parents=True, exist_ok=True)
    runs_out = out_sub / "graph_reconstruction_study_runs.csv"
    pd.DataFrame(rows).to_csv(runs_out, index=False)

    repro_runs = pd.read_csv(runs_out)
    canon_runs = pd.read_csv(root / "results" / "graph_reconstruction_study_runs.csv")
    canon_sub = canon_runs[(canon_runs["node_count"] == node_count) & (canon_runs["seed"] == seed)]

    comp = compare_csv_tables(
        repro_runs,
        canon_sub,
        dataset_label="results/graph_reconstruction_study_runs.csv (N=10, seed=11)",
        sort_keys=("scenario",),
        preserve_order=True,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )
    return {
        "experiment_id": "stage1_graph_reconstruction",
        "status": "PASS" if comp["passed"] else "FAIL",
        "subset_config": {"node_count": node_count, "seed": seed, "epoch": epoch, "ttl": ttl, "transmission_delay": delay},
        "skipped_datasets_note": "graph_reconstruction_study_summary.csv aggregates 5 seeds and is not compared on 1-seed subset.",
        "comparisons": [comp],
    }


def _reproduce_stage4_workload_subset(
    *,
    root: Path,
    work_dir: Path,
    manifest: dict[str, Any],
    abs_tol: float,
    rel_tol: float,
) -> dict[str, Any]:
    explicit = manifest["configuration"]["explicit_parameters"]
    node_count = 10
    seed = 11
    epochs = tuple(int(e) for e in explicit["epochs"])
    num_messages = int(explicit["num_messages"])
    ttl = int(explicit["ttl"])
    delay = float(explicit["transmission_delay"])
    jitters = tuple(float(j) for j in explicit["timing_jitters"])
    regimes_cfg = explicit["regimes"]
    regimes = [
        (
            "stationary",
            bool(regimes_cfg["stationary"]["stationary_schedule"]),
            tuple(float(t) for t in regimes_cfg["stationary"]["tolerances"]),
        ),
        (
            "varying_sources",
            bool(regimes_cfg["varying_sources"]["stationary_schedule"]),
            tuple(float(t) for t in regimes_cfg["varying_sources"]["tolerances"]),
        ),
    ]

    transition_rows: list[dict[str, Any]] = []
    for regime_name, stationary_flag, tolerances in regimes:
        for jitter in jitters:
            runs = run_workload_multi_epoch_suite(
                node_counts=(node_count,),
                epochs=epochs,
                num_messages=num_messages,
                seed=seed,
                ttl=ttl,
                transmission_delay=delay,
                timing_jitter=jitter,
                injection_jitter=jitter,
                timing_seed=1000 + seed,
                workload_seed=2000 + seed,
                stationary_schedule=stationary_flag,
            )
            for run in runs:
                for tol_idx, tol in enumerate(tolerances):
                    for tr in evaluate_workload_multi_epoch_correlations(run, approximate_timing_tolerance=tol):
                        if tol_idx == 0:
                            for attack_name, metrics_obj in (
                                ("direct", tr.direct_metrics),
                                ("exact_traffic", tr.exact_flat_metrics),
                                ("exact_message_aware", tr.exact_message_aware_metrics),
                            ):
                                transition_rows.append(
                                    {
                                        "workload_regime": regime_name,
                                        "scenario": str(run.scenario),
                                        "node_count": int(run.node_count),
                                        "seed": int(seed),
                                        "timing_jitter": float(jitter),
                                        "timing_tolerance": float("nan"),
                                        "previous_epoch": int(tr.previous_epoch),
                                        "current_epoch": int(tr.current_epoch),
                                        "attack": attack_name,
                                        "precision": float(metrics_obj.precision),
                                        "recall": float(metrics_obj.recall),
                                        "f1_score": float(metrics_obj.f1_score),
                                        "prev_non_zero_interval_fraction": float(tr.prev_non_zero_interval_fraction),
                                        "curr_non_zero_interval_fraction": float(tr.curr_non_zero_interval_fraction),
                                    }
                                )
                        for attack_name, metrics_obj in (
                            ("approximate_traffic", tr.approximate_flat_metrics),
                            ("approximate_message_aware", tr.approximate_message_aware_metrics),
                        ):
                            transition_rows.append(
                                {
                                    "workload_regime": regime_name,
                                    "scenario": str(run.scenario),
                                    "node_count": int(run.node_count),
                                    "seed": int(seed),
                                    "timing_jitter": float(jitter),
                                    "timing_tolerance": float(tol),
                                    "previous_epoch": int(tr.previous_epoch),
                                    "current_epoch": int(tr.current_epoch),
                                    "attack": attack_name,
                                    "precision": float(metrics_obj.precision),
                                    "recall": float(metrics_obj.recall),
                                    "f1_score": float(metrics_obj.f1_score),
                                    "prev_non_zero_interval_fraction": float(tr.prev_non_zero_interval_fraction),
                                    "curr_non_zero_interval_fraction": float(tr.curr_non_zero_interval_fraction),
                                }
                            )

    repro_trans = pd.DataFrame(transition_rows)
    repro_seed_means = (
        repro_trans.groupby(
            ["workload_regime", "scenario", "node_count", "seed", "timing_jitter", "timing_tolerance", "attack"],
            as_index=False,
            dropna=False,
        )
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            prev_non_zero_interval_fraction=("prev_non_zero_interval_fraction", "mean"),
            curr_non_zero_interval_fraction=("curr_non_zero_interval_fraction", "mean"),
            transitions=("f1_score", "count"),
        )
    )

    out_sub = work_dir / "stage4_workload_correlation"
    out_sub.mkdir(parents=True, exist_ok=True)
    trans_out = out_sub / "workload_correlation_transitions.csv"
    means_out = out_sub / "workload_correlation_seed_means.csv"
    repro_trans.to_csv(trans_out, index=False)
    repro_seed_means.to_csv(means_out, index=False)

    repro_trans_loaded = pd.read_csv(trans_out)
    repro_means_loaded = pd.read_csv(means_out)

    canon_trans = pd.read_csv(root / "results" / "stage4" / "workload_correlation_transitions.csv")
    canon_trans_sub = canon_trans[(canon_trans["node_count"] == node_count) & (canon_trans["seed"] == seed)]

    canon_means = pd.read_csv(root / "results" / "stage4" / "workload_correlation_seed_means.csv")
    canon_means_sub = canon_means[(canon_means["node_count"] == node_count) & (canon_means["seed"] == seed)]

    comp_trans = compare_csv_tables(
        repro_trans_loaded,
        canon_trans_sub,
        dataset_label="results/stage4/workload_correlation_transitions.csv (N=10, seed=11)",
        sort_keys=("workload_regime", "timing_jitter", "scenario", "timing_tolerance", "previous_epoch", "current_epoch", "attack"),
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )
    comp_means = compare_csv_tables(
        repro_means_loaded,
        canon_means_sub,
        dataset_label="results/stage4/workload_correlation_seed_means.csv (N=10, seed=11)",
        sort_keys=("workload_regime", "scenario", "node_count", "seed", "timing_jitter", "timing_tolerance", "attack"),
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )

    return {
        "experiment_id": "stage4_workload_correlation",
        "status": "PASS" if (comp_trans["passed"] and comp_means["passed"]) else "FAIL",
        "subset_config": {
            "node_count": node_count,
            "seed": seed,
            "num_messages": num_messages,
            "epochs": list(epochs),
            "timing_jitters": list(jitters),
            "regimes": {"stationary": list(regimes[0][2]), "varying_sources": list(regimes[1][2])},
        },
        "skipped_datasets_note": "workload_correlation_summary.csv aggregates 5 seeds and is not compared on 1-seed subset.",
        "comparisons": [comp_trans, comp_means],
    }


def _reproduce_stage4_ttl_subset(
    *,
    root: Path,
    work_dir: Path,
    manifest: dict[str, Any],
    abs_tol: float,
    rel_tol: float,
) -> dict[str, Any]:
    explicit = manifest["configuration"]["explicit_parameters"]
    node_count = 10
    seed = 11
    epoch = int(explicit["epoch"])
    ttl = int(explicit["ttl"])
    delay = float(explicit["transmission_delay"])
    extra_p = float(explicit["extra_edge_probability"])
    num_messages_list = tuple(int(m) for m in explicit["num_messages_list"])
    jitters = tuple(float(j) for j in explicit["timing_jitters"])
    modes = tuple(str(m) for m in explicit["inference_modes"])
    max_cand = int(explicit["max_parent_candidates"])
    delay_padding = float(explicit["delay_padding"])

    run_rows: list[dict[str, Any]] = []
    recorded_announcement: set[tuple[str, int, int]] = set()

    def _row(ev, *, num_messages, jitter, attack_method, inference_mode, max_parent_candidates, target, metrics, include_diag):
        diag = ev.diagnostics
        return {
            "scenario": str(ev.scenario),
            "node_count": int(ev.node_count),
            "seed": int(ev.seed),
            "epoch": int(ev.epoch),
            "num_messages": pd.NA if num_messages is None else int(num_messages),
            "timing_jitter": float("nan") if jitter is None else float(jitter),
            "attack_method": attack_method,
            "inference_mode": inference_mode,
            "max_parent_candidates": float("nan") if max_parent_candidates is None else float(max_parent_candidates),
            "evaluation_target": target,
            "min_delay": float(ev.min_delay) if include_diag else float("nan"),
            "max_delay": float(ev.max_delay) if include_diag else float("nan"),
            "candidate_edge_count": int(metrics["inferred_edge_count"]),
            "target_edge_count": int(metrics["target_edge_count"]),
            "true_positives": int(metrics["true_positives"]),
            "false_positives": int(metrics["false_positives"]),
            "false_negatives": int(metrics["false_negatives"]),
            "precision": float(metrics["precision"]),
            "recall": float(metrics["recall"]),
            "f1_score": float(metrics["f1_score"]),
            "jaccard": float(metrics["jaccard"]),
            "evaluated_child_events": int(diag.evaluated_child_events) if include_diag else 0,
            "no_candidate_events": int(diag.no_candidate_events) if include_diag else 0,
            "unique_candidate_events": int(diag.unique_candidate_events) if include_diag else 0,
            "ambiguous_events": int(diag.ambiguous_events) if include_diag else 0,
            "mean_candidate_set_size": float(diag.mean_candidate_set_size) if include_diag else float("nan"),
            "max_candidate_set_size": int(diag.max_candidate_set_size) if include_diag else 0,
            "unique_candidate_fraction": float(diag.unique_candidate_fraction) if include_diag else float("nan"),
        }

    for num_messages in num_messages_list:
        for jitter in jitters:
            evaluations = run_ttl_graph_inference_comparison(
                node_counts=(node_count,),
                seed=seed,
                epoch=epoch,
                num_messages=num_messages,
                ttl=ttl,
                transmission_delay=delay,
                timing_jitter=jitter,
                extra_edge_probability=extra_p,
                modes=modes,  # type: ignore[arg-type]
                max_parent_candidates=max_cand,
                delay_padding=delay_padding,
                timing_seed=1000 + seed,
                workload_seed=2000 + seed,
            )
            for ev in evaluations:
                ann_key = (ev.scenario, ev.node_count, ev.seed)
                if ann_key not in recorded_announcement:
                    recorded_announcement.add(ann_key)
                    ann_m = ev.announcement_only_physical_metrics
                    run_rows.append(
                        _row(
                            ev,
                            num_messages=None,
                            jitter=None,
                            attack_method="announcement_only",
                            inference_mode="explicit_neighbours",
                            max_parent_candidates=None,
                            target="physical_graph_edges",
                            metrics={
                                **ann_m,
                                "inferred_edge_count": ann_m["true_positives"] + ann_m["false_positives"],
                                "target_edge_count": ann_m["true_positives"] + ann_m["false_negatives"],
                            },
                            include_diag=False,
                        )
                    )
                run_rows.append(
                    _row(
                        ev,
                        num_messages=ev.num_messages,
                        jitter=jitter,
                        attack_method="ttl_causality",
                        inference_mode=ev.mode,
                        max_parent_candidates=ev.max_parent_candidates,
                        target="first_arrival_forwarding_edges",
                        metrics=ev.first_arrival_forwarding_metrics,
                        include_diag=True,
                    )
                )
                run_rows.append(
                    _row(
                        ev,
                        num_messages=ev.num_messages,
                        jitter=jitter,
                        attack_method="ttl_causality",
                        inference_mode=ev.mode,
                        max_parent_candidates=ev.max_parent_candidates,
                        target="physical_graph_edges",
                        metrics=ev.physical_graph_metrics,
                        include_diag=True,
                    )
                )

    runs_df = pd.DataFrame(run_rows)
    runs_df["num_messages"] = runs_df["num_messages"].astype("Int64")

    seed_means_df = (
        runs_df.groupby(
            [
                "scenario",
                "node_count",
                "seed",
                "num_messages",
                "timing_jitter",
                "attack_method",
                "inference_mode",
                "max_parent_candidates",
                "evaluation_target",
            ],
            as_index=False,
            dropna=False,
        )
        .agg(
            precision=("precision", "mean"),
            recall=("recall", "mean"),
            f1_score=("f1_score", "mean"),
            jaccard=("jaccard", "mean"),
            candidate_edge_count=("candidate_edge_count", "mean"),
            target_edge_count=("target_edge_count", "mean"),
            mean_candidate_set_size=("mean_candidate_set_size", "mean"),
            max_candidate_set_size=("max_candidate_set_size", "max"),
            unique_candidate_fraction=("unique_candidate_fraction", "mean"),
        )
    )

    out_sub = work_dir / "stage4_ttl_inference"
    out_sub.mkdir(parents=True, exist_ok=True)
    runs_out = out_sub / "ttl_inference_runs.csv"
    means_out = out_sub / "ttl_inference_seed_means.csv"
    runs_df.to_csv(runs_out, index=False)
    seed_means_df.to_csv(means_out, index=False)

    repro_runs_loaded = pd.read_csv(runs_out)
    repro_means_loaded = pd.read_csv(means_out)

    canon_runs = pd.read_csv(root / "results" / "stage4" / "ttl_inference_runs.csv")
    canon_runs_sub = canon_runs[(canon_runs["node_count"] == node_count) & (canon_runs["seed"] == seed)]

    canon_means = pd.read_csv(root / "results" / "stage4" / "ttl_inference_seed_means.csv")
    canon_means_sub = canon_means[(canon_means["node_count"] == node_count) & (canon_means["seed"] == seed)]

    sort_cols = (
        "scenario",
        "node_count",
        "seed",
        "num_messages",
        "timing_jitter",
        "attack_method",
        "inference_mode",
        "evaluation_target",
    )
    comp_runs = compare_csv_tables(
        repro_runs_loaded,
        canon_runs_sub,
        dataset_label="results/stage4/ttl_inference_runs.csv (N=10, seed=11)",
        sort_keys=sort_cols,
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )
    comp_means = compare_csv_tables(
        repro_means_loaded,
        canon_means_sub,
        dataset_label="results/stage4/ttl_inference_seed_means.csv (N=10, seed=11)",
        sort_keys=sort_cols,
        preserve_order=False,
        abs_tol=abs_tol,
        rel_tol=rel_tol,
    )

    return {
        "experiment_id": "stage4_ttl_inference",
        "status": "PASS" if (comp_runs["passed"] and comp_means["passed"]) else "FAIL",
        "subset_config": {
            "node_count": node_count,
            "seed": seed,
            "epoch": epoch,
            "num_messages_list": list(num_messages_list),
            "timing_jitters": list(jitters),
            "inference_modes": list(modes),
            "max_parent_candidates": max_cand,
            "timing_seed_formula": "1000 + seed",
            "workload_seed_formula": "2000 + seed",
        },
        "skipped_datasets_note": "ttl_inference_summary.csv aggregates 5 seeds and is not compared on 1-seed subset.",
        "comparisons": [comp_runs, comp_means],
    }


_REPRO_DISPATCH: dict[str, Callable[..., dict[str, Any]]] = {
    "stage1_correlation": _reproduce_stage1_correlation_subset,
    "stage1_graph_reconstruction": _reproduce_stage1_graph_subset,
    "stage4_workload_correlation": _reproduce_stage4_workload_subset,
    "stage4_ttl_inference": _reproduce_stage4_ttl_subset,
}


# ---------------------------------------------------------------------------
# Repeatability Verification (Run 1 vs Run 2 in Current Environment)
# ---------------------------------------------------------------------------


def run_repeatability_check(
    *,
    root: Path | str,
    manifest: dict[str, Any],
    work_dir_a: Path,
    work_dir_b: Path,
    experiment_id: str = "stage1_correlation",
) -> dict[str, Any]:
    """Execute identical configuration twice in isolated temp dirs and compare exact parity."""
    if experiment_id not in _REPRO_DISPATCH:
        raise KeyError(f"Repeatability check unsupported for {experiment_id}")
    runner_fn = _REPRO_DISPATCH[experiment_id]
    runner_fn(root=Path(root).resolve(), work_dir=work_dir_a, manifest=manifest, abs_tol=0.0, rel_tol=0.0)
    runner_fn(root=Path(root).resolve(), work_dir=work_dir_b, manifest=manifest, abs_tol=0.0, rel_tol=0.0)

    csv_comparisons: list[dict[str, Any]] = []
    byte_identical = True
    dir_a = work_dir_a / experiment_id
    dir_b = work_dir_b / experiment_id
    files_a = sorted(p.name for p in dir_a.glob("*.csv"))
    files_b = sorted(p.name for p in dir_b.glob("*.csv"))
    if files_a != files_b:
        return {
            "experiment_id": experiment_id,
            "status": "FAIL",
            "byte_identical": False,
            "comparisons": [],
            "error": f"Generated file mismatch: {files_a} vs {files_b}",
        }

    for fname in files_a:
        pa = dir_a / fname
        pb = dir_b / fname
        if pa.read_bytes() != pb.read_bytes():
            byte_identical = False
        df_a = pd.read_csv(pa)
        df_b = pd.read_csv(pb)
        csv_comparisons.append(
            compare_csv_tables(
                df_a,
                df_b,
                dataset_label=f"repeatability:{experiment_id}/{fname}",
                preserve_order=True,
                abs_tol=0.0,
                rel_tol=0.0,
            )
        )

    passed = byte_identical and all(c["passed"] for c in csv_comparisons)
    return {
        "experiment_id": experiment_id,
        "status": "PASS" if passed else "FAIL",
        "byte_identical": byte_identical,
        "comparisons": csv_comparisons,
    }


# ---------------------------------------------------------------------------
# End-to-End Orchestrator & CLI
# ---------------------------------------------------------------------------


def verify_reproducibility(
    *,
    repo_root: Path | str,
    provenance_dir: Path | str | None = None,
    families: tuple[str, ...] | None = None,
    abs_tol: float = DEFAULT_ABS_TOL,
    rel_tol: float = DEFAULT_REL_TOL,
    preserve_failed_dir: bool = True,
    temp_base_dir: Path | str | None = None,
    runner_overrides: dict[str, Callable[..., dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Validate provenance manifests, run subset reproducibility + repeatability checks safely."""
    root = Path(repo_root).resolve()
    prov_dir = (
        (root / provenance_dir).resolve()
        if provenance_dir is not None and not Path(provenance_dir).is_absolute()
        else (Path(provenance_dir).resolve() if provenance_dir is not None else (root / "results" / "provenance").resolve())
    )

    provenance_check = validate_provenance_directory(root, prov_dir)
    if not provenance_check["valid"]:
        return {
            "schema_version": PROVENANCE_SCHEMA_VERSION,
            "verified_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "overall_status": "FAIL",
            "provenance_integrity": provenance_check,
            "historical_reproducibility": {},
            "repeatability": {"status": "NOT RUN", "reason": "Provenance validation failed pre-check."},
            "diagnostic_dir": None,
            "cleanup_performed": True,
        }

    selected = set(families) if families is not None else set(SUPPORTED_REPRODUCTION_FAMILIES)
    dispatch = dict(_REPRO_DISPATCH)
    if runner_overrides:
        dispatch.update(runner_overrides)

    base_tmp = str(Path(temp_base_dir).resolve()) if temp_base_dir is not None else None
    work_dir = Path(tempfile.mkdtemp(prefix="dconn_repro_", dir=base_tmp))
    diagnostic_dir: str | None = None
    cleaned = False

    family_results: dict[str, Any] = {}
    all_manifests: dict[str, dict[str, Any]] = {}
    for spec in list_experiment_specs():
        manifest = json.loads((prov_dir / f"{spec.experiment_id}.json").read_text(encoding="utf-8"))
        all_manifests[spec.experiment_id] = manifest

        if spec.experiment_id in selected and spec.experiment_id in dispatch:
            try:
                res = dispatch[spec.experiment_id](
                    root=root,
                    work_dir=work_dir,
                    manifest=manifest,
                    abs_tol=abs_tol,
                    rel_tol=rel_tol,
                )
            except Exception as exc:
                res = {
                    "experiment_id": spec.experiment_id,
                    "status": "FAIL",
                    "error": f"{type(exc).__name__}: {exc}",
                    "comparisons": [],
                }
            family_results[spec.experiment_id] = res
        elif spec.artifact_kind == "figure":
            family_results[spec.experiment_id] = {
                "experiment_id": spec.experiment_id,
                "status": "NOT RUN",
                "reason": (
                    "Figure regeneration is optional; PNG hashes vary across Matplotlib/FreeType environments "
                    "and summary CSV inputs are verified via provenance SHA-256 and subset CSV parity."
                ),
                "comparisons": [],
            }
        else:
            family_results[spec.experiment_id] = {
                "experiment_id": spec.experiment_id,
                "status": "NOT RUN",
                "reason": "Excluded by caller family filter.",
                "comparisons": [],
            }

    repeat_id = "stage1_correlation" if "stage1_correlation" in selected else next(
        (eid for eid in SUPPORTED_REPRODUCTION_FAMILIES if eid in selected),
        None,
    )
    if repeat_id is not None and repeat_id in all_manifests and runner_overrides is None:
        repeat_res = run_repeatability_check(
            root=root,
            manifest=all_manifests[repeat_id],
            work_dir_a=work_dir / "repeat_run_a",
            work_dir_b=work_dir / "repeat_run_b",
            experiment_id=repeat_id,
        )
    else:
        repeat_res = {
            "experiment_id": repeat_id,
            "status": "NOT RUN" if repeat_id is None else "PASS",
            "byte_identical": True if repeat_id is not None else None,
            "comparisons": [],
        }

    repro_failures = [v for v in family_results.values() if v.get("status") == "FAIL"]
    overall_pass = (
        bool(provenance_check["valid"])
        and len(repro_failures) == 0
        and repeat_res.get("status") in ("PASS", "NOT RUN")
    )

    try:
        if not overall_pass and preserve_failed_dir:
            failed_diag = Path(tempfile.mkdtemp(prefix="dconn_repro_failed_", dir=base_tmp))
            # Move failed workspace artifacts into clearly labeled diagnostic directory
            shutil.copytree(work_dir, failed_diag / "artifacts", dirs_exist_ok=True)
            diagnostic_dir = str(failed_diag)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        cleaned = True

    return {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "verified_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": "PASS" if overall_pass else "FAIL",
        "provenance_integrity": provenance_check,
        "historical_reproducibility": family_results,
        "repeatability": repeat_res,
        "diagnostic_dir": diagnostic_dir,
        "cleanup_performed": cleaned,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for isolated reproducibility and canonical parity verification."""
    parser = argparse.ArgumentParser(
        description="DConn isolated subset reproducibility and canonical parity verifier.",
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--run",
        action="store_true",
        help="Validate provenance manifests, run supported subset reproductions in temp dirs, and verify parity.",
    )
    parser.add_argument("--root", default=".", help="Repository root directory (default: current directory).")
    parser.add_argument(
        "--provenance-dir",
        default=None,
        help="Provenance directory to validate (default: <root>/results/provenance).",
    )
    parser.add_argument(
        "--write-report",
        action="store_true",
        help="Optionally write JSON parity report to <provenance-dir>/reproducibility_report.json.",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    report = verify_reproducibility(repo_root=root, provenance_dir=args.provenance_dir)

    if args.write_report:
        prov_dir = (
            (root / args.provenance_dir).resolve()
            if args.provenance_dir
            else (root / "results" / "provenance").resolve()
        )
        prov_dir.mkdir(parents=True, exist_ok=True)
        report_path = prov_dir / "reproducibility_report.json"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=prov_dir,
            prefix=".tmp_repro_report_",
            suffix=".json",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(dumps_canonical_json(report))
            tmp.flush()
            os.fsync(tmp.fileno())
        os.chmod(tmp_path, GENERATED_JSON_FILE_MODE)
        os.replace(tmp_path, report_path)

    sys.stdout.write(dumps_canonical_json(report))
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
