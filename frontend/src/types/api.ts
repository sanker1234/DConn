export type ScenarioCode = "B0" | "B1" | "B2" | "B3";
export type Perspective = "observer" | "evaluator_truth" | "evaluator_overlay";
export type ProjectionMode = "2d" | "2.5d" | "3d";
export type ElevationMode = "flat" | "synthetic_tx" | "eval_degree";
export type WorkspaceId = "simulator" | "experiments" | "identity" | "graph" | "timing";
export type CorrelationAttackKind = "direct" | "exact_traffic" | "approximate_traffic";

export interface SimulationConfig {
  scenario: ScenarioCode;
  node_count: number;
  seed: number;
  epoch: number;
  ttl: number;
  transmission_delay: number;
  timing_jitter: number;
  extra_edge_probability: number;
}

export interface SimulationCreatedResponse {
  run_id: string;
  created_at: string;
  cached: boolean;
  config: SimulationConfig;
}

export interface ObserverAnnouncement {
  identity: string;
  epoch: number;
  protocol_version?: number;
  announcement_id?: string;
  neighbours?: string[];
}

export interface ObserverNode {
  slot: number;
  x: number;
  y: number;
  visible_id: string;
  short_id: string;
  tx_count: number;
  announcement: ObserverAnnouncement | null;
}

export interface ObserverTransmissionEvent {
  event_idx: number;
  sender_slot: number;
  sender_visible: string;
  ttl: number;
  time: number;
  message_id: string;
}

export interface ObserverTelemetry {
  observed_nodes: number;
  inferred_link_count: number;
  observed_tx_count: number;
  disclosure_mode: "ordinary_list" | "minimum_disclosure_token";
}

export interface ObserverSimulationResponse {
  run_id: string;
  perspective: "observer";
  config: SimulationConfig;
  nodes: ObserverNode[];
  announcements: ObserverAnnouncement[];
  inferred_edges: [number, number][];
  selected_edge: [number, number] | null;
  transmissions: ObserverTransmissionEvent[];
  telemetry: ObserverTelemetry;
}

export interface EvaluatorNode {
  id: number;
  x: number;
  y: number;
  degree: number;
  visible_id: string;
  short_id: string;
  delivered: boolean;
  delivery_time: number | null;
  neighbours: number[];
  inferred_neighbours: number[];
  tx_count: number;
  announcement: Record<string, unknown> | null;
}

export interface EvaluatorEdgeClassification {
  u: number;
  v: number;
  status: "tp" | "fp" | "fn" | "truth";
}

export interface EvaluatorTransmissionEvent {
  event_idx: number;
  sender: number;
  receiver: number;
  sender_visible: string;
  ttl: number;
  time: number;
  delivery_time: number | null;
  message_id: string;
}

export interface EvaluatorSimulationResponse {
  run_id: string;
  perspective: "evaluator_truth" | "evaluator_overlay";
  config: SimulationConfig;
  nodes: EvaluatorNode[];
  ground_truth_edges: [number, number][];
  inferred_edges: [number, number][];
  edge_classifications: EvaluatorEdgeClassification[];
  selected_edge: [number, number] | null;
  transmissions: EvaluatorTransmissionEvent[];
  metrics: {
    true_positives: number;
    false_positives: number;
    false_negatives: number;
    precision: number;
    recall: number;
    f1_score: number;
    jaccard: number;
  };
  delivery_ratio: number;
  latency_stats: {
    delivered_messages: number;
    mean_latency: number | null;
    median_latency: number | null;
    p95_latency: number | null;
  };
  overhead: {
    transmissions: number;
    estimated_bytes: number | null;
  };
  duplicate_drops: number;
}

export type ScopedSimulationResponse =
  | ObserverSimulationResponse
  | EvaluatorSimulationResponse;

export interface HealthResponse {
  status: "ok";
  engine_ready: boolean;
  datasets_valid: number;
  datasets_total: number;
  total_records: number;
  custom_run_count: number;
}

export interface DatasetDescriptor {
  filename: string;
  label: string;
  valid: boolean;
  row_count: number;
  columns: string[];
}

export interface MetadataResponse {
  scenarios: ScenarioCode[];
  node_counts: number[];
  max_node_count: number | null;
  seeds: number[];
  epochs: number[];
  epoch_transitions: string[];
  timing_jitters: number[];
  correlation_attacks: CorrelationAttackKind[];
  graph_attacks: string[];
  all_attacks: string[];
  figure_count: number;
  total_records: number;
  correlation_record_count: number;
  graph_record_count: number;
  figures: string[];
  datasets: Record<string, DatasetDescriptor>;
}

// ---------------------------------------------------------------------------
// Comparisons (POST/GET /api/v1/comparisons)
// ---------------------------------------------------------------------------

export interface ComparisonConfig {
  node_count: number;
  seed: number;
  epoch: number;
  ttl: number;
  transmission_delay: number;
  timing_jitter: number;
}

