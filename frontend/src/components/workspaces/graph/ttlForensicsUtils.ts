import type {
  EvaluatorTTLCandidateEdge,
  EvaluatorTTLCandidateObservation,
  EvaluatorTTLNode,
  EvaluatorTTLScenarioView,
  ObserverNode,
  ObserverTTLCandidateEdge,
  ObserverTTLCandidateObservation,
  ObserverTTLScenarioView,
  Perspective,
  TTLInferenceTarget,
} from "../../../types/api";

export type TTLObservationFilter = "all" | "unique" | "ambiguous" | "none";
export type TTLEvalEdgeFilter = "all" | "tp" | "fp" | "fn";

export interface PositionedTTLNode {
  key: number; // slot in Observer, true id in Evaluator
  x2d: number;
  y2d: number;
  visibleId: string;
  shortId: string;
  txCount: number;
  hasZeroParentEvent: boolean;
  hasAmbiguousEvent: boolean;
  hasUniqueEvent: boolean;
  rawObserver?: ObserverNode;
  rawEvaluator?: EvaluatorTTLNode;
}

export interface RenderedTTLEdge {
  u: number;
  v: number;
  key: string;
  status: "unique" | "ambiguous" | "tp" | "fp" | "fn" | "truth";
  support: number;
  fractionalWeight: number;
  supportingObservationIndices: number[];
}

export function ttlPairKey(a: number, b: number): string {
  return `${Math.min(a, b)}-${Math.max(a, b)}`;
}

