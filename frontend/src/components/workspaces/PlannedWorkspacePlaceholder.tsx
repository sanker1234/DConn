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
        background: "#0e1014",
        padding: 24,
      }}
    >
      <div
        style={{
          maxWidth: 540,
          border: "1px solid #282e3a",
          background: "#171b22",
          padding: 18,
          borderRadius: 2,
        }}
      >
        <div
          className="mono"
          style={{ fontSize: 10, color: "#c7934b", textTransform: "uppercase", marginBottom: 6 }}
        >
          Scheduled for {info.stage} · Not implemented in Stage 2
        </div>
        <div style={{ fontSize: 15, fontWeight: 600, color: "#d6dce6", marginBottom: 8 }}>
          {info.title}
        </div>
        <p style={{ fontSize: 12, color: "#9aa3b2", lineHeight: 1.5, margin: "0 0 10px 0" }}>
          {info.summary}
        </p>
        <div
          className="mono"
          style={{
            fontSize: 11,
            color: "#707989",
            background: "#0e1014",
            border: "1px solid #282e3a",
            padding: "6px 8px",
            marginBottom: 14,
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