export interface ComparisonCreatedResponse {
  comparison_id: string;
  created_at: string;
  cached: boolean;
  config: ComparisonConfig;
}

export interface EvaluatorComparisonSummaryRow {
  scenario: ScenarioCode;
  dynamic_id: boolean;
  restricted_disclosure: boolean;
  delivery_ratio: number;
  mean_latency: number | null;
  p95_latency: number | null;
  transmissions: number;
  duplicate_drops: number;
  ground_truth_edges: number;
  inferred_edges: number;
  graph_f1: number;
  graph_jaccard: number;
}

export interface ObserverComparisonResponse {
  comparison_id: string;
  perspective: "observer";
  config: ComparisonConfig;
  scenarios: Record<ScenarioCode, ObserverSimulationResponse>;
}

export interface EvaluatorComparisonResponse {
  comparison_id: string;
  perspective: "evaluator_truth" | "evaluator_overlay";
  config: ComparisonConfig;
  summary: EvaluatorComparisonSummaryRow[];
  scenarios: Record<ScenarioCode, EvaluatorSimulationResponse>;
}

export type ScopedComparisonResponse =
  | ObserverComparisonResponse
  | EvaluatorComparisonResponse;

// ---------------------------------------------------------------------------
// Identity Investigations (POST/GET /api/v1/identity/investigations)
// ---------------------------------------------------------------------------

export interface IdentityInvestigationConfig {
  scenario: ScenarioCode;
  node_count: number;
  seed: number;
  epochs: number[];
  ttl: number;
  transmission_delay: number;
  timing_jitter: number;
  timing_tolerance: number;
}

export interface IdentityInvestigationCreatedResponse {
  investigation_id: string;
  created_at: string;
  cached: boolean;
  config: IdentityInvestigationConfig;
}

export interface ObservedInvestigationEvent {
  sender: string;
  message_id: string;
  ttl: number;
  time: number;
}

export interface IdentitySignatureEvidence {
  visible_id: string;
  tx_count: number;
  ttl_sequence: number[];
  timestamps: number[];
  intervals: number[];
}

export interface ObserverEpochTimeline {
  epoch: number;
  observed_events: ObservedInvestigationEvent[];
  signatures: IdentitySignatureEvidence[];
}

export interface ObserverTransitionPredictions {
  previous_epoch: number;
  current_epoch: number;
  direct_predicted_links: [string, string][];
  exact_predicted_links: [string, string][];
  approximate_predicted_links: [string, string][];
}

export interface ObserverIdentityInvestigationResponse {
  investigation_id: string;
  perspective: "observer";
  config: IdentityInvestigationConfig;
  epochs: ObserverEpochTimeline[];
  transitions: ObserverTransitionPredictions[];
}

export interface EvaluatorAttackMetrics {
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  precision: number;
  recall: number;
  f1_score: number;
}

export interface EvaluatorEpochDetail {
  epoch: number;
  observed_events: ObservedInvestigationEvent[];
  signatures: IdentitySignatureEvidence[];
  identity_to_node: Record<string, number>;
}

export interface EvaluatorTransitionResult {
  previous_epoch: number;
  current_epoch: number;
  direct_predicted_links: [string, string][];
  exact_predicted_links: [string, string][];
  approximate_predicted_links: [string, string][];
  true_links: [string, string][];
  direct_metrics: EvaluatorAttackMetrics;
  exact_metrics: EvaluatorAttackMetrics;
  approximate_metrics: EvaluatorAttackMetrics;
}

export interface EvaluatorIdentityInvestigationResponse {
  investigation_id: string;
  perspective: "evaluator_truth" | "evaluator_overlay";
  config: IdentityInvestigationConfig;
  epochs: EvaluatorEpochDetail[];
  transitions: EvaluatorTransitionResult[];
}

export type ScopedIdentityInvestigationResponse =
  | ObserverIdentityInvestigationResponse
  | EvaluatorIdentityInvestigationResponse;

// ---------------------------------------------------------------------------
// Datasets, Analytics & Custom Studies
// ---------------------------------------------------------------------------

export type DatasetKey =
  | "correlation_transitions"
  | "correlation_seed_means"
  | "correlation_summary"
  | "graph_runs"
  | "graph_summary";

export interface CorrelationSummaryRow {
  scenario: ScenarioCode;
  node_count: number;
  timing_jitter: number;
  attack: CorrelationAttackKind;
  precision_mean: number;
  precision_std: number;
  recall_mean: number;
  recall_std: number;
  f1_mean: number;
  f1_std: number;
  seed_count: number;
}

export interface CorrelationTransitionRow {
  scenario: ScenarioCode;
  node_count: number;
  seed: number;
  timing_jitter: number;
  previous_epoch: number;
  current_epoch: number;
  attack: CorrelationAttackKind;
  precision: number;
  recall: number;
  f1_score: number;
}

export interface CorrelationSeedMeanRow {
  scenario: ScenarioCode;
  node_count: number;
  seed: number;
  timing_jitter: number;
  attack: CorrelationAttackKind;
  precision: number;
  recall: number;
  f1_score: number;
  transitions: number;
}