export function positionTTLNodes(
  nodes: (ObserverNode | EvaluatorTTLNode)[],
  isObserver: boolean,
  observations: (ObserverTTLCandidateObservation | EvaluatorTTLCandidateObservation)[],
): PositionedTTLNode[] {
  const zeroKeys = new Set<number>();
  const ambKeys = new Set<number>();
  const uniqKeys = new Set<number>();

  for (const obs of observations) {
    const k = isObserver
      ? (obs as ObserverTTLCandidateObservation).child_slot
      : (obs as EvaluatorTTLCandidateObservation).child_id;
    if (obs.candidate_count === 0) zeroKeys.add(k);
    else if (obs.candidate_count === 1) uniqKeys.add(k);
    else ambKeys.add(k);
  }

  const rawList = nodes.map((n) => ({
    key: isObserver ? (n as ObserverNode).slot : (n as EvaluatorTTLNode).id,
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
    return {
      key: item.key,
      x2d: item.nx,
      y2d: item.ny,
      visibleId: n.visible_id,
      shortId: n.short_id,
      txCount: n.tx_count,
      hasZeroParentEvent: zeroKeys.has(item.key),
      hasAmbiguousEvent: ambKeys.has(item.key),
      hasUniqueEvent: uniqKeys.has(item.key),
      rawObserver: isObserver ? (n as ObserverNode) : undefined,
      rawEvaluator: !isObserver ? (n as EvaluatorTTLNode) : undefined,
    };
  });
}

export function isUniqueOnlyCandidateEdge(
  edge: ObserverTTLCandidateEdge | EvaluatorTTLCandidateEdge,
  observations: (ObserverTTLCandidateObservation | EvaluatorTTLCandidateObservation)[],
): boolean {
  if (edge.supporting_observation_indices.length === 0) {
    return edge.fractional_weight >= edge.support - 1e-9;
  }
  return edge.supporting_observation_indices.every(
    (idx) => observations[idx]?.candidate_count === 1,
  );
}

export function buildObserverTTLEdges(sc: ObserverTTLScenarioView): RenderedTTLEdge[] {
  return sc.candidate_edges.map((e) => {
    const u = Math.min(e.u_slot, e.v_slot);
    const v = Math.max(e.u_slot, e.v_slot);
    const uniqueOnly = isUniqueOnlyCandidateEdge(e, sc.candidate_observations);
    return {
      u,
      v,
      key: ttlPairKey(u, v),
      status: uniqueOnly ? "unique" : "ambiguous",
      support: e.support,
      fractionalWeight: e.fractional_weight,
      supportingObservationIndices: e.supporting_observation_indices,
    };
  });
}

export function buildEvaluatorTTLEdges(
  sc: EvaluatorTTLScenarioView,
  perspective: Exclude<Perspective, "observer">,
  target: TTLInferenceTarget,
): RenderedTTLEdge[] {
  const targetView =
    target === "first_arrival_forwarding_edges" ? sc.first_arrival_target : sc.physical_target;

  const candByKey = new Map<string, EvaluatorTTLCandidateEdge>();
  for (const ce of sc.candidate_edges) {
    candByKey.set(ttlPairKey(ce.u, ce.v), ce);
  }

  if (perspective === "evaluator_truth") {
    return targetView.target_edges.map(([uRaw, vRaw]) => {
      const u = Math.min(uRaw, vRaw);
      const v = Math.max(uRaw, vRaw);
      const key = ttlPairKey(u, v);
      const ce = candByKey.get(key);
      return {
        u,
        v,
        key,
        status: "truth",
        support: ce?.support ?? 0,
        fractionalWeight: ce?.fractional_weight ?? 0,
        supportingObservationIndices: ce?.supporting_observation_indices ?? [],
      };
    });
  }

  return targetView.edge_classifications
    .filter(
      (ec): ec is { u: number; v: number; status: "tp" | "fp" | "fn" } =>
        ec.status === "tp" || ec.status === "fp" || ec.status === "fn",
    )
    .map((ec) => {
      const u = Math.min(ec.u, ec.v);
      const v = Math.max(ec.u, ec.v);
      const key = ttlPairKey(u, v);
      const ce = candByKey.get(key);
      return {
        u,
        v,
        key,
        status: ec.status,
        support: ce?.support ?? 0,
        fractionalWeight: ce?.fractional_weight ?? 0,
        supportingObservationIndices: ce?.supporting_observation_indices ?? [],
      };
    });
}

export function filterTTLObservations<
  T extends ObserverTTLCandidateObservation | EvaluatorTTLCandidateObservation,
>(
  observations: T[],
  filter: TTLObservationFilter,
  searchQuery: string,
  highlightedIndices?: Set<number>,
): { index: number; obs: T }[] {
  const q = searchQuery.trim().toLowerCase();
  const out: { index: number; obs: T }[] = [];

  for (let i = 0; i < observations.length; i += 1) {
    const obs = observations[i];
    if (highlightedIndices && highlightedIndices.size > 0 && !highlightedIndices.has(i)) {
      continue;
    }
    if (filter === "unique" && obs.candidate_count !== 1) continue;
    if (filter === "ambiguous" && obs.candidate_count < 2) continue;
    if (filter === "none" && obs.candidate_count !== 0) continue;

    if (q) {
      const hay = `${obs.message_id} ${obs.child_visible} ttl=${obs.child_ttl} ${obs.candidate_parents.join(" ")}`.toLowerCase();
      if (!hay.includes(q)) continue;
    }
    out.push({ index: i, obs });
  }
  return out;
}

export const TTL_OBS_FILTER_LABELS: Record<TTLObservationFilter, string> = {
  all: "All Events",
  unique: "Unique (|P|=1)",
  ambiguous: "Ambiguous (|P|≥2)",
  none: "Zero Parent (P=0)",
};

export interface TTLObservationScopeSummary {
  edgeScoped: boolean;
  totalEdgeSupport: number;
  visibleCount: number;
  filterLabel: string;
  tabLabel: string;
  headerPillText: string;
  emptyStateDetail: string | null;
}

/** Summarize selected-edge total support vs active child-event filter and visible matches. */
export function describeTTLObservationScope(
  obsFilter: TTLObservationFilter,
  visibleCount: number,
  totalAllObservations: number,
  highlightedIndices?: Set<number>,
  searchQuery = "",
): TTLObservationScopeSummary {
  const filterLabel = TTL_OBS_FILTER_LABELS[obsFilter];
  const hasSearch = searchQuery.trim().length > 0;
  const edgeScoped = Boolean(highlightedIndices && highlightedIndices.size > 0);
  const totalEdgeSupport = edgeScoped ? (highlightedIndices as Set<number>).size : 0;

  if (edgeScoped) {
    const isNarrowed = obsFilter !== "all" || hasSearch;
    return {
      edgeScoped: true,
      totalEdgeSupport,
      visibleCount,
      filterLabel,
      tabLabel: isNarrowed
        ? `Supp. (${visibleCount}/${totalEdgeSupport})`
        : `Supp. (${totalEdgeSupport})`,
      headerPillText: `${visibleCount}/${totalEdgeSupport} edge obs`,
      emptyStateDetail:
        visibleCount === 0
          ? `Selected edge has ${totalEdgeSupport} total supporting ${
              totalEdgeSupport === 1 ? "observation" : "observations"
            }, but 0 match ${filterLabel}${hasSearch ? ` and search "${searchQuery.trim()}"` : ""}. Switch filter or click Show All to clear edge scope.`
          : null,
    };
  }

  return {
    edgeScoped: false,
    totalEdgeSupport: 0,
    visibleCount,
    filterLabel,
    tabLabel: `Events (${visibleCount})`,
    headerPillText:
      obsFilter === "all" && !hasSearch
        ? `${visibleCount} events`
        : `${visibleCount}/${totalAllObservations} events`,
    emptyStateDetail:
      visibleCount === 0
        ? `No child observations match ${filterLabel}${hasSearch ? ` and search "${searchQuery.trim()}"` : ""}.`
        : null,
  };
}
