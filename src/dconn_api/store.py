"""Bounded thread-safe execution store and background custom-study runner backed by src/dconn."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
from threading import Lock
from typing import Any
import uuid

from dconn_api.services.data_loader import (
    DEFAULT_RESULTS_DIR,
    CUSTOM_RUNS_SUBDIR,
    discover_custom_runs,
    save_custom_experiment_run,
)
from dconn_api.services.simulation_service import (
    LiveGraphSnapshot,
    run_custom_correlation_study,
    run_timing_tolerance_sweep,
)

logger = logging.getLogger("dconn_api.store")
from dconn.experiments import (
    SCENARIOS,
    evaluate_multi_epoch_correlations,
    run_experiment_suite,
    run_multi_epoch_suite,
)
from dconn.metrics import (
    calculate_communication_overhead,
    calculate_delivery_ratio,
    calculate_graph_reconstruction_metrics,
    calculate_latency_statistics,
    evaluate_ttl_candidate_topology,
)
from dconn.observer import infer_edges_ttl_causality
from dconn.simulation import (
    generate_epoch_workload,
    generate_simulation_secrets,
    simulate_privacy_scenario,
    simulate_workload_scenario,
)
from dconn.topology import generate_mesh_topology
from dconn_api.schemas import (
    ComparisonCreateRequest,
    CustomStudyCreateRequest,
    CustomStudyJobResponse,
    IdentityInvestigationCreateRequest,
    SimulationCreateRequest,
    TTLInferenceCreateRequest,
    TimingSweepCreateRequest,
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _config_hash(prefix: str, payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(raw).hexdigest()[:16]}"


def _snapshot_exact(
    *,
    graph: Any,
    result: Any,
    scenario: str,
    node_count: int,
    seed: int,
    epoch: int,
    ttl: int,
) -> LiveGraphSnapshot:
    """Convert dconn PrivacySimulationResult to LiveGraphSnapshot preserving exact float64 timestamps."""
    graph_metrics = calculate_graph_reconstruction_metrics(
        observer_result=result.observer_result,
        identity_to_node=result.identity_to_node,
        ground_truth_edges=result.ground_truth_edges,
    )
    delivery_ratio = calculate_delivery_ratio(graph, result.flood_result, ttl=ttl)
    latency_stats = calculate_latency_statistics(result.flood_result)
    overhead = calculate_communication_overhead(result.flood_result)

    node_to_visible_id: dict[int, str] = {}
    for event in result.observer_events:
        sender_id = str(event["sender"])
        if sender_id in result.identity_to_node:
            node_to_visible_id[result.identity_to_node[sender_id]] = sender_id

    node_to_announcement: dict[int, dict[str, object]] = {}
    for ann in result.announcements:
        ident = str(ann["identity"])
        if ident in result.identity_to_node:
            mapped_node = int(result.identity_to_node[ident])
            node_to_announcement[mapped_node] = dict(ann)
            if mapped_node not in node_to_visible_id:
                node_to_visible_id[mapped_node] = ident

    gt_edges = sorted(tuple(sorted((int(u), int(v)))) for u, v in result.ground_truth_edges)

    inferred_node_edges_set: set[tuple[int, int]] = set()
    for first_id, second_id in result.observer_result.inferred_edges:
        u = result.identity_to_node[first_id]
        v = result.identity_to_node[second_id]
        if u != v:
            inferred_node_edges_set.add(tuple(sorted((int(u), int(v)))))
    inferred_edges = sorted(inferred_node_edges_set)

    inferred_adj: dict[int, set[int]] = {int(n): set() for n in graph.nodes}
    for u, v in inferred_edges:
        inferred_adj.setdefault(int(u), set()).add(int(v))
        inferred_adj.setdefault(int(v), set()).add(int(u))

    tx_counts: dict[int, int] = {int(n): 0 for n in graph.nodes}
    tx_list: list[dict[str, object]] = []
    for tx in result.flood_result.transmissions:
        sender_node = int(tx["sender"])
        tx_counts[sender_node] = tx_counts.get(sender_node, 0) + 1
        tx_list.append(
            {
                "sender": sender_node,
                "receiver": int(tx["receiver"]),
                "ttl": int(tx["ttl"]),
                "time": float(tx["time"]),
                "sender_visible": node_to_visible_id.get(sender_node, str(sender_node)),
            }
        )

    nodes: list[dict[str, object]] = []
    for node_id in sorted(graph.nodes):
        attrs = graph.nodes[node_id]
        nid = int(node_id)
        vis_id = node_to_visible_id.get(nid, f"node-{nid}")
        nodes.append(
            {
                "id": nid,
                "x": float(attrs.get("x", 0.5)),
                "y": float(attrs.get("y", 0.5)),
                "degree": int(graph.degree(node_id)),
                "visible_id": vis_id,
                "short_id": vis_id[:12] + ("..." if len(vis_id) > 12 else ""),
                "delivered": nid in result.flood_result.delivered_nodes,
                "delivery_time": result.flood_result.delivery_times.get(nid),
                "neighbours": sorted(int(nb) for nb in graph.neighbors(node_id)),
                "inferred_neighbours": sorted(inferred_adj.get(nid, set())),
                "tx_count": tx_counts.get(nid, 0),
                "announcement": node_to_announcement.get(nid),
            }
        )

    return LiveGraphSnapshot(
        scenario=scenario,
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        nodes=nodes,
        ground_truth_edges=gt_edges,
        inferred_edges=inferred_edges,
        transmissions=tx_list,
        announcements_preview=result.announcements[:10],
        metrics=graph_metrics,
        delivery_ratio=delivery_ratio,
        latency_stats=latency_stats,
        overhead=overhead,
        duplicate_drops=int(result.flood_result.duplicate_drops),
    )


@dataclass
class StoredSimulation:
    run_id: str
    created_at: str
    config: SimulationCreateRequest
    snapshot: LiveGraphSnapshot
    announcements: list[dict[str, Any]]


@dataclass
class StoredComparison:
    comparison_id: str
    created_at: str
    config: ComparisonCreateRequest
    summary_rows: list[dict[str, Any]]
    snapshots: dict[str, LiveGraphSnapshot]


@dataclass
class StoredInvestigation:
    investigation_id: str
    created_at: str
    config: IdentityInvestigationCreateRequest
    multi_run: Any
    corr_results: list[Any]


@dataclass
class StoredSweep:
    sweep_id: str
    created_at: str
    config: TimingSweepCreateRequest
    rows: list[dict[str, Any]]


@dataclass
class StoredTTLScenario:
    scenario: str
    workload_result: Any
    ttl_result: Any
    announcement_metrics: dict[str, Any]
    dual_eval: Any


@dataclass
class StoredTTLInference:
    inference_id: str
    created_at: str
    config: TTLInferenceCreateRequest
    graph: Any
    scenarios: dict[str, StoredTTLScenario]


class BoundedLRU(OrderedDict):
    def __init__(self, maxsize: int = 128) -> None:
        super().__init__()
        self.maxsize = maxsize

    def put(self, key: str, value: Any) -> None:
        if key in self:
            self.move_to_end(key)
        self[key] = value
        while len(self) > self.maxsize:
            self.popitem(last=False)

    def fetch(self, key: str) -> Any | None:
        if key not in self:
            return None
        self.move_to_end(key)
        return self[key]


class ResearchWorkbenchStore:
    """In-memory bounded store for POST-created runs + isolated async custom study jobs."""

    def __init__(self, max_entries: int = 128, max_jobs: int = 128) -> None:
        self._lock = Lock()
        self._simulations: BoundedLRU = BoundedLRU(maxsize=max_entries)
        self._comparisons: BoundedLRU = BoundedLRU(maxsize=max_entries)
        self._investigations: BoundedLRU = BoundedLRU(maxsize=max_entries)
        self._sweeps: BoundedLRU = BoundedLRU(maxsize=max_entries)
        self._ttl_inferences: BoundedLRU = BoundedLRU(maxsize=max_entries)
        self._max_jobs = max(1, int(max_jobs))
        self._jobs: OrderedDict[str, CustomStudyJobResponse] = OrderedDict()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dconn-study")

    def create_simulation(self, req: SimulationCreateRequest) -> tuple[StoredSimulation, bool]:
        run_id = _config_hash("sim", req.model_dump())
        with self._lock:
            existing = self._simulations.fetch(run_id)
            if existing is not None:
                return existing, True

        settings = SCENARIOS[req.scenario]
        graph = generate_mesh_topology(
            node_count=req.node_count,
            extra_edge_probability=req.extra_edge_probability,
            seed=req.seed,
        )
        node_secrets = generate_simulation_secrets(graph, seed=req.seed)
        result = simulate_privacy_scenario(
            graph=graph,
            source=0,
            message_id=f"dconn-live-{req.scenario}-e{req.epoch}",
            ttl=req.ttl,
            epoch=req.epoch,
            node_secrets=node_secrets,
            dynamic_identity_enabled=bool(settings["dynamic_identity_enabled"]),
            restricted_disclosure_enabled=bool(settings["restricted_disclosure_enabled"]),
            transmission_delay=req.transmission_delay,
            timing_jitter=req.timing_jitter,
            timing_seed=1000 + req.seed + req.epoch,
        )
        snap = _snapshot_exact(
            graph=graph,
            result=result,
            scenario=req.scenario,
            node_count=req.node_count,
            seed=req.seed,
            epoch=req.epoch,
            ttl=req.ttl,
        )
        rec = StoredSimulation(
            run_id=run_id,
            created_at=_utc_iso(),
            config=req,
            snapshot=snap,
            announcements=[dict(a) for a in result.announcements],
        )
        with self._lock:
            self._simulations.put(run_id, rec)
        return rec, False

    def get_simulation(self, run_id: str) -> StoredSimulation | None:
        with self._lock:
            return self._simulations.fetch(run_id)

    def create_comparison(self, req: ComparisonCreateRequest) -> tuple[StoredComparison, bool]:
        comp_id = _config_hash("cmp", req.model_dump())
        with self._lock:
            existing = self._comparisons.fetch(comp_id)
            if existing is not None:
                return existing, True

        graph = generate_mesh_topology(node_count=req.node_count, seed=req.seed)
        node_secrets = generate_simulation_secrets(graph, seed=req.seed)
        summary_rows: list[dict[str, Any]] = []
        snapshots: dict[str, LiveGraphSnapshot] = {}

        if req.timing_jitter == 0.0:
            runs = run_experiment_suite(
                node_counts=(req.node_count,),
                seed=req.seed,
                epoch=req.epoch,
                ttl=req.ttl,
                transmission_delay=req.transmission_delay,
            )
            iter_items = [
                (r.scenario, bool(r.dynamic_identity_enabled), bool(r.restricted_disclosure_enabled), r.result)
                for r in runs
            ]
        else:
            iter_items = []
            for sc_name, settings in SCENARIOS.items():
                res = simulate_privacy_scenario(
                    graph=graph,
                    source=0,
                    message_id=f"dconn-live-{sc_name}-e{req.epoch}",
                    ttl=req.ttl,
                    epoch=req.epoch,
                    node_secrets=node_secrets,
                    dynamic_identity_enabled=bool(settings["dynamic_identity_enabled"]),
                    restricted_disclosure_enabled=bool(settings["restricted_disclosure_enabled"]),
                    transmission_delay=req.transmission_delay,
                    timing_jitter=req.timing_jitter,
                    timing_seed=1000 + req.seed + req.epoch,
                )
                iter_items.append(
                    (sc_name, bool(settings["dynamic_identity_enabled"]), bool(settings["restricted_disclosure_enabled"]), res)
                )

        for sc_name, dyn_id, rest_disc, sim_res in iter_items:
            snap = _snapshot_exact(
                graph=graph,
                result=sim_res,
                scenario=sc_name,
                node_count=req.node_count,
                seed=req.seed,
                epoch=req.epoch,
                ttl=req.ttl,
            )
            snapshots[sc_name] = snap
            summary_rows.append(
                {
                    "scenario": sc_name,
                    "dynamic_id": dyn_id,
                    "restricted_disclosure": rest_disc,
                    "delivery_ratio": snap.delivery_ratio,
                    "mean_latency": snap.latency_stats["mean_latency"],
                    "p95_latency": snap.latency_stats["p95_latency"],
                    "transmissions": snap.overhead["transmissions"],
                    "duplicate_drops": snap.duplicate_drops,
                    "ground_truth_edges": len(snap.ground_truth_edges),
                    "inferred_edges": len(snap.inferred_edges),
                    "graph_f1": snap.metrics["f1_score"],
                    "graph_jaccard": snap.metrics["jaccard"],
                }
            )

        rec = StoredComparison(
            comparison_id=comp_id,
            created_at=_utc_iso(),
            config=req,
            summary_rows=summary_rows,
            snapshots=snapshots,
        )
        with self._lock:
            self._comparisons.put(comp_id, rec)
        return rec, False

    def get_comparison(self, comparison_id: str) -> StoredComparison | None:
        with self._lock:
            return self._comparisons.fetch(comparison_id)

    def create_investigation(
        self,
        req: IdentityInvestigationCreateRequest,
    ) -> tuple[StoredInvestigation, bool]:
        inv_id = _config_hash("inv", req.model_dump())
        with self._lock:
            existing = self._investigations.fetch(inv_id)
            if existing is not None:
                return existing, True

        suite = run_multi_epoch_suite(
            node_counts=(req.node_count,),
            epochs=tuple(req.epochs),
            seed=req.seed,
            ttl=req.ttl,
            transmission_delay=req.transmission_delay,
            timing_jitter=req.timing_jitter,
            timing_seed=1000 + req.seed,
        )
        target_run = next(r for r in suite if r.scenario == req.scenario)
        corr_results = evaluate_multi_epoch_correlations(
            target_run,
            approximate_timing_tolerance=req.timing_tolerance,
        )
        rec = StoredInvestigation(
            investigation_id=inv_id,
            created_at=_utc_iso(),
            config=req,
            multi_run=target_run,
            corr_results=corr_results,
        )
        with self._lock:
            self._investigations.put(inv_id, rec)
        return rec, False

    def get_investigation(self, investigation_id: str) -> StoredInvestigation | None:
        with self._lock:
            return self._investigations.fetch(investigation_id)

    def create_sweep(self, req: TimingSweepCreateRequest) -> tuple[StoredSweep, bool]:
        sweep_id = _config_hash("swp", req.model_dump())
        with self._lock:
            existing = self._sweeps.fetch(sweep_id)
            if existing is not None:
                return existing, True

        df = run_timing_tolerance_sweep(
            node_count=req.node_count,
            seed=req.seed,
            timing_jitter=req.timing_jitter,
            tolerances=tuple(req.tolerances),
            epochs=tuple(req.epochs),
            ttl=req.ttl,
            transmission_delay=req.transmission_delay,
        )
        rows = df.to_dict(orient="records") if not df.empty else []
        rec = StoredSweep(sweep_id=sweep_id, created_at=_utc_iso(), config=req, rows=rows)
        with self._lock:
            self._sweeps.put(sweep_id, rec)
        return rec, False

    def get_sweep(self, sweep_id: str) -> StoredSweep | None:
        with self._lock:
            return self._sweeps.fetch(sweep_id)

    def create_ttl_inference(
        self,
        req: TTLInferenceCreateRequest,
    ) -> tuple[StoredTTLInference, bool]:
        inf_id = _config_hash("ttl", req.model_dump())
        with self._lock:
            existing = self._ttl_inferences.fetch(inf_id)
            if existing is not None:
                return existing, True

        graph = generate_mesh_topology(
            node_count=req.node_count,
            extra_edge_probability=req.extra_edge_probability,
            seed=req.seed,
        )
        node_secrets = generate_simulation_secrets(graph, seed=req.seed)
        schedule = generate_epoch_workload(
            graph=graph,
            num_messages=req.num_messages,
            epoch=req.epoch,
            ttl=req.ttl,
            transmission_delay=req.transmission_delay,
            timing_jitter=req.timing_jitter,
            injection_jitter=req.timing_jitter,
            workload_seed=req.workload_seed,
            timing_seed=req.timing_seed,
            stationary_schedule=True,
        )

        scenarios_out: dict[str, StoredTTLScenario] = {}
        for sc_name, settings in SCENARIOS.items():
            workload_result = simulate_workload_scenario(
                graph=graph,
                schedule=schedule,
                epoch=req.epoch,
                node_secrets=node_secrets,
                dynamic_identity_enabled=bool(settings["dynamic_identity_enabled"]),
                restricted_disclosure_enabled=bool(settings["restricted_disclosure_enabled"]),
                transmission_delay=req.transmission_delay,
                timing_jitter=req.timing_jitter,
                timing_seed=req.timing_seed + req.epoch,
            )
            ttl_result = infer_edges_ttl_causality(
                transmissions=workload_result.observer_events,
                mode=req.mode,
                max_parent_candidates=req.max_parent_candidates,
                transmission_delay=req.transmission_delay,
                timing_jitter=req.timing_jitter,
                delay_padding=req.delay_padding,
            )
            ann_metrics = calculate_graph_reconstruction_metrics(
                observer_result=workload_result.observer_result,
                identity_to_node=workload_result.identity_to_node,
                ground_truth_edges=workload_result.ground_truth_edges,
            )
            dual_eval = evaluate_ttl_candidate_topology(
                candidate_edges=ttl_result.candidate_edges,
                identity_to_node=workload_result.identity_to_node,
                first_arrival_tree_edges=workload_result.first_arrival_tree_edges,
                ground_truth_edges=workload_result.ground_truth_edges,
            )
            scenarios_out[sc_name] = StoredTTLScenario(
                scenario=sc_name,
                workload_result=workload_result,
                ttl_result=ttl_result,
                announcement_metrics=ann_metrics,
                dual_eval=dual_eval,
            )

        rec = StoredTTLInference(
            inference_id=inf_id,
            created_at=_utc_iso(),
            config=req,
            graph=graph,
            scenarios=scenarios_out,
        )
        with self._lock:
            self._ttl_inferences.put(inf_id, rec)
        return rec, False

    def get_ttl_inference(self, inference_id: str) -> StoredTTLInference | None:
        with self._lock:
            return self._ttl_inferences.fetch(inference_id)

    @staticmethod
    def _sanitize_job_error(exc: Exception) -> str:
        if isinstance(exc, ValueError):
            return "Invalid custom study parameters encountered during execution."
        if isinstance(exc, OSError):
            return "Unable to store custom study results on server disk."
        return "Custom study execution failed due to an internal server error."

    def _prune_finished_jobs_locked(self, reserve_slots: int = 0) -> None:
        """Evict oldest completed/failed jobs to respect _max_jobs; never evict active jobs."""
        target = max(0, self._max_jobs - reserve_slots)
        if len(self._jobs) <= target:
            return
        finished_keys = [
            jid for jid, job in self._jobs.items() if job.state in ("completed", "failed")
        ]
        for jid in finished_keys:
            if len(self._jobs) <= target:
                break
            del self._jobs[jid]

    def list_custom_runs(self) -> list[dict[str, object]]:
        return discover_custom_runs(results_dir=DEFAULT_RESULTS_DIR)

    def start_custom_study(self, req: CustomStudyCreateRequest) -> CustomStudyJobResponse:
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        total_steps = len(req.timing_jitters) * len(req.node_counts) * len(req.seeds)
        job = CustomStudyJobResponse(
            job_id=job_id,
            state="queued",
            completed_steps=0,
            total_steps=total_steps,
            status_message="Queued custom simulation study",
        )
        with self._lock:
            self._prune_finished_jobs_locked(reserve_slots=1)
            self._jobs[job_id] = job
            snapshot = job.model_copy()

        def _worker() -> None:
            with self._lock:
                cur = self._jobs.get(job_id)
                if cur is not None:
                    cur.state = "running"
                    cur.status_message = "Starting multi-seed correlation suite"

            def _progress(completed: int, total: int, msg: str) -> None:
                with self._lock:
                    cur = self._jobs.get(job_id)
                    if cur is not None:
                        cur.completed_steps = completed
                        cur.total_steps = total
                        cur.status_message = msg

            try:
                summary_df, transitions_df = run_custom_correlation_study(
                    node_counts=tuple(req.node_counts),
                    seeds=tuple(req.seeds),
                    timing_jitters=tuple(req.timing_jitters),
                    epochs=tuple(req.epochs),
                    ttl=req.ttl,
                    transmission_delay=req.transmission_delay,
                    approximate_timing_tolerance=req.approximate_timing_tolerance,
                    progress_callback=_progress,
                )
                run_dir = save_custom_experiment_run(
                    summary_df=summary_df,
                    transitions_df=transitions_df,
                    config=req.model_dump(),
                    results_dir=DEFAULT_RESULTS_DIR,
                )
                with self._lock:
                    cur = self._jobs.get(job_id)
                    if cur is not None:
                        cur.state = "completed"
                        cur.completed_steps = total_steps
                        cur.status_message = "Completed and saved under custom_runs/"
                        cur.run_id = run_dir.name
                    self._prune_finished_jobs_locked()
            except Exception as exc:
                logger.exception("Custom study job %s failed", job_id)
                sanitized_msg = self._sanitize_job_error(exc)
                with self._lock:
                    cur = self._jobs.get(job_id)
                    if cur is not None:
                        cur.state = "failed"
                        cur.status_message = "Failed"
                        cur.error = sanitized_msg
                    self._prune_finished_jobs_locked()

        self._executor.submit(_worker)
        return snapshot

    def get_job(self, job_id: str) -> CustomStudyJobResponse | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy() if job is not None else None

    @staticmethod
    def resolve_custom_run_dir(run_id: str):
        if not run_id or run_id.startswith(".") or "/" in run_id or "\\" in run_id or ".." in run_id:
            raise ValueError("Invalid custom run identifier")
        base = (DEFAULT_RESULTS_DIR / CUSTOM_RUNS_SUBDIR).resolve()
        candidate = (base / run_id).resolve()
        if candidate.parent != base or not candidate.is_dir():
            return None
        return candidate
