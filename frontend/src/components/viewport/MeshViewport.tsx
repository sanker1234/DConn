import { Component, useRef, useState, type ReactNode } from "react";
import { Canvas } from "@react-three/fiber";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import type { ElevationMode, ProjectionMode, ScopedSimulationResponse } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import {
  computePositionedNodes,
  computeRenderedEdges,
  formatCompactId,
  getElevationDisclosure,
  type PositionedNode,
  type RenderedEdge,
} from "../../utils/topologyLayout";
import {
  extractFirstArrivalPath,
  resolveActiveStepEvent,
  type ExtractedDestinationPath,
  type JourneyFocusMode,
} from "../../utils/journeyFocus";
import { MeshMinimap } from "./MeshMinimap";
import { MeshScene, type HoverTarget } from "./MeshScene";

interface CanvasErrorBoundaryProps {
  children: ReactNode;
  fallback: ReactNode;
  onCatchError: () => void;
}

class CanvasErrorBoundary extends Component<CanvasErrorBoundaryProps, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  componentDidCatch(): void {
    this.props.onCatchError();
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function MeshFallback2D({
  nodes,
  edges,
  isObserver,
  sourceId,
  destinationId,
  journeyFocus,
  extractedPath,
  activeStepNodeKey,
  activeStepEdgeKey,
  selectedNodeId,
  selectedEdge,
  onSelectNode,
  onSelectEdge,
}: {
  nodes: PositionedNode[];
  edges: RenderedEdge[];
  isObserver: boolean;
  sourceId: number;
  destinationId: number | null;
  journeyFocus: JourneyFocusMode;
  extractedPath: ExtractedDestinationPath;
  activeStepNodeKey: number | null;
  activeStepEdgeKey: string | null;
  selectedNodeId: number | null;
  selectedEdge: [number, number] | null;
  onSelectNode: (id: number) => void;
  onSelectEdge: (edge: [number, number]) => void;
}) {
  const w = 680;
  const h = 420;
  const pad = 42;
  const nodeMap = new Map<number, PositionedNode>();
  for (const n of nodes) nodeMap.set(n.key, n);
  const selectedEdgeKey = selectedEdge
    ? `${Math.min(selectedEdge[0], selectedEdge[1])}-${Math.max(selectedEdge[0], selectedEdge[1])}`
    : null;

  return (
    <div style={{ width: "100%", height: "100%", position: "relative", background: "#F8FAFC" }}>
      <div
        className="mono"
        style={{
          position: "absolute",
          top: 8,
          right: 10,
          fontSize: 10,
          color: "var(--text-muted)",
          background: "var(--bg-surface)",
          border: "1px solid var(--border)",
          padding: "2px 6px",
          borderRadius: 2,
          zIndex: 2,
        }}
      >
        2D Canvas Fallback (WebGL unavailable)
      </div>
      <svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${w} ${h}`}
        preserveAspectRatio="xMidYMid meet"
        aria-label="2D mesh fallback canvas"
      >
        {edges.map((edge) => {
          const p1 = nodeMap.get(edge.u);
          const p2 = nodeMap.get(edge.v);
          if (!p1 || !p2) return null;
          const isSel = selectedEdgeKey === edge.key;
          const isPathEdge =
            !isObserver &&
            journeyFocus === "destination_path" &&
            extractedPath.available &&
            extractedPath.pathEdgeKeys.has(edge.key);
          const isStepEdge =
            !isObserver && journeyFocus === "step_by_step" && activeStepEdgeKey === edge.key;
          const fade =
            !isObserver &&
            journeyFocus === "destination_path" &&
            ((extractedPath.available && !isPathEdge) || extractedPath.reason === "unreachable") &&
            !isSel;
          const stroke = isSel
            ? "#C58A35"
            : isStepEdge
              ? "#D97706"
              : isPathEdge
                ? "#0D9488"
                : edge.kind === "fp"
                  ? "#D34C55"
                  : edge.kind === "tp"
                    ? "#0F766E"
                    : edge.kind === "fn"
                      ? "#C58A35"
                      : "#64748B";
          return (
            <line
              key={`fb-e-${edge.key}`}
              x1={pad + p1.x2d * (w - pad * 2)}
              y1={pad + p1.y2d * (h - pad * 2)}
              x2={pad + p2.x2d * (w - pad * 2)}
              y2={pad + p2.y2d * (h - pad * 2)}
              stroke={stroke}
              strokeWidth={isSel || isPathEdge || isStepEdge ? 3.2 : 1.4}
              strokeDasharray={edge.kind === "fp" || edge.kind === "fn" ? "4 3" : undefined}
              strokeOpacity={isSel || isPathEdge || isStepEdge ? 1 : fade ? 0.16 : 0.7}
              style={{ cursor: "pointer" }}
              onClick={() => onSelectEdge([edge.u, edge.v])}
            />
          );
        })}

        {nodes.map((n) => {
          const cx = pad + n.x2d * (w - pad * 2);
          const cy = pad + n.y2d * (h - pad * 2);
          const isSel = selectedEdge === null && selectedNodeId === n.key;
          const isStep = journeyFocus === "step_by_step" && activeStepNodeKey === n.key;
          const isDst = !isObserver && destinationId !== null && n.key === destinationId;
          const isOnPath =
            !isObserver &&
            journeyFocus === "destination_path" &&
            extractedPath.available &&
            extractedPath.pathNodeSet.has(n.key);
          const faded =
            !isObserver &&
            journeyFocus === "destination_path" &&
            ((extractedPath.available && !isOnPath) ||
              (extractedPath.reason === "unreachable" && n.key !== sourceId && !isDst)) &&
            !isSel;
          const ev = n.rawEvaluator;
          const fill = isSel
            ? "#C58A35"
            : isStep
              ? "#D97706"
              : isObserver
                ? "#475569"
                : ev?.id === sourceId
                  ? "#0F766E"
                  : isDst
                    ? ev?.delivered
                      ? "#0D9488"
                      : "#4F46E5"
                    : ev?.delivered && (ev.tx_count ?? 0) > 0
                      ? "#2B4C7E"
                      : ev?.delivered
                        ? "#5B7699"
                        : "#94A3B8";
          const label = isObserver
            ? formatCompactId(n.visibleId, "label")
            : isDst && n.key === sourceId
              ? `n${n.key} SRC+DST`
              : n.key === sourceId
                ? `n${n.key} SRC`
                : isDst
                  ? `n${n.key} DST`
                  : `n${n.key}`;
          return (
            <g
              key={`fb-n-${n.key}`}
              opacity={faded ? 0.25 : 1}
              style={{ cursor: "pointer" }}
              onClick={() => onSelectNode(n.key)}
            >
              {(isSel || isStep || isDst || isOnPath) && (
                <circle
                  cx={cx}
                  cy={cy}
                  r={12}
                  fill="none"
                  stroke={isSel ? "#C58A35" : isStep ? "#D97706" : "#0D9488"}
                  strokeWidth={1.8}
                />
              )}
              <circle cx={cx} cy={cy} r={8} fill={fill} stroke="#FFFFFF" strokeWidth={1.5} />
              <text
                x={cx}
                y={cy - 13}
                textAnchor="middle"
                fontSize="10"
                fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                fill="#151B26"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

interface MeshViewportProps {
  data: ScopedSimulationResponse;
  timelineMax: number;
}

const PROJECTIONS: { id: ProjectionMode; label: string }[] = [
  { id: "2d", label: "2D Planar" },
  { id: "2.5d", label: "2.5D Iso" },
  { id: "3d", label: "3D Orbit" },
];

const JOURNEY_FOCUS_MODES: { id: JourneyFocusMode; label: string }[] = [
  { id: "destination_path", label: "Destination Path" },
  { id: "full_flooding", label: "Full Flooding" },
  { id: "step_by_step", label: "Step-by-Step" },
];

export function MeshViewport({ data, timelineMax }: MeshViewportProps) {
  const projection = useWorkbenchStore((s) => s.projection);
  const setProjection = useWorkbenchStore((s) => s.setProjection);
  const elevationMode = useWorkbenchStore((s) => s.elevationMode);
  const setElevationMode = useWorkbenchStore((s) => s.setElevationMode);
  const journeyFocus = useWorkbenchStore((s) => s.journeyFocus);
  const setJourneyFocus = useWorkbenchStore((s) => s.setJourneyFocus);
  const layers = useWorkbenchStore((s) => s.layers);
  const toggleLayer = useWorkbenchStore((s) => s.toggleLayer);
  const triggerCamera = useWorkbenchStore((s) => s.triggerCamera);
  const simTime = useWorkbenchStore((s) => s.simTime);
  const selectedEventIdx = useWorkbenchStore((s) => s.selectedEventIdx);

  const [hovered, setHovered] = useState<HoverTarget>(null);
  const [webglUnavailable, setWebglUnavailable] = useState<boolean>(() => {
    if (typeof document === "undefined") return false;
    try {
      const probe = document.createElement("canvas");
      return !(
        probe.getContext("webgl2") ||
        probe.getContext("webgl") ||
        probe.getContext("experimental-webgl")
      );
    } catch {
      return true;
    }
  });
  const labelElementsRef = useRef<Map<number, HTMLDivElement>>(new Map());
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);

  const isObserver = data.perspective === "observer";
  const nodes = computePositionedNodes(data, projection, elevationMode);
  const edges = computeRenderedEdges(data);
  const elevationText = getElevationDisclosure(projection, elevationMode, data.perspective);
  const extractedPath = extractFirstArrivalPath(data);
  const stepResolution = resolveActiveStepEvent(data, simTime, selectedEventIdx);
  const fallbackView = (
    <MeshFallback2D
      nodes={nodes}
      edges={edges}
      isObserver={isObserver}
      sourceId={!isObserver ? (data.source_id ?? 0) : -1}
      destinationId={!isObserver ? (data.destination_id ?? null) : null}
      journeyFocus={journeyFocus}
      extractedPath={extractedPath}
      activeStepNodeKey={journeyFocus === "step_by_step" ? stepResolution.activeNodeKey : null}
      activeStepEdgeKey={journeyFocus === "step_by_step" ? stepResolution.activeEdgeKey : null}
      selectedNodeId={selectedNodeId}
      selectedEdge={selectedEdge}
      onSelectNode={selectNode}
      onSelectEdge={selectEdge}
    />
  );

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

          <div className="wb-vp-focus-group" role="group" aria-label="Journey Focus mode">
            <span className="wb-vp-focus-label">Journey Focus</span>
            {JOURNEY_FOCUS_MODES.map((mode) => (
              <button
                key={mode.id}
                type="button"
                aria-pressed={journeyFocus === mode.id}
                className={`wb-btn ${journeyFocus === mode.id ? "is-active" : ""}`}
                onClick={() => setJourneyFocus(mode.id)}
              >
                {mode.label}
              </button>
            ))}
          </div>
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

      {/* Non-overlapping Journey Focus status bar */}
      <div className="wb-journey-strip" role="status" aria-label="Journey Focus summary">
        {journeyFocus === "destination_path" && (
          isObserver ? (
            <>
              <span className="wb-scope-tag is-obs">Destination Path</span>
              <span className="wb-journey-muted">
                Observer (Public): intended destination and forwarding path are withheld — showing observer-visible evidence only.
              </span>
            </>
          ) : extractedPath.available ? (
            <>
              <span className="wb-delivery-chip is-ok">
                Destination Path · {extractedPath.hopCount} {extractedPath.hopCount === 1 ? "hop" : "hops"}
              </span>
              <span className="mono wb-journey-stat">
                Delivery:{" "}
                {extractedPath.deliveryTime !== null
                  ? `${extractedPath.deliveryTime.toFixed(4)} u`
                  : "0.0000 u"}
              </span>
              <span className="mono wb-journey-seq">
                {extractedPath.pathNodes.map((id) => `node-${id}`).join(" → ")}
              </span>
            </>
          ) : extractedPath.reason === "unreachable" ? (
            <>
              <span className="wb-delivery-chip is-miss">Destination Not Reached</span>
              <span className="mono wb-journey-muted">
                Target node-{extractedPath.destinationId} unreached under TTL={data.config.ttl}; no forwarding path exists.
              </span>
            </>
          ) : (
            <>
              <span className="wb-delivery-chip is-info">Destination Path</span>
              <span className="wb-journey-muted">
                No intended destination configured (Broadcast mode) — select Dst or switch to Full Flooding.
              </span>
            </>
          )
        )}

        {journeyFocus === "full_flooding" && (
          isObserver ? (
            <>
              <span className="wb-scope-tag is-obs">Full Flooding</span>
              <span className="mono wb-journey-stat">
                Observed TXs: {data.transmissions.length} · Inferred links: {data.inferred_edges.length}
              </span>
              <span className="wb-journey-muted">
                Disclosure: {data.telemetry.disclosure_mode}
              </span>
            </>
          ) : (
            <>
              <span className="wb-scope-tag is-eval">Full Flooding</span>
              <span className="mono wb-journey-stat">
                Reached: {Math.round(data.delivery_ratio * data.nodes.length)}/{data.nodes.length} ·
                Branches: {data.first_arrival_tree_edges?.length ?? 0} · Drops: {data.duplicate_drops} ·
                TTL: {data.config.ttl}
              </span>
            </>
          )
        )}

        {journeyFocus === "step_by_step" && (
          stepResolution.currentEvent ? (
            <>
              <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
                Step {stepResolution.index + 1}/{stepResolution.total} (#{stepResolution.currentEvent.seq})
              </span>
              <span className={`wb-jtype-badge is-${stepResolution.currentEvent.eventType}`}>
                {stepResolution.currentEvent.eventType.toUpperCase()}
              </span>
              {isObserver ? (
                <span className="mono wb-journey-stat">
                  Sender: {formatCompactId(stepResolution.currentEvent.senderVisible, "list")} · Msg:{" "}
                  {stepResolution.currentEvent.messageId} · TTL: {stepResolution.currentEvent.ttl} · t=
                  {stepResolution.currentEvent.time.toFixed(4)}u
                </span>
              ) : (
                <span className="mono wb-journey-stat">
                  node-{stepResolution.currentEvent.nodeKey}
                  {stepResolution.currentEvent.receiverKey !== null
                    ? ` (node-${stepResolution.currentEvent.senderKey} → node-${stepResolution.currentEvent.receiverKey})`
                    : ""}
                  {" · "}Msg: {stepResolution.currentEvent.messageId} · TTL: {stepResolution.currentEvent.ttl} · t=
                  {stepResolution.currentEvent.time.toFixed(4)}u
                </span>
              )}
            </>
          ) : (
            <span className="wb-journey-muted">Step-by-Step Journey: no recorded events.</span>
          )
        )}
      </div>

      <div className="wb-vp-canvas-stage">
        {hovered && (
          <div className="wb-vp-tooltip" role="status">
            {hovered.kind === "node" ? (
              isObserver ? (
                <>
                  <div style={{ color: "var(--accent-secondary-text)", fontWeight: 600 }}>
                    Observer-Visible Sender
                  </div>
                  <div>ID: {hovered.node.visibleId}</div>
                  <div>Broadcasts: {hovered.node.txCount}</div>
                </>
              ) : (
                <>
                  <div style={{ color: "var(--warning-text)", fontWeight: 600 }}>
                    node-{hovered.node.key} (Evaluator)
                    {hovered.node.key === (data.source_id ?? 0)
                      ? " · SRC"
                      : hovered.node.key === data.destination_id
                        ? " · DST"
                        : ""}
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
                <div style={{ color: "var(--accent-secondary-text)", fontWeight: 600 }}>
                  Observer-Inferred Link
                </div>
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

        {webglUnavailable ? (
          fallbackView
        ) : (
          <CanvasErrorBoundary fallback={fallbackView} onCatchError={() => setWebglUnavailable(true)}>
            <Canvas
              dpr={[1, 2]}
              onCreated={({ gl }) => {
                gl.domElement.addEventListener("webglcontextlost", (ev) => {
                  ev.preventDefault();
                  setWebglUnavailable(true);
                });
              }}
            >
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
          </CanvasErrorBoundary>
        )}

        {/* Screen-space projected label layer (stays cleanly beneath HUD bars & zero React 19 root races) */}
        {!webglUnavailable && (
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
              let label = isObserver ? formatCompactId(n.visibleId, "label") : `n${n.key}`;
              if (!isObserver) {
                const isSrc = n.key === (data.source_id ?? 0);
                const isDst = data.destination_id !== null && data.destination_id !== undefined && n.key === data.destination_id;
                if (isSrc && isDst) label = `n${n.key} SRC+DST`;
                else if (isSrc) label = `n${n.key} SRC`;
                else if (isDst) label = `n${n.key} DST`;
              }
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
        )}

        <div className="wb-vp-hud-bottom">
          <MeshMinimap
            nodes={nodes}
            edges={edges}
            isObserver={isObserver}
            sourceId={!isObserver ? (data.source_id ?? 0) : -1}
            destinationId={!isObserver ? (data.destination_id ?? null) : null}
            journeyFocus={journeyFocus}
            extractedPath={extractedPath}
            activeStepNodeKey={journeyFocus === "step_by_step" ? stepResolution.activeNodeKey : null}
            activeStepEdgeKey={journeyFocus === "step_by_step" ? stepResolution.activeEdgeKey : null}
          />

          <div className="wb-legend-bar">
            {isObserver ? (
              <>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#475569" }} />
                  Observed sender
                </span>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#0F766E" }} />
                  Active TX
                </span>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#D97706" }} />
                  TX pulse
                </span>
                <span>
                  <i className="wb-leg-line" style={{ background: "#64748B" }} />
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
                  <i className="wb-leg-dot" style={{ background: "#0F766E" }} />
                  Source
                </span>
                {data.destination_id !== null && data.destination_id !== undefined && (
                  <span>
                    <i
                      className="wb-leg-dot"
                      style={{ background: data.destination_reached ? "#0D9488" : "#4F46E5" }}
                    />
                    {data.destination_reached ? "Dst (Reached)" : "Dst (Pending/Missed)"}
                  </span>
                )}
                {journeyFocus === "destination_path" && extractedPath.available && (
                  <span>
                    <i className="wb-leg-line" style={{ background: "#0D9488", height: 3 }} />
                    First-arrival path
                  </span>
                )}
                <span>
                  <i className="wb-leg-dot" style={{ background: "#D97706" }} />
                  Active TX
                </span>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#2B4C7E" }} />
                  Relay
                </span>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#5B7699" }} />
                  Leaf
                </span>
                <span>
                  <i className="wb-leg-dot" style={{ background: "#94A3B8" }} />
                  Unreached
                </span>
                {journeyFocus !== "destination_path" && (
                  <span>
                    <i className="wb-leg-dot" style={{ background: "#D34C55" }} />
                    Suppressed
                  </span>
                )}
                {data.perspective === "evaluator_overlay" ? (
                  <>
                    <span>
                      <i className="wb-leg-line" style={{ background: "#0F766E" }} />
                      TP
                    </span>
                    <span>
                      <i className="wb-leg-line" style={{ background: "#D34C55" }} />
                      FP
                    </span>
                    <span>
                      <i className="wb-leg-line is-dashed" style={{ borderColor: "#C58A35" }} />
                      FN
                    </span>
                  </>
                ) : (
                  <>
                    <span>
                      <i className="wb-leg-line" style={{ background: "#0D9488" }} />
                      Forwarding
                    </span>
                    <span>
                      <i className="wb-leg-line" style={{ background: "#738296" }} />
                      Truth link
                    </span>
                  </>
                )}
              </>
            )}
            <span style={{ color: "var(--text-muted)", marginLeft: 6 }}>| {elevationText}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
