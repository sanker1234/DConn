import type {
  EvaluatorJourneyEvent,
  EvaluatorSimulationResponse,
  EvaluatorTransmissionEvent,
  JourneyEventType,
  ObserverTransmissionEvent,
  ScopedSimulationResponse,
} from "../types/api";

export type JourneyFocusMode = "destination_path" | "full_flooding" | "step_by_step";

export interface ExtractedDestinationPath {
  available: boolean;
  reason: "ok" | "observer" | "no_destination" | "unreachable" | "missing_parent_chain";
  sourceId: number | null;
  destinationId: number | null;
  pathNodes: number[];
  pathNodeSet: Set<number>;
  directedEdges: [number, number][];
  pathEdgeKeys: Set<string>;
  hopCount: number | null;
  deliveryTime: number | null;
}

export interface OrderedTimelineEvent {
  seq: number;
  time: number;
  eventType: JourneyEventType;
  messageId: string;
  ttl: number;
  senderVisible: string;
  // Evaluator-only fields remain strictly null/omitted in Observer mode.
  nodeKey: number;
  senderKey: number | null;
  receiverKey: number | null;
  isDestination: boolean;
}

export interface ActiveStepResolution {
  currentEvent: OrderedTimelineEvent | null;
  index: number;
  total: number;
  activeNodeKey: number | null;
  activeEdgeKey: string | null;
  traversedEdgeKeys: Set<string>;
}

export function canonicalEdgeKey(u: number, v: number): string {
  const a = Math.min(u, v);
  const b = Math.max(u, v);
  return `${a}-${b}`;
}

function readParentEntry(
  parentMap: Record<number, number> | Record<string, number> | undefined,
  nodeId: number,
): number | undefined {
  if (!parentMap) return undefined;
  const raw =
    (parentMap as Record<string, unknown>)[String(nodeId)] ??
    (parentMap as Record<number, unknown>)[nodeId];
  if (typeof raw === "number" && Number.isInteger(raw)) return raw;
  return undefined;
}

/**
 * Extract the actual first-arrival path from Evaluator ground-truth records
 * (`first_arrival_parent`). Never computes an arbitrary shortest path and
 * returns unavailable in Observer mode or when destination is unreachable.
 */
export function extractFirstArrivalPath(
  data: ScopedSimulationResponse | null | undefined,
): ExtractedDestinationPath {
  if (!data || data.perspective === "observer") {
    return {
      available: false,
      reason: "observer",
      sourceId: null,
      destinationId: null,
      pathNodes: [],
      pathNodeSet: new Set(),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: null,
      deliveryTime: null,
    };
  }

  const ev = data as EvaluatorSimulationResponse;
  const nodes = Array.isArray(ev.nodes) ? ev.nodes : [];
  const sourceId = typeof ev.source_id === "number" && Number.isFinite(ev.source_id) ? ev.source_id : 0;
  const rawDst = ev.destination_id;
  const destinationId =
    typeof rawDst === "number" && Number.isInteger(rawDst) ? rawDst : null;

  if (destinationId === null) {
    return {
      available: false,
      reason: "no_destination",
      sourceId,
      destinationId: null,
      pathNodes: [],
      pathNodeSet: new Set(),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: null,
      deliveryTime: null,
    };
  }

  const destNode = nodes.find((n) => n.id === destinationId);
  if (!destNode && ev.destination_reached !== true) {
    return {
      available: false,
      reason: "unreachable",
      sourceId,
      destinationId,
      pathNodes: [],
      pathNodeSet: new Set(),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: null,
      deliveryTime: null,
    };
  }
  const reached = Boolean(ev.destination_reached ?? destNode?.delivered);
  if (!reached) {
    return {
      available: false,
      reason: "unreachable",
      sourceId,
      destinationId,
      pathNodes: [],
      pathNodeSet: new Set(),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: null,
      deliveryTime: null,
    };
  }

  const deliveryTime = ev.destination_delivery_time ?? destNode?.delivery_time ?? null;

  if (destinationId === sourceId) {
    return {
      available: true,
      reason: "ok",
      sourceId,
      destinationId,
      pathNodes: [sourceId],
      pathNodeSet: new Set([sourceId]),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: 0,
      deliveryTime: deliveryTime ?? 0,
    };
  }

  const reversedNodes: number[] = [destinationId];
  const visited = new Set<number>([destinationId]);
  const maxSteps = Math.max(nodes.length + 2, 16);
  let cur = destinationId;

  for (let step = 0; step < maxSteps && cur !== sourceId; step += 1) {
    const parent = readParentEntry(ev.first_arrival_parent, cur);
    if (parent === undefined || visited.has(parent)) {
      break;
    }
    visited.add(parent);
    reversedNodes.push(parent);
    cur = parent;
  }

  if (cur !== sourceId) {
    return {
      available: false,
      reason: "missing_parent_chain",
      sourceId,
      destinationId,
      pathNodes: [],
      pathNodeSet: new Set(),
      directedEdges: [],
      pathEdgeKeys: new Set(),
      hopCount: null,
      deliveryTime,
    };
  }

  const pathNodes = reversedNodes.reverse();
  const directedEdges: [number, number][] = [];
  const pathEdgeKeys = new Set<string>();
  for (let i = 0; i < pathNodes.length - 1; i += 1) {
    const u = pathNodes[i];
    const v = pathNodes[i + 1];
    directedEdges.push([u, v]);
    pathEdgeKeys.add(canonicalEdgeKey(u, v));
  }

  return {
    available: true,
    reason: "ok",
    sourceId,
    destinationId,
    pathNodes,
    pathNodeSet: new Set(pathNodes),
    directedEdges,
    pathEdgeKeys,
    hopCount: directedEdges.length,
    deliveryTime,
  };
}

