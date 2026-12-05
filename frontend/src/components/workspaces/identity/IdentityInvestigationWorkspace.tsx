import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Activity, Eye, Network, Play, Search, ShieldAlert, TriangleAlert } from "lucide-react";
import {
  createIdentityInvestigation,
  fetchIdentityInvestigation,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  CorrelationAttackKind,
  EvaluatorIdentityInvestigationResponse,
  EvaluatorTransitionResult,
  IdentityInvestigationConfig,
  IdentitySignatureEvidence,
  ObserverIdentityInvestigationResponse,
  ScenarioCode,
} from "../../../types/api";
import { SCENARIO_LABELS } from "../../../types/api";
import {
  buildEvaluatorTimeline,
  buildObserverTimeline,
  getPredictedLinksForAttack,
  shortIdentityChip,
} from "../../../utils/identityTimeline";
import { parseIntList, validateInvestigationConfig } from "../../../utils/validation";

const ATTACK_LABELS: Record<CorrelationAttackKind, string> = {
  direct: "Direct Same-ID",
  exact_traffic: "Exact Traffic Fingerprint",
  approximate_traffic: "Approx. Traffic Fingerprint",
};

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

function fmtTime(t: number): string {
  return Number.isInteger(t) ? `${t}.0` : String(Number(t.toFixed(6)));
}

