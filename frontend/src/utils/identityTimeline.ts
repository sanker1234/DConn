import type {
  CorrelationAttackKind,
  EvaluatorIdentityInvestigationResponse,
  EvaluatorTransitionResult,
  IdentitySignatureEvidence,
  ObserverIdentityInvestigationResponse,
  ObserverTransitionPredictions,
  Perspective,
} from "../types/api";

export function shortIdentityChip(visibleId: string): string {
  if (visibleId.startsWith("stable-node-")) {
    return `s-${visibleId.slice("stable-node-".length)}`;
  }
  if (visibleId.length <= 14) return visibleId;
  return `${visibleId.slice(0, 6)}..${visibleId.slice(-4)}`;
}

export function getIdentitySearchPlaceholder(perspective: Perspective): string {
  return perspective === "observer"
    ? "Search visible identity or chain..."
    : "Search visible identity or node...";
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
  status: "truth" | "tp" | "fp" | "fn" | "candidate";
}

export interface EvaluatorTruthTransitionSummary {
  previousEpoch: number;
  currentEpoch: number;
  trueLinkCount: number;
  rotatedCount: number;
  staticCount: number;
}

export interface EvaluatorTruthLinkRow {
  prevId: string;
  currId: string;
  trueNodeId: number | null;
  rotated: boolean;
}

export interface NodeEpochIdentityEntry {
  epoch: number;
  sig: IdentitySignatureEvidence | undefined;
}

function collectEvaluatorNodeLanes(
  data: EvaluatorIdentityInvestigationResponse,
  searchQuery: string,
): { lanes: TimelineLane[]; posIndex: Map<string, number> } {
  const q = searchQuery.trim().toLowerCase();
  const epochs = data.epochs;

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

  const posIndex = new Map<string, number>();
  lanes.forEach((lane, idx) => {
    for (const ep of epochs) {
      const sig = lane.cells[ep.epoch];
      if (sig) posIndex.set(`${ep.epoch}|${sig.visible_id}`, idx);
    }
  });

  return { lanes, posIndex };
}

/**
 * Build pure ground-truth continuity timeline for Evaluator Truth perspective.
 * Displays true_links across true node lanes without attacker TP/FP/FN overlay.
 */
export function buildEvaluatorTruthTimeline(
  data: EvaluatorIdentityInvestigationResponse,
  searchQuery: string,
): { lanes: TimelineLane[]; connectors: TimelineConnector[] } {
  const { lanes, posIndex } = collectEvaluatorNodeLanes(data, searchQuery);

  const connectors: TimelineConnector[] = [];
  data.transitions.forEach((tr, tIdx) => {
    for (const [prevId, currId] of tr.true_links) {
      const fromLaneIdx = posIndex.get(`${tr.previous_epoch}|${prevId}`);
      const toLaneIdx = posIndex.get(`${tr.current_epoch}|${currId}`);
      if (fromLaneIdx === undefined || toLaneIdx === undefined) continue;
      connectors.push({
        key: `truth-${tIdx}-${prevId}-${currId}`,
        epochIdx: tIdx,
        fromEpoch: tr.previous_epoch,
        toEpoch: tr.current_epoch,
        fromVisibleId: prevId,
        toVisibleId: currId,
        fromLaneIdx,
        toLaneIdx,
        status: "truth",
      });
    }
  });

  return { lanes, connectors };
}

export function summarizeEvaluatorTruthTransition(
  tr: EvaluatorTransitionResult,
): EvaluatorTruthTransitionSummary {
  let rotatedCount = 0;
  let staticCount = 0;
  for (const [prevId, currId] of tr.true_links) {
    if (prevId === currId) {
      staticCount += 1;
    } else {
      rotatedCount += 1;
    }
  }
  return {
    previousEpoch: tr.previous_epoch,
    currentEpoch: tr.current_epoch,
    trueLinkCount: tr.true_links.length,
    rotatedCount,
    staticCount,
  };
}

