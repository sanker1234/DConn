import { useEffect, useMemo, useState } from "react";
import {
  analyzeSignatureIntervalComparison,
  buildDetailedNodeEpochHistory,
  buildObserverChainHistory,
  shortIdentityChip,
} from "../../../utils/identityTimeline";
import type {
  CorrelationAttackKind,
  EvaluatorIdentityInvestigationResponse,
  IdentitySignatureEvidence,
  ObservedInvestigationEvent,
  ObserverIdentityInvestigationResponse,
} from "../../../types/api";

const ATTACK_LABELS: Record<CorrelationAttackKind, string> = {
  direct: "Direct Same-ID",
  exact_traffic: "Exact Traffic Fingerprint",
  approximate_traffic: "Approx. Traffic Fingerprint",
};

function fmtTime(t: number): string {
  return Number.isInteger(t) ? `${t}.0` : String(Number(t.toFixed(6)));
}

export interface AdjacentMatchEntry {
  direction: "incoming" | "outgoing";
  attack: CorrelationAttackKind;
  previousEpoch: number;
  currentEpoch: number;
  counterpartEpoch: number;
  counterpartId: string;
  verdict: "tp" | "fp" | "candidate";
}

interface IdentityInspectorPanelProps {
  scenario: string;
  isDynamicScenario: boolean;
  isObserver: boolean;
  isEvalTruth: boolean;
  selectedEpoch: number;
  selectedVisibleId: string | null;
  selectedTrueNode: number | undefined;
  selectedSig: IdentitySignatureEvidence | undefined;
  selectedEvents: ObservedInvestigationEvent[];
  selectedAttack: CorrelationAttackKind;
  timingTolerance: number;
  obsData: ObserverIdentityInvestigationResponse | null;
  evalData: EvaluatorIdentityInvestigationResponse | null;
  adjacentMatches: {
    incoming: AdjacentMatchEntry[];
    outgoing: AdjacentMatchEntry[];
  };
  onSelectIdentity: (epoch: number, visibleId: string) => void;
}

