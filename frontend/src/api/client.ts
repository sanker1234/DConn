import type {
  AnalyticsSummaryResponse,
  ComparisonConfig,
  ComparisonCreatedResponse,
  CustomRunDetailResponse,
  CustomRunMetadata,
  CustomStudyConfig,
  CustomStudyJobResponse,
  CustomTopologyComparisonRequest,
  CustomTopologyCreateRequest,
  CustomTopologyInvestigationRequest,
  CustomTopologyRecord,
  CustomTopologySimulationRequest,
  CustomTopologyTTLInferenceRequest,
  CustomTopologyTimingSweepRequest,
  DatasetKey,
  DatasetQueryResponse,
  HealthResponse,
  IdentityInvestigationConfig,
  IdentityInvestigationCreatedResponse,
  MetadataResponse,
  Perspective,
  ScopedComparisonResponse,
  ScopedCustomSimulationSummary,
  ScopedIdentityInvestigationResponse,
  ScopedSimulationResponse,
  ScopedTTLInferenceResponse,
  SimulationConfig,
  SimulationCreatedResponse,
  Stage4DatasetInfo,
  Stage4DatasetKey,
  Stage4DatasetQueryResponse,
  Stage4FigureInfo,
  TTLInferenceConfig,
  TTLInferenceCreatedResponse,
  TimingSweepConfig,
  TimingSweepCreatedResponse,
  TimingSweepResponse,
} from "../types/api";

export class ApiHttpError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
  }
}

async function parseJsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (body && typeof body.detail === "string") {
        detail = body.detail;
      } else if (body && Array.isArray(body.detail)) {
        detail = body.detail
          .map((item) =>
            typeof item === "object" && item !== null && "msg" in item
              ? String((item as { msg: unknown }).msg)
              : JSON.stringify(item),
          )
          .join("; ");
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiHttpError(res.status, detail);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/v1/health");
  return parseJsonOrThrow<HealthResponse>(res);
}

export async function fetchMetadata(): Promise<MetadataResponse> {
  const res = await fetch("/api/v1/metadata");
  return parseJsonOrThrow<MetadataResponse>(res);
}

