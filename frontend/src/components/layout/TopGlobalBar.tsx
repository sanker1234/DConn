import { Activity, Cpu, Eye, GitBranch, GitCompare, Network, ShieldCheck, Timer } from "lucide-react";
import type { HealthResponse, Perspective, WorkspaceId } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";

interface TopGlobalBarProps {
  health?: HealthResponse;
  healthError?: boolean;
}

const WORKSPACES: {
  id: WorkspaceId;
  label: string;
  stageTag?: string;
  Icon: typeof Network;
}[] = [
  { id: "simulator", label: "Mesh Simulator", Icon: Network },
  { id: "custom_topology", label: "Custom Topology", Icon: GitBranch },
  { id: "experiments", label: "Experiments", Icon: Cpu },
  { id: "identity", label: "Identity Lab", Icon: Activity },
  { id: "graph", label: "Graph Forensics", Icon: GitCompare },
  { id: "timing", label: "Timing & Data", Icon: Timer },
];

const PERSPECTIVES: { id: Perspective; label: string; kind: "obs" | "eval" }[] = [
  { id: "observer", label: "Observer (Public)", kind: "obs" },
  { id: "evaluator_truth", label: "Evaluator Truth", kind: "eval" },
  { id: "evaluator_overlay", label: "Compare Overlay", kind: "eval" },
];

export function TopGlobalBar({ health, healthError }: TopGlobalBarProps) {
  const workspace = useWorkbenchStore((s) => s.workspace);
  const setWorkspace = useWorkbenchStore((s) => s.setWorkspace);
  const perspective = useWorkbenchStore((s) => s.perspective);
  const setPerspective = useWorkbenchStore((s) => s.setPerspective);

  return (
    <header className="wb-global-bar">
      <div className="wb-brand">
        <span className="wb-brand-code">DCONN</span>
        <span className="wb-brand-sub">Mesh Workbench</span>
      </div>

      <nav className="wb-ws-tabs" aria-label="Workspaces">
        {WORKSPACES.map(({ id, label, stageTag, Icon }) => (
          <button
            key={id}
            type="button"
            className={`wb-ws-tab ${workspace === id ? "is-active" : ""} ${stageTag ? "is-planned" : ""}`}
            onClick={() => setWorkspace(id)}
            title={stageTag ? `Planned for Stage ${stageTag.slice(1)}` : label}
          >
            <Icon size={12} />
            <span>{label}</span>
            {stageTag ? (
              <span style={{ fontSize: 9, color: "var(--text-muted)" }}>[{stageTag}]</span>
            ) : null}
          </button>
        ))}
      </nav>

      <div className="wb-toolbar-group" style={{ flexWrap: "nowrap", gap: 6 }}>
        <div className="wb-persp-group" role="group" aria-label="Authoritative perspective">
          {PERSPECTIVES.map((p) => {
            const active = perspective === p.id;
            const cls = active
              ? p.kind === "obs"
                ? "is-active-obs"
                : "is-active-eval"
              : "";
            return (
              <button
                key={p.id}
                type="button"
                className={`wb-persp-btn ${cls}`}
                onClick={() => setPerspective(p.id)}
                title={
                  p.kind === "obs"
                    ? "Fetch strictly Observer-visible payload from FastAPI"
                    : "Fetch Evaluator payload from FastAPI"
                }
              >
                {p.kind === "obs" ? (
                  <Eye size={10} style={{ marginRight: 4, verticalAlign: "middle" }} />
                ) : (
                  <ShieldCheck size={10} style={{ marginRight: 4, verticalAlign: "middle" }} />
                )}
                {p.label}
              </button>
            );
          })}
        </div>

        <div className="wb-status-pill" title="FastAPI research engine status">
          <span className={`wb-status-dot ${healthError ? "is-err" : ""}`} />
          <span>
            {healthError
              ? "API: OFF"
              : health
              ? `API ${health.datasets_valid}/${health.datasets_total}`
              : "API..."}
          </span>
        </div>
      </div>
    </header>
  );
}
