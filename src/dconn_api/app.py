"""FastAPI application factory and REST route definitions for DConn."""

from __future__ import annotations

from dataclasses import asdict
import json
import logging
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import pandas as pd

from dconn_api.services.analytics import (
    build_scenario_comparison_matrix,
    compute_graph_confusion_summary,
    compute_timing_jitter_deltas,
    derive_research_findings,
)
from dconn_api.services.data_loader import (
    DATASET_SPECS,
    compute_research_metadata,
    delete_custom_topology,
    list_custom_topologies,
    load_all_datasets,
    load_custom_topology,
    save_custom_topology,
)
from dconn_api.sanitizer import (
    project_evaluator_identity_investigation,
    project_evaluator_snapshot,
    project_evaluator_trace,
    project_evaluator_ttl_inference,
    project_observer_identity_investigation,
    project_observer_snapshot,
    project_observer_trace,
    project_observer_ttl_inference,
)
from dconn_api.schemas import (
    ComparisonCreateRequest,
    ComparisonCreatedResponse,
    CustomStudyCreateRequest,
    CustomStudyJobResponse,
    CustomTopologyComparisonRequest,
    CustomTopologyCreateRequest,
    CustomTopologyInvestigationRequest,
    CustomTopologyListResponse,
    CustomTopologyRecordResponse,
    CustomTopologySimulationRequest,
    CustomTopologyTTLInferenceRequest,
    CustomTopologyTimingSweepRequest,
    EvaluatorComparisonResponse,
    EvaluatorCustomSimulationListResponse,
    EvaluatorCustomSimulationSummary,
    EvaluatorIdentityInvestigationResponse,
    EvaluatorSimulationResponse,
    EvaluatorTTLInferenceResponse,
    EvaluatorTraceResponse,
    HealthResponse,
    IdentityInvestigationCreateRequest,
    IdentityInvestigationCreatedResponse,
    ObserverComparisonResponse,
    ObserverCustomSimulationListResponse,
    ObserverCustomSimulationSummary,
    ObserverIdentityInvestigationResponse,
    ObserverSimulationResponse,
    ObserverTTLInferenceResponse,
    ObserverTraceResponse,
    Perspective,
    SimulationCreateRequest,
    SimulationCreatedResponse,
    TTLInferenceCreateRequest,
    TTLInferenceCreatedResponse,
    TimingSweepCreateRequest,
    TimingSweepCreatedResponse,
    TimingSweepResponse,
)
from dconn_api.stage4_data import (
    dataframe_to_json_records,
    list_stage4_dataset_catalog,
    list_stage4_figures,
    query_stage4_dataset,
    resolve_stage4_figure_path,
    sanitize_json_value,
)
from dconn_api.store import ResearchWorkbenchStore

logger = logging.getLogger("dconn_api.app")


def _parse_edge_param(selected_edge: str | None) -> tuple[int, int] | None:
    if not selected_edge:
        return None
    parts = [p.strip() for p in selected_edge.split(",")]
    if len(parts) != 2:
        raise HTTPException(status_code=422, detail="selected_edge must be formatted as 'u,v'")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="selected_edge endpoints must be integers") from exc