export function buildEvaluatorTruthLinkRows(
  data: EvaluatorIdentityInvestigationResponse,
  tr: EvaluatorTransitionResult,
): EvaluatorTruthLinkRow[] {
  const prevEp = data.epochs.find((e) => e.epoch === tr.previous_epoch);
  const currEp = data.epochs.find((e) => e.epoch === tr.current_epoch);
  return tr.true_links.map(([prevId, currId]) => {
    const nid =
      prevEp?.identity_to_node[prevId] ?? currEp?.identity_to_node[currId] ?? null;
    return {
      prevId,
      currId,
      trueNodeId: nid,
      rotated: prevId !== currId,
    };
  });
}

export function getEvaluatorNodeHistory(
  data: EvaluatorIdentityInvestigationResponse,
  nodeId: number,
): NodeEpochIdentityEntry[] {
  return data.epochs.map((ep) => {
    const sig = ep.signatures.find((s) => ep.identity_to_node[s.visible_id] === nodeId);
    return { epoch: ep.epoch, sig };
  });
}

export interface NodeEpochIdentityDetailedEntry {
  epoch: number;
  visibleId: string | null;
  txCount: number;
  identityType: "dynamic_hmac" | "static" | "silent";
  changedFromPrevious: boolean | null;
}

export interface ObserverChainHistoryEntry {
  epoch: number;
  visibleId: string;
  txCount: number;
  identityType: "dynamic_hmac" | "static";
  changedFromPrevious: boolean | null;
}

/** Build ordered per-epoch identity history with change detection for Evaluator true nodes. */
export function buildDetailedNodeEpochHistory(
  data: EvaluatorIdentityInvestigationResponse,
  nodeId: number,
): NodeEpochIdentityDetailedEntry[] {
  const isDynamic = data.config.scenario === "B1" || data.config.scenario === "B3";
  let prevActiveId: string | null = null;
  return data.epochs.map((ep) => {
    const sig = ep.signatures.find((s) => ep.identity_to_node[s.visible_id] === nodeId);
    if (!sig) {
      return {
        epoch: ep.epoch,
        visibleId: null,
        txCount: 0,
        identityType: "silent",
        changedFromPrevious: null,
      };
    }
    const changed = prevActiveId === null ? null : prevActiveId !== sig.visible_id;
    prevActiveId = sig.visible_id;
    return {
      epoch: ep.epoch,
      visibleId: sig.visible_id,
      txCount: sig.tx_count,
      identityType: isDynamic ? "dynamic_hmac" : "static",
      changedFromPrevious: changed,
    };
  });
}

/**
 * Build Observer-only chain history around (selectedEpoch, selectedVisibleId) along the active attack.
 * Uses strictly observer-visible IDs and predicted links; never infers hidden true nodes.
 */
export function buildObserverChainHistory(
  data: ObserverIdentityInvestigationResponse,
  attack: CorrelationAttackKind,
  selectedEpoch: number,
  selectedVisibleId: string | null,
): ObserverChainHistoryEntry[] {
  if (!selectedVisibleId) return [];
  const isDynamic = data.config.scenario === "B1" || data.config.scenario === "B3";
  const sigByKey = new Map<string, IdentitySignatureEvidence>();
  for (const ep of data.epochs) {
    for (const sig of ep.signatures) {
      sigByKey.set(`${ep.epoch}|${sig.visible_id}`, sig);
    }
  }

  const prevEdge = new Map<string, string>();
  const nextEdge = new Map<string, string>();
  for (const tr of data.transitions) {
    for (const [prevId, currId] of getPredictedLinksForAttack(tr, attack)) {
      const fromKey = `${tr.previous_epoch}|${prevId}`;
      const toKey = `${tr.current_epoch}|${currId}`;
      if (!nextEdge.has(fromKey)) nextEdge.set(fromKey, toKey);
      if (!prevEdge.has(toKey)) prevEdge.set(toKey, fromKey);
    }
  }

  const startKey = `${selectedEpoch}|${selectedVisibleId}`;
  if (!sigByKey.has(startKey)) return [];

  const visited = new Set<string>([startKey]);
  const chainKeys: string[] = [startKey];

  // Walk backward along inferred candidate chain
  let backCursor = prevEdge.get(startKey);
  while (backCursor && !visited.has(backCursor)) {
    visited.add(backCursor);
    chainKeys.unshift(backCursor);
    backCursor = prevEdge.get(backCursor);
  }

  // Walk forward along inferred candidate chain
  let fwdCursor = nextEdge.get(startKey);
  while (fwdCursor && !visited.has(fwdCursor)) {
    visited.add(fwdCursor);
    chainKeys.push(fwdCursor);
    fwdCursor = nextEdge.get(fwdCursor);
  }

  let prevVisible: string | null = null;
  const rows: ObserverChainHistoryEntry[] = [];
  for (const key of chainKeys) {
    const epStr = key.slice(0, key.indexOf("|"));
    const sig = sigByKey.get(key);
    if (!sig) continue;
    const changed = prevVisible === null ? null : prevVisible !== sig.visible_id;
    prevVisible = sig.visible_id;
    rows.push({
      epoch: Number(epStr),
      visibleId: sig.visible_id,
      txCount: sig.tx_count,
      identityType: isDynamic ? "dynamic_hmac" : "static",
      changedFromPrevious: changed,
    });
  }
  return rows;
}

