import { useWorkbenchStore } from "../../store/workbenchStore";
import type { PositionedNode, RenderedEdge } from "../../utils/topologyLayout";

interface MeshMinimapProps {
  nodes: PositionedNode[];
  edges: RenderedEdge[];
}

export function MeshMinimap({ nodes, edges }: MeshMinimapProps) {
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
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
        <rect x={0} y={0} width={w} height={h} fill="transparent" />
        {layers.links &&
          edges.map((edge) => {
            const p1 = nodeMap.get(edge.u);
            const p2 = nodeMap.get(edge.v);
            if (!p1 || !p2) return null;
            const isSel =
              selectedEdge &&
              Math.min(selectedEdge[0], selectedEdge[1]) === edge.u &&
              Math.max(selectedEdge[0], selectedEdge[1]) === edge.v;
            return (
              <line
                key={`mm-${edge.key}`}
                x1={pad + p1.x2d * (w - pad * 2)}
                y1={pad + p1.y2d * (h - pad * 2)}
                x2={pad + p2.x2d * (w - pad * 2)}
                y2={pad + p2.y2d * (h - pad * 2)}
                stroke={
                  isSel
                    ? "#C58A35"
                    : edge.kind === "fp"
                    ? "#D34C55"
                    : edge.kind === "tp"
                    ? "#168B83"
                    : "#CBD5E1"
                }
                strokeWidth={isSel ? 1.6 : 0.9}
                strokeOpacity={0.9}
              />
            );
          })}
        {nodes.map((n) => {
          const isSel = selectedEdge === null && n.key === selectedNodeId;
          return (
            <circle
              key={`mm-n-${n.key}`}
              cx={pad + n.x2d * (w - pad * 2)}
              cy={pad + n.y2d * (h - pad * 2)}
              r={isSel ? 3.5 : 2.3}
              fill={isSel ? "#C58A35" : "#475569"}
              style={{ cursor: "pointer" }}
              onClick={() => selectNode(n.key)}
            />
          );
        })}
      </svg>
    </div>
  );
}
