import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Cpu, Database, FolderArchive, Layers } from "lucide-react";
import { fetchMetadata, listCustomStudies } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { ExperimentSubView } from "../../../store/workbenchStore";
import { ScenarioComparisonPane } from "./ScenarioComparisonPane";
import { ParameterSweepPane } from "./ParameterSweepPane";
import { CustomStudiesPane } from "./CustomStudiesPane";

export function ExperimentManagerWorkspace() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const subView = useWorkbenchStore((s) => s.expSubView);
  const setSubView = useWorkbenchStore((s) => s.setExpSubView);
  const expComparisonConfig = useWorkbenchStore((s) => s.expComparisonConfig);
  const selectedCustomRunId = useWorkbenchStore((s) => s.expSelectedCustomRunId);
  const setSelectedCustomRunId = useWorkbenchStore((s) => s.setExpSelectedCustomRunId);

  const metaQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  const customRunsQuery = useQuery({
    queryKey: ["custom-studies-list"],
    queryFn: listCustomStudies,
  });

  const navItems: {
    id: ExperimentSubView;
    label: string;
    detail: string;
    Icon: typeof Cpu;
  }[] = [
    {
      id: "matrix",
      label: "Scenario Matrix (B0–B3)",
      detail: `N=${expComparisonConfig.node_count} · seed=${expComparisonConfig.seed} · epoch=${expComparisonConfig.epoch}`,
      Icon: Layers,
    },
    {
      id: "sweeps",
      label: "Parameter Sweeps",
      detail: metaQuery.data
        ? `${metaQuery.data.total_records} canonical rows`
        : "Canonical CSV sweeps",
      Icon: Database,
    },
    {
      id: "custom",
      label: "Custom Studies",
      detail: `${customRunsQuery.data?.length ?? 0} isolated runs`,
      Icon: FolderArchive,
    },
  ];

  return (
    <div className="wb-workspace-fill">
      <PanelGroup direction="horizontal" autoSaveId="dconn-exp-manager-v1">
        {/* Left Dock: MATLAB-inspired Experiment Browser */}
        <Panel defaultSize={19} minSize={14} maxSize={30} className="wb-panel">
          <div className="wb-panel-head">
            <span className="wb-panel-title">Experiment Browser</span>
            <span className="wb-pill">MATLAB Style</span>
          </div>
          <div className="wb-panel-body">
            <div className="wb-tree-group">
              <div className="wb-tree-group-label">WORKBENCH VIEWS</div>
              {navItems.map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  className={`wb-tree-item ${subView === id ? "is-selected" : ""}`}
                  onClick={() => setSubView(id)}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <Icon size={12} style={{ flexShrink: 0, color: "#707989" }} />
                    <span>{label}</span>
                  </span>
                </button>
              ))}
              <div className="wb-note" style={{ padding: "2px 6px 6px 6px" }}>
                {navItems.find((x) => x.id === subView)?.detail}
              </div>
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-group-label">CANONICAL INVENTORIES</div>
              {metaQuery.data ? (
                <div className="wb-kv-section" style={{ marginBottom: 4 }}>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Scenarios</span>
                    <span className="wb-kv-v">{metaQuery.data.scenarios.join(", ")}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Sizes</span>
                    <span className="wb-kv-v">{metaQuery.data.node_counts.join(", ")}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Seeds</span>
                    <span className="wb-kv-v">{metaQuery.data.seeds.join(", ")}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Jitters</span>
                    <span className="wb-kv-v">{metaQuery.data.timing_jitters.join(", ")}</span>
                  </div>
                </div>
              ) : (
                <div className="wb-note" style={{ padding: "4px 6px" }}>
                  Loading metadata...
                </div>
              )}
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-group-label">
                CUSTOM RUNS ({customRunsQuery.data?.length ?? 0})
              </div>
              {customRunsQuery.data && customRunsQuery.data.length > 0 ? (
                customRunsQuery.data.map((run) => (
                  <button
                    key={run.run_id}
                    type="button"
                    className={`wb-tree-item ${
                      subView === "custom" && selectedCustomRunId === run.run_id
                        ? "is-selected"
                        : ""
                    }`}
                    title={`Nodes: ${run.node_counts.join(",")} | Seeds: ${run.seeds.join(",")} | Jitters: ${run.timing_jitters.join(",")}`}
                    onClick={() => {
                      setSelectedCustomRunId(run.run_id);
                      setSubView("custom");
                    }}
                  >
                    <span className="wb-tree-id">{run.run_id.replace("custom_correlation_", "")}</span>
                    <span className="wb-tree-meta">N={run.node_counts.join(",")}</span>
                  </button>
                ))
              ) : (
                <div className="wb-note" style={{ padding: "4px 6px" }}>
                  None yet under custom_runs/
                </div>
              )}
            </div>
          </div>
        </Panel>

        <PanelResizeHandle className="wb-resize-handle-v" />

        {/* Main Experiment Workspace Area */}
        <Panel defaultSize={81} minSize={55} className="wb-exp-main-panel">
          <div className="wb-exp-subtabs">
            {navItems.map(({ id, label, Icon }) => (
              <button
                key={id}
                type="button"
                className={`wb-exp-subtab ${subView === id ? "is-active" : ""}`}
                onClick={() => setSubView(id)}
              >
                <Icon size={12} />
                <span>{label}</span>
              </button>
            ))}
          </div>

          {subView === "matrix" ? <ScenarioComparisonPane perspective={perspective} /> : null}
          {subView === "sweeps" ? <ParameterSweepPane /> : null}
          {subView === "custom" ? <CustomStudiesPane /> : null}
        </Panel>
      </PanelGroup>
    </div>
  );
}