export interface AggregatedAttackMetrics {
  precision: number;
  recall: number;
  f1: number;
  tp: number;
  fp: number;
  fn: number;
}

export interface ScenarioAttackDelta {
  attack: CorrelationAttackKind;
  staticMetrics: AggregatedAttackMetrics;
  dynamicMetrics: AggregatedAttackMetrics;
  deltaPrecision: number;
  deltaRecall: number;
  deltaF1: number;
  deltaTp: number;
  deltaFp: number;
  deltaFn: number;
}

export interface ObserverCandidateCounts {
  directCandidates: number;
  exactCandidates: number;
  approximateCandidates: number;
}

export interface ObserverStaticDynamicDelta {
  staticCounts: ObserverCandidateCounts;
  dynamicCounts: ObserverCandidateCounts;
  deltaDirect: number;
  deltaExact: number;
  deltaApproximate: number;
}

export function getPairedScenarioPair(scenario: "B0" | "B1" | "B2" | "B3"): {
  staticScenario: "B0" | "B2";
  dynamicScenario: "B1" | "B3";
  disclosureLabel: string;
} {
  if (scenario === "B0" || scenario === "B1") {
    return {
      staticScenario: "B0",
      dynamicScenario: "B1",
      disclosureLabel: "Full neighbour disclosure (ordinary_list)",
    };
  }
  return {
    staticScenario: "B2",
    dynamicScenario: "B3",
    disclosureLabel: "Restricted neighbour disclosure (minimum_disclosure_token)",
  };
}

export function aggregateEvaluatorAttackMetrics(
  evalData: EvaluatorIdentityInvestigationResponse,
  attack: CorrelationAttackKind,
): AggregatedAttackMetrics {
  const trs = evalData.transitions;
  if (trs.length === 0) {
    return { precision: 0, recall: 0, f1: 0, tp: 0, fp: 0, fn: 0 };
  }
  const metricKey =
    attack === "direct"
      ? "direct_metrics"
      : attack === "exact_traffic"
        ? "exact_metrics"
        : "approximate_metrics";
  const n = trs.length;
  return {
    precision: trs.reduce((a, t) => a + t[metricKey].precision, 0) / n,
    recall: trs.reduce((a, t) => a + t[metricKey].recall, 0) / n,
    f1: trs.reduce((a, t) => a + t[metricKey].f1_score, 0) / n,
    tp: trs.reduce((a, t) => a + t[metricKey].true_positives, 0),
    fp: trs.reduce((a, t) => a + t[metricKey].false_positives, 0),
    fn: trs.reduce((a, t) => a + t[metricKey].false_negatives, 0),
  };
}

