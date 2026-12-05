import type {
  AnalyticsSummaryResponse,
  ComparisonConfig,
  ComparisonCreatedResponse,
  CustomRunDetailResponse,
  CustomRunMetadata,
  CustomStudyConfig,
  CustomStudyJobResponse,
  DatasetKey,
  DatasetQueryResponse,
  HealthResponse,
  IdentityInvestigationConfig,
  IdentityInvestigationCreatedResponse,
  MetadataResponse,
  Perspective,
  ScopedComparisonResponse,
  ScopedIdentityInvestigationResponse,
  ScopedSimulationResponse,
  SimulationConfig,
  SimulationCreatedResponse,
  TimingSweepConfig,
  TimingSweepCreatedResponse,
  TimingSweepResponse,
} from "../types/api";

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
    throw new Error(detail);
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
