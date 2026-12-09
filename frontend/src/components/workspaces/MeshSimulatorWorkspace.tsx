import { useMemo } from "react";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import type { ScopedSimulationResponse } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import { EventConsole } from "../console/EventConsole";
import { PlaybackBar } from "../console/PlaybackBar";
import { ContextualInspector } from "../inspector/ContextualInspector";
import { ObjectNavigator } from "../navigator/ObjectNavigator";
import { MeshViewport } from "../viewport/MeshViewport";

interface MeshSimulatorWorkspaceProps {
  data?: ScopedSimulationResponse;
  isLoading: boolean;
  error: Error | null;
}

export function MeshSimulatorWorkspace({
  data,
  isLoading,
  error,
}: MeshSimulatorWorkspaceProps) {
  const navigatorOpen = useWorkbenchStore((s) => s.navigatorOpen);
  const inspectorOpen = useWorkbenchStore((s) => s.inspectorOpen);
  const consoleOpen = useWorkbenchStore((s) => s.consoleOpen);

  const timelineMax = useMemo(() => {
    if (!data || data.transmissions.length === 0) return 1.0;
    let maxT = 0;
    for (const tx of data.transmissions) {
      if (tx.time > maxT) maxT = tx.time;
    }
    return Math.max(maxT + 1.0, 1.0);
  }, [data]);

  if (error) {
    return (
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          height: "100%",
          color: "var(--danger-text)",
          fontFamily: "var(--font-mono)",
        }}
      >
        Backend error: {error.message}. Verify FastAPI is running on port 8000.
      </div>
    );
  }

  if (!data) {
    return (
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          height: "100%",
          color: "var(--text-muted)",
          fontFamily: "var(--font-mono)",
        }}
      >
        {isLoading ? "Running dconn simulation via POST /api/v1/simulations..." : "Waiting for simulation run..."}
      </div>
    );
  }

  return (
    <div style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
      <PanelGroup direction="vertical" style={{ flex: 1, minHeight: 0 }}>
        <Panel defaultSize={consoleOpen ? 68 : 100} minSize={38}>
          <PanelGroup direction="horizontal" style={{ height: "100%" }}>
            {navigatorOpen && (
              <>
                <Panel defaultSize={20} minSize={15} maxSize={30}>
                  <ObjectNavigator data={data} />
                </Panel>
                <PanelResizeHandle className="wb-resize-h" />
              </>
            )}

            <Panel minSize={35}>
              <MeshViewport data={data} timelineMax={timelineMax} />
            </Panel>

            {inspectorOpen && (
              <>
                <PanelResizeHandle className="wb-resize-h" />
                <Panel defaultSize={23} minSize={17} maxSize={35}>
                  <ContextualInspector data={data} />
                </Panel>
              </>
            )}
          </PanelGroup>
        </Panel>

        {consoleOpen && (
          <>
            <PanelResizeHandle className="wb-resize-v" />
            <Panel defaultSize={32} minSize={18} maxSize={60}>
              <EventConsole data={data} timelineMax={timelineMax} />
            </Panel>
          </>
        )}
      </PanelGroup>

      {!consoleOpen && <PlaybackBar data={data} timelineMax={timelineMax} />}
    </div>
  );
}
