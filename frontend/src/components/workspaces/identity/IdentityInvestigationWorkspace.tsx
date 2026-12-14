import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import {
  Activity,
  Download,
  Eye,
  Network,
  Play,
  Search,
  ShieldAlert,
  TriangleAlert,
} from "lucide-react";
import {
  createCustomTopologyInvestigation,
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
  ScopedCustomSimulationSummary,
} from "../../../types/api";
import { CustomSimulationSelectorBar } from "../custom/CustomSimulationSelectorBar";
import { SCENARIO_LABELS } from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import {
  buildEvaluatorTimeline,
  buildEvaluatorTruthLinkRows,
  buildEvaluatorTruthTimeline,
  buildIdentityCsvRows,
  buildIdentityExportFilename,
  buildIdentityExportPayload,
  buildObserverTimeline,
  getIdentitySearchPlaceholder,
  getPairedScenarioPair,
  getPredictedLinksForAttack,
  shortIdentityChip,
  summarizeEvaluatorTruthTransition,
} from "../../../utils/identityTimeline";
import { parseIntList, validateInvestigationConfig } from "../../../utils/validation";
import { IdentityCollisionPanel } from "./IdentityCollisionPanel";
import { IdentityComparisonPanel } from "./IdentityComparisonPanel";
import { type AdjacentMatchEntry, IdentityInspectorPanel } from "./IdentityInspectorPanel";

const ATTACK_LABELS: Record<CorrelationAttackKind, string> = {
  direct: "Direct Same-ID",
  exact_traffic: "Exact Traffic Fingerprint",
  approximate_traffic: "Approx. Traffic Fingerprint",
};

const SEMANTIC_COLORS = {
  truth: "#356AE6",
  candidate: "#356AE6",
  tp: "#168B83",
  fp: "#D34C55",
  fn: "#C58A35",
} as const;

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