export async function createSimulation(
  config: SimulationConfig,
): Promise<SimulationCreatedResponse> {
  const res = await fetch("/api/v1/simulations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<SimulationCreatedResponse>(res);
}

export async function fetchSimulation(
  runId: string,
  perspective: Perspective,
): Promise<ScopedSimulationResponse> {
  const params = new URLSearchParams({ perspective });
  const res = await fetch(`/api/v1/simulations/${encodeURIComponent(runId)}?${params.toString()}`);
  return parseJsonOrThrow<ScopedSimulationResponse>(res);
}

export async function createComparison(
  config: ComparisonConfig,
): Promise<ComparisonCreatedResponse> {
  const res = await fetch("/api/v1/comparisons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<ComparisonCreatedResponse>(res);
}

export async function fetchComparison(
  comparisonId: string,
  perspective: Perspective,
): Promise<ScopedComparisonResponse> {
  const params = new URLSearchParams({ perspective });
  const res = await fetch(
    `/api/v1/comparisons/${encodeURIComponent(comparisonId)}?${params.toString()}`,
  );
  return parseJsonOrThrow<ScopedComparisonResponse>(res);
}

export async function createIdentityInvestigation(
  config: IdentityInvestigationConfig,
): Promise<IdentityInvestigationCreatedResponse> {
  const res = await fetch("/api/v1/identity/investigations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<IdentityInvestigationCreatedResponse>(res);
}

export async function fetchIdentityInvestigation(
  investigationId: string,
  perspective: Perspective,
): Promise<ScopedIdentityInvestigationResponse> {
  const params = new URLSearchParams({ perspective });
  const res = await fetch(
    `/api/v1/identity/investigations/${encodeURIComponent(investigationId)}?${params.toString()}`,
  );
  return parseJsonOrThrow<ScopedIdentityInvestigationResponse>(res);
}

export async function fetchDataset<TRow = Record<string, unknown>>(
  datasetKey: DatasetKey,
  filters?: {
    scenario?: string;
    node_count?: number;
    timing_jitter?: number;
    attack?: string;
    seed?: number;
  },
): Promise<DatasetQueryResponse<TRow>> {
  const params = new URLSearchParams();
  if (filters?.scenario) params.set("scenario", filters.scenario);
  if (filters?.node_count !== undefined) params.set("node_count", String(filters.node_count));
  if (filters?.timing_jitter !== undefined)
    params.set("timing_jitter", String(filters.timing_jitter));
  if (filters?.attack) params.set("attack", filters.attack);
  if (filters?.seed !== undefined) params.set("seed", String(filters.seed));
  const qs = params.toString();
  const res = await fetch(`/api/v1/datasets/${encodeURIComponent(datasetKey)}${qs ? `?${qs}` : ""}`);
  return parseJsonOrThrow<DatasetQueryResponse<TRow>>(res);
}

export async function fetchStage4Datasets(): Promise<Stage4DatasetInfo[]> {
  const res = await fetch("/api/v1/stage4/datasets");
  const body = await parseJsonOrThrow<{ datasets: Stage4DatasetInfo[] }>(res);
  return body.datasets;
}

export async function fetchStage4Dataset<TRow = Record<string, unknown>>(
  datasetKey: Stage4DatasetKey,
  filters?: {
    scenario?: string;
    node_count?: number;
    workload_regime?: string;
    attack?: string;
    attack_method?: string;
    inference_mode?: string;
    evaluation_target?: string;
    timing_jitter?: number;
    num_messages?: number;
    seed?: number;
  },
): Promise<Stage4DatasetQueryResponse<TRow>> {
  const params = new URLSearchParams();
  if (filters?.scenario) params.set("scenario", filters.scenario);
  if (filters?.node_count !== undefined) params.set("node_count", String(filters.node_count));
  if (filters?.workload_regime) params.set("workload_regime", filters.workload_regime);
  if (filters?.attack) params.set("attack", filters.attack);
  if (filters?.attack_method) params.set("attack_method", filters.attack_method);
  if (filters?.inference_mode) params.set("inference_mode", filters.inference_mode);
  if (filters?.evaluation_target) params.set("evaluation_target", filters.evaluation_target);
  if (filters?.timing_jitter !== undefined)
    params.set("timing_jitter", String(filters.timing_jitter));
  if (filters?.num_messages !== undefined) params.set("num_messages", String(filters.num_messages));
  if (filters?.seed !== undefined) params.set("seed", String(filters.seed));
  const qs = params.toString();
  const res = await fetch(
    `/api/v1/stage4/datasets/${encodeURIComponent(datasetKey)}${qs ? `?${qs}` : ""}`,
  );
  return parseJsonOrThrow<Stage4DatasetQueryResponse<TRow>>(res);
}

export async function fetchStage4Figures(): Promise<Stage4FigureInfo[]> {
  const res = await fetch("/api/v1/stage4/figures");
  const body = await parseJsonOrThrow<{ figures: Stage4FigureInfo[] }>(res);
  return body.figures;
}

export async function fetchAnalyticsSummary(params?: {
  node_count?: number;
  timing_jitter?: number;
}): Promise<AnalyticsSummaryResponse> {
  const qs = new URLSearchParams();
  if (params?.node_count !== undefined) qs.set("node_count", String(params.node_count));
  if (params?.timing_jitter !== undefined)
    qs.set("timing_jitter", String(params.timing_jitter));
  const q = qs.toString();
  const res = await fetch(`/api/v1/analytics/summary${q ? `?${q}` : ""}`);
  return parseJsonOrThrow<AnalyticsSummaryResponse>(res);
}

export async function startCustomStudy(
  config: CustomStudyConfig,
): Promise<CustomStudyJobResponse> {
  const res = await fetch("/api/v1/studies/custom", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<CustomStudyJobResponse>(res);
}

export async function fetchCustomStudyJob(
  jobId: string,
): Promise<CustomStudyJobResponse> {
  const res = await fetch(`/api/v1/studies/jobs/${encodeURIComponent(jobId)}`);
  return parseJsonOrThrow<CustomStudyJobResponse>(res);
}

export async function listCustomStudies(): Promise<CustomRunMetadata[]> {
  const res = await fetch("/api/v1/studies/custom");
  return parseJsonOrThrow<CustomRunMetadata[]>(res);
}

export async function fetchCustomStudyRun(
  runId: string,
): Promise<CustomRunDetailResponse> {
  const res = await fetch(`/api/v1/studies/custom/${encodeURIComponent(runId)}`);
  return parseJsonOrThrow<CustomRunDetailResponse>(res);
}

export async function createTimingSweep(
  config: TimingSweepConfig,
): Promise<TimingSweepCreatedResponse> {
  const res = await fetch("/api/v1/timing/sweeps", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<TimingSweepCreatedResponse>(res);
}

export async function fetchTimingSweep(sweepId: string): Promise<TimingSweepResponse> {
  const res = await fetch(`/api/v1/timing/sweeps/${encodeURIComponent(sweepId)}`);
  return parseJsonOrThrow<TimingSweepResponse>(res);
}

export async function createTTLInference(
  config: TTLInferenceConfig,
): Promise<TTLInferenceCreatedResponse> {
  const res = await fetch("/api/v1/ttl-inference", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  return parseJsonOrThrow<TTLInferenceCreatedResponse>(res);
}

export async function fetchTTLInference(
  inferenceId: string,
  perspective: Perspective,
  selectedEdge?: [number, number] | null,
): Promise<ScopedTTLInferenceResponse> {
  const params = new URLSearchParams({ perspective });
  if (selectedEdge) {
    params.set("selected_edge", `${selectedEdge[0]},${selectedEdge[1]}`);
  }
  const res = await fetch(
    `/api/v1/ttl-inference/${encodeURIComponent(inferenceId)}?${params.toString()}`,
  );
  return parseJsonOrThrow<ScopedTTLInferenceResponse>(res);
}

export async function fetchCustomTopologies(): Promise<CustomTopologyRecord[]> {
  const res = await fetch("/api/v1/custom-topologies");
  const body = await parseJsonOrThrow<{ topologies: CustomTopologyRecord[] }>(res);
  return body.topologies;
}

export async function saveCustomTopology(
  payload: CustomTopologyCreateRequest,
): Promise<CustomTopologyRecord> {
  const res = await fetch("/api/v1/custom-topologies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<CustomTopologyRecord>(res);
}

export async function deleteCustomTopology(
  topologyId: string,
): Promise<{ deleted: boolean; topology_id: string }> {
  const res = await fetch(`/api/v1/custom-topologies/${encodeURIComponent(topologyId)}`, {
    method: "DELETE",
  });
  return parseJsonOrThrow<{ deleted: boolean; topology_id: string }>(res);
}

export async function createCustomTopologySimulation(
  payload: CustomTopologySimulationRequest,
): Promise<SimulationCreatedResponse> {
  const res = await fetch("/api/v1/custom-topologies/simulations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<SimulationCreatedResponse>(res);
}

export async function fetchCustomTopologySimulations(
  perspective: Perspective,
): Promise<ScopedCustomSimulationSummary[]> {
  const params = new URLSearchParams({ perspective });
  const res = await fetch(`/api/v1/custom-topologies/simulations?${params.toString()}`);
  const body = await parseJsonOrThrow<{ runs: ScopedCustomSimulationSummary[] }>(res);
  return body.runs;
}

export async function createCustomTopologyComparison(
  payload: CustomTopologyComparisonRequest,
): Promise<ComparisonCreatedResponse> {
  const res = await fetch("/api/v1/custom-topologies/comparisons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<ComparisonCreatedResponse>(res);
}

export async function createCustomTopologyInvestigation(
  payload: CustomTopologyInvestigationRequest,
): Promise<IdentityInvestigationCreatedResponse> {
  const res = await fetch("/api/v1/custom-topologies/investigations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<IdentityInvestigationCreatedResponse>(res);
}

export async function createCustomTopologyTTLInference(
  payload: CustomTopologyTTLInferenceRequest,
): Promise<TTLInferenceCreatedResponse> {
  const res = await fetch("/api/v1/custom-topologies/ttl-inference", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<TTLInferenceCreatedResponse>(res);
}

export async function createCustomTopologyTimingSweep(
  payload: CustomTopologyTimingSweepRequest,
): Promise<TimingSweepCreatedResponse> {
  const res = await fetch("/api/v1/custom-topologies/timing-sweeps", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<TimingSweepCreatedResponse>(res);
}
