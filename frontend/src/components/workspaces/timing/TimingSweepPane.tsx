import { useCallback, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Play, ShieldAlert } from "lucide-react";
import {
  createCustomTopologyTimingSweep,
  createTimingSweep,
  fetchTimingSweep,
} from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { ScopedCustomSimulationSummary, TimingSweepConfig } from "../../../types/api";
import { CustomSimulationSelectorBar } from "../custom/CustomSimulationSelectorBar";
import { downloadCsv, downloadJson } from "../../../utils/export";
import {
  parseFloatList,
  parseIntList,
  validateTimingSweepConfig,
} from "../../../utils/validation";
import { STUDIO_CHART_COLORS, formatMetric4 } from "../../../utils/workspaceHelpers";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

export function TimingSweepPane() {
  const storedCfg = useWorkbenchStore((s) => s.timingSweepConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setTimingSweepConfig);
  const analysisSourceMode = useWorkbenchStore((s) => s.analysisSourceMode);
  const selectedCustomRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const isCustomMode = analysisSourceMode === "custom";
  const lastSyncedRunRef = useRef<string | null>(null);

  const [nodeCount, setNodeCount] = useState(storedCfg.node_count);
  const [seed, setSeed] = useState(storedCfg.seed);
  const [jitter, setJitter] = useState(storedCfg.timing_jitter);
  const [delay, setDelay] = useState(storedCfg.transmission_delay);
  const [ttl, setTtl] = useState(storedCfg.ttl);
  const [epochsRaw, setEpochsRaw] = useState(storedCfg.epochs.join(", "));
  const [tolerancesRaw, setTolerancesRaw] = useState(storedCfg.tolerances.join(", "));
  const [showExactRaw, setShowExactRaw] = useState(false);

  const parsedDraft = useMemo(() => {
    const epochs = parseIntList(epochsRaw);
    const tolerances = parseFloatList(tolerancesRaw);
    const errs: string[] = [];
    if (epochs === null) errs.push("Epochs must be comma-separated integers.");
    if (tolerances === null) errs.push("Tolerances must be comma-separated numbers.");
    const cfg: TimingSweepConfig | null =
      epochs !== null && tolerances !== null
        ? {
            node_count: nodeCount,
            seed,
            timing_jitter: jitter,
            tolerances,
            epochs,
            ttl,
            transmission_delay: delay,
          }
        : null;
    if (cfg) errs.push(...validateTimingSweepConfig(cfg));
    return { cfg, errors: errs };
  }, [nodeCount, seed, jitter, delay, ttl, epochsRaw, tolerancesRaw]);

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
      setNodeCount(run.node_count);
      setSeed(run.seed);
      setJitter(run.timing_jitter);
      setDelay(run.transmission_delay);
      setTtl(run.ttl);
      setEpochsRaw(epochs.join(", "));
      setStoredCfg({
        ...storedCfg,
        node_count: run.node_count,
        seed: run.seed,
        timing_jitter: run.timing_jitter,
        transmission_delay: run.transmission_delay,
        ttl: run.ttl,
        epochs,
      });
    },
    [setStoredCfg, storedCfg],
  );

  const createSweepQuery = useQuery({
    queryKey: isCustomMode
      ? ["timing-custom-sweep-create", selectedCustomRunId, storedCfg]
      : ["timing-sweep-create", storedCfg],
    queryFn: () =>
      isCustomMode
        ? createCustomTopologyTimingSweep({
            custom_run_id: selectedCustomRunId as string,
            seed: storedCfg.seed,
            timing_jitter: storedCfg.timing_jitter,
            tolerances: storedCfg.tolerances,
            epochs: storedCfg.epochs,
            ttl: storedCfg.ttl,
            transmission_delay: storedCfg.transmission_delay,
          })
        : createTimingSweep(storedCfg),
    enabled: !isCustomMode || Boolean(selectedCustomRunId),
    staleTime: Infinity,
  });

  const sweepId = createSweepQuery.data?.sweep_id;

  const sweepQuery = useQuery({
    queryKey: ["timing-sweep-view", sweepId],
    queryFn: () => fetchTimingSweep(sweepId as string),
    enabled: Boolean(sweepId),
    staleTime: Infinity,
  });

  const rows = useMemo(() => sweepQuery.data?.rows ?? [], [sweepQuery.data?.rows]);

  const toleranceLineSeries = useMemo(() => {
    const b3Rows = rows.filter((r) => r.scenario === "B3");
    const b0Rows = rows.filter((r) => r.scenario === "B0");
    return [
      {
        key: "b3_approx",
        label: "B3 Approx F1",
        color: STUDIO_CHART_COLORS.teal,
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.approximate_f1,
        })),
      },
      {
        key: "b3_exact",
        label: "B3 Exact F1",
        color: STUDIO_CHART_COLORS.blue,
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.exact_f1,
        })),
      },
      {
        key: "b3_direct",
        label: "B3 Direct F1",
        color: STUDIO_CHART_COLORS.red,
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.direct_f1,
        })),
      },
      {
        key: "b0_direct",
        label: "B0 Direct F1",
        color: STUDIO_CHART_COLORS.amber,
        dashed: true,
        points: b0Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.direct_f1,
        })),
      },
    ];
  }, [rows]);

  const exactVsApproxBars = useMemo(() => {
    const b3Rows = rows.filter((r) => r.scenario === "B3");
    return b3Rows.map((r) => ({
      label: `δ=${r.timing_tolerance}`,
      values: [
        { key: "exact", label: "Exact F1", value: r.exact_f1, color: STUDIO_CHART_COLORS.blue },
        { key: "approx", label: "Approx F1", value: r.approximate_f1, color: STUDIO_CHART_COLORS.teal },
        { key: "approx_r", label: "Approx Recall", value: r.approximate_recall, color: STUDIO_CHART_COLORS.amber },
      ],
    }));
  }, [rows]);

  const sweepSummary = useMemo(() => {
    const b3Rows = rows.filter((r) => r.scenario === "B3");
    if (b3Rows.length === 0) return null;
    const peakExact = Math.max(...b3Rows.map((r) => r.exact_f1));
    const peakApprox = Math.max(...b3Rows.map((r) => r.approximate_f1));
    const peakDirectB3 = Math.max(...b3Rows.map((r) => r.direct_f1));
    return {
      tolerancesCount: storedCfg.tolerances.length,
      peakExact,
      peakApprox,
      peakDirectB3,
    };
  }, [rows, storedCfg.tolerances.length]);

  const fmt = (v: number) => (showExactRaw ? String(v) : formatMetric4(v));
  const isLoading = createSweepQuery.isFetching || sweepQuery.isFetching;
  const queryError = (createSweepQuery.error ?? sweepQuery.error) as Error | null;

  return (
    <div className="wb-exp-content">
      <CustomSimulationSelectorBar
        requirementNote="Timing-tolerance sweep (δ) requires ≥ 2 epochs executed across B0 & B3 on the exact selected custom topology."
        onSelectRunMeta={handleSelectCustomRunMeta}
      />

      {/* Grouped Timing Sweep Controls */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Mesh</span>
            <label className="wb-field">
              <span>Nodes</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 56 }}
                min={2}
                max={500}
                disabled={isCustomMode}
                value={nodeCount}
                onChange={(e) => setNodeCount(Number(e.target.value))}
              />
            </label>
            <label className="wb-field">
              <span>Seed</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 56 }}
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
              />
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Timing</span>
            <label className="wb-field">
              <span>Delay</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 54 }}
                min={0}
                step={0.1}
                value={delay}
                onChange={(e) => setDelay(Number(e.target.value))}
              />
            </label>
            <label className="wb-field">
              <span>Jitter</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 54 }}
                min={0}
                step={0.05}
                value={jitter}
                onChange={(e) => setJitter(Number(e.target.value))}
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
                value={ttl}
                onChange={(e) => setTtl(Number(e.target.value))}
              />
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Arrays</span>
            <label className="wb-field">
              <span>Epochs</span>
              <input
                type="text"
                className="wb-input mono"
                style={{ width: 92 }}
                value={epochsRaw}
                onChange={(e) => setEpochsRaw(e.target.value)}
              />
            </label>
            <label className="wb-field">
              <span>Tolerances δ</span>
              <input
                type="text"
                className="wb-input mono"
                style={{ width: 170 }}
                value={tolerancesRaw}
                onChange={(e) => setTolerancesRaw(e.target.value)}
              />
            </label>
          </div>

          <div className="wb-ttl-config-actions">
            <button
              type="button"
              className="wb-btn is-primary"
              disabled={parsedDraft.errors.length > 0 || isLoading}
              onClick={() => parsedDraft.cfg && setStoredCfg(parsedDraft.cfg)}
            >
              <Play size={11} aria-hidden="true" />
              <span>{isLoading ? "Sweeping..." : "Run Sweep"}</span>
            </button>
          </div>
        </div>
        {parsedDraft.errors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {parsedDraft.errors.join(" · ")}
          </div>
        ) : null}
      </div>

      {/* Status & Export Strip */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">{sweepId ?? "PENDING"}</span>
          <span>
            {rows.length} rows (B0 & B3 across {storedCfg.tolerances.length} tolerances)
          </span>
          <label className="wb-field">
            <input
              type="checkbox"
              checked={showExactRaw}
              onChange={(e) => setShowExactRaw(e.target.checked)}
            />
            <span>Show unrounded floats</span>
          </label>
          <button
            type="button"
            className="wb-btn"
            disabled={rows.length === 0}
            onClick={() =>
              downloadCsv(
                `dconn_timing_sweep_n${storedCfg.node_count}_j${storedCfg.timing_jitter}.csv`,
                rows as unknown as Record<string, unknown>[],
              )
            }
          >
            <Download size={11} aria-hidden="true" />
            <span>CSV (Unrounded)</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={!sweepQuery.data}
            onClick={() => sweepQuery.data && downloadJson("dconn_timing_sweep.json", sweepQuery.data)}
          >
            <Download size={11} aria-hidden="true" />
            <span>JSON</span>
          </button>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} aria-hidden="true" />{" "}
            {isCustomMode
              ? "Evaluator Sweep Output (POST /api/v1/custom-topologies/timing-sweeps)"
              : "Evaluator Sweep Output (POST /api/v1/timing/sweeps)"}
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {queryError ? (
          <div className="wb-state-banner is-error" role="alert">
            Timing sweep failed: {queryError.message}
          </div>
        ) : isLoading ? (
          <div className="wb-state-banner" role="status">
            Running tolerance sweep across δ values...
          </div>
        ) : null}

        {sweepSummary ? (
          <div className="wb-id-collision-kpis">
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Evaluated δ Values</span>
              <span className="wb-id-kpi-val mono">{sweepSummary.tolerancesCount}</span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Peak B3 Exact F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepSummary.peakExact)}</span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Peak B3 Approx F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepSummary.peakApprox)}</span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Peak B3 Direct F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepSummary.peakDirectB3)}</span>
            </div>
          </div>
        ) : null}

        <div className="wb-exp-charts-grid">
          <MultiLineChart
            title={`Timing Tolerance δ vs Correlation F1 (N=${storedCfg.node_count}, Jitter=${storedCfg.timing_jitter})`}
            subtitle="Evaluated via dconn.experiments timing-sweep engine across B0 & B3"
            series={toleranceLineSeries}
            xAxisLabel="Timing Tolerance δ (sim units)"
            yMax={1.0}
          />
          <GroupedBarChart
            title="B3 Exact vs Approximate Matching Across Tolerances δ"
            subtitle="Approximate matching compares inter-transmission intervals rather than start times"
            items={exactVsApproxBars}
            maxValue={1.0}
          />
        </div>

        <div className="wb-table-frame">
          <table className="wb-research-table">
            <thead>
              <tr>
                <th className="wb-sticky-col">Scenario</th>
                <th>Tolerance δ</th>
                <th>Direct F1</th>
                <th>Exact Traffic F1</th>
                <th>Approx. Traffic F1</th>
                <th>Approx. Precision</th>
                <th>Approx. Recall</th>
              </tr>
            </thead>
            <tbody>
              {!isLoading && rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="mono wb-empty-table-cell">
                    No timing sweep results yet. Adjust parameters and run sweep.
                  </td>
                </tr>
              ) : (
                rows.map((r, i) => (
                  <tr key={`${r.scenario}-${r.timing_tolerance}-${i}`}>
                    <td className="mono wb-sticky-col">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.timing_tolerance}</td>
                    <td className="mono num" title={String(r.direct_f1)}>
                      {fmt(r.direct_f1)}
                    </td>
                    <td className="mono num" title={String(r.exact_f1)}>
                      {fmt(r.exact_f1)}
                    </td>
                    <td
                      className={`mono num ${r.approximate_f1 > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                      title={String(r.approximate_f1)}
                    >
                      {fmt(r.approximate_f1)}
                    </td>
                    <td className="mono num" title={String(r.approximate_precision)}>
                      {fmt(r.approximate_precision)}
                    </td>
                    <td className="mono num" title={String(r.approximate_recall)}>
                      {fmt(r.approximate_recall)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
