import type {
  CorrelationAttackKind,
  EvaluatorIdentityInvestigationResponse,
  EvaluatorTransitionResult,
  IdentitySignatureEvidence,
  ObserverIdentityInvestigationResponse,
  ObserverTransitionPredictions,
} from "../types/api";

export function shortIdentityChip(visibleId: string): string {
  if (visibleId.startsWith("stable-node-")) {
    return `s-${visibleId.slice("stable-node-".length)}`;
  }
  if (visibleId.length <= 14) return visibleId;
  return `${visibleId.slice(0, 6)}..${visibleId.slice(-4)}`;
}

export function getPredictedLinksForAttack(
  transition: ObserverTransitionPredictions | EvaluatorTransitionResult,
  attack: CorrelationAttackKind,
): [string, string][] {
  if (attack === "direct") return transition.direct_predicted_links;
  if (attack === "exact_traffic") return transition.exact_predicted_links;
  return transition.approximate_predicted_links;
}

export interface TimelineLane {
  laneId: string;
  laneLabel: string;
  nodeId: number | null;
  // epoch -> IdentitySignatureEvidence
  cells: Record<number, IdentitySignatureEvidence | undefined>;
}

export interface TimelineConnector {
  key: string;
  epochIdx: number;
  fromEpoch: number;
  toEpoch: number;
  fromVisibleId: string;
  toVisibleId: string;
  fromLaneIdx: number;
  toLaneIdx: number;
  status: "tp" | "fp" | "fn" | "candidate";
}

export function buildEvaluatorTimeline(
  data: EvaluatorIdentityInvestigationResponse,
  attack: CorrelationAttackKind,
  searchQuery: string,
): { lanes: TimelineLane[]; connectors: TimelineConnector[] } {
  const q = searchQuery.trim().toLowerCase();
  const epochs = data.epochs;

  // Collect all observed true node IDs from identity_to_node + signatures
  const nodeMap = new Map<number, Record<number, IdentitySignatureEvidence>>();
  for (const ep of epochs) {
    for (const sig of ep.signatures) {
      const nid = ep.identity_to_node[sig.visible_id];
      if (nid === undefined) continue;
      if (!nodeMap.has(nid)) nodeMap.set(nid, {});
      nodeMap.get(nid)![ep.epoch] = sig;
    }
  }

  const orderedNodeIds = Array.from(nodeMap.keys()).sort((a, b) => a - b);
  let lanes: TimelineLane[] = orderedNodeIds.map((nid) => ({
    laneId: `node-${nid}`,
    laneLabel: `node-${nid}`,
    nodeId: nid,
    cells: nodeMap.get(nid) ?? {},
  }));

  if (q) {
    lanes = lanes.filter((lane) => {
      if (lane.laneLabel.toLowerCase().includes(q)) return true;
      return Object.values(lane.cells).some((sig) =>
        sig?.visible_id.toLowerCase().includes(q),
      );
    });
  }

  // Map (epoch, visible_id) -> lane index
  const posIndex = new Map<string, number>();
  lanes.forEach((lane, idx) => {
    for (const ep of epochs) {
      const sig = lane.cells[ep.epoch];
      if (sig) posIndex.set(`${ep.epoch}|${sig.visible_id}`, idx);
    }
  });

  const connectors: TimelineConnector[] = [];
  data.transitions.forEach((tr, tIdx) => {
    const predList = getPredictedLinksForAttack(tr, attack);
    const predSet = new Set(predList.map(([a, b]) => `${a}|${b}`));
    const trueSet = new Set(tr.true_links.map(([a, b]) => `${a}|${b}`));

    for (const [prevId, currId] of predList) {
      const fromLaneIdx = posIndex.get(`${tr.previous_epoch}|${prevId}`);
      const toLaneIdx = posIndex.get(`${tr.current_epoch}|${currId}`);
      if (fromLaneIdx === undefined || toLaneIdx === undefined) continue;
      const isTp = trueSet.has(`${prevId}|${currId}`);
      connectors.push({
        key: `pred-${tIdx}-${prevId}-${currId}`,
        epochIdx: tIdx,
        fromEpoch: tr.previous_epoch,
        toEpoch: tr.current_epoch,
        fromVisibleId: prevId,
        toVisibleId: currId,
        fromLaneIdx,
        toLaneIdx,
        status: isTp ? "tp" : "fp",
      });
    }

    for (const [prevId, currId] of tr.true_links) {
      if (predSet.has(`${prevId}|${currId}`)) continue;
      const fromLaneIdx = posIndex.get(`${tr.previous_epoch}|${prevId}`);
      const toLaneIdx = posIndex.get(`${tr.current_epoch}|${currId}`);
      if (fromLaneIdx === undefined || toLaneIdx === undefined) continue;
      connectors.push({
        key: `fn-${tIdx}-${prevId}-${currId}`,
        epochIdx: tIdx,
        fromEpoch: tr.previous_epoch,
        toEpoch: tr.current_epoch,
        fromVisibleId: prevId,
        toVisibleId: currId,
        fromLaneIdx,
        toLaneIdx,
        status: "fn",
      });
    }
  });

  return { lanes, connectors };
}

