"""Stage 4 TTL-causality vs. announcement-only topology inference study."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from dconn.experiments import run_ttl_graph_inference_comparison

SEEDS = (11, 22, 33, 44, 55)
NODE_COUNTS = (10, 50, 100)
EPOCH = 1
TTL = 10
TRANSMISSION_DELAY = 1.0
EXTRA_EDGE_PROBABILITY = 0.15
NUM_MESSAGES_LIST = (1, 6)
TIMING_JITTERS = (0.0, 0.2)
INFERENCE_MODES = (
    "unique_candidate_only",
    "ambiguity_bounded",
    "all_candidates",
)
MAX_PARENT_CANDIDATES = 2

OUTPUT_DIR = Path("results") / "stage4"


def _build_eval_row(
    ev,
    *,
    num_messages: int | None,
    jitter: float | None,
    attack_method: str,
    inference_mode: str,
    max_parent_candidates: int | None,
    evaluation_target: str,
    metrics: dict,
    include_ttl_diagnostics: bool,
) -> dict:
    diag = ev.diagnostics
    return {
        "scenario": str(ev.scenario),
        "node_count": int(ev.node_count),
        "seed": int(ev.seed),
        "epoch": int(ev.epoch),
        "num_messages": pd.NA if num_messages is None else int(num_messages),
        "timing_jitter": (float("nan") if jitter is None else float(jitter)),
        "attack_method": attack_method,
        "inference_mode": inference_mode,
        "max_parent_candidates": (
            float("nan")
            if max_parent_candidates is None
            else float(max_parent_candidates)
        ),
        "evaluation_target": evaluation_target,
        "min_delay": float(ev.min_delay) if include_ttl_diagnostics else float("nan"),
        "max_delay": float(ev.max_delay) if include_ttl_diagnostics else float("nan"),
        "candidate_edge_count": int(metrics["inferred_edge_count"]),
        "target_edge_count": int(metrics["target_edge_count"]),
        "true_positives": int(metrics["true_positives"]),
        "false_positives": int(metrics["false_positives"]),
        "false_negatives": int(metrics["false_negatives"]),
        "precision": float(metrics["precision"]),
        "recall": float(metrics["recall"]),
        "f1_score": float(metrics["f1_score"]),
        "jaccard": float(metrics["jaccard"]),
        "evaluated_child_events": (
            int(diag.evaluated_child_events) if include_ttl_diagnostics else 0
        ),
        "no_candidate_events": (
            int(diag.no_candidate_events) if include_ttl_diagnostics else 0
        ),
        "unique_candidate_events": (
            int(diag.unique_candidate_events) if include_ttl_diagnostics else 0
        ),
        "ambiguous_events": (
            int(diag.ambiguous_events) if include_ttl_diagnostics else 0
        ),
        "mean_candidate_set_size": (
            float(diag.mean_candidate_set_size)
            if include_ttl_diagnostics
            else float("nan")
        ),
        "max_candidate_set_size": (
            int(diag.max_candidate_set_size) if include_ttl_diagnostics else 0
        ),
        "unique_candidate_fraction": (
            float(diag.unique_candidate_fraction)
            if include_ttl_diagnostics
            else float("nan")
        ),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    run_rows: list[dict] = []
    # Announcement-only reconstruction depends only on (scenario, node_count, seed, epoch);
    # record it once per independent configuration across num_messages and timing_jitter.
    recorded_announcement: set[tuple[str, int, int]] = set()

    print("=" * 72)
    print("DConn Stage 4 - TTL-Causality Topology Inference Evaluation")
    print("=" * 72)
    print(f"Seeds: {SEEDS}, Node counts: {NODE_COUNTS}, Messages: {NUM_MESSAGES_LIST}")

    for num_messages in NUM_MESSAGES_LIST:
        for jitter in TIMING_JITTERS:
            for node_count in NODE_COUNTS:
                for seed in SEEDS:
                    evaluations = run_ttl_graph_inference_comparison(
                        node_counts=(node_count,),
                        seed=seed,
                        epoch=EPOCH,
                        num_messages=num_messages,
                        ttl=TTL,
                        transmission_delay=TRANSMISSION_DELAY,
                        timing_jitter=jitter,
                        extra_edge_probability=EXTRA_EDGE_PROBABILITY,
                        modes=INFERENCE_MODES,
                        max_parent_candidates=MAX_PARENT_CANDIDATES,
                        delay_padding=0.0,
                        timing_seed=1000 + seed,
                        workload_seed=2000 + seed,
                    )

                    for ev in evaluations:
                        ann_key = (ev.scenario, ev.node_count, ev.seed)
                        if ann_key not in recorded_announcement:
                            recorded_announcement.add(ann_key)
                            ann_m = ev.announcement_only_physical_metrics
                            run_rows.append(
                                _build_eval_row(
                                    ev,
                                    num_messages=None,
                                    jitter=None,
                                    attack_method="announcement_only",
                                    inference_mode="explicit_neighbours",
                                    max_parent_candidates=None,
                                    evaluation_target="physical_graph_edges",
                                    metrics={
                                        **ann_m,
                                        "inferred_edge_count": (
                                            ann_m["true_positives"]
                                            + ann_m["false_positives"]
                                        ),
                                        "target_edge_count": (
                                            ann_m["true_positives"]
                                            + ann_m["false_negatives"]
                                        ),
                                    },
                                    include_ttl_diagnostics=False,
                                )
                            )

                        # Two strictly separate TTL targets: never merge or conflate.
                        run_rows.append(
                            _build_eval_row(
                                ev,
                                num_messages=ev.num_messages,
                                jitter=jitter,
                                attack_method="ttl_causality",
                                inference_mode=ev.mode,
                                max_parent_candidates=ev.max_parent_candidates,
                                evaluation_target="first_arrival_forwarding_edges",
                                metrics=ev.first_arrival_forwarding_metrics,
                                include_ttl_diagnostics=True,
                            )
                        )
                        run_rows.append(
                            _build_eval_row(
                                ev,
                                num_messages=ev.num_messages,
                                jitter=jitter,
                                attack_method="ttl_causality",
                                inference_mode=ev.mode,
                                max_parent_candidates=ev.max_parent_candidates,
                                evaluation_target="physical_graph_edges",
                                metrics=ev.physical_graph_metrics,
                                include_ttl_diagnostics=True,
                            )
                        )

    runs_df = pd.DataFrame(run_rows)
    runs_df["num_messages"] = runs_df["num_messages"].astype("Int64")
    runs_path = OUTPUT_DIR / "ttl_inference_runs.csv"
    runs_df.to_csv(runs_path, index=False)

    seed_group_cols = [
        "scenario",
        "node_count",
        "seed",
        "num_messages",
        "timing_jitter",
        "attack_method",
        "inference_mode",
        "max_parent_candidates",
        "evaluation_target",
    ]
    seed_means_df = (
        runs_df
        .groupby(seed_group_cols, as_index=False, dropna=False)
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
    seed_means_path = OUTPUT_DIR / "ttl_inference_seed_means.csv"
    seed_means_df.to_csv(seed_means_path, index=False)

    summary_group_cols = [
        "scenario",
        "node_count",
        "num_messages",
        "timing_jitter",
        "attack_method",
        "inference_mode",
        "max_parent_candidates",
        "evaluation_target",
    ]
    summary_df = (
        seed_means_df
        .groupby(summary_group_cols, as_index=False, dropna=False)
        .agg(
            precision_mean=("precision", "mean"),
            precision_std=("precision", "std"),
            recall_mean=("recall", "mean"),
            recall_std=("recall", "std"),
            f1_mean=("f1_score", "mean"),
            f1_std=("f1_score", "std"),
            jaccard_mean=("jaccard", "mean"),
            jaccard_std=("jaccard", "std"),
            candidate_edge_count_mean=("candidate_edge_count", "mean"),
            target_edge_count_mean=("target_edge_count", "mean"),
            mean_candidate_set_size_mean=("mean_candidate_set_size", "mean"),
            max_candidate_set_size_max=("max_candidate_set_size", "max"),
            unique_candidate_fraction_mean=("unique_candidate_fraction", "mean"),
            seed_count=("seed", "nunique"),
        )
    )
    std_cols = ["precision_std", "recall_std", "f1_std", "jaccard_std"]
    summary_df[std_cols] = summary_df[std_cols].fillna(0.0)

    summary_path = OUTPUT_DIR / "ttl_inference_summary.csv"
    summary_df.to_csv(summary_path, index=False)

    print(f"Saved runs:       {runs_path} ({len(runs_df)} rows)")
    print(f"Saved seed means: {seed_means_path} ({len(seed_means_df)} rows)")
    print(f"Saved summary:    {summary_path} ({len(summary_df)} rows)")


if __name__ == "__main__":
    main()
