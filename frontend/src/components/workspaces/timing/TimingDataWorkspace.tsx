import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Clock, Database, Eye, ShieldAlert, SlidersHorizontal } from "lucide-react";
import { fetchMetadata, fetchStage4Datasets } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { TimingSubView } from "../../../store/workbenchStore";
import { TimingTelemetryPane } from "./TimingTelemetryPane";
import { TimingSweepPane } from "./TimingSweepPane";
import { DataExplorerPane } from "./DataExplorerPane";

export function TimingDataWorkspace() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const subView = useWorkbenchStore((s) => s.timingSubView);
  const setSubView = useWorkbenchStore((s) => s.setTimingSubView);
  const speed = useWorkbenchStore((s) => s.speed);

  const metaQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  const stage4CatalogQuery = useQuery({
    queryKey: ["stage4-datasets-catalog"],
    queryFn: fetchStage4Datasets,
    staleTime: Infinity,
  });

  const navItems: { id: TimingSubView; label: string; detail: string; Icon: typeof Clock }[] = [
    {
      id: "telemetry",
      label: "Timing Telemetry & Intervals",
      detail: "Timestamps, Δt histograms, Evaluator latency",
      Icon: Clock,
    },
    {
      id: "sweeps",
      label: "Timing-Tolerance Sweeps",
      detail: "Approximate δ sensitivity across B0 & B3",
      Icon: SlidersHorizontal,
    },
    {
      id: "explorer",
      label: "Stage 4 & CSV Explorer",
      detail: stage4CatalogQuery.data
        ? `${stage4CatalogQuery.data.length} Stage 4 + ${metaQuery.data ? Object.keys(metaQuery.data.datasets).length : 5} Canonical CSVs`
        : "Paginated research datasets",
      Icon: Database,
    },
  ];

  const isObserver = perspective === "observer";

  return (
    <div className="wb-workspace-fill wb-timing-workspace">
      <PanelGroup direction="horizontal" autoSaveId="dconn-timing-data-v2">
        {/* Left Dock: Timing & Dataset Browser */}
        <Panel defaultSize={20} minSize={14} maxSize={32} className="wb-panel wb-dock-sidebar">
          <div className="wb-panel-head">
            <span className="wb-panel-title">Timing & Data</span>
            <span className="wb-pill mono">Research Lab</span>
          </div>

          <div className="wb-panel-body">
            <div className="wb-tree-group" role="navigation" aria-label="Timing and data views">
              <div className="wb-tree-group-label">ANALYSIS MODES</div>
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
              <div className="wb-tree-group-label">TIMING MODEL DEFINITIONS</div>
              <div className="wb-kv-section">
                <div className="wb-kv-row">
                  <span className="wb-kv-k">Clock Domain</span>
                  <span className="wb-kv-v">SimPy env.now</span>
                </div>
                <div className="wb-kv-row">
                  <span className="wb-kv-k">Physical Radio</span>
                  <span className="wb-kv-v">Not modeled (BLE N/A)</span>
                </div>
                <div className="wb-kv-row">
                  <span className="wb-kv-k">Jitter Constraint</span>
                  <span className="wb-kv-v">0 ≤ jitter ≤ delay</span>
                </div>
                <div className="wb-kv-row">
                  <span className="wb-kv-k">Replay Speed</span>
                  <span className="wb-kv-v">{speed}x (UI only)</span>
                </div>
              </div>
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-group-label">STAGE 4 DATASETS</div>
              {stage4CatalogQuery.error ? (
                <div className="wb-note wb-nav-detail">Failed to load catalog.</div>
              ) : stage4CatalogQuery.data ? (
                stage4CatalogQuery.data.map((ds) => (
                  <div
                    key={ds.dataset_key}
                    className="wb-kv-row wb-compact-kv"
                    title={ds.filename}
                  >
                    <span className="wb-kv-k">{ds.label.replace("Stage 4 ", "")}</span>
                    <span className="wb-kv-v">{ds.row_count}</span>
                  </div>
                ))
              ) : (
                <div className="wb-note wb-nav-detail">Loading Stage 4 catalog...</div>
              )}
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-group-label">CANONICAL DATASETS</div>
              {metaQuery.error ? (
                <div className="wb-note wb-nav-detail">Failed to load metadata.</div>
              ) : metaQuery.data ? (
                Object.entries(metaQuery.data.datasets).map(([k, desc]) => (
                  <div
                    key={k}
                    className="wb-kv-row wb-compact-kv"
                    title={desc.filename}
                  >
                    <span className="wb-kv-k">{desc.label}</span>
                    <span className="wb-kv-v">{desc.row_count}</span>
                  </div>
                ))
              ) : (
                <div className="wb-note wb-nav-detail">Loading inventory...</div>
              )}
            </div>
          </div>
        </Panel>

        <PanelResizeHandle className="wb-resize-handle-v" />

        {/* Right Main Pane */}
        <Panel defaultSize={80} minSize={55} className="wb-exp-main-panel">
          <div className="wb-exp-subtabs-bar">
            <div className="wb-exp-subtabs" role="tablist" aria-label="Timing & Data sections">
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

          {subView === "telemetry" ? <TimingTelemetryPane /> : null}
          {subView === "sweeps" ? <TimingSweepPane /> : null}
          {subView === "explorer" ? <DataExplorerPane /> : null}
        </Panel>
      </PanelGroup>
    </div>
  );
}