/**
 * Build Observer-only swimlanes grouped strictly from Observer-visible candidate chains.
 * Never infers or accesses hidden Evaluator node orderings.
 */
export function buildObserverTimeline(
  data: ObserverIdentityInvestigationResponse,
  attack: CorrelationAttackKind,
  searchQuery: string,
): { lanes: TimelineLane[]; connectors: TimelineConnector[] } {
  const q = searchQuery.trim().toLowerCase();
  const epochs = data.epochs;

  // Build adjacency forward/backward along selected attack's candidate predicted links
  const sigLookup = new Map<string, IdentitySignatureEvidence>();
  for (const ep of epochs) {
    for (const sig of ep.signatures) {
      sigLookup.set(`${ep.epoch}|${sig.visible_id}`, sig);
    }
  }

  const nextMap = new Map<string, string>();
  const hasIncoming = new Set<string>();

  for (const tr of data.transitions) {
    for (const [prevId, currId] of getPredictedLinksForAttack(tr, attack)) {
      const fromKey = `${tr.previous_epoch}|${prevId}`;
      const toKey = `${tr.current_epoch}|${currId}`;
      if (!nextMap.has(fromKey) && !hasIncoming.has(toKey)) {
        nextMap.set(fromKey, toKey);
        hasIncoming.add(toKey);
      }
    }
  }

  const visited = new Set<string>();
  let lanes: TimelineLane[] = [];
  let chainSeq = 1;

  for (const ep of epochs) {
    const orderedSigs = [...ep.signatures].sort((a, b) =>
      a.visible_id.localeCompare(b.visible_id),
    );
    for (const sig of orderedSigs) {
      const startKey = `${ep.epoch}|${sig.visible_id}`;
      if (visited.has(startKey) || hasIncoming.has(startKey)) continue;

      const cells: Record<number, IdentitySignatureEvidence> = {};
      let cursor: string | undefined = startKey;
      while (cursor && !visited.has(cursor)) {
        visited.add(cursor);
        const [epStr, visId] = cursor.split("|");
        const foundSig = sigLookup.get(cursor);
        if (foundSig) cells[Number(epStr)] = foundSig;
        void visId;
        cursor = nextMap.get(cursor);
      }

      const spanCount = Object.keys(cells).length;
      lanes.push({
        laneId: `obs-chain-${chainSeq}`,
        laneLabel: spanCount > 1 ? `chain-${chainSeq} (${spanCount}ep)` : `solo-${chainSeq}`,
        nodeId: null,
        cells,
      });
      chainSeq += 1;
    }
  }

  // Fallback pass for any unvisited nodes (e.g. non-monotonic epoch inputs or cycles)
  for (const ep of epochs) {
    for (const sig of [...ep.signatures].sort((a, b) => a.visible_id.localeCompare(b.visible_id))) {
      const key = `${ep.epoch}|${sig.visible_id}`;
      if (visited.has(key)) continue;
      visited.add(key);
      lanes.push({
        laneId: `obs-chain-${chainSeq}`,
        laneLabel: `solo-${chainSeq}`,
        nodeId: null,
        cells: { [ep.epoch]: sig },
      });
      chainSeq += 1;
    }
  }

  if (q) {
    lanes = lanes.filter((lane) => {
      if (lane.laneLabel.toLowerCase().includes(q)) return true;
      return Object.values(lane.cells).some((sig) =>
        sig?.visible_id.toLowerCase().includes(q),
      );
    });
  }

  const posIndex = new Map<string, number>();
  lanes.forEach((lane, idx) => {
    for (const ep of epochs) {
      const sig = lane.cells[ep.epoch];
      if (sig) posIndex.set(`${ep.epoch}|${sig.visible_id}`, idx);
    }
  });

  const connectors: TimelineConnector[] = [];
  data.transitions.forEach((tr, tIdx) => {
    for (const [prevId, currId] of getPredictedLinksForAttack(tr, attack)) {
      const fromLaneIdx = posIndex.get(`${tr.previous_epoch}|${prevId}`);
      const toLaneIdx = posIndex.get(`${tr.current_epoch}|${currId}`);
      if (fromLaneIdx === undefined || toLaneIdx === undefined) continue;
      connectors.push({
        key: `obs-${tIdx}-${prevId}-${currId}`,
        epochIdx: tIdx,
        fromEpoch: tr.previous_epoch,
        toEpoch: tr.current_epoch,
        fromVisibleId: prevId,
        toVisibleId: currId,
        fromLaneIdx,
        toLaneIdx,
        status: "candidate",
      });
    }
  });

  return { lanes, connectors };
}