export function computeStaticDynamicComparison(
  staticEval: EvaluatorIdentityInvestigationResponse,
  dynamicEval: EvaluatorIdentityInvestigationResponse,
): ScenarioAttackDelta[] {
  const attacks: CorrelationAttackKind[] = ["direct", "exact_traffic", "approximate_traffic"];
  return attacks.map((attack) => {
    const s = aggregateEvaluatorAttackMetrics(staticEval, attack);
    const d = aggregateEvaluatorAttackMetrics(dynamicEval, attack);
    return {
      attack,
      staticMetrics: s,
      dynamicMetrics: d,
      deltaPrecision: d.precision - s.precision,
      deltaRecall: d.recall - s.recall,
      deltaF1: d.f1 - s.f1,
      deltaTp: d.tp - s.tp,
      deltaFp: d.fp - s.fp,
      deltaFn: d.fn - s.fn,
    };
  });
}

export function aggregateObserverCandidateCounts(
  obsData: ObserverIdentityInvestigationResponse,
): ObserverCandidateCounts {
  return {
    directCandidates: obsData.transitions.reduce(
      (a, t) => a + t.direct_predicted_links.length,
      0,
    ),
    exactCandidates: obsData.transitions.reduce(
      (a, t) => a + t.exact_predicted_links.length,
      0,
    ),
    approximateCandidates: obsData.transitions.reduce(
      (a, t) => a + t.approximate_predicted_links.length,
      0,
    ),
  };
}

export function computeObserverStaticDynamicComparison(
  staticObs: ObserverIdentityInvestigationResponse,
  dynamicObs: ObserverIdentityInvestigationResponse,
): ObserverStaticDynamicDelta {
  const staticCounts = aggregateObserverCandidateCounts(staticObs);
  const dynamicCounts = aggregateObserverCandidateCounts(dynamicObs);
  return {
    staticCounts,
    dynamicCounts,
    deltaDirect: dynamicCounts.directCandidates - staticCounts.directCandidates,
    deltaExact: dynamicCounts.exactCandidates - staticCounts.exactCandidates,
    deltaApproximate: dynamicCounts.approximateCandidates - staticCounts.approximateCandidates,
  };
}

export type SignatureGroupingMode = "exact_timestamps" | "interval_structure";

export interface SignatureCollisionGroup {
  signatureKey: string;
  txCount: number;
  ttlSequence: number[];
  timingValues: number[];
  size: number;
  isCollision: boolean;
  memberVisibleIds: string[];
}

export interface EpochCollisionAnalysis {
  epoch: number;
  mode: SignatureGroupingMode;
  totalIdentities: number;
  distinctGroups: number;
  singletonGroupCount: number;
  collisionGroupCount: number;
  collidingIdentityCount: number;
  nonUniqueFraction: number;
  groups: SignatureCollisionGroup[];
}

/**
 * Group an epoch's observed signatures by exact attack fingerprint
 * ((tx_count, ttl_sequence, timestamps)) or interval-structure fingerprint
 * ((tx_count, ttl_sequence, intervals)). Descriptive multiplicity only.
 */
export function analyzeEpochSignatureCollisions(
  epoch: number,
  signatures: IdentitySignatureEvidence[],
  mode: SignatureGroupingMode = "exact_timestamps",
): EpochCollisionAnalysis {
  const buckets = new Map<
    string,
    {
      txCount: number;
      ttlSequence: number[];
      timingValues: number[];
      memberVisibleIds: string[];
    }
  >();

  for (const sig of signatures) {
    const timingValues =
      mode === "exact_timestamps"
        ? sig.timestamps.map((t) => Number(t.toFixed(6)))
        : sig.intervals.map((d) => Number(d.toFixed(6)));
    const key = `${sig.tx_count}|${sig.ttl_sequence.join(",")}|${timingValues.join(",")}`;
    const existing = buckets.get(key);
    if (existing) {
      existing.memberVisibleIds.push(sig.visible_id);
    } else {
      buckets.set(key, {
        txCount: sig.tx_count,
        ttlSequence: [...sig.ttl_sequence],
        timingValues,
        memberVisibleIds: [sig.visible_id],
      });
    }
  }

  const groups: SignatureCollisionGroup[] = Array.from(buckets.entries())
    .map(([signatureKey, b]) => ({
      signatureKey,
      txCount: b.txCount,
      ttlSequence: b.ttlSequence,
      timingValues: b.timingValues,
      size: b.memberVisibleIds.length,
      isCollision: b.memberVisibleIds.length >= 2,
      memberVisibleIds: [...b.memberVisibleIds].sort(),
    }))
    .sort((a, b) => b.size - a.size || a.signatureKey.localeCompare(b.signatureKey));

  const singletonGroupCount = groups.filter((g) => !g.isCollision).length;
  const collisionGroupCount = groups.filter((g) => g.isCollision).length;
  const collidingIdentityCount = groups
    .filter((g) => g.isCollision)
    .reduce((acc, g) => acc + g.size, 0);
  const totalIdentities = signatures.length;

  return {
    epoch,
    mode,
    totalIdentities,
    distinctGroups: groups.length,
    singletonGroupCount,
    collisionGroupCount,
    collidingIdentityCount,
    nonUniqueFraction: totalIdentities > 0 ? collidingIdentityCount / totalIdentities : 0,
    groups,
  };
}

