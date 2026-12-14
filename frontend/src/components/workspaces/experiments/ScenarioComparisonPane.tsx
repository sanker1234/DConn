import { useCallback, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Eye, Play, Search, ShieldAlert } from "lucide-react";
import {
  createComparison,
  createCustomTopologyComparison,
  createCustomTopologyInvestigation,
  createIdentityInvestigation,
  fetchComparison,
  fetchIdentityInvestigation,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  ComparisonConfig,
  CorrelationAttackKind,
  EvaluatorComparisonResponse,
  EvaluatorIdentityInvestigationResponse,
  IdentityInvestigationConfig,
  ObserverComparisonResponse,
  ObserverIdentityInvestigationResponse,
  Perspective,
  ScenarioCode,
  ScopedCustomSimulationSummary,
} from "../../../types/api";
import { CustomSimulationSelectorBar } from "../custom/CustomSimulationSelectorBar";
import { SCENARIO_LABELS } from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { parseIntList, validateComparisonConfig, validateInvestigationConfig } from "../../../utils/validation";
import { STUDIO_CHART_COLORS, formatMetric4 } from "../../../utils/workspaceHelpers";
import { GroupedBarChart } from "../../charts/ResearchCharts";

type MatrixColumnView = "all" | "perf_graph" | "correlation";

function macroAttackMetrics(
  evalInv: EvaluatorIdentityInvestigationResponse | undefined,
  attack: "direct_metrics" | "exact_metrics" | "approximate_metrics",
): { precision: number | null; recall: number | null; f1: number | null } {
  if (!evalInv || evalInv.transitions.length === 0) {
    return { precision: null, recall: null, f1: null };
  }
  const n = evalInv.transitions.length;
  const sumP = evalInv.transitions.reduce((acc, t) => acc + t[attack].precision, 0);
  const sumR = evalInv.transitions.reduce((acc, t) => acc + t[attack].recall, 0);
  const sumF = evalInv.transitions.reduce((acc, t) => acc + t[attack].f1_score, 0);
  return { precision: sumP / n, recall: sumR / n, f1: sumF / n };
}

function macroCandidateCount(
  obsInv: ObserverIdentityInvestigationResponse | undefined,
  field: "direct_predicted_links" | "exact_predicted_links" | "approximate_predicted_links",
): number | null {
  if (!obsInv || obsInv.transitions.length === 0) return null;
  const total = obsInv.transitions.reduce((acc, t) => acc + t[field].length, 0);
  return total / obsInv.transitions.length;
}