export interface GraphSummaryRow {
  scenario: ScenarioCode;
  node_count: number;
  attack: string;
  precision_mean: number;
  precision_std: number;
  recall_mean: number;
  recall_std: number;
  f1_mean: number;
  f1_std: number;
  jaccard_mean: number;
  jaccard_std: number;
  seed_count: number;
}

export interface GraphRunRow {
  scenario: ScenarioCode;
  node_count: number;
  seed: number;
  epoch: number;
  attack: string;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  precision: number;
  recall: number;
  f1_score: number;
  jaccard: number;
  inferred_edges: number;
  ground_truth_edges: number;
}

export interface DatasetQueryResponse<TRow = Record<string, unknown>> {
  dataset_key: DatasetKey;
  filename: string;
  columns: string[];
  total_rows: number;
  filtered_rows: number;
  rows: TRow[];
}

export interface ScenarioMatrixRow {
  scenario: ScenarioCode;
  direct_f1: number | null;
  direct_precision: number | null;
  direct_recall: number | null;
  exact_traffic_f1: number | null;
  exact_traffic_precision: number | null;
  exact_traffic_recall: number | null;
  approximate_traffic_f1: number | null;
  approximate_traffic_precision: number | null;
  approximate_traffic_recall: number | null;
  graph_f1: number | null;
  graph_jaccard: number | null;
  graph_precision: number | null;
  graph_recall: number | null;
}

export interface AnalyticsSummaryResponse {
  scenario_matrix: ScenarioMatrixRow[];
  timing_deltas: Array<{
    scenario: ScenarioCode;
    attack: CorrelationAttackKind;
    node_count: number;
    timing_jitter: number;
    f1_mean: number;
    precision_mean: number;
    recall_mean: number;
  }>;
  confusion_summary: Array<{
    scenario: ScenarioCode;
    node_count: number;
    mean_tp: number;
    mean_fp: number;
    mean_fn: number;
    mean_inferred: number;
    mean_ground_truth: number;
    f1_mean: number;
    jaccard_mean: number;
  }>;
  findings: Array<{ title: string; metric: string; detail: string }>;
}

export interface CustomStudyConfig {
  node_counts: number[];
  seeds: number[];
  timing_jitters: number[];
  epochs: number[];
  ttl: number;
  transmission_delay: number;
  approximate_timing_tolerance: number;
}

export interface CustomStudyJobResponse {
  job_id: string;
  state: "queued" | "running" | "completed" | "failed";
  completed_steps: number;
  total_steps: number;
  status_message: string;
  run_id: string | null;
  error: string | null;
}

export interface CustomRunMetadata {
  run_id: string;
  created_utc: string;
  node_counts: number[];
  seeds: number[];
  timing_jitters: number[];
  epochs: number[];
  ttl: number;
  transmission_delay: number;
  approximate_timing_tolerance: number;
}

export interface CustomRunDetailResponse {
  metadata: CustomRunMetadata;
  summary: CorrelationSummaryRow[];
  transitions: CorrelationTransitionRow[];
}

// ---------------------------------------------------------------------------
// Timing Tolerance Sweeps (POST/GET /api/v1/timing/sweeps)
// ---------------------------------------------------------------------------

export interface TimingSweepConfig {
  node_count: number;
  seed: number;
  timing_jitter: number;
  tolerances: number[];
  epochs: number[];
  ttl: number;
  transmission_delay: number;
}

export interface TimingSweepCreatedResponse {
  sweep_id: string;
  created_at: string;
  cached: boolean;
  config: TimingSweepConfig;
}

export interface TimingSweepRow {
  scenario: ScenarioCode;
  timing_tolerance: number;
  direct_f1: number;
  exact_f1: number;
  approximate_f1: number;
  approximate_precision: number;
  approximate_recall: number;
}

export interface TimingSweepResponse {
  sweep_id: string;
  config: TimingSweepConfig;
  rows: TimingSweepRow[];
}

export const SCENARIO_LABELS: Record<
  ScenarioCode,
  { name: string; summary: string; protections: string }
> = {
  B0: {
    name: "Baseline",
    summary: "Stable node identifiers + ordinary neighbour-list announcements.",
    protections: "Stable ID · Full neighbour list",
  },
  B1: {
    name: "Dynamic identity only",
    summary: "HMAC-SHA256 rotating epoch IDs + ordinary neighbour-list announcements.",
    protections: "Dynamic epoch ID · Full neighbour list",
  },
  B2: {
    name: "Restricted disclosure only",
    summary: "Stable node IDs + minimum-disclosure tokens (neighbour lists omitted).",
    protections: "Stable ID · Restricted token",
  },
  B3: {
    name: "Combined protection",
    summary: "Dynamic HMAC-SHA256 epoch IDs paired with minimum-disclosure tokens.",
    protections: "Dynamic epoch ID · Restricted token",
  },
};
