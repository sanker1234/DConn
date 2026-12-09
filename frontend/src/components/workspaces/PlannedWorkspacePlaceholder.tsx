import { ArrowLeft } from "lucide-react";
import { useWorkbenchStore } from "../../store/workbenchStore";
import type { WorkspaceId } from "../../types/api";

const DESCRIPTIONS: Record<
  Extract<WorkspaceId, "graph" | "timing">,
  { title: string; stage: string; summary: string; endpoints: string }
> = {
  graph: {
    title: "Graph Inference & Forensics",
    stage: "Stage 4",
    summary:
      "Detailed TP/FP/FN topology attribution, announcement-disclosure audit, and canonical graph reconstruction benchmarks.",
    endpoints: "GET /api/v1/datasets/graph_summary · GET /api/v1/analytics/summary",
  },
  timing: {
    title: "Timing Telemetry & Canonical Data Explorer",
    stage: "Stage 4",
    summary:
      "Timing-tolerance sweep diagnostics, single-burst protocol timing limitations, read-only canonical CSV explorer, and export workflows.",
    endpoints: "POST /api/v1/timing/sweeps · GET /api/v1/datasets/{name}",
  },
};

export function PlannedWorkspacePlaceholder({
  workspaceId,
}: {
  workspaceId: Extract<WorkspaceId, "graph" | "timing">;
}) {
  const setWorkspace = useWorkbenchStore((s) => s.setWorkspace);
  const info = DESCRIPTIONS[workspaceId];

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        height: "100%",
        background: "var(--bg-app)",
        padding: 24,
      }}
    >
      <div
        style={{
          maxWidth: 540,
          border: "1px solid var(--border)",
          background: "var(--bg-surface)",
          boxShadow: "var(--shadow-sm)",
          padding: 18,
          borderRadius: "var(--radius-md)",
        }}
      >
        <div
          className="mono"
          style={{ fontSize: 10, color: "var(--warning-text)", textTransform: "uppercase", marginBottom: 6 }}
        >
          Scheduled for {info.stage} · Not implemented in Stage 2
        </div>
        <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", marginBottom: 8 }}>
          {info.title}
        </div>
        <p style={{ fontSize: 12, color: "var(--text-secondary)", lineHeight: 1.5, margin: "0 0 10px 0" }}>
          {info.summary}
        </p>
        <div
          className="mono"
          style={{
            fontSize: 11,
            color: "var(--text-secondary)",
            background: "var(--bg-subtle)",
            border: "1px solid var(--border)",
            padding: "6px 8px",
            marginBottom: 14,
            borderRadius: "var(--radius-xs)",
          }}
        >
          Backend contract ready: {info.endpoints}
        </div>
        <button
          type="button"
          className="wb-btn is-primary"
          onClick={() => setWorkspace("simulator")}
        >
          <ArrowLeft size={12} />
          <span>Return to Mesh Simulator</span>
        </button>
      </div>
    </div>
  );
}
