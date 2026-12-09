/**
 * Shared pure helpers for pagination, Light Research Studio chart palettes,
 * histogram binning, and numeric formatting across Experiments & Timing workspaces.
 */

export const STUDIO_CHART_COLORS = {
  blue: "#356AE6",
  teal: "#168B83",
  amber: "#C58A35",
  red: "#D34C55",
  slate: "#64748B",
  indigo: "#4F46E5",
} as const;

export interface PaginatedSlice<T> {
  pageRows: T[];
  totalRows: number;
  totalPages: number;
  safePage: number;
  startIndex: number;
  endIndex: number;
  startRowDisplay: number;
  endRowDisplay: number;
}

export function paginateRows<T>(
  rows: readonly T[],
  requestedPage: number,
  pageSize: number,
): PaginatedSlice<T> {
  const safeSize = Math.max(1, Math.floor(Number.isFinite(pageSize) ? pageSize : 50));
  const totalRows = rows.length;
  const totalPages = Math.max(1, Math.ceil(totalRows / safeSize));
  const clampedReq = Number.isFinite(requestedPage) ? Math.floor(requestedPage) : 1;
  const safePage = Math.min(totalPages, Math.max(1, clampedReq));
  if (totalRows === 0) {
    return {
      pageRows: [],
      totalRows: 0,
      totalPages: 1,
      safePage: 1,
      startIndex: 0,
      endIndex: 0,
      startRowDisplay: 0,
      endRowDisplay: 0,
    };
  }
  const startIndex = (safePage - 1) * safeSize;
  const endIndex = Math.min(totalRows, startIndex + safeSize);
  return {
    pageRows: rows.slice(startIndex, endIndex),
    totalRows,
    totalPages,
    safePage,
    startIndex,
    endIndex,
    startRowDisplay: startIndex + 1,
    endRowDisplay: endIndex,
  };
}

export function shouldShowChartXLabel(
  index: number,
  total: number,
  maxVisibleLabels = 7,
): boolean {
  if (total <= maxVisibleLabels) return true;
  if (index === 0 || index === total - 1) return true;
  const step = Math.ceil((total - 1) / (maxVisibleLabels - 1));
  return index % step === 0 && index < total - Math.max(1, Math.floor(step / 2));
}

export function formatMetric4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

export function buildNumericHistogram(
  values: number[],
  bucketCount = 6,
): { label: string; count: number }[] {
  if (values.length === 0) return [];
  const finiteValues = values.filter((v) => Number.isFinite(v));
  if (finiteValues.length === 0) return [];
  const minVal = Math.min(...finiteValues);
  const maxVal = Math.max(...finiteValues);
  if (Math.abs(maxVal - minVal) < 1e-9) {
    return [{ label: minVal.toFixed(2), count: finiteValues.length }];
  }
  const safeBuckets = Math.max(1, Math.floor(bucketCount));
  const step = (maxVal - minVal) / safeBuckets;
  const bins = Array.from({ length: safeBuckets }, (_, i) => ({
    lo: minVal + i * step,
    hi: minVal + (i + 1) * step,
    count: 0,
  }));
  for (const v of finiteValues) {
    const rawIdx = Math.floor((v - minVal) / step);
    const idx = Math.min(safeBuckets - 1, Math.max(0, rawIdx));
    bins[idx].count += 1;
  }
  return bins.map((b) => ({
    label: `${b.lo.toFixed(2)}..${b.hi.toFixed(2)}`,
    count: b.count,
  }));
}

export interface CustomJobPollSnapshot {
  status?: "pending" | "error" | "success";
  error?: unknown;
  data?: { state?: string | null } | null;
}

export const CUSTOM_JOB_POLL_INTERVAL_MS = 350;

export function resolveCustomJobRefetchInterval(
  snapshot: CustomJobPollSnapshot,
): number | false {
  if (snapshot.status === "error" || Boolean(snapshot.error)) {
    return false;
  }
  const state = snapshot.data?.state;
  if (state === "completed" || state === "failed") {
    return false;
  }
  return CUSTOM_JOB_POLL_INTERVAL_MS;
}

export function isCustomJobNotFoundError(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const maybeStatus = (error as { status?: unknown }).status;
  if (maybeStatus === 404) return true;
  const msg = error instanceof Error ? error.message.toLowerCase() : "";
  return msg.includes("404") || msg.includes("not found");
}

export function formatCustomJobQueryError(error: unknown): string {
  if (isCustomJobNotFoundError(error)) {
    return "Custom study job is no longer available (expired or evicted). You can start a new study or inspect saved runs below.";
  }
  const msg = error instanceof Error && error.message ? error.message : "Unable to check job status.";
  return `Job polling stopped: ${msg}`;
}
