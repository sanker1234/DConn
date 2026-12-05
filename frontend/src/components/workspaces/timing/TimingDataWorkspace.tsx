import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Clock, Database, SlidersHorizontal } from "lucide-react";
import { fetchMetadata } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { TimingSubView } from "../../../store/workbenchStore";
import { TimingTelemetryPane } from "./TimingTelemetryPane";
import { TimingSweepPane } from "./TimingSweepPane";
import { DataExplorerPane } from "./DataExplorerPane";

export function TimingDataWorkspace() {
  const subView = useWorkbenchStore((s) => s.timingSubView);
  const setSubView = useWorkbenchStore((s) => s.setTimingSubView);
  const speed = useWorkbenchStore((s) => s.speed);

  const metaQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  const navItems: { id: TimingSubView; label: string; Icon: typeof Clock }[] = [
    { id: "telemetry", label: "Timing Telemetry & Intervals", Icon: Clock },
    { id: "sweeps", label: "Timing-Tolerance Sweeps", Icon: SlidersHorizontal },
    { id: "explorer", label: "Canonical Data Explorer", Icon: Database },
  ];

  return (
    <div className="wb-workspace-fill">
      <PanelGroup direction="horizontal" autoSaveId="dconn-timing-data-v1">
        {/* Left Dock: Timing & Dataset Browser */}
        <Panel defaultSize={19} minSize={14} maxSize={30} className="wb-panel">
          <div className="wb-panel-head">
            <span className="wb-panel-title">Timing & Data</span>
            <span className="wb-pill mono">Research Lab</span>
          </div>

          <div className="wb-panel-body">
            <div className="wb-tree-group">
              <div className="wb-tree-group-label">ANALYSIS MODES</div>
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
              <div className="wb-tree-group-label">CANONICAL DATASETS</div>
              {metaQuery.data ? (
                Object.entries(metaQuery.data.datasets).map(([k, desc]) => (
                  <div
                    key={k}
                    className="wb-kv-row"
                    style={{ padding: "3px 4px", fontSize: 10.5 }}
                    title={desc.filename}
                  >
                    <span className="wb-kv-k">{desc.label}</span>
                    <span className="wb-kv-v">{desc.row_count}</span>
                  </div>
                ))
              ) : (
                <div className="wb-note">Loading inventory...</div>
              )}
            </div>
          </div>
        </Panel>

        <PanelResizeHandle className="wb-resize-handle-v" />

        {/* Right Main Pane */}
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

          {subView === "telemetry" ? <TimingTelemetryPane /> : null}
          {subView === "sweeps" ? <TimingSweepPane /> : null}
          {subView === "explorer" ? <DataExplorerPane /> : null}
        </Panel>
      </PanelGroup>
    </div>
  );
}
