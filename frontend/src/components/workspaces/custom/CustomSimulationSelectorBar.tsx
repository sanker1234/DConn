import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { GitBranch } from "lucide-react";
import { fetchCustomTopologySimulations } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  EvaluatorCustomSimulationSummary,
  ScopedCustomSimulationSummary,
} from "../../../types/api";

interface CustomSimulationSelectorBarProps {
  requirementNote?: string;
  onSelectRunMeta?: (run: ScopedCustomSimulationSummary | null) => void;
}

export function CustomSimulationSelectorBar({
  requirementNote,
  onSelectRunMeta,
}: CustomSimulationSelectorBarProps) {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const mode = useWorkbenchStore((s) => s.analysisSourceMode);
  const setMode = useWorkbenchStore((s) => s.setAnalysisSourceMode);
  const selectedRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const setSelectedRunId = useWorkbenchStore((s) => s.setSelectedCustomAnalysisRunId);
  const setWorkspace = useWorkbenchStore((s) => s.setWorkspace);

  const isObserver = perspective === "observer";

  const runsQuery = useQuery({
    queryKey: ["custom-topo-simulations", perspective],
    queryFn: () => fetchCustomTopologySimulations(perspective),
  });

  const runs = runsQuery.data ?? [];
  const activeRun =
    runs.find((r) => r.run_id === selectedRunId) ?? (runs.length > 0 ? runs[0] : null);

  useEffect(() => {
    if (mode === "custom" && !selectedRunId && runs.length > 0) {
      setSelectedRunId(runs[0].run_id);
    }
  }, [mode, selectedRunId, runs, setSelectedRunId]);

  useEffect(() => {
    if (onSelectRunMeta) {
      onSelectRunMeta(mode === "custom" ? activeRun : null);
    }
  }, [mode, activeRun, onSelectRunMeta]);

  return (
    <div className="wb-ct-analysis-bar" role="region" aria-label="Research topology source selector">
      <div className="wb-ct-analysis-row">
        <div className="wb-pill-toggle-group" role="group" aria-label="Topology source">
          <button
            type="button"
            className={`wb-btn ${mode === "standard" ? "is-active" : ""}`}
            onClick={() => setMode("standard")}
          >
            Standard Mesh
          </button>
          <button
            type="button"
            className={`wb-btn ${mode === "custom" ? "is-active" : ""}`}
            onClick={() => setMode("custom")}
          >
            <GitBranch size={11} aria-hidden="true" />
            <span>Custom Topology Run</span>
          </button>
        </div>

        {mode === "custom" ? (
          runsQuery.isLoading ? (
            <span className="mono wb-subtle-meta">Loading custom simulation runs...</span>
          ) : runsQuery.isError ? (
            <span className="wb-inline-error mono">
              Failed to load custom runs: {(runsQuery.error as Error).message}
            </span>
          ) : runs.length === 0 ? (
            <div className="wb-toolbar-group" style={{ gap: 6 }}>
              <span className="mono wb-subtle-meta">
                No completed Custom Topology runs yet.
              </span>
              <button
                type="button"
                className="wb-btn is-primary"
                onClick={() => setWorkspace("custom_topology")}
              >
                Open Custom Topology
              </button>
            </div>
          ) : (
            <label className="wb-field" style={{ flex: "1 1 260px", maxWidth: 420 }}>
              <span>Run</span>
              <select
                className="wb-select mono"
                style={{ width: "100%" }}
                aria-label="Select completed custom simulation run"
                value={activeRun?.run_id ?? ""}
                onChange={(e) => setSelectedRunId(e.target.value || null)}
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.topology_name} · {r.scenario} · N={r.node_count} · {r.run_id}
                  </option>
                ))}
              </select>
            </label>
          )
        ) : null}

        {requirementNote && mode === "custom" ? (
          <span className="wb-subtle-meta mono" style={{ marginLeft: "auto" }}>
            {requirementNote}
          </span>
        ) : null}
      </div>

      {mode === "custom" && activeRun ? (
        <div className="wb-ct-run-meta mono">
          <span className="wb-status-pill">Topology: {activeRun.topology_name}</span>
          <span className="wb-status-pill">Nodes: {activeRun.node_count}</span>
          <span className="wb-status-pill">
            Edges:{" "}
            {isObserver
              ? "Withheld (Observer)"
              : (activeRun as EvaluatorCustomSimulationSummary).edge_count}
          </span>
          <span className="wb-status-pill">Scenario: {activeRun.scenario}</span>
          <span className="wb-status-pill">
            Source:{" "}
            {isObserver
              ? "Withheld (Observer)"
              : `node-${(activeRun as EvaluatorCustomSimulationSummary).source_node_id}`}
          </span>
          <span className="wb-status-pill">Run ID: {activeRun.run_id}</span>
        </div>
      ) : null}
    </div>
  );
}
