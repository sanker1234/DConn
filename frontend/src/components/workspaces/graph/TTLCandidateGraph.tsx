import type { ScenarioCode, TTLInferenceTarget } from "../../../types/api";
import { formatCompactId } from "../../../utils/topologyLayout";
import {
  ttlPairKey,
  type PositionedTTLNode,
  type RenderedTTLEdge,
} from "./ttlForensicsUtils";
import { useForensicCanvasControls } from "./useForensicCanvasControls";

import { GitCompare, Maximize2, ZoomIn, ZoomOut } from "lucide-react";

interface TTLCandidateGraphProps {
  scenario: ScenarioCode;
  nodeCount: number;
  epoch: number;
  modeLabel: string;
  isObserver: boolean;
  evalTarget: TTLInferenceTarget;
  nodes: PositionedTTLNode[];
  edges: RenderedTTLEdge[];
  selectedNodeKey: number | null;
  selectedEdge: [number, number] | null;
  minDelay: number;
  maxDelay: number;
  onSelectNode: (nodeKey: number | null) => void;
  onSelectEdge: (edge: [number, number] | null) => void;
}

export function TTLCandidateGraph({
  scenario,
  nodeCount,
  epoch,
  modeLabel,
  isObserver,
  evalTarget,
  nodes,
  edges,
  selectedNodeKey,
  selectedEdge,
  minDelay,
  maxDelay,
  onSelectNode,
  onSelectEdge,
}: TTLCandidateGraphProps) {
  const {
    wrapRef,
    zoom,
    pan,
    zoomPercent,
    hoveredNodeKey,
    setHoveredNodeKey,
    hoveredEdgeKey,
    setHoveredEdgeKey,
    zoomIn,
    zoomOut,
    resetView,
    onPointerDown,
    onPointerMove,
    endDrag,
    onInteractiveKeyDown,
  } = useForensicCanvasControls();

  const SVG_W = 820;
  const SVG_H = 460;
  const PAD_X = 68;
  const PAD_Y = 44;

  const nodeByKey = new Map(nodes.map((n) => [n.key, n]));
  const selectedEdgeKey = selectedEdge ? ttlPairKey(selectedEdge[0], selectedEdge[1]) : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0 }}>
      <div className="wb-panel-head">
        <div className="wb-toolbar-group" style={{ gap: 6 }}>
          <span className="wb-panel-title">
            <GitCompare size={12} style={{ marginRight: 6, verticalAlign: "middle" }} />
            TTL-Causality Candidate Canvas ({scenario} · N={nodeCount} · Ep {epoch} · {modeLabel})
          </span>
          <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
            {isObserver
              ? "Observer Candidate"
              : evalTarget === "first_arrival_forwarding_edges"
                ? "Target 1 · Forwarding"
                : "Target 2 · Physical"}
          </span>
        </div>

        <div className="wb-toolbar-group" style={{ gap: 4 }}>
          <span className="wb-pill mono">
            Δt ∈ [{minDelay.toFixed(2)}, {maxDelay.toFixed(2)}]u
          </span>
          <span className="wb-pill mono" aria-label="Canvas zoom level">
            {zoomPercent}%
          </span>
          <button
            type="button"
            className="wb-btn"
            onClick={zoomIn}
            title="Zoom in"
            aria-label="Zoom in"
          >
            <ZoomIn size={11} />
          </button>
          <button
            type="button"
            className="wb-btn"
            onClick={zoomOut}
            title="Zoom out"
            aria-label="Zoom out"
          >
            <ZoomOut size={11} />
          </button>
          <button
            type="button"
            className="wb-btn"
            onClick={resetView}
            title="Reset view"
            aria-label="Reset view"
          >
            <Maximize2 size={11} />
          </button>
        </div>
      </div>

      {/* Non-overlapping legend strip */}
      <div className="wb-forensic-legend" aria-label="TTL graph legend">
        <div className="wb-forensic-legend-items">
          {isObserver ? (
            <>
              <span>
                <i className="wb-leg-line" style={{ background: "#168B83" }} />
                Unique (|P|=1)
              </span>
              <span>
                <i className="wb-leg-line is-dashed" style={{ borderColor: "#356AE6" }} />
                Ambiguous (|P|≥2)
              </span>
              <span>
                <i className="wb-leg-line" style={{ background: "#B45309", height: 2.5 }} />
                Selected
              </span>
              <span>
                <i
                  className="wb-leg-box"
                  style={{ borderColor: "#94A3B8", background: "#F8FAFC" }}
                />
                Zero-Parent (P=0)
              </span>
            </>
          ) : (
            <>
              <span>
                <i className="wb-leg-line" style={{ background: "#168B83" }} />
                TP
              </span>
              <span>
                <i className="wb-leg-line is-dashed" style={{ borderColor: "#D34C55" }} />
                FP
              </span>
              <span>
                <i className="wb-leg-line is-dashed" style={{ borderColor: "#C58A35" }} />
                FN
              </span>
              <span>
                <i className="wb-leg-line" style={{ background: "#B45309", height: 2.5 }} />
                Selected
              </span>
            </>
          )}
        </div>
        <span style={{ color: "var(--text-muted)" }}>
          {isObserver
            ? "Candidate links ≠ physical adjacency"
            : evalTarget === "first_arrival_forwarding_edges"
              ? "Scored vs first-arrival forwarding tree"
              : "Scored vs NetworkX physical edges"}
        </span>
      </div>

      <div
        ref={wrapRef}
        className="wb-forensic-canvas-wrap"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerLeave={endDrag}
      >
        <svg
          viewBox={`0 0 ${SVG_W} ${SVG_H}`}
          className="wb-forensic-svg"
          role="img"
          aria-label="TTL-causality candidate topology canvas"
        >
          <defs>
            <pattern
              id="dconnTtlGrid"
              width="28"
              height="28"
              patternUnits="userSpaceOnUse"
            >
              <circle cx="1" cy="1" r="0.85" fill="#CBD5E1" opacity="0.65" />
            </pattern>
          </defs>
          <rect width={SVG_W} height={SVG_H} fill="url(#dconnTtlGrid)" />

          <g
            transform={`translate(${SVG_W / 2 + pan.x}, ${SVG_H / 2 + pan.y}) scale(${zoom}) translate(${-SVG_W / 2}, ${-SVG_H / 2})`}
          >
            {edges.map((e) => {
              const a = nodeByKey.get(e.u);
              const b = nodeByKey.get(e.v);
              if (!a || !b) return null;
              const x1 = PAD_X + a.x2d * (SVG_W - PAD_X * 2);
              const y1 = PAD_Y + a.y2d * (SVG_H - PAD_Y * 2);
              const x2 = PAD_X + b.x2d * (SVG_W - PAD_X * 2);
              const y2 = PAD_Y + b.y2d * (SVG_H - PAD_Y * 2);

              const isSelected = selectedEdgeKey === e.key;
              const isHovered = hoveredEdgeKey === e.key;
              const isIncident =
                selectedNodeKey !== null &&
                (e.u === selectedNodeKey || e.v === selectedNodeKey);
              const dimmed =
                (selectedEdgeKey !== null && !isSelected) ||
                (selectedNodeKey !== null && !isIncident && !isHovered);

              const baseStroke =
                e.status === "unique" || e.status === "tp"
                  ? "#168B83"
                  : e.status === "ambiguous"
                    ? "#356AE6"
                    : e.status === "fp"
                      ? "#D34C55"
                      : e.status === "fn"
                        ? "#C58A35"
                        : "#64748B";

              const stroke = isSelected
                ? "#B45309"
                : isHovered
                  ? "#172033"
                  : baseStroke;

              const isDashed =
                e.status === "ambiguous" || e.status === "fp" || e.status === "fn";
              const dashArray =
                e.status === "fp" ? "4 3" : isDashed ? "5 3" : undefined;

              const baseWidth =
                e.status === "unique" || e.status === "tp"
                  ? 2.1
                  : e.status === "ambiguous"
                    ? Math.min(2.4, 1.4 + e.fractionalWeight * 0.5)
                    : e.status === "fn"
                      ? 1.6
                      : 1.9;

              const edgeLabel = `${isObserver ? formatCompactId(a.visibleId, "label") : `node-${a.key}`} to ${isObserver ? formatCompactId(b.visibleId, "label") : `node-${b.key}`} (${e.status}, support ${e.support})`;

              return (
                <g
                  key={e.key}
                  data-interactive="true"
                  tabIndex={0}
                  role="button"
                  aria-label={`Select candidate edge ${edgeLabel}`}
                  style={{ cursor: "pointer" }}
                  onClick={() => onSelectEdge([e.u, e.v])}
                  onKeyDown={(ev) => onInteractiveKeyDown(ev, () => onSelectEdge([e.u, e.v]))}
                  onPointerEnter={() => setHoveredEdgeKey(e.key)}
                  onPointerLeave={() => setHoveredEdgeKey((k) => (k === e.key ? null : k))}
                >
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke="transparent"
                    strokeWidth={14}
                  />
                  {(isSelected || isHovered) && (
                    <line
                      x1={x1}
                      y1={y1}
                      x2={x2}
                      y2={y2}
                      stroke={isSelected ? "rgba(180, 83, 9, 0.22)" : "rgba(53, 106, 230, 0.16)"}
                      strokeWidth={6.5}
                      strokeLinecap="round"
                    />
                  )}
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke={stroke}
                    strokeWidth={isSelected || isHovered || isIncident ? 2.8 : baseWidth}
                    strokeOpacity={dimmed ? 0.22 : isSelected || isHovered ? 1 : 0.88}
                    strokeDasharray={dashArray}
                    strokeLinecap="round"
                  >
                    <title>
                      {`${a.visibleId} <-> ${b.visibleId} [${e.status.toUpperCase()}] · support=${e.support}, weight=${e.fractionalWeight.toFixed(3)}`}
                    </title>
                  </line>
                </g>
              );
            })}

            {nodes.map((n) => {
              const cx = PAD_X + n.x2d * (SVG_W - PAD_X * 2);
              const cy = PAD_Y + n.y2d * (SVG_H - PAD_Y * 2);
              const isSelNode = selectedNodeKey === n.key;
              const isHoveredNode = hoveredNodeKey === n.key;
              const isEdgeEndpoint =
                selectedEdge !== null &&
                (selectedEdge[0] === n.key || selectedEdge[1] === n.key);
              const boxW = 76;
              const boxH = 28;

              const titleText = isObserver
                ? formatCompactId(n.visibleId, "label")
                : `node-${n.key}`;
              const ambFlag = n.hasAmbiguousEvent
                ? "AMB"
                : n.hasUniqueEvent
                  ? "UNQ"
                  : n.hasZeroParentEvent
                    ? "P=0"
                    : "";
              const subText = isObserver
                ? `tx:${n.txCount}${ambFlag ? ` · ${ambFlag}` : ""}`
                : `d:${n.rawEvaluator?.degree ?? 0} tx:${n.txCount}`;

              const cardFill = isSelNode
                ? "#FFF8EC"
                : isHoveredNode || isEdgeEndpoint
                  ? "#F0F6FF"
                  : n.hasZeroParentEvent && !n.hasUniqueEvent && !n.hasAmbiguousEvent
                    ? "#F8FAFC"
                    : "#FFFFFF";

              const cardStroke =
                isSelNode || isEdgeEndpoint
                  ? "#B45309"
                  : isHoveredNode
                    ? "#356AE6"
                    : n.hasAmbiguousEvent
                      ? "#356AE6"
                      : n.hasUniqueEvent
                        ? "#168B83"
                        : n.hasZeroParentEvent
                          ? "#94A3B8"
                          : "#CBD5E1";

              return (
                <g
                  key={n.key}
                  data-interactive="true"
                  tabIndex={0}
                  role="button"
                  aria-label={`Select node ${titleText} (${subText})`}
                  style={{ cursor: "pointer" }}
                  onClick={() => onSelectNode(n.key)}
                  onKeyDown={(ev) => onInteractiveKeyDown(ev, () => onSelectNode(n.key))}
                  onPointerEnter={() => setHoveredNodeKey(n.key)}
                  onPointerLeave={() => setHoveredNodeKey((k) => (k === n.key ? null : k))}
                >
                  <rect
                    x={cx - boxW / 2}
                    y={cy - boxH / 2}
                    width={boxW}
                    height={boxH}
                    rx={4}
                    fill={cardFill}
                    stroke={cardStroke}
                    strokeWidth={isSelNode || isEdgeEndpoint || isHoveredNode ? 1.9 : 1.2}
                  />
                  <text
                    x={cx}
                    y={cy - 1.5}
                    textAnchor="middle"
                    fill="#172033"
                    fontSize="9.5"
                    fontWeight={600}
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                  >
                    {titleText}
                  </text>
                  <text
                    x={cx}
                    y={cy + 9.5}
                    textAnchor="middle"
                    fill="#64748B"
                    fontSize="8"
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                  >
                    {subText}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>
      </div>
    </div>
  );
}