export interface IntervalDiffRow {
  index: number;
  previousInterval: number | null;
  currentInterval: number | null;
  absDiff: number | null;
  withinTolerance: boolean | null;
}

export interface SignatureIntervalComparison {
  txCountMatch: boolean;
  ttlSeqMatch: boolean;
  lengthMatch: boolean;
  hasIntervals: boolean;
  tolerance: number;
  allWithinTolerance: boolean;
  eligibleForApproximateMatch: boolean;
  rows: IntervalDiffRow[];
}

/** Evaluate abs(previous_interval - current_interval) <= tolerance faithfully to correlation.py. */
export function analyzeSignatureIntervalComparison(
  previousSig: IdentitySignatureEvidence,
  currentSig: IdentitySignatureEvidence,
  tolerance: number,
): SignatureIntervalComparison {
  const txCountMatch = previousSig.tx_count === currentSig.tx_count;
  const ttlSeqMatch =
    previousSig.ttl_sequence.length === currentSig.ttl_sequence.length &&
    previousSig.ttl_sequence.every((v, i) => v === currentSig.ttl_sequence[i]);
  const prevGaps = previousSig.intervals;
  const currGaps = currentSig.intervals;
  const lengthMatch = prevGaps.length === currGaps.length;
  const maxLen = Math.max(prevGaps.length, currGaps.length);

  const rows: IntervalDiffRow[] = [];
  for (let i = 0; i < maxLen; i += 1) {
    const p = i < prevGaps.length ? Number(prevGaps[i].toFixed(6)) : null;
    const c = i < currGaps.length ? Number(currGaps[i].toFixed(6)) : null;
    const absDiff = p !== null && c !== null ? Number(Math.abs(p - c).toFixed(6)) : null;
    const within = absDiff !== null ? absDiff <= tolerance : null;
    rows.push({
      index: i,
      previousInterval: p,
      currentInterval: c,
      absDiff,
      withinTolerance: within,
    });
  }

  const allWithinTolerance =
    lengthMatch && rows.every((r) => r.withinTolerance === true);

  return {
    txCountMatch,
    ttlSeqMatch,
    lengthMatch,
    hasIntervals: maxLen > 0,
    tolerance,
    allWithinTolerance,
    eligibleForApproximateMatch:
      txCountMatch && ttlSeqMatch && lengthMatch && allWithinTolerance,
    rows,
  };
}

export interface IdentityExportFilenameArgs {
  scenario: string;
  nodeCount: number;
  seed: number;
  perspective: Perspective;
}

export function buildIdentityExportFilename(
  args: IdentityExportFilenameArgs,
  ext: "json" | "csv",
): string {
  return `dconn-identity-${args.scenario}-n${args.nodeCount}-s${args.seed}-${args.perspective}.${ext}`;
}

/**
 * Build a strictly perspective-scoped JSON export payload.
 * Observer exports NEVER include identity_to_node, true_links, TP/FP/FN, metrics, or secrets.
 */
