import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Cpu, Database, Eye, FolderArchive, Image as ImageIcon, Layers, ShieldAlert } from "lucide-react";
import { fetchMetadata, fetchStage4Datasets, listCustomStudies } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { ExperimentSubView } from "../../../store/workbenchStore";
import { ScenarioComparisonPane } from "./ScenarioComparisonPane";
import { ParameterSweepPane } from "./ParameterSweepPane";
import { Stage4GalleryPane } from "./Stage4GalleryPane";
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

  const stage4DatasetsQuery = useQuery({
    queryKey: ["stage4-datasets-catalog"],
    queryFn: fetchStage4Datasets,
    staleTime: Infinity,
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
      id: "stage4",
      label: "Stage 4 Benchmarks",
      detail: stage4DatasetsQuery.data
        ? `${stage4DatasetsQuery.data.length} CSVs · 5 PNG figures`
        : "Stage 4 CSVs & figures",
      Icon: ImageIcon,
    },
    {
      id: "custom",
      label: "Custom Studies",
      detail: `${customRunsQuery.data?.length ?? 0} isolated runs`,
      Icon: FolderArchive,
    },
  ];

  const isObserver = perspective === "observer";

  return (
    <div className="wb-workspace-fill wb-exp-workspace">
      <PanelGroup direction="horizontal" autoSaveId="dconn-exp-manager-v2">
        {/* Left Dock: Experiment Browser */}
        <Panel defaultSize={20} minSize={14} maxSize={32} className="wb-panel wb-dock-sidebar">
          <div className="wb-panel-head">
            <span className="wb-panel-title">Experiments</span>
            <span className="wb-pill">Research Suite</span>
          </div>
          <div className="wb-panel-body">
            <div className="wb-tree-group" role="navigation" aria-label="Experiment views">
              <div className="wb-tree-group-label">WORKBENCH VIEWS</div>
              {navItems.map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  className={`wb-tree-item ${subView === id ? "is-selected" : ""}`}
                  aria-current={subView === id ? "page" : undefined}
                  onClick={() => setSubView(id)}
                >
                  <span className="wb-tree-item-label">
                    <Icon size={12} className="wb-nav-icon" aria-hidden="true" />
                    <span>{label}</span>
                  </span>
                </button>
              ))}
              <div className="wb-note wb-nav-detail">
                {navItems.find((x) => x.id === subView)?.detail}
              </div>
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-group-label">CANONICAL INVENTORIES</div>
              {metaQuery.error ? (
                <div className="wb-note wb-nav-detail">Unable to load metadata.</div>
              ) : metaQuery.data ? (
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
                <div className="wb-note wb-nav-detail">Loading metadata...</div>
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
                    <span className="wb-tree-id">
                      {run.run_id.replace("custom_correlation_", "")}
                    </span>
                    <span className="wb-tree-meta">N={run.node_counts.join(",")}</span>
                  </button>
                ))
              ) : (
                <div className="wb-note wb-nav-detail">None yet under custom_runs/</div>
              )}
            </div>
          </div>
        </Panel>

        <PanelResizeHandle className="wb-resize-handle-v" />

        {/* Main Experiment Workspace Area */}
        <Panel defaultSize={80} minSize={55} className="wb-exp-main-panel">
          <div className="wb-exp-subtabs-bar">
            <div className="wb-exp-subtabs" role="tablist" aria-label="Experiment Manager sections">
              {navItems.map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={subView === id}
                  className={`wb-exp-subtab ${subView === id ? "is-active" : ""}`}
                  onClick={() => setSubView(id)}
                >
                  <Icon size={12} aria-hidden="true" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
            <div className="wb-exp-subtabs-meta">
              <span className={`wb-prov-badge ${isObserver ? "is-obs" : "is-eval"}`}>
                {isObserver ? <Eye size={11} aria-hidden="true" /> : <ShieldAlert size={11} aria-hidden="true" />}
                <span>{isObserver ? "Observer" : "Evaluator"}</span>
              </span>
            </div>
          </div>

          {subView === "matrix" ? <ScenarioComparisonPane perspective={perspective} /> : null}
          {subView === "sweeps" ? <ParameterSweepPane /> : null}
          {subView === "stage4" ? <Stage4GalleryPane /> : null}
          {subView === "custom" ? <CustomStudiesPane /> : null}
        </Panel>
      </PanelGroup>
    </div>
  );
}