export function getOrderedTimelineEvents(
  data: ScopedSimulationResponse,
): OrderedTimelineEvent[] {
  if (data.perspective === "observer") {
    return [...(data.transmissions as ObserverTransmissionEvent[])]
      .sort((a, b) => a.time - b.time || a.event_idx - b.event_idx)
      .map((tx) => ({
        seq: tx.event_idx,
        time: tx.time,
        eventType: "transmission",
        messageId: tx.message_id,
        ttl: tx.ttl,
        senderVisible: tx.sender_visible,
        nodeKey: tx.sender_slot,
        senderKey: null,
        receiverKey: null,
        isDestination: false,
      }));
  }

  const ev = data as EvaluatorSimulationResponse;
  if (ev.journey_events && ev.journey_events.length > 0) {
    return [...(ev.journey_events as EvaluatorJourneyEvent[])]
      .sort((a, b) => a.time - b.time || a.seq - b.seq)
      .map((je) => ({
        seq: je.seq,
        time: je.time,
        eventType: je.event_type,
        messageId: je.message_id,
        ttl: je.ttl,
        senderVisible: je.sender_visible,
        nodeKey: je.node,
        senderKey: je.sender,
        receiverKey: je.receiver,
        isDestination: je.is_destination,
      }));
  }

  return [...(ev.transmissions as EvaluatorTransmissionEvent[])]
    .sort((a, b) => a.time - b.time || a.event_idx - b.event_idx)
    .map((tx) => ({
      seq: tx.event_idx,
      time: tx.time,
      eventType: "transmission",
      messageId: tx.message_id,
      ttl: tx.ttl,
      senderVisible: tx.sender_visible,
      nodeKey: tx.sender,
      senderKey: tx.sender,
      receiverKey: tx.receiver,
      isDestination:
        ev.destination_id !== null &&
        ev.destination_id !== undefined &&
        tx.receiver === ev.destination_id,
    }));
}

export function resolveActiveStepEvent(
  data: ScopedSimulationResponse,
  simTime: number,
  selectedEventIdx: number | null,
): ActiveStepResolution {
  const ordered = getOrderedTimelineEvents(data);
  if (ordered.length === 0) {
    return {
      currentEvent: null,
      index: -1,
      total: 0,
      activeNodeKey: null,
      activeEdgeKey: null,
      traversedEdgeKeys: new Set(),
    };
  }

  let index = -1;
  if (selectedEventIdx !== null) {
    index = ordered.findIndex((e) => e.seq === selectedEventIdx);
  }
  if (index === -1) {
    if (simTime <= 1e-6) {
      index = 0;
    } else {
      for (let i = 0; i < ordered.length; i += 1) {
        if (ordered[i].time <= simTime + 1e-6) {
          index = i;
        } else {
          break;
        }
      }
      if (index === -1) index = 0;
    }
  }

  const currentEvent = ordered[index];
  const traversedEdgeKeys = new Set<string>();
  if (data.perspective !== "observer") {
    for (let i = 0; i <= index; i += 1) {
      const item = ordered[i];
      if (
        item.senderKey !== null &&
        item.receiverKey !== null &&
        item.eventType !== "suppression"
      ) {
        traversedEdgeKeys.add(canonicalEdgeKey(item.senderKey, item.receiverKey));
      }
    }
  }

  const activeEdgeKey =
    data.perspective !== "observer" &&
    currentEvent.senderKey !== null &&
    currentEvent.receiverKey !== null
      ? canonicalEdgeKey(currentEvent.senderKey, currentEvent.receiverKey)
      : null;

  return {
    currentEvent,
    index,
    total: ordered.length,
    activeNodeKey: currentEvent.nodeKey,
    activeEdgeKey,
    traversedEdgeKeys,
  };
}