export function buildIdentityExportPayload(
  data: ObserverIdentityInvestigationResponse | EvaluatorIdentityInvestigationResponse,
  perspective: Perspective,
  selectedAttack: CorrelationAttackKind,
): Record<string, unknown> {
  if (perspective === "observer" || data.perspective === "observer") {
    const obs = data as ObserverIdentityInvestigationResponse;
    return {
      export_perspective: "observer",
      exported_at_note: "Derived strictly from Observer API response",
      investigation_id: obs.investigation_id,
      config: { ...obs.config },
      selected_attack: selectedAttack,
      epochs: obs.epochs.map((ep) => ({
        epoch: ep.epoch,
        observed_events: ep.observed_events.map((ev) => ({
          sender: ev.sender,
          message_id: ev.message_id,
          ttl: ev.ttl,
          time: ev.time,
        })),
        signatures: ep.signatures.map((s) => ({
          visible_id: s.visible_id,
          tx_count: s.tx_count,
          ttl_sequence: [...s.ttl_sequence],
          timestamps: [...s.timestamps],
          intervals: [...s.intervals],
        })),
      })),
      transitions: obs.transitions.map((tr) => ({
        previous_epoch: tr.previous_epoch,
        current_epoch: tr.current_epoch,
        direct_predicted_links: tr.direct_predicted_links,
        exact_predicted_links: tr.exact_predicted_links,
        approximate_predicted_links: tr.approximate_predicted_links,
      })),
    };
  }

  const evalData = data as EvaluatorIdentityInvestigationResponse;
  if (perspective === "evaluator_truth") {
    return {
      export_perspective: "evaluator_truth",
      investigation_id: evalData.investigation_id,
      config: { ...evalData.config },
      epochs: evalData.epochs.map((ep) => ({
        epoch: ep.epoch,
        identity_to_node: { ...ep.identity_to_node },
        observed_events: ep.observed_events,
        signatures: ep.signatures,
      })),
      transitions: evalData.transitions.map((tr) => ({
        previous_epoch: tr.previous_epoch,
        current_epoch: tr.current_epoch,
        true_links: tr.true_links,
      })),
    };
  }

  return {
    export_perspective: "evaluator_overlay",
    investigation_id: evalData.investigation_id,
    config: { ...evalData.config },
    selected_attack: selectedAttack,
    epochs: evalData.epochs.map((ep) => ({
      epoch: ep.epoch,
      identity_to_node: { ...ep.identity_to_node },
      observed_events: ep.observed_events,
      signatures: ep.signatures,
    })),
    transitions: evalData.transitions,
  };
}

/**
 * Build flat, strictly perspective-scoped CSV rows ready for export.ts downloadCsv().
 */