export function ScenarioComparisonPane({ perspective }: { perspective: Perspective }) {
  const storedCfg = useWorkbenchStore((s) => s.expComparisonConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setExpComparisonConfig);
  const includeCorrelation = useWorkbenchStore((s) => s.expIncludeCorrelation);
  const setIncludeCorrelation = useWorkbenchStore((s) => s.setExpIncludeCorrelation);
  const openScenarioInSimulator = useWorkbenchStore((s) => s.openScenarioInSimulator);
  const openScenarioInIdentityLab = useWorkbenchStore((s) => s.openScenarioInIdentityLab);
  const analysisSourceMode = useWorkbenchStore((s) => s.analysisSourceMode);
  const selectedCustomRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const isCustomMode = analysisSourceMode === "custom";
  const lastSyncedRunRef = useRef<string | null>(null);

  const [draft, setDraft] = useState<ComparisonConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState<string>("0, 1, 2, 3, 4");
  const [appliedEpochs, setAppliedEpochs] = useState<number[]>([0, 1, 2, 3, 4]);
  const [tolerance, setTolerance] = useState<number>(0.45);
  const [appliedTolerance, setAppliedTolerance] = useState<number>(0.45);
  const [visibleScenarios, setVisibleScenarios] = useState<ScenarioCode[]>(["B0", "B1", "B2", "B3"]);
  const [selectedScenario, setSelectedScenario] = useState<ScenarioCode>("B3");
  const [columnView, setColumnView] = useState<MatrixColumnView>("all");
  const [selectedCorrAttack, setSelectedCorrAttack] = useState<CorrelationAttackKind>("exact_traffic");

  const parsedEpochs = useMemo(() => parseIntList(epochsRaw), [epochsRaw]);
  const cmpErrors = useMemo(() => validateComparisonConfig(draft), [draft]);
  const invErrors = useMemo(() => {
    if (!includeCorrelation) return [];
    if (parsedEpochs === null) return ["Epochs must be a comma-separated list of integers."];
    const sampleCfg: IdentityInvestigationConfig = {
      scenario: "B0",
      node_count: draft.node_count,
      seed: draft.seed,
      epochs: parsedEpochs,
      ttl: draft.ttl,
      transmission_delay: draft.transmission_delay,
      timing_jitter: draft.timing_jitter,
      timing_tolerance: tolerance,
    };
    return validateInvestigationConfig(sampleCfg);
  }, [draft, includeCorrelation, parsedEpochs, tolerance]);

  const allErrors = useMemo(() => Array.from(new Set([...cmpErrors, ...invErrors])), [cmpErrors, invErrors]);

  const handleSelectCustomRunMeta = useCallback(
    (run: ScopedCustomSimulationSummary | null) => {
      if (!run) {
        lastSyncedRunRef.current = null;
        return;
      }
      if (lastSyncedRunRef.current === run.run_id) return;
      lastSyncedRunRef.current = run.run_id;
      const nextCfg: ComparisonConfig = {
        node_count: run.node_count,
        seed: run.seed,
        epoch: run.epoch,
        ttl: run.ttl,
        transmission_delay: run.transmission_delay,
        timing_jitter: run.timing_jitter,
      };
      setDraft(nextCfg);
      setStoredCfg(nextCfg);
      setSelectedScenario(run.scenario);
    },
    [setStoredCfg],
  );

  // Step 1: POST /api/v1/comparisons (or custom-topologies/comparisons when custom run selected)
  const createCmpQuery = useQuery({
    queryKey: isCustomMode
      ? ["exp-custom-comparison-create", selectedCustomRunId, storedCfg]
      : ["exp-comparison-create", storedCfg],
    queryFn: () =>
      isCustomMode
        ? createCustomTopologyComparison({
            custom_run_id: selectedCustomRunId as string,
            seed: storedCfg.seed,
            epoch: storedCfg.epoch,
            ttl: storedCfg.ttl,
            transmission_delay: storedCfg.transmission_delay,
            timing_jitter: storedCfg.timing_jitter,
          })
        : createComparison(storedCfg),
    enabled: !isCustomMode || Boolean(selectedCustomRunId),
    staleTime: Infinity,
  });

  const comparisonId = createCmpQuery.data?.comparison_id;

  // Step 2: GET /api/v1/comparisons/{id}?perspective=...
  const cmpDataQuery = useQuery({
    queryKey: ["exp-comparison-view", comparisonId, perspective],
    queryFn: () => fetchComparison(comparisonId as string, perspective),
    enabled: Boolean(comparisonId),
    staleTime: Infinity,
  });

  // Step 3: Live multi-epoch identity correlation for B0-B3 strictly scoped to current perspective
  const corrMatrixQuery = useQuery({
    queryKey: isCustomMode
      ? [
          "exp-custom-comparison-corr",
          selectedCustomRunId,
          storedCfg,
          appliedEpochs,
          appliedTolerance,
          perspective,
          includeCorrelation,
        ]
      : [
          "exp-comparison-corr",
          storedCfg,
          appliedEpochs,
          appliedTolerance,
          perspective,
          includeCorrelation,
        ],
    enabled: includeCorrelation && (!isCustomMode || Boolean(selectedCustomRunId)),
    staleTime: Infinity,
    queryFn: async () => {
      const entries = await Promise.all(
        SCENARIO_CODES.map(async (scenario) => {
          const created = isCustomMode
            ? await createCustomTopologyInvestigation({
                custom_run_id: selectedCustomRunId as string,
                scenario,
                seed: storedCfg.seed,
                epochs: appliedEpochs,
                ttl: storedCfg.ttl,
                transmission_delay: storedCfg.transmission_delay,
                timing_jitter: storedCfg.timing_jitter,
                timing_tolerance: appliedTolerance,
              })
            : await createIdentityInvestigation({
                scenario,
                node_count: storedCfg.node_count,
                seed: storedCfg.seed,
                epochs: appliedEpochs,
                ttl: storedCfg.ttl,
                transmission_delay: storedCfg.transmission_delay,
                timing_jitter: storedCfg.timing_jitter,
                timing_tolerance: appliedTolerance,
              });
          const data = await fetchIdentityInvestigation(created.investigation_id, perspective);
          return [scenario, data] as const;
        }),
      );
      return Object.fromEntries(entries) as Record<
        ScenarioCode,
        ObserverIdentityInvestigationResponse | EvaluatorIdentityInvestigationResponse
      >;
    },
  });

  const applyConfig = () => {
    if (allErrors.length > 0) return;
    setStoredCfg(draft);
    if (parsedEpochs && parsedEpochs.length >= 2) {
      setAppliedEpochs(parsedEpochs);
    }
    setAppliedTolerance(tolerance);
  };

  const toggleScenarioFilter = (sc: ScenarioCode) => {
    setVisibleScenarios((prev) => {
      const next = prev.includes(sc)
        ? prev.length > 1
          ? prev.filter((x) => x !== sc)
          : prev
        : SCENARIO_CODES.filter((code) => prev.includes(code) || code === sc);
      if (!next.includes(selectedScenario) && next.length > 0) {
        setSelectedScenario(next[0]);
      }
      return next;
    });
  };

  const isObserver = perspective === "observer";
  const cmpData = cmpDataQuery.data;
  const obsCmp =
    cmpData && cmpData.perspective === "observer" ? (cmpData as ObserverComparisonResponse) : null;
  const evalCmp =
    cmpData && cmpData.perspective !== "observer" ? (cmpData as EvaluatorComparisonResponse) : null;

  const isLoading =
    createCmpQuery.isLoading ||
    cmpDataQuery.isLoading ||
    (includeCorrelation && corrMatrixQuery.isLoading);
  const queryError = (createCmpQuery.error ?? cmpDataQuery.error ?? corrMatrixQuery.error) as Error | null;

  const evaluatorRows = useMemo(() => {
    if (!evalCmp) return [];
    return visibleScenarios
      .map((sc) => {
        const sum = evalCmp.summary.find((r) => r.scenario === sc);
        const snap = evalCmp.scenarios[sc];
        const inv = corrMatrixQuery.data?.[sc] as EvaluatorIdentityInvestigationResponse | undefined;
        const direct = macroAttackMetrics(inv, "direct_metrics");
        const exact = macroAttackMetrics(inv, "exact_metrics");
        const approx = macroAttackMetrics(inv, "approximate_metrics");
        if (!sum || !snap) return null;
        return {
          scenario: sc,
          meta: SCENARIO_LABELS[sc],
          delivery_ratio: snap.delivery_ratio,
          mean_latency: snap.latency_stats.mean_latency,
          p95_latency: snap.latency_stats.p95_latency,
          transmissions: snap.overhead.transmissions,
          estimated_bytes: snap.overhead.estimated_bytes,
          duplicate_drops: snap.duplicate_drops,
          graph_precision: snap.metrics.precision,
          graph_recall: snap.metrics.recall,
          graph_f1: snap.metrics.f1_score,
          graph_jaccard: snap.metrics.jaccard,
          inferred_edges: snap.inferred_edges.length,
          ground_truth_edges: snap.ground_truth_edges.length,
          direct,
          exact,
          approx,
        };
      })
      .filter((r): r is NonNullable<typeof r> => r !== null);
  }, [evalCmp, visibleScenarios, corrMatrixQuery.data]);

  const observerRows = useMemo(() => {
    if (!obsCmp) return [];
    return visibleScenarios
      .map((sc) => {
        const snap = obsCmp.scenarios[sc];
        const inv = corrMatrixQuery.data?.[sc] as ObserverIdentityInvestigationResponse | undefined;
        if (!snap) return null;
        return {
          scenario: sc,
          meta: SCENARIO_LABELS[sc],
          disclosure_mode: snap.telemetry.disclosure_mode,
          observed_nodes: snap.telemetry.observed_nodes,
          inferred_link_count: snap.telemetry.inferred_link_count,
          observed_tx_count: snap.telemetry.observed_tx_count,
          announcements: snap.announcements.length,
          mean_direct_links: macroCandidateCount(inv, "direct_predicted_links"),
          mean_exact_links: macroCandidateCount(inv, "exact_predicted_links"),
          mean_approx_links: macroCandidateCount(inv, "approximate_predicted_links"),
        };
      })
      .filter((r): r is NonNullable<typeof r> => r !== null);
  }, [obsCmp, visibleScenarios, corrMatrixQuery.data]);

  const selectedEvalRow =
    evaluatorRows.find((r) => r.scenario === selectedScenario) ?? evaluatorRows[0] ?? null;

  const selectedAttackFocus = useMemo(() => {
    if (!selectedEvalRow) return null;
    if (selectedCorrAttack === "direct") return selectedEvalRow.direct;
    if (selectedCorrAttack === "exact_traffic") return selectedEvalRow.exact;
    return selectedEvalRow.approx;
  }, [selectedEvalRow, selectedCorrAttack]);

  const handleExportCsv = () => {
    if (isObserver) {
      downloadCsv(
        `dconn_comparison_observer_n${storedCfg.node_count}_s${storedCfg.seed}.csv`,
        observerRows.map((r) => ({
          scenario: r.scenario,
          protections: r.meta.protections,
          disclosure_mode: r.disclosure_mode,
          observed_nodes: r.observed_nodes,
          inferred_link_count: r.inferred_link_count,
          observed_tx_count: r.observed_tx_count,
          announcements: r.announcements,
          mean_direct_predicted_links: r.mean_direct_links,
          mean_exact_predicted_links: r.mean_exact_links,
          mean_approx_predicted_links: r.mean_approx_links,
        })),
      );
      return;
    }
    downloadCsv(
      `dconn_comparison_evaluator_n${storedCfg.node_count}_s${storedCfg.seed}.csv`,
      evaluatorRows.map((r) => ({
        scenario: r.scenario,
        node_count: storedCfg.node_count,
        seed: storedCfg.seed,
        epoch: storedCfg.epoch,
        ttl: storedCfg.ttl,
        transmission_delay: storedCfg.transmission_delay,
        timing_jitter: storedCfg.timing_jitter,
        delivery_ratio: r.delivery_ratio,
        mean_latency: r.mean_latency,
        p95_latency: r.p95_latency,
        transmissions: r.transmissions,
        estimated_bytes: r.estimated_bytes,
        duplicate_drops: r.duplicate_drops,
        graph_precision: r.graph_precision,
        graph_recall: r.graph_recall,
        graph_f1: r.graph_f1,
        graph_jaccard: r.graph_jaccard,
        inferred_edges: r.inferred_edges,
        ground_truth_edges: r.ground_truth_edges,
        direct_precision: r.direct.precision,
        direct_recall: r.direct.recall,
        direct_f1: r.direct.f1,
        exact_precision: r.exact.precision,
        exact_recall: r.exact.recall,
        exact_f1: r.exact.f1,
        approximate_precision: r.approx.precision,
        approximate_recall: r.approx.recall,
        approximate_f1: r.approx.f1,
      })),
    );
  };

  const privacyChartItems = useMemo(
    () =>
      evaluatorRows.map((r) => ({
        label: r.scenario,
        values: [
          { key: "graph_f1", label: "Graph F1", value: r.graph_f1, color: STUDIO_CHART_COLORS.amber },
          { key: "direct_f1", label: "Direct ID F1", value: r.direct.f1, color: STUDIO_CHART_COLORS.red },
          { key: "exact_f1", label: "Exact Traffic F1", value: r.exact.f1, color: STUDIO_CHART_COLORS.blue },
          {
            key: "approx_f1",
            label: "Approx Traffic F1",
            value: r.approx.f1,
            color: STUDIO_CHART_COLORS.teal,
          },
        ],
      })),
    [evaluatorRows],
  );

  const perfChartItems = useMemo(
    () =>
      evaluatorRows.map((r) => ({
        label: r.scenario,
        values: [
          {
            key: "delivery",
            label: "Delivery Ratio",
            value: r.delivery_ratio,
            color: STUDIO_CHART_COLORS.teal,
          },
          {
            key: "mean_lat",
            label: "Mean Latency (s)",
            value: r.mean_latency,
            color: STUDIO_CHART_COLORS.blue,
          },
          {
            key: "p95_lat",
            label: "P95 Latency (s)",
            value: r.p95_latency,
            color: STUDIO_CHART_COLORS.amber,
          },
        ],
      })),
    [evaluatorRows],
  );

  const showPerfGraphCols = columnView === "all" || columnView === "perf_graph";
  const showCorrCols = includeCorrelation && (columnView === "all" || columnView === "correlation");

  return (
    <div className="wb-exp-content">
      <CustomSimulationSelectorBar
        requirementNote="Executes B0–B3 on the exact selected custom topology (and multi-epoch correlation when enabled)"
        onSelectRunMeta={handleSelectCustomRunMeta}
      />

      {/* Grouped Parameter Configuration Ribbon */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Mesh</span>
            <div className="wb-field">
              <span>Scenarios</span>
              <div className="wb-pill-toggle-group" role="group" aria-label="Visible scenarios">
                {SCENARIO_CODES.map((sc) => (
                  <button
                    key={sc}
                    type="button"
                    aria-pressed={visibleScenarios.includes(sc)}
                    className={`wb-btn ${visibleScenarios.includes(sc) ? "is-active" : ""}`}
                    onClick={() => toggleScenarioFilter(sc)}
                    title={SCENARIO_LABELS[sc].summary}
                  >
                    {sc}
                  </button>
                ))}
              </div>
            </div>

            <label className="wb-field">
              <span>Nodes</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 58 }}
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
                style={{ width: 58 }}
                value={draft.seed}
                onChange={(e) => setDraft({ ...draft, seed: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Timing</span>
            <label className="wb-field">
              <span>Epoch</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 52 }}
                min={0}
                value={draft.epoch}
                onChange={(e) => setDraft({ ...draft, epoch: Number(e.target.value) })}
              />
            </label>

            <label className="wb-field">
              <span>TTL</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 52 }}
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
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Correlation</span>
            <label className="wb-field" title="Include multi-epoch identity correlation metrics per scenario">
              <input
                type="checkbox"
                checked={includeCorrelation}
                onChange={(e) => setIncludeCorrelation(e.target.checked)}
              />
              <span>Multi-epoch ID</span>
            </label>

            {includeCorrelation ? (
              <>
                <label className="wb-field">
                  <span>Epochs</span>
                  <input
                    type="text"
                    className="wb-input mono"
                    style={{ width: 98 }}
                    value={epochsRaw}
                    onChange={(e) => setEpochsRaw(e.target.value)}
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
                    value={tolerance}
                    onChange={(e) => setTolerance(Number(e.target.value))}
                  />
                </label>
              </>
            ) : null}
          </div>

          <div className="wb-ttl-config-actions">
            <button
              type="button"
              className="wb-btn is-primary"
              disabled={allErrors.length > 0 || isLoading}
              onClick={applyConfig}
            >
              <Play size={11} aria-hidden="true" />
              <span>{isLoading ? "Running..." : "Run Matrix"}</span>
            </button>

            <button
              type="button"
              className="wb-btn"
              disabled={isObserver ? observerRows.length === 0 : evaluatorRows.length === 0}
              onClick={handleExportCsv}
              title="Download visible scenario comparison matrix as CSV"
            >
              <Download size={11} aria-hidden="true" />
              <span>CSV</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={!cmpData}
              onClick={() =>
                cmpData &&
                downloadJson(`dconn_comparison_${cmpData.comparison_id}.json`, cmpData)
              }
              title="Download full server-scoped JSON response"
            >
              <Download size={11} aria-hidden="true" />
              <span>JSON</span>
            </button>
          </div>
        </div>

        {allErrors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {allErrors.join(" · ")}
          </div>
        ) : null}
        {queryError ? (
          <div className="wb-inline-error mono" role="alert">
            API Error: {queryError.message}
          </div>
        ) : null}
      </div>

      {/* Status & Provenance Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">{cmpData ? cmpData.comparison_id : "PENDING"}</span>
          <span>
            {visibleScenarios.length} scenarios · N={storedCfg.node_count} · seed=
            {storedCfg.seed} · delay={storedCfg.transmission_delay} · jitter=
            {storedCfg.timing_jitter}
          </span>
          {createCmpQuery.data ? (
            <span className="wb-pill">
              {createCmpQuery.data.cached ? "Cache Hit" : "Fresh Run"}
            </span>
          ) : null}
        </div>
        <div className="wb-exp-status-right">
          {!isObserver && includeCorrelation ? (
            <div className="wb-pill-toggle-group" role="group" aria-label="Matrix column focus">
              <button
                type="button"
                className={`wb-btn ${columnView === "all" ? "is-active" : ""}`}
                onClick={() => setColumnView("all")}
              >
                All Columns
              </button>
              <button
                type="button"
                className={`wb-btn ${columnView === "perf_graph" ? "is-active" : ""}`}
                onClick={() => setColumnView("perf_graph")}
              >
                Comm + Graph
              </button>
              <button
                type="button"
                className={`wb-btn ${columnView === "correlation" ? "is-active" : ""}`}
                onClick={() => setColumnView("correlation")}
              >
                ID Correlation
              </button>
            </div>
          ) : null}
          {isObserver ? (
            <span className="wb-prov-badge is-obs">
              <Eye size={11} aria-hidden="true" /> Observer Perspective — Truth Stripped Server-Side
            </span>
          ) : (
            <span className="wb-prov-badge is-eval">
              <ShieldAlert size={11} aria-hidden="true" /> Evaluator Mode — Separated by Domain
            </span>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="wb-exp-scroll">
          <div className="wb-state-banner" role="status">
            Executing B0–B3 scenario comparison{includeCorrelation ? " and multi-epoch correlation..." : "..."}
          </div>
        </div>
      ) : isObserver ? (
        <div className="wb-exp-scroll">
          <div className="wb-notice-box">
            <strong>Observer Scope Active:</strong> Only passive radio telemetry (observed nodes,
            announcements, inferred topology links, and candidate cross-epoch link counts) was
            fetched from FastAPI (<code>?perspective=observer</code>). Communication delivery/latency
            and Evaluator ground-truth Precision/Recall/F1 are never retrieved in Observer mode. Switch
            to <strong>Evaluator Truth</strong> in the top bar to evaluate privacy vs performance.
          </div>

          <div className="wb-table-frame">
            <table className="wb-research-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={2}>Scenario Configuration</th>
                  <th colSpan={4} className="is-steel">
                    Observer-Visible Surface
                  </th>
                  {includeCorrelation ? (
                    <th colSpan={3} className="is-ochre">
                      Candidate Transition Links (Mean / Epoch Pair)
                    </th>
                  ) : null}
                  <th>Actions</th>
                </tr>
                <tr>
                  <th className="wb-sticky-col">Scenario</th>
                  <th>Protections</th>
                  <th>Disclosure Mode</th>
                  <th>Obs. Nodes</th>
                  <th>Inferred Links</th>
                  <th>Obs. TX</th>
                  {includeCorrelation ? (
                    <>
                      <th>Direct Links</th>
                      <th>Exact Links</th>
                      <th>Approx. Links</th>
                    </>
                  ) : null}
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {observerRows.map((row) => (
                  <tr
                    key={row.scenario}
                    className={selectedScenario === row.scenario ? "is-row-selected" : undefined}
                    onClick={() => setSelectedScenario(row.scenario)}
                  >
                    <td className="mono wb-sticky-col">
                      <strong>{row.scenario}</strong> · {row.meta.name}
                    </td>
                    <td>{row.meta.protections}</td>
                    <td className="mono">{row.disclosure_mode}</td>
                    <td className="mono num">{row.observed_nodes}</td>
                    <td className="mono num">{row.inferred_link_count}</td>
                    <td className="mono num">{row.observed_tx_count}</td>
                    {includeCorrelation ? (
                      <>
                        <td className="mono num">
                          {row.mean_direct_links !== null
                            ? row.mean_direct_links.toFixed(1)
                            : "—"}
                        </td>
                        <td className="mono num">
                          {row.mean_exact_links !== null ? row.mean_exact_links.toFixed(1) : "—"}
                        </td>
                        <td className="mono num">
                          {row.mean_approx_links !== null ? row.mean_approx_links.toFixed(1) : "—"}
                        </td>
                      </>
                    ) : null}
                    <td>
                      <div className="wb-row-actions">
                        <button
                          type="button"
                          className="wb-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            openScenarioInSimulator({
                              scenario: row.scenario,
                              node_count: storedCfg.node_count,
                              seed: storedCfg.seed,
                              epoch: storedCfg.epoch,
                              ttl: storedCfg.ttl,
                              transmission_delay: storedCfg.transmission_delay,
                              timing_jitter: storedCfg.timing_jitter,
                            });
                          }}
                        >
                          Sim
                        </button>
                        <button
                          type="button"
                          className="wb-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            openScenarioInIdentityLab({
                              scenario: row.scenario,
                              node_count: storedCfg.node_count,
                              seed: storedCfg.seed,
                              epochs: appliedEpochs,
                              ttl: storedCfg.ttl,
                              transmission_delay: storedCfg.transmission_delay,
                              timing_jitter: storedCfg.timing_jitter,
                              timing_tolerance: appliedTolerance,
                            });
                          }}
                        >
                          <Search size={10} aria-hidden="true" /> ID Lab
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="wb-exp-scroll">
          {/* Grouped Comparison Table: Performance vs Privacy */}
          <div className="wb-table-frame">
            <table className="wb-research-table wb-matrix-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={2}>Scenario</th>
                  {showPerfGraphCols ? (
                    <>
                      <th colSpan={5} className="is-steel">
                        Communication Performance
                      </th>
                      <th colSpan={4} className="is-ochre">
                        Privacy: Graph Reconstruction
                      </th>
                    </>
                  ) : null}
                  {showCorrCols ? (
                    <th colSpan={9} className="is-sage">
                      Privacy: Identity Correlation ({Math.max(0, appliedEpochs.length - 1)} Transitions)
                    </th>
                  ) : null}
                  <th>Actions</th>
                </tr>
                <tr>
                  <th className="wb-sticky-col">Code</th>
                  <th>Protections</th>
                  {showPerfGraphCols ? (
                    <>
                      <th title="Delivery Ratio">Deliv.</th>
                      <th title="Mean Latency (sim units)">Mean Lat</th>
                      <th title="95th-Percentile Latency">P95 Lat</th>
                      <th title="Total Transmissions">TX</th>
                      <th title="Estimated Payload Bytes">Bytes</th>
                      <th title="Graph Reconstruction Precision">Graph P</th>
                      <th title="Graph Reconstruction Recall">Graph R</th>
                      <th title="Graph Reconstruction F1 Score">Graph F1</th>
                      <th title="Graph Reconstruction Jaccard Similarity">Jaccard</th>
                    </>
                  ) : null}
                  {showCorrCols ? (
                    <>
                      <th title="Direct same-ID matching Precision">Dir P</th>
                      <th title="Direct same-ID matching Recall">Dir R</th>
                      <th title="Direct same-ID matching F1">Dir F1</th>
                      <th title="Exact traffic fingerprint matching Precision">Ext P</th>
                      <th title="Exact traffic fingerprint matching Recall">Ext R</th>
                      <th title="Exact traffic fingerprint matching F1">Ext F1</th>
                      <th title="Approximate traffic fingerprint matching Precision">Apr P</th>
                      <th title="Approximate traffic fingerprint matching Recall">Apr R</th>
                      <th title="Approximate traffic fingerprint matching F1">Apr F1</th>
                    </>
                  ) : null}
                  <th>Inspect</th>
                </tr>
              </thead>
              <tbody>
                {evaluatorRows.map((row) => (
                  <tr
                    key={row.scenario}
                    className={selectedScenario === row.scenario ? "is-row-selected" : undefined}
                    onClick={() => setSelectedScenario(row.scenario)}
                  >
                    <td className="mono wb-sticky-col">
                      <strong>{row.scenario}</strong>
                    </td>
                    <td title={row.meta.summary}>{row.meta.protections}</td>

                    {showPerfGraphCols ? (
                      <>
                        <td className="mono num" title={String(row.delivery_ratio)}>
                          {formatMetric4(row.delivery_ratio)}
                        </td>
                        <td className="mono num" title={String(row.mean_latency ?? "")}>
                          {formatMetric4(row.mean_latency)}
                        </td>
                        <td className="mono num" title={String(row.p95_latency ?? "")}>
                          {formatMetric4(row.p95_latency)}
                        </td>
                        <td className="mono num">{row.transmissions}</td>
                        <td className="mono num">{row.estimated_bytes ?? "—"}</td>

                        <td className="mono num" title={String(row.graph_precision)}>
                          {formatMetric4(row.graph_precision)}
                        </td>
                        <td className="mono num" title={String(row.graph_recall)}>
                          {formatMetric4(row.graph_recall)}
                        </td>
                        <td
                          className={`mono num ${row.graph_f1 > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                          title={`${row.inferred_edges}/${row.ground_truth_edges} edges · ${row.graph_f1}`}
                        >
                          {formatMetric4(row.graph_f1)}
                        </td>
                        <td className="mono num" title={String(row.graph_jaccard)}>
                          {formatMetric4(row.graph_jaccard)}
                        </td>
                      </>
                    ) : null}

                    {showCorrCols ? (
                      <>
                        <td className="mono num" title={String(row.direct.precision ?? "")}>
                          {formatMetric4(row.direct.precision)}
                        </td>
                        <td className="mono num" title={String(row.direct.recall ?? "")}>
                          {formatMetric4(row.direct.recall)}
                        </td>
                        <td
                          className={`mono num ${(row.direct.f1 ?? 0) > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                          title={String(row.direct.f1 ?? "")}
                        >
                          {formatMetric4(row.direct.f1)}
                        </td>
                        <td className="mono num" title={String(row.exact.precision ?? "")}>
                          {formatMetric4(row.exact.precision)}
                        </td>
                        <td className="mono num" title={String(row.exact.recall ?? "")}>
                          {formatMetric4(row.exact.recall)}
                        </td>
                        <td className="mono num" title={String(row.exact.f1 ?? "")}>
                          {formatMetric4(row.exact.f1)}
                        </td>
                        <td className="mono num" title={String(row.approx.precision ?? "")}>
                          {formatMetric4(row.approx.precision)}
                        </td>
                        <td className="mono num" title={String(row.approx.recall ?? "")}>
                          {formatMetric4(row.approx.recall)}
                        </td>
                        <td className="mono num" title={String(row.approx.f1 ?? "")}>
                          {formatMetric4(row.approx.f1)}
                        </td>
                      </>
                    ) : null}

                    <td>
                      <div className="wb-row-actions">
                        <button
                          type="button"
                          className="wb-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            openScenarioInSimulator({
                              scenario: row.scenario,
                              node_count: storedCfg.node_count,
                              seed: storedCfg.seed,
                              epoch: storedCfg.epoch,
                              ttl: storedCfg.ttl,
                              transmission_delay: storedCfg.transmission_delay,
                              timing_jitter: storedCfg.timing_jitter,
                            });
                          }}
                          title="Open this exact scenario & seed in Mesh Simulator"
                        >
                          Sim
                        </button>
                        <button
                          type="button"
                          className="wb-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            openScenarioInIdentityLab({
                              scenario: row.scenario,
                              node_count: storedCfg.node_count,
                              seed: storedCfg.seed,
                              epochs: appliedEpochs,
                              ttl: storedCfg.ttl,
                              transmission_delay: storedCfg.transmission_delay,
                              timing_jitter: storedCfg.timing_jitter,
                              timing_tolerance: appliedTolerance,
                            });
                          }}
                          title="Investigate identity transitions for this scenario"
                        >
                          <Search size={10} aria-hidden="true" /> ID Lab
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="wb-exp-charts-grid">
            <GroupedBarChart
              title="Privacy Leakage Across B0–B3 (Lower F1 = Lower Leakage)"
              subtitle={`Graph F1 (Epoch ${storedCfg.epoch}) vs Identity Correlation Macro F1 (Epochs ${appliedEpochs.join(",")})`}
              items={privacyChartItems}
              maxValue={1.0}
            />
            <GroupedBarChart
              title="Communication Performance Across B0–B3"
              subtitle="Privacy mitigations preserve flooding delivery, latency, and transmission count"
              items={perfChartItems}
              maxValue={1.0}
            />
          </div>

          {includeCorrelation && corrMatrixQuery.data && selectedEvalRow ? (
            <div className="wb-exp-detail-strip">
              <div className="wb-exp-detail-head">
                <span className="mono wb-subtle-meta">
                  SELECTED SCENARIO DETAIL ·{" "}
                  <strong>
                    {selectedEvalRow.scenario} ({selectedEvalRow.meta.name})
                  </strong>{" "}
                  · {selectedCorrAttack.toUpperCase()}
                </span>
                <div className="wb-pill-toggle-group" role="group" aria-label="Attack focus selector">
                  {(["direct", "exact_traffic", "approximate_traffic"] as CorrelationAttackKind[]).map(
                    (atk) => (
                      <button
                        key={atk}
                        type="button"
                        className={`wb-btn ${selectedCorrAttack === atk ? "is-active" : ""}`}
                        onClick={() => setSelectedCorrAttack(atk)}
                      >
                        {atk === "direct"
                          ? "Direct ID"
                          : atk === "exact_traffic"
                            ? "Exact Traffic"
                            : "Approx Traffic"}
                      </button>
                    ),
                  )}
                </div>
              </div>
              {selectedAttackFocus ? (
                <div className="wb-id-collision-kpis">
                  <div className="wb-id-kpi-tile">
                    <span className="wb-id-kpi-label">Macro Precision</span>
                    <span className="wb-id-kpi-val mono">
                      {formatMetric4(selectedAttackFocus.precision)}
                    </span>
                  </div>
                  <div className="wb-id-kpi-tile">
                    <span className="wb-id-kpi-label">Macro Recall</span>
                    <span className="wb-id-kpi-val mono">
                      {formatMetric4(selectedAttackFocus.recall)}
                    </span>
                  </div>
                  <div className="wb-id-kpi-tile">
                    <span className="wb-id-kpi-label">Macro F1</span>
                    <span className="wb-id-kpi-val mono">
                      {formatMetric4(selectedAttackFocus.f1)}
                    </span>
                  </div>
                  <div className="wb-id-kpi-tile">
                    <span className="wb-id-kpi-label">Graph Inferred / GT Edges</span>
                    <span className="wb-id-kpi-val mono">
                      {selectedEvalRow.inferred_edges} / {selectedEvalRow.ground_truth_edges}
                    </span>
                  </div>
                </div>
              ) : null}
              <div className="wb-note">
                Note on simulated timing: In the single-burst flooding engine, enabling dynamic
                identities (B1, B3) drives Direct Same-ID F1 to 0.0000, while traffic-correlation
                attacks depend on burst collisions (network scale) and inter-transmission timing
                jitter rather than announcement disclosure alone.
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