export function IdentityInspectorPanel({
  scenario,
  isDynamicScenario,
  isObserver,
  isEvalTruth,
  selectedEpoch,
  selectedVisibleId,
  selectedTrueNode,
  selectedSig,
  selectedEvents,
  selectedAttack,
  timingTolerance,
  obsData,
  evalData,
  adjacentMatches,
  onSelectIdentity,
}: IdentityInspectorPanelProps) {
  const [revealFullIds, setRevealFullIds] = useState(false);
  const [selectedCompareIdx, setSelectedCompareIdx] = useState(0);

  useEffect(() => {
    setSelectedCompareIdx(0);
  }, [selectedEpoch, selectedVisibleId]);

  const allMatches = useMemo(
    () => [...adjacentMatches.outgoing, ...adjacentMatches.incoming],
    [adjacentMatches],
  );

  // Also allow ground-truth adjacent-epoch interval comparison when viewing Evaluator Truth
  const truthNeighborPair = useMemo(() => {
    if (!isEvalTruth || !evalData || selectedTrueNode === undefined || !selectedSig) return null;
    const hist = buildDetailedNodeEpochHistory(evalData, selectedTrueNode);
    const idx = hist.findIndex((h) => h.epoch === selectedEpoch);
    if (idx < 0) return null;
    const next = hist.slice(idx + 1).find((h) => h.visibleId !== null);
    if (next && next.visibleId) {
      const nextEp = evalData.epochs.find((e) => e.epoch === next.epoch);
      const nextSig = nextEp?.signatures.find((s) => s.visible_id === next.visibleId);
      if (nextSig) {
        return {
          label: `Ep ${selectedEpoch} → Ep ${next.epoch} (Ground Truth)`,
          previousEpoch: selectedEpoch,
          currentEpoch: next.epoch,
          prevSig: selectedSig,
          currSig: nextSig,
        };
      }
    }
    const prev = [...hist.slice(0, idx)].reverse().find((h) => h.visibleId !== null);
    if (prev && prev.visibleId) {
      const prevEp = evalData.epochs.find((e) => e.epoch === prev.epoch);
      const prevSig = prevEp?.signatures.find((s) => s.visible_id === prev.visibleId);
      if (prevSig) {
        return {
          label: `Ep ${prev.epoch} → Ep ${selectedEpoch} (Ground Truth)`,
          previousEpoch: prev.epoch,
          currentEpoch: selectedEpoch,
          prevSig,
          currSig: selectedSig,
        };
      }
    }
    return null;
  }, [isEvalTruth, evalData, selectedTrueNode, selectedEpoch, selectedSig]);

  const defaultMatchIdx = useMemo(() => {
    const idx = allMatches.findIndex((m) => m.attack === selectedAttack);
    return idx >= 0 ? idx : 0;
  }, [allMatches, selectedAttack]);

  const effectiveMatch =
    allMatches[selectedCompareIdx] ?? allMatches[defaultMatchIdx] ?? undefined;

  const activeData = obsData ?? evalData;

  const comparisonPair = useMemo(() => {
    if (isEvalTruth && truthNeighborPair) {
      return truthNeighborPair;
    }
    if (!effectiveMatch || !selectedSig || !activeData) return null;
    const ep = activeData.epochs.find((e) => e.epoch === effectiveMatch.counterpartEpoch);
    const counterpartSig = ep?.signatures.find(
      (s) => s.visible_id === effectiveMatch.counterpartId,
    );
    if (!counterpartSig) return null;
    const isOut = effectiveMatch.direction === "outgoing";
    return {
      label: `${ATTACK_LABELS[effectiveMatch.attack]} (Ep ${effectiveMatch.previousEpoch} → Ep ${effectiveMatch.currentEpoch})`,
      previousEpoch: effectiveMatch.previousEpoch,
      currentEpoch: effectiveMatch.currentEpoch,
      prevSig: isOut ? selectedSig : counterpartSig,
      currSig: isOut ? counterpartSig : selectedSig,
    };
  }, [isEvalTruth, truthNeighborPair, effectiveMatch, selectedSig, activeData]);

  const intervalAnalysis = useMemo(() => {
    if (!comparisonPair) return null;
    return analyzeSignatureIntervalComparison(
      comparisonPair.prevSig,
      comparisonPair.currSig,
      timingTolerance,
    );
  }, [comparisonPair, timingTolerance]);

  const evaluatorHistory = useMemo(
    () =>
      !isObserver && evalData && selectedTrueNode !== undefined
        ? buildDetailedNodeEpochHistory(evalData, selectedTrueNode)
        : [],
    [isObserver, evalData, selectedTrueNode],
  );

  const observerHistory = useMemo(
    () =>
      isObserver && obsData
        ? buildObserverChainHistory(obsData, selectedAttack, selectedEpoch, selectedVisibleId)
        : [],
    [isObserver, obsData, selectedAttack, selectedEpoch, selectedVisibleId],
  );

  return (
    <>
      <div className="wb-panel-head">
        <span className="wb-panel-title">Identity Inspector</span>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <button
            type="button"
            className="wb-link-btn mono"
            style={{ padding: "1px 6px", fontSize: 9.5 }}
            onClick={() => setRevealFullIds((v) => !v)}
          >
            {revealFullIds ? "Short IDs" : "Full IDs"}
          </button>
          <span className="wb-pill mono">Epoch {selectedEpoch}</span>
        </div>
      </div>

      <div className="wb-panel-body">
        {selectedSig ? (
          <>
            {/* Observed Identity */}
            <div className="wb-kv-section">
              <div className="wb-kv-sec-head">
                <span className="wb-panel-title">Observed Identity</span>
                {selectedTrueNode !== undefined ? (
                  <span className="wb-prov-badge is-eval">True Node: node-{selectedTrueNode}</span>
                ) : (
                  <span className="wb-prov-badge is-obs">Observer-Only ID</span>
                )}
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Visible ID</span>
                <span className="wb-kv-v">{selectedSig.visible_id}</span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Identity Type</span>
                <span className="wb-kv-v">
                  {isDynamicScenario
                    ? "Dynamic Epoch HMAC-SHA256 (128-bit)"
                    : "Static Scenario Identifier"}
                </span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Scenario / Epoch</span>
                <span className="wb-kv-v">
                  {scenario} · Epoch {selectedEpoch}
                </span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">TX Count</span>
                <span className="wb-kv-v">{selectedSig.tx_count}</span>
              </div>
            </div>

            {/* Per-Node Epoch History (Evaluator) OR Observer Chain History (Observer) */}
            <div className="wb-kv-section">
              <div className="wb-kv-sec-head">
                <span className="wb-panel-title">
                  {!isObserver
                    ? `Epoch Identity History${
                        selectedTrueNode !== undefined ? ` (node-${selectedTrueNode})` : ""
                      }`
                    : "Inferred Chain Epoch History"}
                </span>
                <span className={`wb-verdict-badge ${!isObserver ? "is-truth" : "is-candidate"}`}>
                  {!isObserver
                    ? isDynamicScenario
                      ? "HMAC-SHA256"
                      : "Static"
                    : "Observer Chain"}
                </span>
              </div>

              {!isObserver ? (
                evaluatorHistory.length > 0 ? (
                  <div className="wb-id-history-list">
                    {evaluatorHistory.map((row) => {
                      const isCurr = row.epoch === selectedEpoch;
                      return (
                        <div
                          key={row.epoch}
                          className={`wb-match-card ${isCurr ? "is-active" : ""}`}
                        >
                          <div className="wb-match-card-top mono">
                            <span>
                              Ep {row.epoch} ·{" "}
                              {row.identityType === "dynamic_hmac"
                                ? "Dynamic"
                                : row.identityType === "static"
                                  ? "Static"
                                  : "Silent"}
                            </span>
                            <span
                              className={`wb-verdict-badge ${
                                row.changedFromPrevious === true
                                  ? "is-truth"
                                  : row.changedFromPrevious === false
                                    ? "is-fn"
                                    : ""
                              }`}
                            >
                              {row.changedFromPrevious === true
                                ? "Rotated"
                                : row.changedFromPrevious === false
                                  ? "Same ID"
                                  : row.visibleId
                                    ? "Baseline"
                                    : "Silent"}
                            </span>
                          </div>
                          {row.visibleId ? (
                            <button
                              type="button"
                              className="wb-link-btn mono"
                              title={row.visibleId}
                              onClick={() => onSelectIdentity(row.epoch, row.visibleId!)}
                            >
                              {revealFullIds ? row.visibleId : shortIdentityChip(row.visibleId)}{" "}
                              (tx:{row.txCount})
                            </button>
                          ) : (
                            <span className="wb-null-cell mono">No transmissions</span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="wb-note">Select a node chip to view epoch history.</div>
                )
              ) : observerHistory.length > 0 ? (
                <div className="wb-id-history-list">
                  {observerHistory.map((row) => {
                    const isCurr = row.epoch === selectedEpoch;
                    return (
                      <div
                        key={`${row.epoch}-${row.visibleId}`}
                        className={`wb-match-card ${isCurr ? "is-active" : ""}`}
                      >
                        <div className="wb-match-card-top mono">
                          <span>
                            Ep {row.epoch} ·{" "}
                            {row.identityType === "dynamic_hmac" ? "Dynamic" : "Static"}
                          </span>
                          <span
                            className={`wb-verdict-badge ${
                              row.changedFromPrevious === true
                                ? "is-candidate"
                                : row.changedFromPrevious === false
                                  ? "is-fn"
                                  : ""
                            }`}
                          >
                            {row.changedFromPrevious === true
                              ? "Rotated ID"
                              : row.changedFromPrevious === false
                                ? "Same ID"
                                : "Chain Start"}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="wb-link-btn mono"
                          title={row.visibleId}
                          onClick={() => onSelectIdentity(row.epoch, row.visibleId)}
                        >
                          {revealFullIds ? row.visibleId : shortIdentityChip(row.visibleId)} (tx:
                          {row.txCount})
                        </button>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="wb-note">
                  Single-epoch observer observation under {ATTACK_LABELS[selectedAttack]}.
                </div>
              )}
            </div>

            {/* Traffic Fingerprint Evidence */}
            <div className="wb-kv-section">
              <div className="wb-kv-sec-head">
                <span className="wb-panel-title">Traffic Fingerprint Signature</span>
                <span className="wb-pill mono">Observed Evidence</span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">TTL Sequence</span>
                <span className="wb-kv-v">[{selectedSig.ttl_sequence.join(", ")}]</span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Timestamps</span>
                <span className="wb-kv-v">
                  [{selectedSig.timestamps.map(fmtTime).join(", ")}]
                </span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Inter-TX Intervals</span>
                <span className="wb-kv-v">
                  {selectedSig.intervals.length > 0
                    ? `[${selectedSig.intervals.map(fmtTime).join(", ")}]`
                    : "[] (single burst / 1 event)"}
                </span>
              </div>
            </div>

            {/* Cross-Epoch Candidate Matches (Observer & Compare Overlay) */}
            {!isEvalTruth ? (
              <div className="wb-kv-section">
                <div className="wb-kv-sec-head">
                  <span className="wb-panel-title">Cross-Epoch Candidate Matches</span>
                  <span className="wb-pill mono">Inferred Matches</span>
                </div>

                {allMatches.length === 0 ? (
                  <div className="wb-note">
                    No unique cross-epoch match found by Direct, Exact, or Approximate attacks for
                    this identity in adjacent epochs.
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    {allMatches.map((m, i) => (
                      <div
                        key={`${m.direction}-${m.attack}-${m.counterpartId}-${i}`}
                        className={`wb-match-card ${
                          effectiveMatch === m ? "is-active" : ""
                        }`}
                      >
                        <div className="wb-match-card-top mono">
                          <span>
                            {ATTACK_LABELS[m.attack]} (Ep {m.counterpartEpoch})
                          </span>
                          <span className={`wb-verdict-badge is-${m.verdict}`}>
                            {m.verdict === "tp"
                              ? "TP"
                              : m.verdict === "fp"
                                ? "FP"
                                : "Candidate"}
                          </span>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
                          <button
                            type="button"
                            className="wb-link-btn mono"
                            title={m.counterpartId}
                            onClick={() => onSelectIdentity(m.counterpartEpoch, m.counterpartId)}
                          >
                            →{" "}
                            {revealFullIds
                              ? m.counterpartId
                              : shortIdentityChip(m.counterpartId)}
                          </button>
                          <button
                            type="button"
                            className="wb-btn"
                            style={{ height: 20, padding: "0 6px", fontSize: 9.5 }}
                            onClick={() => setSelectedCompareIdx(i)}
                          >
                            Diff Δt
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : null}

            {/* Interval-by-Interval Approximate Matching Analysis */}
            {comparisonPair && intervalAnalysis ? (
              <div className="wb-kv-section">
                <div className="wb-kv-sec-head">
                  <span className="wb-panel-title">Approximate Interval Analysis (δ={timingTolerance})</span>
                  <span
                    className={`wb-verdict-badge ${
                      intervalAnalysis.eligibleForApproximateMatch ? "is-tp" : "is-fp"
                    }`}
                  >
                    {intervalAnalysis.eligibleForApproximateMatch ? "MATCHES δ" : "NO MATCH"}
                  </span>
                </div>
                <div className="wb-note mono" style={{ marginBottom: 4 }}>
                  {comparisonPair.label} · Ep {comparisonPair.previousEpoch} vs Ep{" "}
                  {comparisonPair.currentEpoch} · TX:{" "}
                  {intervalAnalysis.txCountMatch ? "MATCH" : "DIFF"} · TTL Seq:{" "}
                  {intervalAnalysis.ttlSeqMatch ? "MATCH" : "DIFF"}
                </div>

                {!intervalAnalysis.hasIntervals ? (
                  <div className="wb-note mono">
                    No inter-transmission intervals (≤ 1 transmission event). Approximate matcher
                    evaluates <code>all([]) == True</code> when TX count and TTL match.
                  </div>
                ) : (
                  <table className="wb-ev-table" style={{ fontSize: 10 }}>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Prev Δt</th>
                        <th>Curr Δt</th>
                        <th>|Δ|</th>
                        <th>≤ δ ({timingTolerance})</th>
                      </tr>
                    </thead>
                    <tbody>
                      {intervalAnalysis.rows.map((r) => (
                        <tr key={r.index}>
                          <td className="mono">{r.index}</td>
                          <td className="mono">
                            {r.previousInterval !== null ? fmtTime(r.previousInterval) : "—"}
                          </td>
                          <td className="mono">
                            {r.currentInterval !== null ? fmtTime(r.currentInterval) : "—"}
                          </td>
                          <td className="mono">
                            {r.absDiff !== null ? fmtTime(r.absDiff) : "len diff"}
                          </td>
                          <td>
                            <span
                              className={`wb-verdict-badge ${
                                r.withinTolerance === true ? "is-tp" : "is-fp"
                              }`}
                            >
                              {r.withinTolerance === true ? "PASS" : "FAIL"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            ) : null}

            {/* Raw Observed Radio Events */}
            <div className="wb-kv-section">
              <div className="wb-kv-sec-head">
                <span className="wb-panel-title">Observed Events ({selectedEvents.length})</span>
                <span className="wb-pill mono">Passive Capture</span>
              </div>
              <table className="wb-ev-table" style={{ fontSize: 10.5 }}>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>TTL</th>
                    <th>Message ID</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedEvents.map((ev, idx) => (
                    <tr key={idx}>
                      <td className="mono">{fmtTime(ev.time)}</td>
                      <td className="mono">{ev.ttl}</td>
                      <td className="mono">{ev.message_id}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="wb-note">
            Select an observed identity chip on the cross-epoch timeline to inspect its epoch
            history, traffic signature, interval comparison, and raw transmission events.
          </div>
        )}
      </div>
    </>
  );
}