def create_app() -> FastAPI:
    app = FastAPI(
        title="DConn Research Workbench API",
        version="0.1.0",
        description="REST API wrapping the dconn mesh privacy simulator, datasets, and Observer/Evaluator scoping.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    store = ResearchWorkbenchStore()
    app.state.store = store

    # ------------------------------------------------------------------
    # Read-Only Health, Metadata & Canonical Research Datasets (GET)
    # ------------------------------------------------------------------

    @app.get("/api/v1/health", response_model=HealthResponse)
    def get_health() -> HealthResponse:
        bundle = load_all_datasets()
        meta = compute_research_metadata(bundle)
        custom_runs = store.list_custom_runs()
        return HealthResponse(
            status="ok",
            engine_ready=True,
            datasets_valid=bundle.valid_count,
            datasets_total=bundle.total_count,
            total_records=meta.total_records,
            custom_run_count=len(custom_runs),
        )

    @app.get("/api/v1/metadata")
    def get_metadata() -> dict[str, Any]:
        bundle = load_all_datasets()
        meta = compute_research_metadata(bundle)
        out = asdict(meta)
        out["figures"] = [p.name for p in bundle.figures]
        out["datasets"] = {
            k: {
                "filename": v.path.name,
                "label": v.label,
                "valid": v.valid,
                "row_count": v.row_count,
                "columns": v.columns,
            }
            for k, v in bundle.statuses.items()
        }
        return out

    @app.get("/api/v1/datasets/{dataset_key}")
    def get_dataset(
        dataset_key: str,
        scenario: str | None = None,
        node_count: int | None = None,
        timing_jitter: float | None = None,
        attack: str | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        if dataset_key not in DATASET_SPECS:
            raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'")
        bundle = load_all_datasets()
        df_map = {
            "correlation_transitions": bundle.correlation_transitions,
            "correlation_seed_means": bundle.correlation_seed_means,
            "correlation_summary": bundle.correlation_summary,
            "graph_runs": bundle.graph_runs,
            "graph_summary": bundle.graph_summary,
        }
        df = df_map[dataset_key].copy()
        total_rows = int(len(df))
        if scenario and "scenario" in df.columns:
            df = df[df["scenario"] == scenario]
        if node_count is not None and "node_count" in df.columns:
            df = df[df["node_count"] == node_count]
        if timing_jitter is not None and "timing_jitter" in df.columns:
            df = df[df["timing_jitter"].sub(timing_jitter).abs() < 1e-9]
        if attack and "attack" in df.columns:
            df = df[df["attack"] == attack]
        if seed is not None and "seed" in df.columns:
            df = df[df["seed"] == seed]

        return {
            "dataset_key": dataset_key,
            "filename": str(DATASET_SPECS[dataset_key]["filename"]),
            "columns": list(df.columns),
            "total_rows": total_rows,
            "filtered_rows": int(len(df)),
            "rows": dataframe_to_json_records(df),
        }

    @app.get("/api/v1/analytics/summary")
    def get_analytics_summary(
        node_count: int | None = None,
        timing_jitter: float = 0.0,
    ) -> dict[str, Any]:
        bundle = load_all_datasets()
        matrix_df = build_scenario_comparison_matrix(bundle, node_count=node_count, timing_jitter=timing_jitter)
        timing_df = compute_timing_jitter_deltas(bundle)
        confusion_df = compute_graph_confusion_summary(bundle)
        findings = derive_research_findings(bundle)
        return {
            "scenario_matrix": matrix_df.where(pd.notnull(matrix_df), None).to_dict(orient="records"),
            "timing_deltas": timing_df.to_dict(orient="records"),
            "confusion_summary": confusion_df.to_dict(orient="records"),
            "findings": findings,
        }

    # ------------------------------------------------------------------
    # Simulation Lifecycle: POST to Run/Create, GET to Retrieve
    # ------------------------------------------------------------------

    @app.post("/api/v1/simulations", response_model=SimulationCreatedResponse)
    def create_simulation(req: SimulationCreateRequest, response: Response) -> SimulationCreatedResponse:
        rec, cached = store.create_simulation(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return SimulationCreatedResponse(
            run_id=rec.run_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get(
        "/api/v1/simulations/{run_id}",
        response_model=ObserverSimulationResponse | EvaluatorSimulationResponse,
    )
    def get_simulation(
        run_id: str,
        perspective: Perspective = Query(default="observer"),
        selected_edge: str | None = Query(default=None, description="Optional 'u,v' edge to inspect"),
    ) -> ObserverSimulationResponse | EvaluatorSimulationResponse:
        rec = store.get_simulation(run_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Simulation '{run_id}' not found")
        edge_pair = _parse_edge_param(selected_edge)
        if perspective == "observer":
            return project_observer_snapshot(
                run_id=rec.run_id,
                config=rec.config,
                snapshot=rec.snapshot,
                announcements_raw=rec.announcements,
                selected_edge=edge_pair,
            )
        return project_evaluator_snapshot(
            run_id=rec.run_id,
            perspective=perspective,
            config=rec.config,
            snapshot=rec.snapshot,
            selected_edge=edge_pair,
        )

    @app.get(
        "/api/v1/simulations/{run_id}/trace",
        response_model=ObserverTraceResponse | EvaluatorTraceResponse,
    )
    def get_simulation_trace(
        run_id: str,
        perspective: Perspective = Query(default="observer"),
    ) -> ObserverTraceResponse | EvaluatorTraceResponse:
        rec = store.get_simulation(run_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Simulation '{run_id}' not found")
        if perspective == "observer":
            return project_observer_trace(
                run_id=rec.run_id,
                config=rec.config,
                snapshot=rec.snapshot,
                announcements_raw=rec.announcements,
            )
        return project_evaluator_trace(
            run_id=rec.run_id,
            perspective=perspective,
            config=rec.config,
            snapshot=rec.snapshot,
        )

    # ------------------------------------------------------------------
    # Scenario Comparison Lifecycle: POST then GET
    # ------------------------------------------------------------------

    @app.post("/api/v1/comparisons", response_model=ComparisonCreatedResponse)
    def create_comparison(req: ComparisonCreateRequest, response: Response) -> ComparisonCreatedResponse:
        rec, cached = store.create_comparison(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return ComparisonCreatedResponse(
            comparison_id=rec.comparison_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get(
        "/api/v1/comparisons/{comparison_id}",
        response_model=ObserverComparisonResponse | EvaluatorComparisonResponse,
    )
    def get_comparison(
        comparison_id: str,
        perspective: Perspective = Query(default="observer"),
    ) -> ObserverComparisonResponse | EvaluatorComparisonResponse:
        rec = store.get_comparison(comparison_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Comparison '{comparison_id}' not found")

        if perspective == "observer":
            obs_scenarios = {
                sc: project_observer_snapshot(
                    run_id=f"{rec.comparison_id}_{sc}",
                    config=SimulationCreateRequest(
                        scenario=sc,  # type: ignore[arg-type]
                        node_count=rec.config.node_count,
                        seed=rec.config.seed,
                        epoch=rec.config.epoch,
                        ttl=rec.config.ttl,
                        transmission_delay=rec.config.transmission_delay,
                        timing_jitter=rec.config.timing_jitter,
                    ),
                    snapshot=snap,
                )
                for sc, snap in rec.snapshots.items()
            }
            return ObserverComparisonResponse(
                comparison_id=rec.comparison_id,
                config=rec.config,
                scenarios=obs_scenarios,  # type: ignore[arg-type]
            )

        eval_scenarios = {
            sc: project_evaluator_snapshot(
                run_id=f"{rec.comparison_id}_{sc}",
                perspective=perspective,
                config=SimulationCreateRequest(
                    scenario=sc,  # type: ignore[arg-type]
                    node_count=rec.config.node_count,
                    seed=rec.config.seed,
                    epoch=rec.config.epoch,
                    ttl=rec.config.ttl,
                    transmission_delay=rec.config.transmission_delay,
                    timing_jitter=rec.config.timing_jitter,
                ),
                snapshot=snap,
            )
            for sc, snap in rec.snapshots.items()
        }
        return EvaluatorComparisonResponse(
            comparison_id=rec.comparison_id,
            perspective=perspective,
            config=rec.config,
            summary=rec.summary_rows,
            scenarios=eval_scenarios,  # type: ignore[arg-type]
        )

    # ------------------------------------------------------------------
    # Multi-Epoch Identity Investigation Lifecycle: POST then GET
    # ------------------------------------------------------------------

    @app.post("/api/v1/identity/investigations", response_model=IdentityInvestigationCreatedResponse)
    def create_identity_investigation(
        req: IdentityInvestigationCreateRequest,
        response: Response,
    ) -> IdentityInvestigationCreatedResponse:
        rec, cached = store.create_investigation(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return IdentityInvestigationCreatedResponse(
            investigation_id=rec.investigation_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get(
        "/api/v1/identity/investigations/{investigation_id}",
        response_model=ObserverIdentityInvestigationResponse | EvaluatorIdentityInvestigationResponse,
    )
    def get_identity_investigation(
        investigation_id: str,
        perspective: Perspective = Query(default="observer"),
    ) -> ObserverIdentityInvestigationResponse | EvaluatorIdentityInvestigationResponse:
        rec = store.get_investigation(investigation_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found")
        if perspective == "observer":
            return project_observer_identity_investigation(
                investigation_id=rec.investigation_id,
                config=rec.config,
                multi_run=rec.multi_run,
                corr_results=rec.corr_results,
            )
        return project_evaluator_identity_investigation(
            investigation_id=rec.investigation_id,
            perspective=perspective,
            config=rec.config,
            multi_run=rec.multi_run,
            corr_results=rec.corr_results,
        )

    # ------------------------------------------------------------------
    # Timing Tolerance Sweeps: POST then GET
    # ------------------------------------------------------------------

    @app.post("/api/v1/timing/sweeps", response_model=TimingSweepCreatedResponse)
    def create_timing_sweep(
        req: TimingSweepCreateRequest,
        response: Response,
    ) -> TimingSweepCreatedResponse:
        rec, cached = store.create_sweep(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return TimingSweepCreatedResponse(
            sweep_id=rec.sweep_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get("/api/v1/timing/sweeps/{sweep_id}", response_model=TimingSweepResponse)
    def get_timing_sweep(sweep_id: str) -> TimingSweepResponse:
        rec = store.get_sweep(sweep_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Timing sweep '{sweep_id}' not found")
        return TimingSweepResponse(sweep_id=rec.sweep_id, config=rec.config, rows=rec.rows)

    # ------------------------------------------------------------------
    # Stage 3 TTL-Causality Inference Lifecycle: POST then GET
    # ------------------------------------------------------------------

    @app.post("/api/v1/ttl-inference", response_model=TTLInferenceCreatedResponse)
    def create_ttl_inference(
        req: TTLInferenceCreateRequest,
        response: Response,
    ) -> TTLInferenceCreatedResponse:
        rec, cached = store.create_ttl_inference(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return TTLInferenceCreatedResponse(
            inference_id=rec.inference_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get(
        "/api/v1/ttl-inference/{inference_id}",
        response_model=ObserverTTLInferenceResponse | EvaluatorTTLInferenceResponse,
    )
    def get_ttl_inference(
        inference_id: str,
        perspective: Perspective = Query(default="observer"),
        selected_edge: str | None = Query(default=None, description="Optional 'u,v' edge to inspect"),
    ) -> ObserverTTLInferenceResponse | EvaluatorTTLInferenceResponse:
        rec = store.get_ttl_inference(inference_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"TTL inference '{inference_id}' not found")
        edge_pair = _parse_edge_param(selected_edge)
        if perspective == "observer":
            return project_observer_ttl_inference(
                inference_id=rec.inference_id,
                config=rec.config,
                graph=rec.graph,
                scenarios=rec.scenarios,
                selected_edge=edge_pair,
            )
        return project_evaluator_ttl_inference(
            inference_id=rec.inference_id,
            perspective=perspective,
            config=rec.config,
            graph=rec.graph,
            scenarios=rec.scenarios,
            selected_edge=edge_pair,
        )

    # ------------------------------------------------------------------
    # Isolated Custom Studies (results/processed/custom_runs/)
    # ------------------------------------------------------------------

    @app.post(
        "/api/v1/studies/custom",
        response_model=CustomStudyJobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def start_custom_study(req: CustomStudyCreateRequest) -> CustomStudyJobResponse:
        return store.start_custom_study(req)

    @app.get("/api/v1/studies/jobs/{job_id}", response_model=CustomStudyJobResponse)
    def get_custom_study_job(job_id: str) -> CustomStudyJobResponse:
        job = store.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Custom study job '{job_id}' not found")
        return job

    @app.get("/api/v1/studies/custom")
    def list_custom_studies() -> list[dict[str, Any]]:
        runs = store.list_custom_runs()
        out = []
        for item in runs:
            clean = {k: v for k, v in item.items() if k != "path"}
            out.append(clean)
        return out

    @app.get("/api/v1/studies/custom/{run_id}")
    def get_custom_study_run(run_id: str) -> dict[str, Any]:
        try:
            run_dir = store.resolve_custom_run_dir(run_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid custom run identifier") from exc
        if run_dir is None:
            raise HTTPException(status_code=404, detail=f"Custom run '{run_id}' not found")

        meta_path = run_dir / "metadata.json"
        summary_path = run_dir / "summary.csv"
        transitions_path = run_dir / "transitions.csv"
        for req_path in (meta_path, summary_path, transitions_path):
            if not req_path.is_file():
                raise HTTPException(
                    status_code=404,
                    detail=f"Custom run '{run_id}' is missing required artifact '{req_path.name}'",
                )

        try:
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Malformed metadata for custom run %s (%s)", run_id, type(exc).__name__)
            raise HTTPException(
                status_code=422,
                detail=f"Custom run '{run_id}' has malformed metadata",
            ) from exc

        if not isinstance(raw_meta, dict):
            raise HTTPException(
                status_code=422,
                detail=f"Custom run '{run_id}' metadata must be a JSON object",
            )

        try:
            summary_df = pd.read_csv(summary_path)
            transitions_df = pd.read_csv(transitions_path)
        except (
            OSError,
            UnicodeDecodeError,
            pd.errors.EmptyDataError,
            pd.errors.ParserError,
            ValueError,
        ) as exc:
            logger.warning("Malformed CSV data for custom run %s (%s)", run_id, type(exc).__name__)
            raise HTTPException(
                status_code=422,
                detail=f"Custom run '{run_id}' contains empty or malformed CSV data",
            ) from exc

        return {
            "metadata": sanitize_json_value(raw_meta),
            "summary": dataframe_to_json_records(summary_df),
            "transitions": dataframe_to_json_records(transitions_df),
        }

    # ------------------------------------------------------------------
    # Stage 4 Research Datasets & Figure Gallery (Read-Only)
    # ------------------------------------------------------------------

    @app.get("/api/v1/stage4/datasets")
    def get_stage4_datasets() -> dict[str, Any]:
        try:
            datasets = list_stage4_dataset_catalog()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Stage 4 dataset missing: {exc}") from exc
        return {"datasets": datasets}

    @app.get("/api/v1/stage4/datasets/{dataset_key}")
    def get_stage4_dataset(
        dataset_key: str,
        scenario: Literal["B0", "B1", "B2", "B3"] | None = None,
        node_count: int | None = Query(default=None, ge=2, le=500),
        workload_regime: Literal["stationary", "varying_sources"] | None = None,
        attack: (
            Literal[
                "direct",
                "exact_traffic",
                "exact_message_aware",
                "approximate_traffic",
                "approximate_message_aware",
                "announcement_only",
                "ttl_causality",
            ]
            | None
        ) = None,
        attack_method: Literal["announcement_only", "ttl_causality"] | None = None,
        inference_mode: (
            Literal[
                "explicit_neighbours",
                "unique_candidate_only",
                "ambiguity_bounded",
                "all_candidates",
            ]
            | None
        ) = None,
        evaluation_target: (
            Literal["first_arrival_forwarding_edges", "physical_graph_edges"] | None
        ) = None,
        timing_jitter: float | None = Query(default=None, ge=0.0, allow_inf_nan=False),
        num_messages: int | None = Query(default=None, ge=1, le=1000),
        seed: int | None = None,
    ) -> dict[str, Any]:
        try:
            return query_stage4_dataset(
                dataset_key,
                scenario=scenario,
                node_count=node_count,
                workload_regime=workload_regime,
                attack=attack,
                attack_method=attack_method,
                inference_mode=inference_mode,
                evaluation_target=evaluation_target,
                timing_jitter=timing_jitter,
                num_messages=num_messages,
                seed=seed,
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown Stage 4 dataset '{dataset_key}'",
            ) from exc
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail=f"Stage 4 dataset file not found: {exc}",
            ) from exc

    @app.get("/api/v1/stage4/figures")
    def get_stage4_figures() -> dict[str, Any]:
        try:
            figures = list_stage4_figures()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Stage 4 figure missing: {exc}") from exc
        return {"figures": figures}

    @app.get("/api/v1/stage4/figures/{filename:path}")
    def get_stage4_figure(filename: str) -> FileResponse:
        try:
            fig_path = resolve_stage4_figure_path(filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (KeyError, FileNotFoundError) as exc:
            raise HTTPException(
                status_code=404,
                detail=f"Unknown or missing Stage 4 figure '{filename}'",
            ) from exc
        return FileResponse(path=fig_path, media_type="image/png", filename=fig_path.name)

    # ------------------------------------------------------------------
    # Additive Custom Topology Save/Load & Explicit Simulation Routes
    # ------------------------------------------------------------------

    @app.get("/api/v1/custom-topologies", response_model=CustomTopologyListResponse)
    def get_custom_topologies() -> CustomTopologyListResponse:
        return CustomTopologyListResponse(
            topologies=[
                CustomTopologyRecordResponse(**item) for item in list_custom_topologies()
            ]
        )

    @app.post(
        "/api/v1/custom-topologies",
        response_model=CustomTopologyRecordResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_custom_topology(req: CustomTopologyCreateRequest) -> CustomTopologyRecordResponse:
        saved = save_custom_topology(
            name=req.name,
            nodes=[n.model_dump() for n in req.nodes],
            edges=[e.model_dump() for e in req.edges],
            source_node_id=req.source_node_id,
        )
        return CustomTopologyRecordResponse(**saved)

    @app.get(
        "/api/v1/custom-topologies/simulations",
        response_model=ObserverCustomSimulationListResponse | EvaluatorCustomSimulationListResponse,
    )
    def list_custom_topology_simulations(
        perspective: Perspective = Query(default="observer"),
    ) -> ObserverCustomSimulationListResponse | EvaluatorCustomSimulationListResponse:
        metas = store.list_custom_topology_simulations()
        if perspective == "observer":
            return ObserverCustomSimulationListResponse(
                runs=[
                    ObserverCustomSimulationSummary(
                        run_id=m.run_id,
                        created_at=m.created_at,
                        topology_name=m.topology_name,
                        node_count=m.node_count,
                        scenario=m.scenario,  # type: ignore[arg-type]
                        seed=m.seed,
                        epoch=m.epoch,
                        ttl=m.ttl,
                        transmission_delay=m.transmission_delay,
                        timing_jitter=m.timing_jitter,
                    )
                    for m in metas
                ]
            )
        return EvaluatorCustomSimulationListResponse(
            perspective=perspective,
            runs=[
                EvaluatorCustomSimulationSummary(
                    run_id=m.run_id,
                    created_at=m.created_at,
                    topology_name=m.topology_name,
                    node_count=m.node_count,
                    edge_count=m.edge_count,
                    scenario=m.scenario,  # type: ignore[arg-type]
                    source_node_id=m.source_node_id,
                    destination_node_id=m.destination_node_id,
                    message_id=m.message_id,
                    payload_label=m.payload_label,
                    seed=m.seed,
                    epoch=m.epoch,
                    ttl=m.ttl,
                    transmission_delay=m.transmission_delay,
                    timing_jitter=m.timing_jitter,
                    perspective=perspective,
                )
                for m in metas
            ],
        )

    @app.post("/api/v1/custom-topologies/simulations", response_model=SimulationCreatedResponse)
    def create_custom_topology_simulation(
        req: CustomTopologySimulationRequest,
        response: Response,
    ) -> SimulationCreatedResponse:
        rec, cached = store.create_custom_topology_simulation(req)
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return SimulationCreatedResponse(
            run_id=rec.run_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.post("/api/v1/custom-topologies/comparisons", response_model=ComparisonCreatedResponse)
    def create_custom_topology_comparison(
        req: CustomTopologyComparisonRequest,
        response: Response,
    ) -> ComparisonCreatedResponse:
        try:
            rec, cached = store.create_custom_topology_comparison(req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return ComparisonCreatedResponse(
            comparison_id=rec.comparison_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.post(
        "/api/v1/custom-topologies/investigations",
        response_model=IdentityInvestigationCreatedResponse,
    )
    def create_custom_topology_investigation(
        req: CustomTopologyInvestigationRequest,
        response: Response,
    ) -> IdentityInvestigationCreatedResponse:
        try:
            rec, cached = store.create_custom_topology_investigation(req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return IdentityInvestigationCreatedResponse(
            investigation_id=rec.investigation_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.post("/api/v1/custom-topologies/ttl-inference", response_model=TTLInferenceCreatedResponse)
    def create_custom_topology_ttl_inference(
        req: CustomTopologyTTLInferenceRequest,
        response: Response,
    ) -> TTLInferenceCreatedResponse:
        try:
            rec, cached = store.create_custom_topology_ttl_inference(req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return TTLInferenceCreatedResponse(
            inference_id=rec.inference_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.post("/api/v1/custom-topologies/timing-sweeps", response_model=TimingSweepCreatedResponse)
    def create_custom_topology_timing_sweep(
        req: CustomTopologyTimingSweepRequest,
        response: Response,
    ) -> TimingSweepCreatedResponse:
        try:
            rec, cached = store.create_custom_topology_timing_sweep(req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        response.status_code = status.HTTP_200_OK if cached else status.HTTP_201_CREATED
        return TimingSweepCreatedResponse(
            sweep_id=rec.sweep_id,
            created_at=rec.created_at,
            cached=cached,
            config=rec.config,
        )

    @app.get(
        "/api/v1/custom-topologies/{topology_id}",
        response_model=CustomTopologyRecordResponse,
    )
    def get_custom_topology(topology_id: str) -> CustomTopologyRecordResponse:
        try:
            record = load_custom_topology(topology_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if record is None:
            raise HTTPException(status_code=404, detail=f"Custom topology '{topology_id}' not found")
        return CustomTopologyRecordResponse(**record)

    @app.delete("/api/v1/custom-topologies/{topology_id}")
    def remove_custom_topology(topology_id: str) -> dict[str, Any]:
        try:
            deleted = delete_custom_topology(topology_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Custom topology '{topology_id}' not found")
        return {"deleted": True, "topology_id": topology_id}

    return app


app = create_app()