export function IdentityInvestigationWorkspace() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const storedCfg = useWorkbenchStore((s) => s.identityConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setIdentityConfig);
  const selectedAttack = useWorkbenchStore((s) => s.identitySelectedAttack);
  const setSelectedAttack = useWorkbenchStore((s) => s.setIdentitySelectedAttack);
  const selectedEpoch = useWorkbenchStore((s) => s.identitySelectedEpoch);
  const selectedVisibleId = useWorkbenchStore((s) => s.identitySelectedVisibleId);
  const setSelection = useWorkbenchStore((s) => s.setIdentitySelection);
  const selectedTransitionIdx = useWorkbenchStore((s) => s.identitySelectedTransitionIdx);
  const setSelectedTransitionIdx = useWorkbenchStore((s) => s.setIdentitySelectedTransitionIdx);
  const searchQuery = useWorkbenchStore((s) => s.identitySearch);
  const setSearchQuery = useWorkbenchStore((s) => s.setIdentitySearch);
  const openScenarioInSimulator = useWorkbenchStore((s) => s.openScenarioInSimulator);

  const [draft, setDraft] = useState<IdentityInvestigationConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState<string>(storedCfg.epochs.join(", "));
  const [showMissedFn, setShowMissedFn] = useState<boolean>(true);
  const [lowerTab, setLowerTab] = useState<"summary" | "matches">("summary");

  // Keep draft synced when jumped to from Experiment Manager
  useEffect(() => {
    setDraft(storedCfg);
    setEpochsRaw(storedCfg.epochs.join(", "));
  }, [storedCfg]);

  const parsedEpochs = useMemo(() => parseIntList(epochsRaw), [epochsRaw]);
  const draftErrors = useMemo(() => {
    if (parsedEpochs === null) {
      return ["Epochs must be a comma-separated list of integers."];
    }
    return validateInvestigationConfig({ ...draft, epochs: parsedEpochs });
  }, [draft, parsedEpochs]);

  const createInvQuery = useQuery({
    queryKey: ["identity-inv-create", storedCfg],
    queryFn: () => createIdentityInvestigation(storedCfg),
    staleTime: Infinity,
  });

  const investigationId = createInvQuery.data?.investigation_id;

  // Strictly scoped on server via ?perspective=observer | evaluator_*
  const invDataQuery = useQuery({
    queryKey: ["identity-inv-view", investigationId, perspective],
    queryFn: () => fetchIdentityInvestigation(investigationId as string, perspective),
    enabled: Boolean(investigationId),
    staleTime: Infinity,
  });

  const data = invDataQuery.data;
  const isObserver = perspective === "observer";
  const obsData =
    data && data.perspective === "observer"
      ? (data as ObserverIdentityInvestigationResponse)
      : null;
  const evalData =
    data && data.perspective !== "observer"
      ? (data as EvaluatorIdentityInvestigationResponse)
      : null;

  // Default select first signature on first load or config change
  useEffect(() => {
    if (!data || data.epochs.length === 0) return;
    const epExists = data.epochs.some((e) => e.epoch === selectedEpoch);
    const targetEp = epExists ? data.epochs.find((e) => e.epoch === selectedEpoch)! : data.epochs[0];
    const hasSelectedId =
      selectedVisibleId && targetEp.signatures.some((s) => s.visible_id === selectedVisibleId);
    if (!hasSelectedId && targetEp.signatures.length > 0) {
      setSelection(targetEp.epoch, targetEp.signatures[0].visible_id);
    }
  }, [data, selectedEpoch, selectedVisibleId, setSelection]);

  const runInvestigation = () => {
    if (draftErrors.length > 0 || !parsedEpochs) return;
    setStoredCfg({ ...draft, epochs: parsedEpochs });
  };

  // Build swimlanes & SVG connector coordinates
  const timeline = useMemo(() => {
    if (!data) return { lanes: [], connectors: [] };
    if (data.perspective === "observer") {
      return buildObserverTimeline(
        data as ObserverIdentityInvestigationResponse,
        selectedAttack,
        searchQuery,
      );
    }
    return buildEvaluatorTimeline(
      data as EvaluatorIdentityInvestigationResponse,
      selectedAttack,
      searchQuery,
    );
  }, [data, selectedAttack, searchQuery]);

  const LANE_W = 112;
  const COL_W = 148;
  const GAP_W = 34;
  const HEADER_H = 30;
  const ROW_H = 34;

  const epochOrder = useMemo(() => (data ? data.epochs.map((e) => e.epoch) : []), [data]);
  const svgW = LANE_W + epochOrder.length * COL_W + Math.max(0, epochOrder.length - 1) * GAP_W + 16;
  const svgH = HEADER_H + timeline.lanes.length * ROW_H + 8;

  // Compute selected signature & its candidate/truth relationships in adjacent epochs
  const selectedEpochObj = data?.epochs.find((e) => e.epoch === selectedEpoch);
  const selectedSig: IdentitySignatureEvidence | undefined = selectedEpochObj?.signatures.find(
    (s) => s.visible_id === selectedVisibleId,
  );
  const selectedEvents = useMemo(
    () =>
      selectedEpochObj && selectedVisibleId
        ? selectedEpochObj.observed_events.filter((ev) => ev.sender === selectedVisibleId)
        : [],
    [selectedEpochObj, selectedVisibleId],
  );

  const adjacentMatches = useMemo(() => {
    if (!data || !selectedVisibleId) return { incoming: [], outgoing: [] };

    const inspectTransition = (
      trIdx: number,
      direction: "incoming" | "outgoing",
    ) => {
      const tr = data.transitions[trIdx];
      if (!tr) return [];
      const evalTr = evalData?.transitions[trIdx];
      const trueSet = new Set(evalTr?.true_links.map(([a, b]) => `${a}|${b}`) ?? []);

      const methods: CorrelationAttackKind[] = ["direct", "exact_traffic", "approximate_traffic"];
      const matches: {
        attack: CorrelationAttackKind;
        counterpartEpoch: number;
        counterpartId: string;
        verdict: "tp" | "fp" | "candidate";
      }[] = [];

      for (const atk of methods) {
        for (const [prevId, currId] of getPredictedLinksForAttack(tr, atk)) {
          if (direction === "incoming" && currId === selectedVisibleId) {
            matches.push({
              attack: atk,
              counterpartEpoch: tr.previous_epoch,
              counterpartId: prevId,
              verdict: evalTr ? (trueSet.has(`${prevId}|${currId}`) ? "tp" : "fp") : "candidate",
            });
          } else if (direction === "outgoing" && prevId === selectedVisibleId) {
            matches.push({
              attack: atk,
              counterpartEpoch: tr.current_epoch,
              counterpartId: currId,
              verdict: evalTr ? (trueSet.has(`${prevId}|${currId}`) ? "tp" : "fp") : "candidate",
            });
          }
        }
      }
      return matches;
    };

    const incomingIdx = data.transitions.findIndex((t) => t.current_epoch === selectedEpoch);
    const outgoingIdx = data.transitions.findIndex((t) => t.previous_epoch === selectedEpoch);

    return {
      incoming: incomingIdx >= 0 ? inspectTransition(incomingIdx, "incoming") : [],
      outgoing: outgoingIdx >= 0 ? inspectTransition(outgoingIdx, "outgoing") : [],
    };
  }, [data, evalData, selectedEpoch, selectedVisibleId]);

  // Selected counterpart signature for side-by-side deterministic signature diff
  const primaryOutMatch = adjacentMatches.outgoing.find((m) => m.attack === selectedAttack) ??
    adjacentMatches.outgoing[0];
  const primaryInMatch = adjacentMatches.incoming.find((m) => m.attack === selectedAttack) ??
    adjacentMatches.incoming[0];
  const comparisonMatch = primaryOutMatch ?? primaryInMatch;
  const comparisonSig = useMemo(() => {
    if (!comparisonMatch || !data) return undefined;
    const ep = data.epochs.find((e) => e.epoch === comparisonMatch.counterpartEpoch);
    return ep?.signatures.find((s) => s.visible_id === comparisonMatch.counterpartId);
  }, [comparisonMatch, data]);

  // Selected transition match list (for lower "Link Outcomes" tab)
  const activeTransitionIdx = Math.min(
    selectedTransitionIdx,
    Math.max(0, (data?.transitions.length ?? 1) - 1),
  );
  const activeTransition = data?.transitions[activeTransitionIdx];
  const activeEvalTransition: EvaluatorTransitionResult | undefined =
    evalData?.transitions[activeTransitionIdx];

  const transitionOutcomeRows = useMemo(() => {
    if (!activeTransition) return [];
    const preds = getPredictedLinksForAttack(activeTransition, selectedAttack);
    const predSet = new Set(preds.map(([a, b]) => `${a}|${b}`));
    const trueSet = new Set(activeEvalTransition?.true_links.map(([a, b]) => `${a}|${b}`) ?? []);

    const rows: {
      prevId: string;
      currId: string;
      status: "tp" | "fp" | "fn" | "candidate";
    }[] = preds.map(([prevId, currId]) => ({
      prevId,
      currId,
      status: activeEvalTransition
        ? trueSet.has(`${prevId}|${currId}`)
          ? "tp"
          : "fp"
        : "candidate",
    }));

    if (activeEvalTransition) {
      for (const [prevId, currId] of activeEvalTransition.true_links) {
        if (!predSet.has(`${prevId}|${currId}`)) {
          rows.push({ prevId, currId, status: "fn" });
        }
      }
    }
    return rows;
  }, [activeTransition, activeEvalTransition, selectedAttack]);

  // Macro KPIs across all transitions in Evaluator mode
  const macroKpis = useMemo(() => {
    if (!evalData || evalData.transitions.length === 0) return null;
    const trs = evalData.transitions;
    const metricKey =
      selectedAttack === "direct"
        ? "direct_metrics"
        : selectedAttack === "exact_traffic"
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
  }, [evalData, selectedAttack]);

  const isLoading = createInvQuery.isLoading || invDataQuery.isLoading;
  const queryError = (createInvQuery.error ?? invDataQuery.error) as Error | null;
  const selectedTrueNode =
    evalData && selectedEpochObj && selectedVisibleId
      ? evalData.epochs.find((e) => e.epoch === selectedEpoch)?.identity_to_node[selectedVisibleId]
      : undefined;

  return (
    <div className="wb-workspace-fill">
      {/* Splunk Identity Investigator Top Control Bar */}
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <label className="wb-field">
            <span>Scenario</span>
            <select
              className="wb-select"
              value={draft.scenario}
              onChange={(e) => setDraft({ ...draft, scenario: e.target.value as ScenarioCode })}
            >
              {SCENARIO_CODES.map((sc) => (
                <option key={sc} value={sc}>
                  {sc} · {SCENARIO_LABELS[sc].name}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Nodes</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              min={2}
              max={500}
              value={draft.node_count}
              onChange={(e) => setDraft({ ...draft, node_count: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              value={draft.seed}
              onChange={(e) => setDraft({ ...draft, seed: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Epochs</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: 112 }}
              value={epochsRaw}
              onChange={(e) => setEpochsRaw(e.target.value)}
            />
          </label>

          <label className="wb-field">
            <span>TTL</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 54 }}
              min={0}
              max={1000}
              value={draft.ttl}
              onChange={(e) => setDraft({ ...draft, ttl: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Delay</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 58 }}
              min={0}
              step={0.1}
              value={draft.transmission_delay}
              onChange={(e) =>
                setDraft({ ...draft, transmission_delay: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Jitter</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 58 }}
              min={0}
              step={0.05}
              value={draft.timing_jitter}
              onChange={(e) => setDraft({ ...draft, timing_jitter: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Tol δ</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 58 }}
              min={0}
              step={0.05}
              value={draft.timing_tolerance}
              onChange={(e) => setDraft({ ...draft, timing_tolerance: Number(e.target.value) })}
            />
          </label>

          <button
            type="button"
            className="wb-btn is-primary"
            disabled={draftErrors.length > 0 || isLoading}
            onClick={runInvestigation}
          >
            <Play size={11} />
            <span>{isLoading ? "Tracing..." : "Investigate"}</span>
          </button>

          <button
            type="button"
            className="wb-btn"
            onClick={() =>
              openScenarioInSimulator({
                scenario: storedCfg.scenario,
                node_count: storedCfg.node_count,
                seed: storedCfg.seed,
                epoch: selectedEpoch,
                ttl: storedCfg.ttl,
                transmission_delay: storedCfg.transmission_delay,
                timing_jitter: storedCfg.timing_jitter,
              })
            }
            title="Inspect this selected epoch in the interactive Mesh Simulator"
          >
            <Network size={11} />
            <span>Sim Ep {selectedEpoch}</span>
          </button>
        </div>

        {/* Second row: Attack selector + search filter + Evaluator/Observer status */}
        <div className="wb-id-subbar">
          <div className="wb-pill-toggle-group" role="group" aria-label="Correlation Attack">
            {(["direct", "exact_traffic", "approximate_traffic"] as CorrelationAttackKind[]).map(
              (atk) => (
                <button
                  key={atk}
                  type="button"
                  className={`wb-btn ${selectedAttack === atk ? "is-active" : ""}`}
                  onClick={() => setSelectedAttack(atk)}
                >
                  {ATTACK_LABELS[atk]}
                </button>
              ),
            )}
          </div>

          <div className="wb-field" style={{ flex: 1, maxWidth: 280 }}>
            <Search size={12} />
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Search visible_id or node-X..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>

          {!isObserver ? (
            <label className="wb-field">
              <input
                type="checkbox"
                checked={showMissedFn}
                onChange={(e) => setShowMissedFn(e.target.checked)}
              />
              <span>Show missed true links (FN)</span>
            </label>
          ) : null}

          <div className="wb-exp-status-right">
            {isObserver ? (
              <span className="wb-prov-badge is-obs">
                <Eye size={11} /> Observer Evidence + Inferred Candidates Only
              </span>
            ) : (
              <span className="wb-prov-badge is-eval">
                <ShieldAlert size={11} /> Evaluator Attribution · Truth Separated
              </span>
            )}
          </div>
        </div>

        {draftErrors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {draftErrors.join(" · ")}
          </div>
        ) : null}
        {queryError ? (
          <div className="wb-inline-error mono" role="alert">
            API Error: {queryError.message}
          </div>
        ) : null}
      </div>

      {/* Scientific Honesty & Evidence Separation Strip */}
      <div className="wb-id-caveat mono">
        <TriangleAlert size={12} style={{ color: "#c7934b", flexShrink: 0 }} />
        <span>
          <strong>Research Scope:</strong> Dynamic epoch IDs (B1, B3) break direct same-ID matching
          but do <em>not</em> guarantee complete anonymity if burst size, TTL sequences, or
          inter-transmission timing remain linkable. Deterministic unique-signature matching reports
          exact evidence without fabricated probabilities.
        </span>
      </div>

      {/* Main Split: Left Cross-Epoch Swimlanes + Transition Analysis | Right Identity Inspector */}
      <div className="wb-id-main-body">
        <PanelGroup direction="horizontal" autoSaveId="dconn-identity-lab-v1">
          <Panel defaultSize={66} minSize={44} className="wb-id-left-panel">
            <PanelGroup direction="vertical" autoSaveId="dconn-identity-vsplit-v1">
              {/* Top: Cross-Epoch Identity Swimlane Matrix */}
              <Panel defaultSize={58} minSize={30} className="wb-panel" style={{ border: "none" }}>
                <div className="wb-panel-head">
                  <span className="wb-panel-title">
                    <Activity size={12} style={{ marginRight: 6, verticalAlign: "middle" }} />
                    Cross-Epoch Identity Timeline ({storedCfg.scenario} · {ATTACK_LABELS[selectedAttack]})
                  </span>
                  <div className="wb-id-legend mono">
                    {isObserver ? (
                      <span className="wb-legend-item">
                        <span className="wb-legend-swatch" style={{ background: "#5b82a6" }} />
                        Inferred Candidate Link
                      </span>
                    ) : (
                      <>
                        <span className="wb-legend-item">
                          <span className="wb-legend-swatch" style={{ background: "#4a9a7e" }} />
                          Correct Match (TP)
                        </span>
                        <span className="wb-legend-item">
                          <span className="wb-legend-swatch" style={{ background: "#b85c5c" }} />
                          Incorrect Match (FP)
                        </span>
                        <span className="wb-legend-item">
                          <span className="wb-legend-swatch" style={{ background: "#c7934b" }} />
                          Missed Truth (FN)
                        </span>
                      </>
                    )}
                  </div>
                </div>

                <div className="wb-swimlane-scroll">
                  {data ? (
                    <div
                      className="wb-swimlane-canvas"
                      style={{ width: svgW, height: Math.max(svgH, 120) }}
                    >
                      {/* Connector SVG layer */}
                      <svg
                        width={svgW}
                        height={svgH}
                        className="wb-swimlane-svg"
                        aria-hidden="true"
                      >
                        {timeline.connectors
                          .filter((c) => showMissedFn || c.status !== "fn")
                          .map((c) => {
                            const x1 = LANE_W + c.epochIdx * (COL_W + GAP_W) + COL_W - 6;
                            const y1 = HEADER_H + c.fromLaneIdx * ROW_H + ROW_H / 2;
                            const x2 = LANE_W + (c.epochIdx + 1) * (COL_W + GAP_W) + 6;
                            const y2 = HEADER_H + c.toLaneIdx * ROW_H + ROW_H / 2;
                            const midX = (x1 + x2) / 2;
                            const isFocused =
                              (c.fromEpoch === selectedEpoch &&
                                c.fromVisibleId === selectedVisibleId) ||
                              (c.toEpoch === selectedEpoch && c.toVisibleId === selectedVisibleId);
                            const stroke =
                              c.status === "tp"
                                ? "#4a9a7e"
                                : c.status === "fp"
                                  ? "#b85c5c"
                                  : c.status === "fn"
                                    ? "#c7934b"
                                    : "#5b82a6";
                            return (
                              <path
                                key={c.key}
                                d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                                fill="none"
                                stroke={stroke}
                                strokeWidth={isFocused ? 2.4 : c.status === "fn" ? 1.15 : 1.5}
                                strokeOpacity={
                                  isFocused ? 0.98 : c.status === "fn" ? 0.48 : 0.72
                                }
                                strokeDasharray={c.status === "fn" ? "4 3" : undefined}
                              />
                            );
                          })}
                      </svg>

                      {/* Header Row */}
                      <div className="wb-swim-header" style={{ height: HEADER_H }}>
                        <div className="wb-swim-lane-col mono" style={{ width: LANE_W }}>
                          {isObserver ? "Obs. Chain" : "True Node"}
                        </div>
                        {epochOrder.map((ep, idx) => (
                          <div
                            key={ep}
                            className="wb-swim-epoch-col mono"
                            style={{
                              width: COL_W,
                              marginRight: idx < epochOrder.length - 1 ? GAP_W : 0,
                            }}
                          >
                            <span>EPOCH {ep}</span>
                          </div>
                        ))}
                      </div>

                      {/* Identity Rows */}
                      {timeline.lanes.map((lane) => (
                        <div
                          key={lane.laneId}
                          className="wb-swim-row"
                          style={{ height: ROW_H }}
                        >
                          <div
                            className="wb-swim-lane-col mono"
                            style={{ width: LANE_W }}
                            title={
                              lane.nodeId !== null
                                ? `Ground-truth node ${lane.nodeId}`
                                : "Observer-inferred identity chain"
                            }
                          >
                            {lane.laneLabel}
                          </div>

                          {epochOrder.map((ep, idx) => {
                            const sig = lane.cells[ep];
                            const isSelected =
                              sig &&
                              ep === selectedEpoch &&
                              sig.visible_id === selectedVisibleId;
                            return (
                              <div
                                key={ep}
                                className="wb-swim-cell"
                                style={{
                                  width: COL_W,
                                  marginRight: idx < epochOrder.length - 1 ? GAP_W : 0,
                                }}
                              >
                                {sig ? (
                                  <button
                                    type="button"
                                    className={`wb-id-chip mono ${
                                      isSelected ? "is-selected" : ""
                                    }`}
                                    title={`${sig.visible_id} | tx=${sig.tx_count} | ttl=[${sig.ttl_sequence.join(",")}]`}
                                    onClick={() => setSelection(ep, sig.visible_id)}
                                  >
                                    <span className="wb-id-chip-name">
                                      {shortIdentityChip(sig.visible_id)}
                                    </span>
                                    <span className="wb-id-chip-tx">tx:{sig.tx_count}</span>
                                  </button>
                                ) : (
                                  <span className="wb-id-empty mono">—</span>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="wb-note" style={{ padding: 16 }}>
                      {isLoading ? "Running multi-epoch identity simulation..." : "No data loaded."}
                    </div>
                  )}
                </div>
              </Panel>

              <PanelResizeHandle className="wb-resize-handle-h" />

              {/* Bottom: Transition Summaries & Link Match Outcomes */}
              <Panel defaultSize={42} minSize={24} className="wb-console-shell">
                <div className="wb-ev-toolbar">
                  <div className="wb-pill-toggle-group">
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "summary" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("summary")}
                    >
                      Transition Attack Summary
                    </button>
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "matches" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("matches")}
                    >
                      Match Links (
                      {activeTransition
                        ? `Ep ${activeTransition.previous_epoch}->${activeTransition.current_epoch}`
                        : "—"}
                      )
                    </button>
                  </div>

                  {macroKpis ? (
                    <div className="wb-toolbar-group mono" style={{ fontSize: 10.5 }}>
                      <span>
                        Macro P: <strong>{fmt4(macroKpis.precision)}</strong>
                      </span>
                      <span>
                        R: <strong>{fmt4(macroKpis.recall)}</strong>
                      </span>
                      <span>
                        F1: <strong>{fmt4(macroKpis.f1)}</strong>
                      </span>
                      <span className="wb-pill" style={{ color: "#4a9a7e" }}>
                        TP {macroKpis.tp}
                      </span>
                      <span className="wb-pill" style={{ color: "#e08787" }}>
                        FP {macroKpis.fp}
                      </span>
                      <span className="wb-pill" style={{ color: "#c7934b" }}>
                        FN {macroKpis.fn}
                      </span>
                    </div>
                  ) : obsData ? (
                    <div className="wb-toolbar-group mono" style={{ fontSize: 10.5, color: "#9aa3b2" }}>
                      Observer Mode · Precision/Recall/F1 withheld server-side
                    </div>
                  ) : null}
                </div>

                <div style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
                  {lowerTab === "summary" && data ? (
                    <table className="wb-research-table">
                      <thead>
                        <tr>
                          <th>Transition</th>
                          {isObserver ? (
                            <>
                              <th>Direct Candidates</th>
                              <th>Exact Candidates</th>
                              <th>Approx. Candidates</th>
                            </>
                          ) : (
                            <>
                              <th>Direct P / R / F1</th>
                              <th>Exact P / R / F1</th>
                              <th>Approx. P / R / F1</th>
                              <th>Active TP / FP / FN</th>
                            </>
                          )}
                          <th>Inspect</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.transitions.map((tr, idx) => {
                          const evalTr = evalData?.transitions[idx];
                          const activeMetrics = evalTr
                            ? selectedAttack === "direct"
                              ? evalTr.direct_metrics
                              : selectedAttack === "exact_traffic"
                                ? evalTr.exact_metrics
                                : evalTr.approximate_metrics
                            : null;
                          return (
                            <tr
                              key={`${tr.previous_epoch}-${tr.current_epoch}`}
                              className={idx === activeTransitionIdx ? "is-row-selected" : ""}
                            >
                              <td className="mono">
                                Ep {tr.previous_epoch} → Ep {tr.current_epoch}
                              </td>
                              {isObserver ? (
                                <>
                                  <td className="mono num">{tr.direct_predicted_links.length}</td>
                                  <td className="mono num">{tr.exact_predicted_links.length}</td>
                                  <td className="mono num">
                                    {tr.approximate_predicted_links.length}
                                  </td>
                                </>
                              ) : evalTr && activeMetrics ? (
                                <>
                                  <td className="mono">
                                    {fmt4(evalTr.direct_metrics.precision)} /{" "}
                                    {fmt4(evalTr.direct_metrics.recall)} /{" "}
                                    <strong>{fmt4(evalTr.direct_metrics.f1_score)}</strong>
                                  </td>
                                  <td className="mono">
                                    {fmt4(evalTr.exact_metrics.precision)} /{" "}
                                    {fmt4(evalTr.exact_metrics.recall)} /{" "}
                                    <strong>{fmt4(evalTr.exact_metrics.f1_score)}</strong>
                                  </td>
                                  <td className="mono">
                                    {fmt4(evalTr.approximate_metrics.precision)} /{" "}
                                    {fmt4(evalTr.approximate_metrics.recall)} /{" "}
                                    <strong>{fmt4(evalTr.approximate_metrics.f1_score)}</strong>
                                  </td>
                                  <td className="mono">
                                    {activeMetrics.true_positives} / {activeMetrics.false_positives}{" "}
                                    / {activeMetrics.false_negatives}
                                  </td>
                                </>
                              ) : null}
                              <td>
                                <button
                                  type="button"
                                  className="wb-btn"
                                  onClick={() => {
                                    setSelectedTransitionIdx(idx);
                                    setLowerTab("matches");
                                  }}
                                >
                                  Links
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  ) : null}

                  {lowerTab === "matches" && activeTransition ? (
                    <table className="wb-research-table">
                      <thead>
                        <tr>
                          <th>Epoch {activeTransition.previous_epoch} ID</th>
                          <th>Epoch {activeTransition.current_epoch} ID</th>
                          <th>Outcome ({ATTACK_LABELS[selectedAttack]})</th>
                        </tr>
                      </thead>
                      <tbody>
                        {transitionOutcomeRows.map((row, idx) => (
                          <tr key={idx}>
                            <td>
                              <button
                                type="button"
                                className="wb-link-btn mono"
                                title={row.prevId}
                                onClick={() =>
                                  setSelection(activeTransition.previous_epoch, row.prevId)
                                }
                              >
                                {shortIdentityChip(row.prevId)}
                              </button>
                            </td>
                            <td>
                              <button
                                type="button"
                                className="wb-link-btn mono"
                                title={row.currId}
                                onClick={() =>
                                  setSelection(activeTransition.current_epoch, row.currId)
                                }
                              >
                                {shortIdentityChip(row.currId)}
                              </button>
                            </td>
                            <td className="mono">
                              <span className={`wb-verdict-badge is-${row.status}`}>
                                {row.status === "tp"
                                  ? "Correct Match (TP)"
                                  : row.status === "fp"
                                    ? "Incorrect Match (FP)"
                                    : row.status === "fn"
                                      ? "Missed Truth (FN)"
                                      : "Observer Candidate"}
                              </span>
                            </td>
                          </tr>
                        ))}
                        {transitionOutcomeRows.length === 0 ? (
                          <tr>
                            <td colSpan={3} className="mono" style={{ color: "#707989" }}>
                              No candidate or truth links reported for this attack in this epoch
                              transition.
                            </td>
                          </tr>
                        ) : null}
                      </tbody>
                    </table>
                  ) : null}
                </div>
              </Panel>
            </PanelGroup>
          </Panel>

          <PanelResizeHandle className="wb-resize-handle-v" />

          {/* Right Dock: Splunk-inspired Selected Identity & Match Inspector */}
          <Panel defaultSize={34} minSize={24} maxSize={48} className="wb-panel">
            <div className="wb-panel-head">
              <span className="wb-panel-title">Identity Inspector</span>
              <span className="wb-pill mono">Epoch {selectedEpoch}</span>
            </div>

            <div className="wb-panel-body">
              {selectedSig ? (
                <>
                  {/* Identity Header Card */}
                  <div className="wb-kv-section">
                    <div className="wb-kv-sec-head">
                      <span className="wb-panel-title">Observed Identity</span>
                      {selectedTrueNode !== undefined ? (
                        <span className="wb-prov-badge is-eval">
                          True Node: node-{selectedTrueNode}
                        </span>
                      ) : (
                        <span className="wb-prov-badge is-obs">Observer-Only ID</span>
                      )}
                    </div>
                    <div className="wb-kv-row">
                      <span className="wb-kv-k">Visible ID</span>
                      <span className="wb-kv-v">{selectedSig.visible_id}</span>
                    </div>
                    <div className="wb-kv-row">
                      <span className="wb-kv-k">Scenario / Epoch</span>
                      <span className="wb-kv-v">
                        {storedCfg.scenario} · Epoch {selectedEpoch}
                      </span>
                    </div>
                    <div className="wb-kv-row">
                      <span className="wb-kv-k">TX Count</span>
                      <span className="wb-kv-v">{selectedSig.tx_count}</span>
                    </div>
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

                  {/* Cross-Epoch Match Outcomes & Deterministic Evidence Comparison */}
                  <div className="wb-kv-section">
                    <div className="wb-kv-sec-head">
                      <span className="wb-panel-title">Cross-Epoch Candidate Matches</span>
                      <span className="wb-pill mono">Inferred Matches</span>
                    </div>

                    {adjacentMatches.incoming.length === 0 &&
                    adjacentMatches.outgoing.length === 0 ? (
                      <div className="wb-note">
                        No unique cross-epoch match found by Direct, Exact, or Approximate attacks
                        for this identity in adjacent epochs.
                      </div>
                    ) : (
                      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                        {[...adjacentMatches.incoming, ...adjacentMatches.outgoing].map((m, i) => (
                          <div key={i} className="wb-match-card">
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
                            <button
                              type="button"
                              className="wb-link-btn mono"
                              title={m.counterpartId}
                              onClick={() => setSelection(m.counterpartEpoch, m.counterpartId)}
                            >
                              → {shortIdentityChip(m.counterpartId)}
                            </button>
                          </div>
                        ))}
                      </div>
                    )}

                    {comparisonMatch && comparisonSig ? (
                      <div style={{ marginTop: 8, paddingTop: 6, borderTop: "1px solid #282e3a" }}>
                        <div className="wb-tree-group-label" style={{ paddingLeft: 0 }}>
                          SIGNATURE EVIDENCE VS EP {comparisonMatch.counterpartEpoch} MATCH
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Same Visible ID</span>
                          <span className="wb-kv-v">
                            {selectedSig.visible_id === comparisonSig.visible_id ? "YES" : "NO"}
                          </span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">TX Count Match</span>
                          <span className="wb-kv-v">
                            {selectedSig.tx_count} vs {comparisonSig.tx_count} (
                            {selectedSig.tx_count === comparisonSig.tx_count ? "MATCH" : "DIFF"})
                          </span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">TTL Seq Match</span>
                          <span className="wb-kv-v">
                            {selectedSig.ttl_sequence.join(",") ===
                            comparisonSig.ttl_sequence.join(",")
                              ? "EXACT MATCH"
                              : "DIFF"}
                          </span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Counterpart Times</span>
                          <span className="wb-kv-v">
                            [{comparisonSig.timestamps.map(fmtTime).join(", ")}]
                          </span>
                        </div>
                      </div>
                    ) : null}
                  </div>

                  {/* Raw Observed Radio Events for Selected Identity */}
                  <div className="wb-kv-section">
                    <div className="wb-kv-sec-head">
                      <span className="wb-panel-title">
                        Observed Events ({selectedEvents.length})
                      </span>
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
                  Select an observed identity chip on the cross-epoch timeline to inspect its
                  traffic signature, deterministic attack matches, and raw transmission events.
                </div>
              )}
            </div>
          </Panel>
        </PanelGroup>
      </div>
    </div>
  );
}