type LowerTabKind = "summary" | "matches" | "comparison" | "collisions";
type MatchFilterKind = "all" | "tp" | "fp" | "fn";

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
  const analysisSourceMode = useWorkbenchStore((s) => s.analysisSourceMode);
  const selectedCustomRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const isCustomMode = analysisSourceMode === "custom";
  const lastSyncedRunRef = useRef<string | null>(null);

  const [draft, setDraft] = useState<IdentityInvestigationConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState<string>(storedCfg.epochs.join(", "));
  const [showMissedFn, setShowMissedFn] = useState<boolean>(true);
  const [lowerTab, setLowerTab] = useState<LowerTabKind>("summary");
  const [matchFilter, setMatchFilter] = useState<MatchFilterKind>("all");
  const [focusedLinkKey, setFocusedLinkKey] = useState<string | null>(null);
  const [swimDensity, setSwimDensity] = useState<"expanded" | "compact">(() =>
    typeof window !== "undefined" && window.innerWidth <= 1180 ? "compact" : "expanded",
  );
  const swimScrollRef = useRef<HTMLDivElement | null>(null);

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

  const handleSelectCustomRunMeta = useCallback(
    (run: ScopedCustomSimulationSummary | null) => {
      if (!run) {
        lastSyncedRunRef.current = null;
        return;
      }
      if (lastSyncedRunRef.current === run.run_id) return;
      lastSyncedRunRef.current = run.run_id;
      const baseEpochs = [0, 1, 2, 3, 4];
      const epochs = baseEpochs.includes(run.epoch)
        ? baseEpochs
        : [...baseEpochs, run.epoch].sort((a, b) => a - b);
      const nextCfg: IdentityInvestigationConfig = {
        ...storedCfg,
        scenario: run.scenario,
        node_count: run.node_count,
        seed: run.seed,
        epochs,
        ttl: run.ttl,
        transmission_delay: run.transmission_delay,
        timing_jitter: run.timing_jitter,
      };
      setDraft(nextCfg);
      setEpochsRaw(epochs.join(", "));
      setStoredCfg(nextCfg);
    },
    [setStoredCfg, storedCfg],
  );

  const createInvQuery = useQuery({
    queryKey: isCustomMode
      ? ["identity-custom-inv-create", selectedCustomRunId, storedCfg]
      : ["identity-inv-create", storedCfg],
    queryFn: () =>
      isCustomMode
        ? createCustomTopologyInvestigation({
            custom_run_id: selectedCustomRunId as string,
            scenario: storedCfg.scenario,
            seed: storedCfg.seed,
            epochs: storedCfg.epochs,
            ttl: storedCfg.ttl,
            transmission_delay: storedCfg.transmission_delay,
            timing_jitter: storedCfg.timing_jitter,
            timing_tolerance: storedCfg.timing_tolerance,
          })
        : createIdentityInvestigation(storedCfg),
    enabled: !isCustomMode || Boolean(selectedCustomRunId),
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
  const isEvalTruth = perspective === "evaluator_truth";
  const isCompareOverlay = perspective === "evaluator_overlay";
  const isDynamicScenario = storedCfg.scenario === "B1" || storedCfg.scenario === "B3";
  const obsData =
    data && data.perspective === "observer"
      ? (data as ObserverIdentityInvestigationResponse)
      : null;
  const evalData =
    data && data.perspective !== "observer"
      ? (data as EvaluatorIdentityInvestigationResponse)
      : null;

  // Companion paired scenario (B0<->B1 or B2<->B3) for Static vs Dynamic Comparison
  const scenarioPair = useMemo(
    () => getPairedScenarioPair(storedCfg.scenario),
    [storedCfg.scenario],
  );
  const partnerScenario: ScenarioCode =
    storedCfg.scenario === scenarioPair.staticScenario
      ? scenarioPair.dynamicScenario
      : scenarioPair.staticScenario;
  const partnerCfg = useMemo<IdentityInvestigationConfig>(
    () => ({ ...storedCfg, scenario: partnerScenario }),
    [storedCfg, partnerScenario],
  );
  const partnerCreateQuery = useQuery({
    queryKey: isCustomMode
      ? ["identity-custom-inv-create", selectedCustomRunId, partnerCfg]
      : ["identity-inv-create", partnerCfg],
    queryFn: () =>
      isCustomMode
        ? createCustomTopologyInvestigation({
            custom_run_id: selectedCustomRunId as string,
            scenario: partnerCfg.scenario,
            seed: partnerCfg.seed,
            epochs: partnerCfg.epochs,
            ttl: partnerCfg.ttl,
            transmission_delay: partnerCfg.transmission_delay,
            timing_jitter: partnerCfg.timing_jitter,
            timing_tolerance: partnerCfg.timing_tolerance,
          })
        : createIdentityInvestigation(partnerCfg),
    enabled: lowerTab === "comparison" && Boolean(data) && (!isCustomMode || Boolean(selectedCustomRunId)),
    staleTime: Infinity,
  });
  const partnerInvId = partnerCreateQuery.data?.investigation_id;
  const partnerViewQuery = useQuery({
    queryKey: ["identity-inv-view", partnerInvId, perspective],
    queryFn: () => fetchIdentityInvestigation(partnerInvId as string, perspective),
    enabled: lowerTab === "comparison" && Boolean(partnerInvId),
    staleTime: Infinity,
  });
  const partnerData = partnerViewQuery.data;
  const partnerObsData =
    partnerData && partnerData.perspective === "observer"
      ? (partnerData as ObserverIdentityInvestigationResponse)
      : null;
  const partnerEvalData =
    partnerData && partnerData.perspective !== "observer"
      ? (partnerData as EvaluatorIdentityInvestigationResponse)
      : null;

  useEffect(() => {
    setMatchFilter("all");
    setFocusedLinkKey(null);
  }, [perspective, storedCfg]);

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
    if (isEvalTruth) {
      return buildEvaluatorTruthTimeline(
        data as EvaluatorIdentityInvestigationResponse,
        searchQuery,
      );
    }
    return buildEvaluatorTimeline(
      data as EvaluatorIdentityInvestigationResponse,
      selectedAttack,
      searchQuery,
    );
  }, [data, isEvalTruth, selectedAttack, searchQuery]);

  const isCompactSwim = swimDensity === "compact";
  const LANE_W = isCompactSwim ? 80 : 94;
  const COL_W = isCompactSwim ? 108 : 128;
  const GAP_W = isCompactSwim ? 18 : 24;
  const HEADER_H = isCompactSwim ? 26 : 30;
  const ROW_H = isCompactSwim ? 28 : 34;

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
      const matches: AdjacentMatchEntry[] = [];

      for (const atk of methods) {
        for (const [prevId, currId] of getPredictedLinksForAttack(tr, atk)) {
          if (direction === "incoming" && currId === selectedVisibleId) {
            matches.push({
              direction: "incoming",
              attack: atk,
              previousEpoch: tr.previous_epoch,
              currentEpoch: tr.current_epoch,
              counterpartEpoch: tr.previous_epoch,
              counterpartId: prevId,
              verdict: evalTr ? (trueSet.has(`${prevId}|${currId}`) ? "tp" : "fp") : "candidate",
            });
          } else if (direction === "outgoing" && prevId === selectedVisibleId) {
            matches.push({
              direction: "outgoing",
              attack: atk,
              previousEpoch: tr.previous_epoch,
              currentEpoch: tr.current_epoch,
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

  // Selected transition match list (for lower "Match Links" tab)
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

  const transitionOutcomeCounts = useMemo(() => {
    let tp = 0;
    let fp = 0;
    let fn = 0;
    for (const r of transitionOutcomeRows) {
      if (r.status === "tp") tp += 1;
      else if (r.status === "fp") fp += 1;
      else if (r.status === "fn") fn += 1;
    }
    return { all: transitionOutcomeRows.length, tp, fp, fn };
  }, [transitionOutcomeRows]);

  const filteredOutcomeRows = useMemo(() => {
    if (!isCompareOverlay || matchFilter === "all") return transitionOutcomeRows;
    return transitionOutcomeRows.filter((r) => r.status === matchFilter);
  }, [isCompareOverlay, matchFilter, transitionOutcomeRows]);

  const selectChipAndScroll = (epoch: number, visibleId: string, linkKey: string | null = null) => {
    setSelection(epoch, visibleId);
    setFocusedLinkKey(linkKey);
    requestAnimationFrame(() => {
      const container = swimScrollRef.current;
      if (!container) return;
      const btns = container.querySelectorAll<HTMLButtonElement>("[data-chip-key]");
      const targetKey = `${epoch}|${visibleId}`;
      for (const btn of btns) {
        if (btn.dataset.chipKey === targetKey) {
          btn.scrollIntoView({ block: "nearest", inline: "nearest" });
          break;
        }
      }
    });
  };

  const isLoading = createInvQuery.isLoading || invDataQuery.isLoading;
  const isFetching = createInvQuery.isFetching || invDataQuery.isFetching;
  const queryError = (createInvQuery.error ?? invDataQuery.error) as Error | null;
  const canExport = Boolean(
    data && data.perspective === perspective && !isFetching && data.epochs.length > 0,
  );

  const handleExportJson = () => {
    if (!data || !canExport) return;
    const payload = buildIdentityExportPayload(data, perspective, selectedAttack);
    const filename = buildIdentityExportFilename(
      {
        scenario: data.config.scenario,
        nodeCount: data.config.node_count,
        seed: data.config.seed,
        perspective,
      },
      "json",
    );
    downloadJson(filename, payload);
  };

  const handleExportCsv = () => {
    if (!data || !canExport) return;
    const rows = buildIdentityCsvRows(data, perspective, selectedAttack);
    if (rows.length === 0) return;
    const filename = buildIdentityExportFilename(
      {
        scenario: data.config.scenario,
        nodeCount: data.config.node_count,
        seed: data.config.seed,
        perspective,
      },
      "csv",
    );
    downloadCsv(filename, rows);
  };

  const selectedTrueNode =
    evalData && selectedEpochObj && selectedVisibleId
      ? evalData.epochs.find((e) => e.epoch === selectedEpoch)?.identity_to_node[selectedVisibleId]
      : undefined;

  const evalTruthSummaries = useMemo(
    () => (evalData ? evalData.transitions.map(summarizeEvaluatorTruthTransition) : []),
    [evalData],
  );

  const evalTruthTotals = useMemo(() => {
    if (!evalData) return null;
    const trueLinks = evalTruthSummaries.reduce((a, s) => a + s.trueLinkCount, 0);
    const rotated = evalTruthSummaries.reduce((a, s) => a + s.rotatedCount, 0);
    const invariant = evalTruthSummaries.reduce((a, s) => a + s.staticCount, 0);
    return { trueLinks, rotated, invariant };
  }, [evalData, evalTruthSummaries]);

  const evalTruthLinkRows = useMemo(
    () =>
      evalData && activeEvalTransition
        ? buildEvaluatorTruthLinkRows(evalData, activeEvalTransition)
        : [],
    [evalData, activeEvalTransition],
  );

  return (
    <div className="wb-workspace-fill wb-identity-workspace">
      <CustomSimulationSelectorBar
        requirementNote="Cross-epoch identity correlation requires ≥ 2 distinct epochs run on the exact custom topology."
        onSelectRunMeta={handleSelectCustomRunMeta}
      />

      {/* Identity Lab Configuration Strip */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Graph</span>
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
                style={{ width: 54 }}
                min={2}
                max={500}
                disabled={isCustomMode}
                value={draft.node_count}
                onChange={(e) => setDraft({ ...draft, node_count: Number(e.target.value) })}
              />
            </label>

            <label className="wb-field">
              <span>Seed</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 54 }}
                value={draft.seed}
                onChange={(e) => setDraft({ ...draft, seed: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Epochs & Workload</span>
            <label className="wb-field">
              <span>Epochs</span>
              <input
                type="text"
                className="wb-input mono"
                style={{ width: 106 }}
                value={epochsRaw}
                onChange={(e) => setEpochsRaw(e.target.value)}
              />
            </label>

            <label className="wb-field">
              <span>TTL</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 50 }}
                min={0}
                max={1000}
                value={draft.ttl}
                onChange={(e) => setDraft({ ...draft, ttl: Number(e.target.value) })}
              />
            </label>

            {!isCustomMode ? (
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
            ) : null}
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Timing & Correlation</span>
            <label className="wb-field">
              <span>Delay</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 52 }}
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
                style={{ width: 52 }}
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
                style={{ width: 54 }}
                min={0}
                step={0.05}
                value={draft.timing_tolerance}
                onChange={(e) => setDraft({ ...draft, timing_tolerance: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="wb-id-config-actions">
            <button
              type="button"
              className="wb-btn"
              disabled={!canExport}
              onClick={handleExportCsv}
              title={
                canExport
                  ? `Export ${perspective} CSV`
                  : "Wait for results before exporting CSV"
              }
            >
              <Download size={11} />
              <span>CSV</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={!canExport}
              onClick={handleExportJson}
              title={
                canExport
                  ? `Export ${perspective} JSON`
                  : "Wait for results before exporting JSON"
              }
            >
              <Download size={11} />
              <span>JSON</span>
            </button>
            <button
              type="button"
              className="wb-btn is-primary"
              disabled={draftErrors.length > 0 || isLoading}
              onClick={runInvestigation}
            >
              <Play size={11} />
              <span>{isLoading ? "Tracing..." : "Investigate"}</span>
            </button>
          </div>
        </div>

        {/* Second row: Attack selector (Observer / Compare Overlay) or Continuity label (Evaluator Truth) + Search */}
        <div className="wb-id-subbar">
          {!isEvalTruth ? (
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
          ) : (
            <span className="wb-id-truth-mode-note mono">
              Ground-Truth Continuity (true_links) · Switch to Compare Overlay to inspect attack
              scores
            </span>
          )}

          <div className="wb-field wb-id-search-field">
            <Search size={12} />
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder={getIdentitySearchPlaceholder(perspective)}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>

          {isCompareOverlay ? (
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
            ) : isEvalTruth ? (
              <span className="wb-prov-badge is-eval">
                <ShieldAlert size={11} /> Evaluator Truth · Ground-Truth Continuity
              </span>
            ) : (
              <span className="wb-prov-badge is-eval">
                <ShieldAlert size={11} /> Evaluator Overlay · Attacker Scoring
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

      {/* Scientific Honesty, Mechanism & Scenario Semantics Strip */}
      <div className="wb-id-caveat mono">
        <TriangleAlert size={12} className="wb-id-caveat-icon" />
        <span>
          <strong>App-Layer Epoch Pseudonyms:</strong> Dynamic IDs (B1, B3) are domain-separated{" "}
          <strong>HMAC-SHA256</strong> epoch tokens, not BLE MAC addresses, RPAs, or Bluetooth Mesh
          source addresses. <strong>B0/B2</strong> use static IDs; <strong>B1/B3</strong> rotate
          per epoch (B2/B3 additionally restrict neighbour disclosure, evaluated in Graph Forensics).
          Epoch rotation breaks direct ID matching, not traffic correlation when burst size, TTL
          sequences, or timing remain linkable.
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
                    {isEvalTruth
                      ? `Ground-Truth Continuity (${storedCfg.scenario} · ${isDynamicScenario ? "HMAC-SHA256 Rotation" : "Static IDs"})`
                      : `Cross-Epoch Identity Timeline (${storedCfg.scenario} · ${ATTACK_LABELS[selectedAttack]})`}
                  </span>
                  <div className="wb-id-legend mono">
                    <div className="wb-pill-toggle-group" role="group" aria-label="Timeline Density">
                      <button
                        type="button"
                        className={`wb-btn ${swimDensity === "compact" ? "is-active" : ""}`}
                        style={{ height: 20, padding: "0 6px", fontSize: 9.5 }}
                        onClick={() => setSwimDensity("compact")}
                      >
                        Compact
                      </button>
                      <button
                        type="button"
                        className={`wb-btn ${swimDensity === "expanded" ? "is-active" : ""}`}
                        style={{ height: 20, padding: "0 6px", fontSize: 9.5 }}
                        onClick={() => setSwimDensity("expanded")}
                      >
                        Expanded
                      </button>
                    </div>
                    {isObserver ? (
                      <span className="wb-legend-item">
                        <span
                          className="wb-legend-swatch"
                          style={{ background: SEMANTIC_COLORS.candidate }}
                        />
                        Inferred Candidate Link
                      </span>
                    ) : isEvalTruth ? (
                      <span className="wb-legend-item">
                        <span
                          className="wb-legend-swatch"
                          style={{ background: SEMANTIC_COLORS.truth }}
                        />
                        True Node Continuity (true_links)
                      </span>
                    ) : (
                      <>
                        <span className="wb-legend-item">
                          <span
                            className="wb-legend-swatch"
                            style={{ background: SEMANTIC_COLORS.tp }}
                          />
                          Correct Match (TP)
                        </span>
                        <span className="wb-legend-item">
                          <span
                            className="wb-legend-swatch"
                            style={{ background: SEMANTIC_COLORS.fp }}
                          />
                          Incorrect Match (FP)
                        </span>
                        <span className="wb-legend-item">
                          <span
                            className="wb-legend-swatch"
                            style={{ background: SEMANTIC_COLORS.fn }}
                          />
                          Missed Truth (FN)
                        </span>
                      </>
                    )}
                  </div>
                </div>

                <div ref={swimScrollRef} className="wb-swimlane-scroll">
                  {data ? (
                    <div
                      className={`wb-swimlane-canvas ${isCompactSwim ? "is-compact" : ""}`}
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
                          .filter((c) => !isCompareOverlay || showMissedFn || c.status !== "fn")
                          .map((c) => {
                            const x1 = LANE_W + c.epochIdx * (COL_W + GAP_W) + COL_W - 4;
                            const y1 = HEADER_H + c.fromLaneIdx * ROW_H + ROW_H / 2;
                            const x2 = LANE_W + (c.epochIdx + 1) * (COL_W + GAP_W) + 4;
                            const y2 = HEADER_H + c.toLaneIdx * ROW_H + ROW_H / 2;
                            const midX = (x1 + x2) / 2;
                            const linkKey = `${c.fromEpoch}|${c.fromVisibleId}->${c.toEpoch}|${c.toVisibleId}`;
                            const isLinkMatch = focusedLinkKey === linkKey;
                            const isNodeFocused =
                              (c.fromEpoch === selectedEpoch &&
                                c.fromVisibleId === selectedVisibleId) ||
                              (c.toEpoch === selectedEpoch && c.toVisibleId === selectedVisibleId);
                            const isFocused = isLinkMatch || isNodeFocused;
                            const stroke =
                              c.status === "tp"
                                ? SEMANTIC_COLORS.tp
                                : c.status === "fp"
                                  ? SEMANTIC_COLORS.fp
                                  : c.status === "fn"
                                    ? SEMANTIC_COLORS.fn
                                    : SEMANTIC_COLORS.truth;
                            return (
                              <path
                                key={c.key}
                                d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                                fill="none"
                                stroke={stroke}
                                strokeWidth={
                                  isLinkMatch
                                    ? 3.1
                                    : isFocused
                                      ? 2.4
                                      : c.status === "fn"
                                        ? 1.15
                                        : 1.5
                                }
                                strokeOpacity={
                                  isFocused ? 1.0 : c.status === "fn" ? 0.52 : 0.72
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
                                    data-chip-key={`${ep}|${sig.visible_id}`}
                                    className={`wb-id-chip mono ${
                                      isSelected ? "is-selected" : ""
                                    }`}
                                    title={`${sig.visible_id} | tx=${sig.tx_count} | ttl=[${sig.ttl_sequence.join(",")}]`}
                                    onClick={() => selectChipAndScroll(ep, sig.visible_id, null)}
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

              {/* Bottom: Summary, Match Links, Static vs Dynamic, Signature Collisions */}
              <Panel defaultSize={42} minSize={24} className="wb-console-shell">
                <div className="wb-ev-toolbar">
                  <div className="wb-pill-toggle-group" role="tablist" aria-label="Identity Analysis Tabs">
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "summary" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("summary")}
                    >
                      {isEvalTruth ? "Ground-Truth Summary" : "Transition Attack Summary"}
                    </button>
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "matches" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("matches")}
                    >
                      {isEvalTruth ? "True Links (" : "Match Links ("}
                      {activeTransition
                        ? `Ep ${activeTransition.previous_epoch}->${activeTransition.current_epoch}`
                        : "—"}
                      )
                    </button>
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "comparison" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("comparison")}
                    >
                      Static vs Dynamic ({scenarioPair.staticScenario}/{scenarioPair.dynamicScenario})
                    </button>
                    <button
                      type="button"
                      className={`wb-btn ${lowerTab === "collisions" ? "is-active" : ""}`}
                      onClick={() => setLowerTab("collisions")}
                    >
                      Collisions (Ep {selectedEpoch})
                    </button>
                  </div>

                  {lowerTab === "matches" && isCompareOverlay ? (
                    <div className="wb-pill-toggle-group" role="group" aria-label="Match Link Filter">
                      <button
                        type="button"
                        className={`wb-btn ${matchFilter === "all" ? "is-active" : ""}`}
                        onClick={() => setMatchFilter("all")}
                      >
                        ALL ({transitionOutcomeCounts.all})
                      </button>
                      <button
                        type="button"
                        className={`wb-btn ${matchFilter === "tp" ? "is-active" : ""}`}
                        onClick={() => setMatchFilter("tp")}
                      >
                        TP ({transitionOutcomeCounts.tp})
                      </button>
                      <button
                        type="button"
                        className={`wb-btn ${matchFilter === "fp" ? "is-active" : ""}`}
                        onClick={() => setMatchFilter("fp")}
                      >
                        FP ({transitionOutcomeCounts.fp})
                      </button>
                      <button
                        type="button"
                        className={`wb-btn ${matchFilter === "fn" ? "is-active" : ""}`}
                        onClick={() => setMatchFilter("fn")}
                      >
                        FN ({transitionOutcomeCounts.fn})
                      </button>
                    </div>
                  ) : isEvalTruth && evalTruthTotals ? (
                    <div className="wb-toolbar-group mono" style={{ fontSize: 10.5 }}>
                      <span className="wb-verdict-badge is-truth">
                        True Links {evalTruthTotals.trueLinks}
                      </span>
                      <span className="wb-verdict-badge is-tp">
                        Rotated {evalTruthTotals.rotated}
                      </span>
                      <span className="wb-verdict-badge is-fn">
                        Static {evalTruthTotals.invariant}
                      </span>
                    </div>
                  ) : macroKpis ? (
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
                      <span className="wb-verdict-badge is-tp">TP {macroKpis.tp}</span>
                      <span className="wb-verdict-badge is-fp">FP {macroKpis.fp}</span>
                      <span className="wb-verdict-badge is-fn">FN {macroKpis.fn}</span>
                    </div>
                  ) : obsData ? (
                    <div className="wb-toolbar-group wb-id-withheld-note mono">
                      Observer Mode · Precision/Recall/F1 withheld server-side
                    </div>
                  ) : null}
                </div>

                <div className="wb-id-table-scroll">
                  {lowerTab === "comparison" ? (
                    <IdentityComparisonPanel
                      config={storedCfg}
                      isObserver={isObserver}
                      primaryEvalData={evalData}
                      primaryObsData={obsData}
                      partnerEvalData={partnerEvalData}
                      partnerObsData={partnerObsData}
                      isLoading={partnerCreateQuery.isLoading || partnerViewQuery.isLoading}
                      error={(partnerCreateQuery.error ?? partnerViewQuery.error) as Error | null}
                    />
                  ) : null}

                  {lowerTab === "collisions" && data ? (
                    <IdentityCollisionPanel
                      epochs={data.epochs}
                      selectedEpoch={selectedEpoch}
                      selectedVisibleId={selectedVisibleId}
                      isObserver={isObserver}
                      onSelectIdentity={(ep, vid) => selectChipAndScroll(ep, vid, null)}
                    />
                  ) : null}

                  {lowerTab === "summary" && data && isEvalTruth ? (
                    <table className="wb-research-table wb-id-summary-table">
                      <thead>
                        <tr>
                          <th>Transition</th>
                          <th>Identity Mode</th>
                          <th>True Links</th>
                          <th>Rotated IDs</th>
                          <th>Static IDs</th>
                          <th>Inspect</th>
                        </tr>
                      </thead>
                      <tbody>
                        {evalTruthSummaries.map((sumRow, idx) => (
                          <tr
                            key={`${sumRow.previousEpoch}-${sumRow.currentEpoch}`}
                            className={idx === activeTransitionIdx ? "is-row-selected" : ""}
                          >
                            <td className="mono">
                              Ep {sumRow.previousEpoch} → Ep {sumRow.currentEpoch}
                            </td>
                            <td className="mono">
                              {isDynamicScenario ? "HMAC-SHA256 (per-epoch)" : "Static (B0/B2)"}
                            </td>
                            <td className="mono num">{sumRow.trueLinkCount}</td>
                            <td className="mono num">{sumRow.rotatedCount}</td>
                            <td className="mono num">{sumRow.staticCount}</td>
                            <td>
                              <button
                                type="button"
                                className="wb-btn"
                                onClick={() => {
                                  setSelectedTransitionIdx(idx);
                                  setLowerTab("matches");
                                }}
                              >
                                True Links
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : null}

                  {lowerTab === "summary" && data && !isEvalTruth ? (
                    <table className="wb-research-table wb-id-summary-table">
                      <thead>
                        <tr>
                          <th>Transition</th>
                          {isObserver ? (
                            <>
                              <th>Direct Cand.</th>
                              <th>Exact Cand.</th>
                              <th>Approx. Cand.</th>
                            </>
                          ) : (
                            <>
                              <th>Direct P / R / F1</th>
                              <th>Exact P / R / F1</th>
                              <th>Approx. P / R / F1</th>
                              <th>Active TP/FP/FN</th>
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
                                Ep {tr.previous_epoch} → {tr.current_epoch}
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

                  {lowerTab === "matches" && activeTransition && isEvalTruth ? (
                    <table className="wb-research-table wb-id-summary-table">
                      <thead>
                        <tr>
                          <th>True Node</th>
                          <th>Epoch {activeTransition.previous_epoch} ID</th>
                          <th>Epoch {activeTransition.current_epoch} ID</th>
                          <th>Identity Continuity</th>
                        </tr>
                      </thead>
                      <tbody>
                        {evalTruthLinkRows.map((row, idx) => {
                          const lKey = `${activeTransition.previous_epoch}|${row.prevId}->${activeTransition.current_epoch}|${row.currId}`;
                          return (
                            <tr
                              key={idx}
                              className={focusedLinkKey === lKey ? "is-row-selected" : ""}
                              onClick={() =>
                                selectChipAndScroll(activeTransition.previous_epoch, row.prevId, lKey)
                              }
                            >
                              <td className="mono">
                                {row.trueNodeId !== null ? `node-${row.trueNodeId}` : "—"}
                              </td>
                              <td>
                                <button
                                  type="button"
                                  className="wb-link-btn mono"
                                  title={row.prevId}
                                  onClick={(ev) => {
                                    ev.stopPropagation();
                                    selectChipAndScroll(
                                      activeTransition.previous_epoch,
                                      row.prevId,
                                      lKey,
                                    );
                                  }}
                                >
                                  {shortIdentityChip(row.prevId)}
                                </button>
                              </td>
                              <td>
                                <button
                                  type="button"
                                  className="wb-link-btn mono"
                                  title={row.currId}
                                  onClick={(ev) => {
                                    ev.stopPropagation();
                                    selectChipAndScroll(
                                      activeTransition.current_epoch,
                                      row.currId,
                                      lKey,
                                    );
                                  }}
                                >
                                  {shortIdentityChip(row.currId)}
                                </button>
                              </td>
                              <td className="mono">
                                <span
                                  className={`wb-verdict-badge ${row.rotated ? "is-truth" : "is-fn"}`}
                                >
                                  {row.rotated ? "Epoch-Rotated HMAC" : "Static Identifier"}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                        {evalTruthLinkRows.length === 0 ? (
                          <tr>
                            <td colSpan={4} className="mono wb-null-cell">
                              No ground-truth continuity links reported for this epoch transition.
                            </td>
                          </tr>
                        ) : null}
                      </tbody>
                    </table>
                  ) : null}

                  {lowerTab === "matches" && activeTransition && !isEvalTruth ? (
                    <table className="wb-research-table wb-id-summary-table">
                      <thead>
                        <tr>
                          <th>Epoch {activeTransition.previous_epoch} ID</th>
                          <th>Epoch {activeTransition.current_epoch} ID</th>
                          <th>Relation</th>
                          <th>Outcome ({ATTACK_LABELS[selectedAttack]})</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredOutcomeRows.map((row, idx) => {
                          const lKey = `${activeTransition.previous_epoch}|${row.prevId}->${activeTransition.current_epoch}|${row.currId}`;
                          return (
                            <tr
                              key={idx}
                              className={focusedLinkKey === lKey ? "is-row-selected" : ""}
                              onClick={() =>
                                selectChipAndScroll(activeTransition.previous_epoch, row.prevId, lKey)
                              }
                            >
                              <td>
                                <button
                                  type="button"
                                  className="wb-link-btn mono"
                                  title={row.prevId}
                                  onClick={(ev) => {
                                    ev.stopPropagation();
                                    selectChipAndScroll(
                                      activeTransition.previous_epoch,
                                      row.prevId,
                                      lKey,
                                    );
                                  }}
                                >
                                  {shortIdentityChip(row.prevId)}
                                </button>
                              </td>
                              <td>
                                <button
                                  type="button"
                                  className="wb-link-btn mono"
                                  title={row.currId}
                                  onClick={(ev) => {
                                    ev.stopPropagation();
                                    selectChipAndScroll(
                                      activeTransition.current_epoch,
                                      row.currId,
                                      lKey,
                                    );
                                  }}
                                >
                                  {shortIdentityChip(row.currId)}
                                </button>
                              </td>
                              <td className="mono">
                                {row.status === "tp"
                                  ? "Predicted + Ground Truth"
                                  : row.status === "fp"
                                    ? "Predicted Only"
                                    : row.status === "fn"
                                      ? "Ground Truth Only"
                                      : "Predicted Candidate"}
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
                          );
                        })}
                        {filteredOutcomeRows.length === 0 ? (
                          <tr>
                            <td colSpan={4} className="mono wb-null-cell">
                              No{" "}
                              {isCompareOverlay && matchFilter !== "all"
                                ? `${matchFilter.toUpperCase()} `
                                : ""}
                              links reported for this attack in this epoch transition.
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

          {/* Right Dock: Selected Identity, Epoch History, Interval Diff & Events Inspector */}
          <Panel defaultSize={34} minSize={24} maxSize={48} className="wb-panel">
            <IdentityInspectorPanel
              scenario={storedCfg.scenario}
              isDynamicScenario={isDynamicScenario}
              isObserver={isObserver}
              isEvalTruth={isEvalTruth}
              selectedEpoch={selectedEpoch}
              selectedVisibleId={selectedVisibleId}
              selectedTrueNode={selectedTrueNode}
              selectedSig={selectedSig}
              selectedEvents={selectedEvents}
              selectedAttack={selectedAttack}
              timingTolerance={storedCfg.timing_tolerance}
              obsData={obsData}
              evalData={evalData}
              adjacentMatches={adjacentMatches}
              onSelectIdentity={(ep, vid) => selectChipAndScroll(ep, vid, null)}
            />
          </Panel>
        </PanelGroup>
      </div>
    </div>
  );
}
