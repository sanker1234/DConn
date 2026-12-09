import type {
  ComparisonConfig,
  CustomStudyConfig,
  IdentityInvestigationConfig,
  SimulationConfig,
  TTLInferenceConfig,
  TimingSweepConfig,
} from "../types/api";

/**
 * Validate integer / float list inputs strictly against src/dconn_api/schemas.py constraints.
 */
export function parseIntList(raw: string): number[] | null {
  const tokens = raw
    .split(/[,\s]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (tokens.length === 0) return [];
  const nums: number[] = [];
  for (const tok of tokens) {
    if (!/^-?\d+$/.test(tok)) return null;
    const val = Number(tok);
    if (!Number.isSafeInteger(val)) return null;
    nums.push(val);
  }
  return nums;
}

export function parseFloatList(raw: string): number[] | null {
  const tokens = raw
    .split(/[,\s]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (tokens.length === 0) return [];
  const nums: number[] = [];
  for (const tok of tokens) {
    const val = Number(tok);
    if (!Number.isFinite(val)) return null;
    nums.push(val);
  }
  return nums;
}

export function validateComparisonConfig(cfg: ComparisonConfig): string[] {
  const errors: string[] = [];
  if (!Number.isInteger(cfg.node_count) || cfg.node_count < 2 || cfg.node_count > 500) {
    errors.push("Node count must be an integer between 2 and 500.");
  }
  if (!Number.isInteger(cfg.seed)) {
    errors.push("Seed must be an integer.");
  }
  if (!Number.isInteger(cfg.epoch) || cfg.epoch < 0) {
    errors.push("Epoch must be a non-negative integer.");
  }
  if (!Number.isInteger(cfg.ttl) || cfg.ttl < 0 || cfg.ttl > 1000) {
    errors.push("TTL must be an integer between 0 and 1000.");
  }
  if (!Number.isFinite(cfg.transmission_delay) || cfg.transmission_delay < 0) {
    errors.push("Transmission delay must be finite and >= 0.");
  }
  if (!Number.isFinite(cfg.timing_jitter) || cfg.timing_jitter < 0) {
    errors.push("Timing jitter must be finite and >= 0.");
  } else if (cfg.timing_jitter > cfg.transmission_delay) {
    errors.push("Timing jitter cannot exceed transmission delay (backend schema rule).");
  }
  return errors;
}

export const MAX_IDENTITY_EPOCHS = 24;
export const MAX_TIMING_SWEEP_EPOCHS = 24;
export const MAX_TIMING_SWEEP_TOLERANCES = 32;
export const MAX_CUSTOM_STUDY_EPOCHS = 24;

export function validateInvestigationConfig(cfg: IdentityInvestigationConfig): string[] {
  const errors = validateComparisonConfig({
    node_count: cfg.node_count,
    seed: cfg.seed,
    epoch: 0,
    ttl: cfg.ttl,
    transmission_delay: cfg.transmission_delay,
    timing_jitter: cfg.timing_jitter,
  });
  if (cfg.epochs.length < 2) {
    errors.push("At least 2 unique non-negative epochs are required for cross-epoch correlation.");
  } else if (cfg.epochs.length > MAX_IDENTITY_EPOCHS) {
    errors.push(`At most ${MAX_IDENTITY_EPOCHS} epochs are permitted per investigation.`);
  }
  if (new Set(cfg.epochs).size !== cfg.epochs.length) {
    errors.push("Epochs must not contain duplicates.");
  }
  if (cfg.epochs.some((e) => !Number.isInteger(e) || e < 0)) {
    errors.push("All epochs must be non-negative integers.");
  }
  if (!Number.isFinite(cfg.timing_tolerance) || cfg.timing_tolerance < 0) {
    errors.push("Approximate timing tolerance must be finite and >= 0.");
  }
  return errors;
}

export function validateCustomStudyConfig(cfg: CustomStudyConfig): string[] {
  const errors: string[] = [];
  if (cfg.node_counts.length === 0) {
    errors.push("At least one node count is required.");
  } else if (
    cfg.node_counts.some((n) => !Number.isInteger(n) || n < 2 || n > 500) ||
    new Set(cfg.node_counts).size !== cfg.node_counts.length
  ) {
    errors.push("Node counts must be unique integers in [2, 500].");
  }

  if (cfg.seeds.length === 0) {
    errors.push("At least one integer seed is required.");
  } else if (cfg.seeds.some((s) => !Number.isInteger(s))) {
    errors.push("All seeds must be integers.");
  }

  if (!Number.isInteger(cfg.ttl) || cfg.ttl < 0 || cfg.ttl > 1000) {
    errors.push("TTL must be an integer between 0 and 1000.");
  }
  if (!Number.isFinite(cfg.transmission_delay) || cfg.transmission_delay < 0) {
    errors.push("Transmission delay must be finite and >= 0.");
  }
  if (cfg.timing_jitters.length === 0) {
    errors.push("At least one timing jitter value is required.");
  } else if (
    cfg.timing_jitters.some(
      (j) => !Number.isFinite(j) || j < 0 || j > cfg.transmission_delay,
    )
  ) {
    errors.push("Every timing jitter must satisfy 0 <= jitter <= transmission_delay.");
  }

  if (cfg.epochs.length < 2) {
    errors.push("At least 2 unique non-negative epochs are required.");
  } else if (cfg.epochs.length > MAX_CUSTOM_STUDY_EPOCHS) {
    errors.push(`At most ${MAX_CUSTOM_STUDY_EPOCHS} epochs are permitted per study.`);
  } else if (
    new Set(cfg.epochs).size !== cfg.epochs.length ||
    cfg.epochs.some((e) => !Number.isInteger(e) || e < 0)
  ) {
    errors.push("Epochs must be unique non-negative integers.");
  }

  if (
    !Number.isFinite(cfg.approximate_timing_tolerance) ||
    cfg.approximate_timing_tolerance < 0
  ) {
    errors.push("Approximate timing tolerance must be finite and >= 0.");
  }
  return errors;
}

export function validateSimulationConfig(cfg: SimulationConfig): string[] {
  const errors = validateComparisonConfig({
    node_count: cfg.node_count,
    seed: cfg.seed,
    epoch: cfg.epoch,
    ttl: cfg.ttl,
    transmission_delay: cfg.transmission_delay,
    timing_jitter: cfg.timing_jitter,
  });
  if (
    !Number.isFinite(cfg.extra_edge_probability) ||
    cfg.extra_edge_probability < 0 ||
    cfg.extra_edge_probability > 1
  ) {
    errors.push("Extra edge probability must be between 0.0 and 1.0.");
  }
  return errors;
}

export function validateTimingSweepConfig(cfg: TimingSweepConfig): string[] {
  const errors = validateComparisonConfig({
    node_count: cfg.node_count,
    seed: cfg.seed,
    epoch: 0,
    ttl: cfg.ttl,
    transmission_delay: cfg.transmission_delay,
    timing_jitter: cfg.timing_jitter,
  });
  if (cfg.tolerances.length === 0) {
    errors.push("At least one timing tolerance value is required.");
  } else if (cfg.tolerances.length > MAX_TIMING_SWEEP_TOLERANCES) {
    errors.push(`At most ${MAX_TIMING_SWEEP_TOLERANCES} tolerances are permitted per sweep.`);
  } else if (cfg.tolerances.some((t) => !Number.isFinite(t) || t < 0)) {
    errors.push("All timing tolerances must be finite and >= 0.");
  }
  if (cfg.epochs.length < 2) {
    errors.push("At least 2 unique non-negative epochs are required.");
  } else if (cfg.epochs.length > MAX_TIMING_SWEEP_EPOCHS) {
    errors.push(`At most ${MAX_TIMING_SWEEP_EPOCHS} epochs are permitted per timing sweep.`);
  } else if (
    new Set(cfg.epochs).size !== cfg.epochs.length ||
    cfg.epochs.some((e) => !Number.isInteger(e) || e < 0)
  ) {
    errors.push("Epochs must be unique non-negative integers.");
  }
  return errors;
}

export function validateTTLInferenceConfig(cfg: TTLInferenceConfig): string[] {
  const errors: string[] = [];

  if (!Number.isInteger(cfg.node_count) || cfg.node_count < 2 || cfg.node_count > 100) {
    errors.push("Node count must be an integer between 2 and 100.");
  }
  if (!Number.isInteger(cfg.num_messages) || cfg.num_messages < 1 || cfg.num_messages > 12) {
    errors.push("Message count must be an integer between 1 and 12.");
  }
  if (!Number.isInteger(cfg.seed)) {
    errors.push("Seed must be an integer.");
  }
  if (!Number.isInteger(cfg.timing_seed)) {
    errors.push("Timing seed must be an integer.");
  }
  if (!Number.isInteger(cfg.workload_seed)) {
    errors.push("Workload seed must be an integer.");
  }
  if (!Number.isInteger(cfg.epoch) || cfg.epoch < 0) {
    errors.push("Epoch must be a non-negative integer.");
  }
  if (!Number.isInteger(cfg.ttl) || cfg.ttl < 0 || cfg.ttl > 1000) {
    errors.push("TTL must be an integer between 0 and 1000.");
  }
  if (!Number.isFinite(cfg.transmission_delay) || cfg.transmission_delay < 0) {
    errors.push("Transmission delay must be finite and >= 0.");
  }
  if (!Number.isFinite(cfg.timing_jitter) || cfg.timing_jitter < 0) {
    errors.push("Timing jitter must be finite and >= 0.");
  } else if (
    Number.isFinite(cfg.transmission_delay) &&
    cfg.timing_jitter > cfg.transmission_delay
  ) {
    errors.push("Timing jitter cannot exceed transmission delay (backend schema rule).");
  }
  if (!Number.isFinite(cfg.delay_padding) || cfg.delay_padding < 0) {
    errors.push("Delay padding must be finite and >= 0.");
  }
  if (
    !Number.isFinite(cfg.extra_edge_probability) ||
    cfg.extra_edge_probability < 0 ||
    cfg.extra_edge_probability > 1
  ) {
    errors.push("Extra edge probability must be between 0.0 and 1.0.");
  }

  const k = cfg.max_parent_candidates;
  if (cfg.mode === "unique_candidate_only") {
    if (k !== null && k !== 1) {
      errors.push("unique_candidate_only requires max_parent_candidates to be null or 1.");
    }
  } else if (cfg.mode === "ambiguity_bounded") {
    if (k !== null && (!Number.isInteger(k) || k < 1)) {
      errors.push("ambiguity_bounded requires max_parent_candidates to be an integer >= 1.");
    }
  } else if (cfg.mode === "all_candidates") {
    if (k !== null) {
      errors.push("all_candidates does not accept max_parent_candidates.");
    }
  } else {
    errors.push("Inference mode must be unique_candidate_only, ambiguity_bounded, or all_candidates.");
  }

  return errors;
}
