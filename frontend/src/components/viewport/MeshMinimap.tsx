import { useWorkbenchStore } from "../../store/workbenchStore";
import type { ExtractedDestinationPath, JourneyFocusMode } from "../../utils/journeyFocus";
import type { PositionedNode, RenderedEdge } from "../../utils/topologyLayout";

interface MeshMinimapProps {
  nodes: PositionedNode[];
  edges: RenderedEdge[];
  isObserver: boolean;
  sourceId?: number;
  destinationId?: number | null;
  journeyFocus?: JourneyFocusMode;
  extractedPath?: ExtractedDestinationPath;
  activeStepNodeKey?: number | null;
  activeStepEdgeKey?: string | null;
}

export function MeshMinimap({
  nodes,
  edges,
  isObserver,
  sourceId = 0,
  destinationId = null,
  journeyFocus = "full_flooding",
  extractedPath,
  activeStepNodeKey = null,
  activeStepEdgeKey = null,
}: MeshMinimapProps) {
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const simTime = useWorkbenchStore((s) => s.simTime);
  const layers = useWorkbenchStore((s) => s.layers);
  const selectNode = useWorkbenchStore((s) => s.selectNode);

  const nodeMap = new Map<number, PositionedNode>();
  for (const n of nodes) nodeMap.set(n.key, n);

  const w = 148;
  const h = 112;
  const pad = 10;

  return (
    <div className="wb-minimap" title="2D topology overview (click node to select)">
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`}>
        <rect x={2} y={2} width={w - 4} height={h - 4} fill="#F8FAFC" stroke="#CFD6E0" strokeWidth={1} />
        {layers.links &&
          edges.map((edge) => {
            const p1 = nodeMap.get(edge.u);
            const p2 = nodeMap.get(edge.v);
            if (!p1 || !p2) return null;
            const isSel =
              selectedEdge &&
              Math.min(selectedEdge[0], selectedEdge[1]) === edge.u &&
              Math.max(selectedEdge[0], selectedEdge[1]) === edge.v;
            const isPathEdge =
              !isObserver &&
              journeyFocus === "destination_path" &&
              Boolean(extractedPath?.available && extractedPath.pathEdgeKeys.has(edge.key));
            const isStepEdge =
              !isObserver && journeyFocus === "step_by_step" && activeStepEdgeKey === edge.key;
            const fadeEdge =
              !isObserver &&
              journeyFocus === "destination_path" &&
              Boolean(extractedPath?.available) &&
              !isPathEdge &&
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
                key={`mm-${edge.key}`}
                x1={pad + p1.x2d * (w - pad * 2)}
                y1={pad + p1.y2d * (h - pad * 2)}
                x2={pad + p2.x2d * (w - pad * 2)}
                y2={pad + p2.y2d * (h - pad * 2)}
                stroke={stroke}
                strokeWidth={isSel || isPathEdge || isStepEdge ? 2.0 : 1.05}
                strokeDasharray={edge.kind === "fp" || edge.kind === "fn" ? "3 2" : undefined}
                strokeOpacity={
                  isSel || isPathEdge || isStepEdge
                    ? 1
                    : fadeEdge
                      ? 0.14
                      : edge.kind === "truth" || edge.kind === "inferred"
                        ? 0.52
                        : 0.85
                }
              />
            );
          })}
        {nodes.map((n) => {
          const isSel = selectedEdge === null && n.key === selectedNodeId;
          const isStepNode = journeyFocus === "step_by_step" && activeStepNodeKey === n.key;
          const ev = n.rawEvaluator;
          const reached =
            !isObserver &&
            ev &&
            ev.delivered &&
            (ev.delivery_time === null || simTime >= ev.delivery_time - 1e-6);
          const isOnPath =
            !isObserver &&
            journeyFocus === "destination_path" &&
            Boolean(extractedPath?.available && extractedPath.pathNodeSet.has(n.key));
          const fadedNode =
            !isObserver &&
            journeyFocus === "destination_path" &&
            Boolean(extractedPath?.available) &&
            !isOnPath &&
            !isSel;
          const fill = isSel
            ? "#C58A35"
            : isStepNode
              ? "#D97706"
              : isObserver
                ? "#475569"
                : ev?.id === sourceId
                  ? "#0F766E"
                  : destinationId !== null && ev?.id === destinationId
                    ? reached
                      ? "#0D9488"
                      : "#4F46E5"
                    : reached && (ev?.tx_count ?? 0) > 0
                      ? "#2B4C7E"
                      : reached
                        ? "#5B7699"
                        : "#94A3B8";
          return (
            <circle
              key={`mm-n-${n.key}`}
              cx={pad + n.x2d * (w - pad * 2)}
              cy={pad + n.y2d * (h - pad * 2)}
              r={isSel || isStepNode ? 3.8 : !isObserver && (ev?.id === sourceId || isOnPath) ? 3.2 : 2.6}
              fill={fill}
              fillOpacity={fadedNode ? 0.25 : 1}
              stroke="#FFFFFF"
              strokeWidth={0.75}
              style={{ cursor: "pointer" }}
              onClick={() => selectNode(n.key)}
            />
          );
        })}
      </svg>
    </div>
  );
}