export function buildIdentityCsvRows(
  data: ObserverIdentityInvestigationResponse | EvaluatorIdentityInvestigationResponse,
  perspective: Perspective,
  selectedAttack: CorrelationAttackKind,
): Record<string, unknown>[] {
  if (data.epochs.length === 0) return [];
  const base = {
    investigation_id: data.investigation_id,
    scenario: data.config.scenario,
    node_count: data.config.node_count,
    seed: data.config.seed,
    ttl: data.config.ttl,
    transmission_delay: data.config.transmission_delay,
    timing_jitter: data.config.timing_jitter,
    timing_tolerance: data.config.timing_tolerance,
  };

  const rows: Record<string, unknown>[] = [];

  if (perspective === "observer" || data.perspective === "observer") {
    const obs = data as ObserverIdentityInvestigationResponse;
    for (const ep of obs.epochs) {
      for (const sig of ep.signatures) {
        rows.push({
          ...base,
          perspective: "observer",
          record_type: "signature",
          epoch: ep.epoch,
          previous_epoch: "",
          current_epoch: "",
          visible_id: sig.visible_id,
          counterpart_visible_id: "",
          attack: selectedAttack,
          tx_count: sig.tx_count,
          ttl_sequence: sig.ttl_sequence.join("|"),
          timestamps: sig.timestamps.join("|"),
          intervals: sig.intervals.join("|"),
        });
      }
    }
    for (const tr of obs.transitions) {
      for (const [prevId, currId] of getPredictedLinksForAttack(tr, selectedAttack)) {
        rows.push({
          ...base,
          perspective: "observer",
          record_type: "candidate_link",
          epoch: "",
          previous_epoch: tr.previous_epoch,
          current_epoch: tr.current_epoch,
          visible_id: prevId,
          counterpart_visible_id: currId,
          attack: selectedAttack,
          tx_count: "",
          ttl_sequence: "",
          timestamps: "",
          intervals: "",
        });
      }
    }
    return rows;
  }

  const evalData = data as EvaluatorIdentityInvestigationResponse;
  if (perspective === "evaluator_truth") {
    for (const tr of evalData.transitions) {
      for (const row of buildEvaluatorTruthLinkRows(evalData, tr)) {
        rows.push({
          ...base,
          perspective: "evaluator_truth",
          record_type: "true_link",
          previous_epoch: tr.previous_epoch,
          current_epoch: tr.current_epoch,
          true_node: row.trueNodeId ?? "",
          previous_visible_id: row.prevId,
          current_visible_id: row.currId,
          identity_continuity: row.rotated ? "epoch_rotated_hmac" : "static",
        });
      }
    }
    if (rows.length === 0) {
      for (const ep of evalData.epochs) {
        for (const sig of ep.signatures) {
          rows.push({
            ...base,
            perspective: "evaluator_truth",
            record_type: "epoch_identity",
            previous_epoch: ep.epoch,
            current_epoch: "",
            true_node: ep.identity_to_node[sig.visible_id] ?? "",
            previous_visible_id: sig.visible_id,
            current_visible_id: "",
            identity_continuity: "",
          });
        }
      }
    }
    return rows;
  }

  for (const tr of evalData.transitions) {
    const attackRows: [CorrelationAttackKind, EvaluatorTransitionResult["direct_metrics"]][] = [
      ["direct", tr.direct_metrics],
      ["exact_traffic", tr.exact_metrics],
      ["approximate_traffic", tr.approximate_metrics],
    ];
    for (const [atk, m] of attackRows) {
      rows.push({
        ...base,
        perspective: "evaluator_overlay",
        record_type: "attack_metrics",
        previous_epoch: tr.previous_epoch,
        current_epoch: tr.current_epoch,
        attack: atk,
        true_positives: m.true_positives,
        false_positives: m.false_positives,
        false_negatives: m.false_negatives,
        precision: m.precision,
        recall: m.recall,
        f1_score: m.f1_score,
        previous_visible_id: "",
        current_visible_id: "",
        outcome: "",
      });
    }
    const preds = getPredictedLinksForAttack(tr, selectedAttack);
    const predSet = new Set(preds.map(([a, b]) => `${a}|${b}`));
    const trueSet = new Set(tr.true_links.map(([a, b]) => `${a}|${b}`));
    for (const [prevId, currId] of preds) {
      rows.push({
        ...base,
        perspective: "evaluator_overlay",
        record_type: "predicted_link",
        previous_epoch: tr.previous_epoch,
        current_epoch: tr.current_epoch,
        attack: selectedAttack,
        true_positives: "",
        false_positives: "",
        false_negatives: "",
        precision: "",
        recall: "",
        f1_score: "",
        previous_visible_id: prevId,
        current_visible_id: currId,
        outcome: trueSet.has(`${prevId}|${currId}`) ? "TP" : "FP",
      });
    }
    for (const [prevId, currId] of tr.true_links) {
      if (predSet.has(`${prevId}|${currId}`)) continue;
      rows.push({
        ...base,
        perspective: "evaluator_overlay",
        record_type: "missed_truth_link",
        previous_epoch: tr.previous_epoch,
        current_epoch: tr.current_epoch,
        attack: selectedAttack,
        true_positives: "",
        false_positives: "",
        false_negatives: "",
        precision: "",
        recall: "",
        f1_score: "",
        previous_visible_id: prevId,
        current_visible_id: currId,
        outcome: "FN",
      });
    }
  }
  return rows;
}

export function buildEvaluatorTimeline(
  data: EvaluatorIdentityInvestigationResponse,
  attack: CorrelationAttackKind,
  searchQuery: string,
): { lanes: TimelineLane[]; connectors: TimelineConnector[] } {
  const { lanes, posIndex } = collectEvaluatorNodeLanes(data, searchQuery);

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
