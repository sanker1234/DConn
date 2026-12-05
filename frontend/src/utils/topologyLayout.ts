import type {
  ElevationMode,
  EvaluatorNode,
  ObserverNode,
  Perspective,
  ProjectionMode,
  ScopedSimulationResponse,
} from "../types/api";

export interface PositionedNode {
  key: number; // slot in observer, true id in evaluator
  x2d: number; // normalized [0..1]
  y2d: number; // normalized [0..1]
  wx: number;  // Three.js X [-5..5]
  wy: number;  // Three.js Y (elevation)
  wz: number;  // Three.js Z [-5..5]
  visibleId: string;
  shortId: string;
  txCount: number;
  rawObserver?: ObserverNode;
  rawEvaluator?: EvaluatorNode;
}

export interface RenderedEdge {
  u: number;
  v: number;
  key: string;
  kind: "inferred" | "truth" | "tp" | "fp" | "fn";
}

export function formatCompactId(visibleId: string, mode: "label" | "list" = "label"): string {
  if (visibleId.startsWith("stable-node-")) {
    const suffix = visibleId.slice("stable-node-".length);
    return mode === "list" ? visibleId : `s-${suffix}`;
  }
  if (visibleId.length <= 14) return visibleId;
  return mode === "list"
    ? `${visibleId.slice(0, 7)}..${visibleId.slice(-4)}`
    : visibleId.slice(0, 6);
}

export function computePositionedNodes(
  data: ScopedSimulationResponse,
  projection: ProjectionMode,
  elevationMode: ElevationMode,
): PositionedNode[] {
  const isObserver = data.perspective === "observer";
  const rawList = data.nodes.map((n) => ({
    key: isObserver ? (n as ObserverNode).slot : (n as EvaluatorNode).id,
    nx: n.x,
    ny: n.y,
    node: n,
  }));

  if (rawList.length > 1) {
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const p of rawList) {
      if (p.nx < minX) minX = p.nx;
      if (p.nx > maxX) maxX = p.nx;
      if (p.ny < minY) minY = p.ny;
      if (p.ny > maxY) maxY = p.ny;
    }
    const spanX = Math.max(0.08, maxX - minX);
    const spanY = Math.max(0.08, maxY - minY);
    for (const p of rawList) {
      p.nx = 0.08 + ((p.nx - minX) / spanX) * 0.84;
      p.ny = 0.08 + ((p.ny - minY) / spanY) * 0.84;
    }
    const minDist = Math.min(0.15, 0.72 / Math.sqrt(rawList.length));
    for (let iter = 0; iter < 24; iter += 1) {
      for (let i = 0; i < rawList.length; i += 1) {
        for (let j = i + 1; j < rawList.length; j += 1) {
          const a = rawList[i];
          const b = rawList[j];
          let dx = b.nx - a.nx;
          let dy = b.ny - a.ny;
          let dist = Math.hypot(dx, dy);
          if (dist < 1e-4) {
            dx = 0.01 * ((i % 3) - 1 || 1);
            dy = 0.01 * ((j % 3) - 1 || -1);
            dist = Math.hypot(dx, dy);
          }
          if (dist < minDist) {
            const push = (minDist - dist) * 0.28;
            const ux = dx / dist;
            const uy = dy / dist;
            a.nx = Math.min(0.95, Math.max(0.05, a.nx - ux * push));
            a.ny = Math.min(0.95, Math.max(0.05, a.ny - uy * push));
            b.nx = Math.min(0.95, Math.max(0.05, b.nx + ux * push));
            b.ny = Math.min(0.95, Math.max(0.05, b.ny + uy * push));
          }
        }
      }
    }
  }

  return rawList.map((item) => {
    const n = item.node;
    let wy = 0;
    if (projection !== "2d") {
      if (elevationMode === "eval_degree" && !isObserver) {
        wy = 0.25 + Math.min(2.1, ((n as EvaluatorNode).degree || 0) * 0.24);
      } else if (elevationMode === "synthetic_tx") {
        wy = 0.2 + Math.min(1.6, (n.tx_count || 0) * 0.18);
      }
    }
    return {
      key: item.key,
      x2d: item.nx,
      y2d: item.ny,
      wx: (item.nx - 0.5) * 10.6,
      wy,
      wz: (item.ny - 0.5) * 10.6,
      visibleId: n.visible_id,
      shortId: n.short_id,
      txCount: n.tx_count,
      rawObserver: isObserver ? (n as ObserverNode) : undefined,
      rawEvaluator: !isObserver ? (n as EvaluatorNode) : undefined,
    };
  });
}

export function computeRenderedEdges(data: ScopedSimulationResponse): RenderedEdge[] {
  if (data.perspective === "observer") {
    return data.inferred_edges.map(([u, v]) => {
      const a = Math.min(u, v);
      const b = Math.max(u, v);
      return { u: a, v: b, key: `${a}-${b}`, kind: "inferred" };
    });
  }
  return data.edge_classifications.map((ec) => {
    const a = Math.min(ec.u, ec.v);
    const b = Math.max(ec.u, ec.v);
    return { u: a, v: b, key: `${a}-${b}`, kind: ec.status };
  });
}

export function getElevationDisclosure(
  projection: ProjectionMode,
  elevationMode: ElevationMode,
  perspective: Perspective,
): string {
  if (projection === "2d") {
    return "2D Planar · raw (x, y) coords · Z = 0";
  }
  if (elevationMode === "flat") {
    return `${projection === "3d" ? "3D Orbit" : "2.5D Iso"} · Z = 0 (Flat)`;
  }
  if (elevationMode === "eval_degree" && perspective !== "observer") {
    return `${projection === "3d" ? "3D Orbit" : "2.5D Iso"} · Z = Evaluator truth degree`;
  }
  return `${projection === "3d" ? "3D Orbit" : "2.5D Iso"} · Z = Synthetic TX separation (non-physical)`;
}
