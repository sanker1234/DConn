import { useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import type { ElevationMode, ProjectionMode, ScopedSimulationResponse } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import {
  computePositionedNodes,
  computeRenderedEdges,
  formatCompactId,
  getElevationDisclosure,
} from "../../utils/topologyLayout";
import { MeshMinimap } from "./MeshMinimap";
import { MeshScene, type HoverTarget } from "./MeshScene";

interface MeshViewportProps {
  data: ScopedSimulationResponse;
  timelineMax: number;
}

const PROJECTIONS: { id: ProjectionMode; label: string }[] = [
  { id: "2d", label: "2D Planar" },
  { id: "2.5d", label: "2.5D Iso" },
  { id: "3d", label: "3D Orbit" },
];

export function MeshViewport({ data, timelineMax }: MeshViewportProps) {
  const projection = useWorkbenchStore((s) => s.projection);
  const setProjection = useWorkbenchStore((s) => s.setProjection);
  const elevationMode = useWorkbenchStore((s) => s.elevationMode);
  const setElevationMode = useWorkbenchStore((s) => s.setElevationMode);
  const layers = useWorkbenchStore((s) => s.layers);
  const toggleLayer = useWorkbenchStore((s) => s.toggleLayer);
  const triggerCamera = useWorkbenchStore((s) => s.triggerCamera);

  const [hovered, setHovered] = useState<HoverTarget>(null);
  const labelElementsRef = useRef<Map<number, HTMLDivElement>>(new Map());
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);

  const isObserver = data.perspective === "observer";
  const nodes = computePositionedNodes(data, projection, elevationMode);
  const edges = computeRenderedEdges(data);
  const elevationText = getElevationDisclosure(projection, elevationMode, data.perspective);

  const hoveredKey =
    hovered?.kind === "node"
      ? `node:${hovered.node.key}`
      : hovered?.kind === "edge"
      ? `edge:${hovered.edge.key}`
      : null;

  return (
    <div className="wb-viewport-wrap">
      <div className="wb-vp-topbar">
        <div className="wb-vp-pillbar">
          {PROJECTIONS.map((proj) => (
            <button
              key={proj.id}
              type="button"
              className={`wb-btn ${projection === proj.id ? "is-active" : ""}`}
              onClick={() => setProjection(proj.id)}
            >
              {proj.label}
            </button>
          ))}

          {projection !== "2d" && (
            <label className="wb-field" style={{ marginLeft: 4 }}>
              <span>Z</span>
              <select
                className="wb-select"
                value={elevationMode}
                onChange={(e) => setElevationMode(e.target.value as ElevationMode)}
                aria-label="Visual elevation mode"
              >
                <option value="flat">Flat (0)</option>
                <option value="synthetic_tx">TX Activity (Synthetic)</option>
                {!isObserver && <option value="eval_degree">Truth Degree (Eval)</option>}
              </select>
            </label>
          )}
        </div>

        <div className="wb-vp-pillbar">
          <label className="wb-field" style={{ cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={layers.links}
              onChange={() => toggleLayer("links")}
            />
            <span>Links</span>
          </label>
          <label className="wb-field" style={{ cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={layers.activity}
              onChange={() => toggleLayer("activity")}
            />
            <span>{isObserver ? "Pulses" : "Packets"}</span>
          </label>
          <label className="wb-field" style={{ cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={layers.labels}
              onChange={() => toggleLayer("labels")}
            />
            <span>Labels</span>
          </label>
          <label className="wb-field" style={{ cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={layers.grid}
              onChange={() => toggleLayer("grid")}
            />
            <span>Grid</span>
          </label>

          <button
            type="button"
            className="wb-btn"
            onClick={() => triggerCamera("zoom_in")}
            title="Zoom in"
            aria-label="Zoom in"
          >
            <ZoomIn size={12} />
          </button>
          <button
            type="button"
            className="wb-btn"
            onClick={() => triggerCamera("zoom_out")}
            title="Zoom out"
            aria-label="Zoom out"
          >
            <ZoomOut size={12} />
          </button>
          <button
            type="button"
            className="wb-btn"
            onClick={() => triggerCamera("reset")}
            title="Reset camera"
            aria-label="Reset camera"
          >
            <RotateCcw size={12} />
          </button>
        </div>
      </div>

      {hovered && (
        <div className="wb-vp-tooltip" role="status">
          {hovered.kind === "node" ? (
            isObserver ? (
              <>
                <div style={{ color: "var(--accent-primary-text)", fontWeight: 600 }}>
                  Observer-Visible Sender
                </div>
                <div>ID: {hovered.node.visibleId}</div>
                <div>Broadcasts: {hovered.node.txCount}</div>
              </>
            ) : (
              <>
                <div style={{ color: "var(--warning-text)", fontWeight: 600 }}>
                  node-{hovered.node.key} (Evaluator)
                </div>
                <div>Visible: {formatCompactId(hovered.node.visibleId, "list")}</div>
                <div>
                  Degree: {hovered.node.rawEvaluator?.degree ?? 0} · TXs: {hovered.node.txCount}
                </div>
                <div>
                  Delivered:{" "}
                  {hovered.node.rawEvaluator?.delivery_time !== null &&
                  hovered.node.rawEvaluator?.delivery_time !== undefined
                    ? `${hovered.node.rawEvaluator.delivery_time.toFixed(4)} u`
                    : "No"}
                </div>
              </>
            )
          ) : isObserver ? (
            <>
              <div style={{ color: "var(--accent-primary-text)", fontWeight: 600 }}>Observer-Inferred Link</div>
              <div>
                {formatCompactId(hovered.p1.visibleId, "list")} ↔{" "}
                {formatCompactId(hovered.p2.visibleId, "list")}
              </div>
              <div>Basis: Announcement neighbour list</div>
            </>
          ) : (
            <>
              <div style={{ color: "var(--warning-text)", fontWeight: 600 }}>
                node-{hovered.edge.u} ↔ node-{hovered.edge.v}
              </div>
              <div>Status: {hovered.edge.kind.toUpperCase()}</div>
            </>
          )}
        </div>
      )}

      <Canvas dpr={[1, 2]}>
        <MeshScene
          data={data}
          nodes={nodes}
          edges={edges}
          timelineMax={timelineMax}
          hoveredKey={hoveredKey}
          onHoverChange={setHovered}
          labelElementsRef={labelElementsRef}
        />
      </Canvas>

      {/* Screen-space projected label layer (stays cleanly beneath HUD bars & zero React 19 root races) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          zIndex: 3,
          overflow: "hidden",
        }}
      >
        {nodes.map((n) => {
          const isSelected = selectedEdge === null && n.key === selectedNodeId;
          const label = isObserver ? formatCompactId(n.visibleId, "label") : `n${n.key}`;
          return (
            <div
              key={`lbl-${n.key}`}
              ref={(el) => {
                if (el) labelElementsRef.current.set(n.key, el);
                else labelElementsRef.current.delete(n.key);
              }}
              className={`wb-node-label ${isSelected ? "is-selected" : ""}`}
              style={{ position: "absolute", top: 0, left: 0, display: "none" }}
            >
              {label}
            </div>
          );
        })}
      </div>

      <div className="wb-vp-hud-bottom">
        <MeshMinimap nodes={nodes} edges={edges} />

        <div className="wb-legend-bar">
          {isObserver ? (
            <>
              <span>
                <i className="wb-leg-dot" style={{ background: "#64748B" }} />
                Observed sender
              </span>
              <span>
                <i className="wb-leg-dot" style={{ background: "#356AE6" }} />
                Active TX
              </span>
              <span>
                <i className="wb-leg-line" style={{ background: "#4C78D4" }} />
                Inferred link ({data.inferred_edges.length})
              </span>
              <span>
                <i className="wb-leg-dot" style={{ background: "#C58A35" }} />
                Selected
              </span>
            </>
          ) : (
            <>
              <span>
                <i className="wb-leg-dot" style={{ background: "#168B83" }} />
                Source
              </span>
              <span>
                <i className="wb-leg-dot" style={{ background: "#356AE6" }} />
                Relay
              </span>
              <span>
                <i className="wb-leg-dot" style={{ background: "#94A3B8" }} />
                Unreached
              </span>
              {data.perspective === "evaluator_overlay" ? (
                <>
                  <span>
                    <i className="wb-leg-line" style={{ background: "#168B83" }} />
                    TP
                  </span>
                  <span>
                    <i className="wb-leg-line" style={{ background: "#D34C55" }} />
                    FP
                  </span>
                  <span>
                    <i className="wb-leg-line" style={{ background: "#C58A35" }} />
                    FN (dashed)
                  </span>
                </>
              ) : (
                <span>
                  <i className="wb-leg-line" style={{ background: "#94A3B8" }} />
                  Truth link
                </span>
              )}
            </>
          )}
          <span style={{ color: "var(--text-muted)", marginLeft: 6 }}>| {elevationText}</span>
        </div>
      </div>
    </div>
  );
}
