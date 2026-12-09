"""Stage 6 standalone runner: multi-epoch TTL-causality topology pooling.

Writes CSV datasets and run configuration strictly under ``results/stage6/``
(or caller-specified ``--output-dir``). Never modifies canonical Stage 1-4
results, never runs automatically on import, and never registers provenance
manifests unless explicitly implemented in a future authorized phase.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dconn.experiments import (
    MultiEpochTTLPoolingEvaluation,
    run_multi_epoch_ttl_pooling_study,
)

DEFAULT_OUTPUT_DIR = Path("results") / "stage6"


def _parse_int_csv(raw: str) -> tuple[int, ...]:
    return tuple(int(tok.strip()) for tok in raw.split(",") if tok.strip())


def _parse_float_csv(raw: str) -> tuple[float, ...]:
    return tuple(float(tok.strip()) for tok in raw.split(",") if tok.strip())


def _parse_str_csv(raw: str) -> tuple[str, ...]:
    return tuple(tok.strip() for tok in raw.split(",") if tok.strip())


def _rows_from_evaluation(ev: MultiEpochTTLPoolingEvaluation) -> list[dict[str, Any]]:
    """Expand one evaluation into strictly target-separated rows (plus optional oracle arm)."""
    obs = ev.observer_pooling
    lnk = obs.linkage
    diag = ev.evaluator_metrics.chain_diagnostics

    shared = {
        "workload_regime": ev.workload_regime,
        "pooling_scope": ev.pooling_scope,
        "scenario": ev.scenario,
        "node_count": ev.node_count,
        "seed": ev.seed,
        "epoch_count": len(ev.epochs),
        "epochs": ",".join(str(e) for e in ev.epochs),
        "num_messages": ev.num_messages,
        "ttl": ev.ttl,
        "transmission_delay": ev.transmission_delay,
        "timing_jitter": ev.timing_jitter,
        "extra_edge_probability": ev.extra_edge_probability,
        "approximate_timing_tolerance": ev.approximate_timing_tolerance,
        "inference_mode": ev.mode,
        "max_parent_candidates": ev.max_parent_candidates,
        "delay_padding": ev.delay_padding,
        "min_epoch_support": ev.min_epoch_support,
        "linkage_method": ev.linkage_method,
    }

    rows: list[dict[str, Any]] = []
    for target_name, target_m in (
        ("physical_graph_edges", ev.evaluator_metrics.physical_graph_metrics),
        ("first_arrival_forwarding_edges", ev.evaluator_metrics.first_arrival_forwarding_metrics),
    ):
        rows.append(
            {
                **shared,
                "arm": "observer",
                "evaluation_target": target_name,
                "linked_identities": lnk.linked_identities,
                "unlinked_identities": lnk.unlinked_identities,
                "ambiguous_identities": lnk.ambiguous_identities,
                "linkage_coverage": lnk.linkage_coverage,
                "abstention_rate": lnk.abstention_rate,
                "chain_count": lnk.chain_count,
                "mean_chain_purity": diag.mean_chain_purity,
                "contaminated_chains": diag.contaminated_chains,
                "chain_misattribution_rate": diag.chain_misattribution_rate,
                "mean_distinct_true_nodes_per_chain": diag.mean_distinct_true_nodes_per_chain,
                "mean_candidate_set_size": obs.mean_candidate_set_size,
                "unique_candidate_fraction": obs.unique_candidate_fraction,
                "pooled_edge_count": len(obs.candidate_chain_edges),
                "mean_epoch_support": obs.mean_epoch_support,
                "mean_fractional_weight_sum": obs.mean_fractional_weight_sum,
                "mean_distinct_epoch_fractional_weight": obs.mean_distinct_epoch_fractional_weight,
                "true_positives": target_m.true_positives,
                "false_positives": target_m.false_positives,
                "false_negatives": target_m.false_negatives,
                "precision": target_m.precision,
                "recall": target_m.recall,
                "f1_score": target_m.f1_score,
                "jaccard": target_m.jaccard,
                "false_positive_rate": target_m.false_positive_rate,
                "target_edge_count": target_m.target_edge_count,
            }
        )

    if ev.oracle_upper_bound is not None:
        oracle = ev.oracle_upper_bound
        for target_name, target_m in (
            ("physical_graph_edges", oracle.physical_graph_metrics),
            ("first_arrival_forwarding_edges", oracle.first_arrival_forwarding_metrics),
        ):
            rows.append(
                {
                    **shared,
                    "arm": oracle.diagnostic_label,
                    "evaluation_target": target_name,
                    "linked_identities": None,
                    "unlinked_identities": None,
                    "ambiguous_identities": None,
                    "linkage_coverage": 1.0,
                    "abstention_rate": 0.0,
                    "chain_count": ev.node_count,
                    "mean_chain_purity": 1.0,
                    "contaminated_chains": 0,
                    "chain_misattribution_rate": 0.0,
                    "mean_distinct_true_nodes_per_chain": 1.0,
                    "mean_candidate_set_size": obs.mean_candidate_set_size,
                    "unique_candidate_fraction": obs.unique_candidate_fraction,
                    "pooled_edge_count": oracle.pooled_edge_count,
                    "mean_epoch_support": oracle.mean_epoch_support,
                    "mean_fractional_weight_sum": oracle.mean_fractional_weight_sum,
                    "mean_distinct_epoch_fractional_weight": oracle.mean_distinct_epoch_fractional_weight,
                    "true_positives": target_m.true_positives,
                    "false_positives": target_m.false_positives,
                    "false_negatives": target_m.false_negatives,
                    "precision": target_m.precision,
                    "recall": target_m.recall,
                    "f1_score": target_m.f1_score,
                    "jaccard": target_m.jaccard,
                    "false_positive_rate": target_m.false_positive_rate,
                    "target_edge_count": target_m.target_edge_count,
                }
            )

    return rows


def run_and_save_stage6(
    *,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    node_counts: tuple[int, ...] = (10, 50, 100),
    seeds: tuple[int, ...] = (11, 22, 33, 44, 55),
    epochs: tuple[int, ...] = (0, 1, 2, 3, 4),
    scenarios: tuple[str, ...] = ("B0", "B1", "B2", "B3"),
    workload_regimes: tuple[str, ...] = ("stationary", "varying_sources"),
    pooling_scopes: tuple[str, ...] = ("single_epoch", "multi_epoch"),
    linkage_methods: tuple[str, ...] = ("direct", "approximate_message_aware"),
    modes: tuple[str, ...] = ("unique_candidate_only", "ambiguity_bounded", "all_candidates"),
    min_epoch_supports: tuple[int, ...] = (1, 2),
    num_messages: int = 6,
    ttl: int = 10,
    transmission_delay: float = 1.0,
    extra_edge_probability: float = 0.15,
    timing_jitters: tuple[float, ...] = (0.0, 0.2),
    max_parent_candidates: int = 2,
    delay_padding: float = 0.0,
    approximate_timing_tolerance: float = 0.45,
    include_oracle_upper_bound: bool = True,
) -> tuple[Path, Path, Path]:
    """Execute Stage 6 study and save runs, summary CSVs, and config metadata under output_dir."""
    resolved_out = output_dir.resolve()
    if resolved_out == Path("results").resolve() or resolved_out == (Path("results") / "stage4").resolve():
        raise ValueError(f"Refusing to write Stage 6 outputs into Stage 1-4 directory: {resolved_out}")
    resolved_out.mkdir(parents=True, exist_ok=True)

    evaluations = run_multi_epoch_ttl_pooling_study(
        node_counts=node_counts,
        seeds=seeds,
        epochs=epochs,
        scenarios=scenarios,
        workload_regimes=workload_regimes,
        pooling_scopes=pooling_scopes,
        linkage_methods=linkage_methods,  # type: ignore[arg-type]
        modes=modes,  # type: ignore[arg-type]
        min_epoch_supports=min_epoch_supports,
        num_messages=num_messages,
        ttl=ttl,
        transmission_delay=transmission_delay,
        extra_edge_probability=extra_edge_probability,
        timing_jitters=timing_jitters,
        max_parent_candidates=max_parent_candidates,
        delay_padding=delay_padding,
        approximate_timing_tolerance=approximate_timing_tolerance,
        include_oracle_upper_bound=include_oracle_upper_bound,
    )

    rows: list[dict[str, Any]] = []
    for ev in evaluations:
        rows.extend(_rows_from_evaluation(ev))

    runs_df = pd.DataFrame(rows)
    runs_path = resolved_out / "stage6_multi_epoch_ttl_runs.csv"
    runs_df.to_csv(runs_path, index=False)

    group_cols = [
        "workload_regime",
        "pooling_scope",
        "scenario",
        "node_count",
        "timing_jitter",
        "inference_mode",
        "max_parent_candidates",
        "min_epoch_support",
        "linkage_method",
        "arm",
        "evaluation_target",
    ]
    summary_df = (
        runs_df.groupby(group_cols, as_index=False, dropna=False)
        .agg(
            precision_mean=("precision", "mean"),
            recall_mean=("recall", "mean"),
            f1_mean=("f1_score", "mean"),
            jaccard_mean=("jaccard", "mean"),
            fpr_mean=("false_positive_rate", "mean"),
            linkage_coverage_mean=("linkage_coverage", "mean"),
            abstention_rate_mean=("abstention_rate", "mean"),
            chain_misattribution_rate_mean=("chain_misattribution_rate", "mean"),
            pooled_edge_count_mean=("pooled_edge_count", "mean"),
            seed_count=("seed", "nunique"),
        )
    )
    summary_path = resolved_out / "stage6_multi_epoch_ttl_summary.csv"
    summary_df.to_csv(summary_path, index=False)

    config_payload = {
        "experiment_id": "stage6_multi_epoch_ttl_pooling",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "parameters": {
            "node_counts": list(node_counts),
            "seeds": list(seeds),
            "epochs": list(epochs),
            "scenarios": list(scenarios),
            "workload_regimes": list(workload_regimes),
            "pooling_scopes": list(pooling_scopes),
            "linkage_methods": list(linkage_methods),
            "modes": list(modes),
            "min_epoch_supports": list(min_epoch_supports),
            "num_messages": num_messages,
            "ttl": ttl,
            "transmission_delay": transmission_delay,
            "extra_edge_probability": extra_edge_probability,
            "timing_jitters": list(timing_jitters),
            "max_parent_candidates": max_parent_candidates,
            "delay_padding": delay_padding,
            "approximate_timing_tolerance": approximate_timing_tolerance,
            "timing_seed_formula": "1000 + seed (+ epoch inside flood/workload)",
            "workload_seed_formula": "2000 + seed (+ epoch when varying_sources)",
            "include_oracle_upper_bound": include_oracle_upper_bound,
        },
        "row_counts": {"runs": int(len(runs_df)), "summary": int(len(summary_df))},
    }
    config_path = resolved_out / "stage6_config.json"
    config_path.write_text(json.dumps(config_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return runs_path, summary_path, config_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 6 multi-epoch TTL-causality topology pooling runner.",
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--node-counts", default="10,50,100")
    parser.add_argument("--seeds", default="11,22,33,44,55")
    parser.add_argument("--epochs", default="0,1,2,3,4")
    parser.add_argument("--scenarios", default="B0,B1,B2,B3")
    parser.add_argument("--workload-regimes", default="stationary,varying_sources")
    parser.add_argument("--pooling-scopes", default="single_epoch,multi_epoch")
    parser.add_argument("--linkage-methods", default="direct,approximate_message_aware")
    parser.add_argument("--modes", default="unique_candidate_only,ambiguity_bounded,all_candidates")
    parser.add_argument("--min-epoch-supports", default="1,2")
    parser.add_argument("--num-messages", type=int, default=6)
    parser.add_argument("--ttl", type=int, default=10)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--extra-edge-prob", type=float, default=0.15)
    parser.add_argument("--jitters", default="0.0,0.2")
    parser.add_argument("--max-parent-candidates", type=int, default=2)
    parser.add_argument("--delay-padding", type=float, default=0.0)
    parser.add_argument("--tolerance", type=float, default=0.45)
    parser.add_argument("--no-oracle", action="store_true")
    args = parser.parse_args(argv)

    runs_path, summary_path, config_path = run_and_save_stage6(
        output_dir=Path(args.output_dir),
        node_counts=_parse_int_csv(args.node_counts),
        seeds=_parse_int_csv(args.seeds),
        epochs=_parse_int_csv(args.epochs),
        scenarios=_parse_str_csv(args.scenarios),
        workload_regimes=_parse_str_csv(args.workload_regimes),
        pooling_scopes=_parse_str_csv(args.pooling_scopes),
        linkage_methods=_parse_str_csv(args.linkage_methods),
        modes=_parse_str_csv(args.modes),
        min_epoch_supports=_parse_int_csv(args.min_epoch_supports),
        num_messages=args.num_messages,
        ttl=args.ttl,
        transmission_delay=args.delay,
        extra_edge_probability=args.extra_edge_prob,
        timing_jitters=_parse_float_csv(args.jitters),
        max_parent_candidates=args.max_parent_candidates,
        delay_padding=args.delay_padding,
        approximate_timing_tolerance=args.tolerance,
        include_oracle_upper_bound=not args.no_oracle,
    )
    print(f"Saved Stage 6 runs:    {runs_path}")
    print(f"Saved Stage 6 summary: {summary_path}")
    print(f"Saved Stage 6 config:  {config_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
