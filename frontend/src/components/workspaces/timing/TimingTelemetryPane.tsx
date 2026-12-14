import { useCallback, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Clock, Download, Eye, Play, Search, ShieldAlert } from "lucide-react";
import {
  createCustomTopologyInvestigation,
  createIdentityInvestigation,
  createSimulation,
  fetchIdentityInvestigation,
  fetchSimulation,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  EvaluatorSimulationResponse,
  IdentityInvestigationConfig,
  ObserverSimulationResponse,
  ScenarioCode,
  ScopedCustomSimulationSummary,
} from "../../../types/api";
import { CustomSimulationSelectorBar } from "../custom/CustomSimulationSelectorBar";
import { SCENARIO_LABELS } from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { parseIntList, validateInvestigationConfig } from "../../../utils/validation";
import {
  STUDIO_CHART_COLORS,
  buildNumericHistogram,
  formatMetric4,
  paginateRows,
} from "../../../utils/workspaceHelpers";
import { GroupedBarChart } from "../../charts/ResearchCharts";

export function TimingTelemetryPane() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const storedCfg = useWorkbenchStore((s) => s.identityConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setIdentityConfig);
  const replaySpeed = useWorkbenchStore((s) => s.speed);
  const analysisSourceMode = useWorkbenchStore((s) => s.analysisSourceMode);
  const selectedCustomRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const isCustomMode = analysisSourceMode === "custom";
  const lastSyncedRunRef = useRef<string | null>(null);

  const [customScope, setCustomScope] = useState<"single_run" | "multi_epoch">("single_run");
  const [draft, setDraft] = useState<IdentityInvestigationConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState(storedCfg.epochs.join(", "));
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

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
      setPage(1);
    },
    [setStoredCfg, storedCfg],
  );

  const isObserver = perspective === "observer";
  const parsedEpochs = useMemo(() => parseIntList(epochsRaw), [epochsRaw]);
  const errors = useMemo(() => {
    if (parsedEpochs === null) return ["Epochs must be comma-separated integers."];
    return validateInvestigationConfig({ ...draft, epochs: parsedEpochs });
  }, [draft, parsedEpochs]);

  const useMultiEpochInv = !isCustomMode || customScope === "multi_epoch";

  // 1. Multi-epoch investigation (standard mesh OR custom multi-epoch when selected)
  const createInvQuery = useQuery({
    queryKey: isCustomMode
      ? ["timing-tel-custom-inv-create", selectedCustomRunId, storedCfg]
      : ["timing-tel-inv-create", storedCfg],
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
    enabled: useMultiEpochInv && (!isCustomMode || Boolean(selectedCustomRunId)),
    staleTime: Infinity,
  });

  const invId = createInvQuery.data?.investigation_id;
  const invQuery = useQuery({
    queryKey: ["timing-tel-inv-view", invId, perspective],
    queryFn: () => fetchIdentityInvestigation(invId as string, perspective),
    enabled: useMultiEpochInv && Boolean(invId),
    staleTime: Infinity,
  });

  // 2. Single-run simulation fetch (in Custom single_run mode for BOTH Observer & Evaluator; in standard/multi mode ONLY Evaluator latency)
  const simConfig = useMemo(
    () => ({
      scenario: storedCfg.scenario,
      node_count: storedCfg.node_count,
      seed: storedCfg.seed,
      epoch: storedCfg.epochs[0] ?? 0,
      ttl: storedCfg.ttl,
      transmission_delay: storedCfg.transmission_delay,
      timing_jitter: storedCfg.timing_jitter,
      extra_edge_probability: 0.15,
    }),
    [storedCfg],
  );

  const createSimQuery = useQuery({
    queryKey: ["timing-tel-sim-create", simConfig],
    queryFn: () => createSimulation(simConfig),
    enabled: !isCustomMode && !isObserver,
    staleTime: Infinity,
  });

  const simRunId = isCustomMode ? selectedCustomRunId : createSimQuery.data?.run_id;
  const simViewQuery = useQuery({
    queryKey: ["timing-tel-sim-view", simRunId, perspective],
    queryFn: () => fetchSimulation(simRunId as string, perspective),
    enabled: Boolean(simRunId) && (isCustomMode || !isObserver),
    staleTime: Infinity,
  });

  const applyConfig = () => {
    if (errors.length > 0 || !parsedEpochs) return;
    setPage(1);
    setStoredCfg({ ...draft, epochs: parsedEpochs });
  };

  const inv = useMultiEpochInv ? invQuery.data : undefined;
  const evalSim =
    !isObserver && simViewQuery.data && simViewQuery.data.perspective !== "observer"
      ? (simViewQuery.data as EvaluatorSimulationResponse)
      : null;

  const { txTimestamps, intervals, signatureRows } = useMemo(() => {
    const tsList: number[] = [];
    const intList: number[] = [];
    const rows: {
      epoch: number;
      visible_id: string;
      tx_count: number;
      timestamps: number[];
      intervals: number[];
      ttl_sequence: number[];
    }[] = [];

    if (isCustomMode && customScope === "single_run" && simViewQuery.data) {
      const sim = simViewQuery.data;
      const runEpoch = sim.config.epoch;
      const grouped = new Map<string, { time: number; ttl: number }[]>();
      if (sim.perspective === "observer") {
        const obsSim = sim as ObserverSimulationResponse;
        for (const ev of obsSim.transmissions) {
          tsList.push(ev.time);
          const list = grouped.get(ev.sender_visible) ?? [];
          list.push({ time: Math.round(ev.time * 1e6) / 1e6, ttl: ev.ttl });
          grouped.set(ev.sender_visible, list);
        }
      } else {
        const evSim = sim as EvaluatorSimulationResponse;
        for (const ev of evSim.transmissions) {
          tsList.push(ev.time);
          const list = grouped.get(ev.sender_visible) ?? [];
          list.push({ time: Math.round(ev.time * 1e6) / 1e6, ttl: ev.ttl });
          grouped.set(ev.sender_visible, list);
        }
      }
      for (const visible_id of Array.from(grouped.keys()).sort()) {
        const ordered = grouped.get(visible_id)!.sort((a, b) => a.time - b.time);
        const timestamps = ordered.map((x) => x.time);
        const ttl_sequence = ordered.map((x) => x.ttl);
        const itemIntervals: number[] = [];
        for (let i = 1; i < timestamps.length; i += 1) {
          itemIntervals.push(Math.round((timestamps[i] - timestamps[i - 1]) * 1e6) / 1e6);
        }
        intList.push(...itemIntervals);
        rows.push({
          epoch: runEpoch,
          visible_id,
          tx_count: ordered.length,
          timestamps,
          intervals: itemIntervals,
          ttl_sequence,
        });
      }
      return { txTimestamps: tsList, intervals: intList, signatureRows: rows };
    }

    if (!inv) return { txTimestamps: [], intervals: [], signatureRows: [] };

    for (const ep of inv.epochs) {
      for (const ev of ep.observed_events) {
        tsList.push(ev.time);
      }
      for (const sig of ep.signatures) {
        intList.push(...sig.intervals);
        rows.push({
          epoch: ep.epoch,
          visible_id: sig.visible_id,
          tx_count: sig.tx_count,
          timestamps: sig.timestamps,
          intervals: sig.intervals,
          ttl_sequence: sig.ttl_sequence,
        });
      }
    }
    return { txTimestamps: tsList, intervals: intList, signatureRows: rows };
  }, [isCustomMode, customScope, simViewQuery.data, inv]);

  const txHistItems = useMemo(() => {
    const bins = buildNumericHistogram(txTimestamps, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "tx_cnt", label: "TX Events", value: b.count, color: STUDIO_CHART_COLORS.blue }],
    }));
  }, [txTimestamps]);

  const intHistItems = useMemo(() => {
    const bins = buildNumericHistogram(intervals, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "int_cnt", label: "Intervals (Δt)", value: b.count, color: STUDIO_CHART_COLORS.teal }],
    }));
  }, [intervals]);

  const latencyHistItems = useMemo(() => {
    if (!evalSim) return [];
    const sourceId = evalSim.source_id ?? 0;
    const latencies = evalSim.nodes
      .filter((n) => n.id !== sourceId && n.delivery_time !== null)
      .map((n) => n.delivery_time as number);
    const bins = buildNumericHistogram(latencies, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "deliv_cnt", label: "Delivered Nodes", value: b.count, color: STUDIO_CHART_COLORS.amber }],
    }));
  }, [evalSim]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return signatureRows;
    return signatureRows.filter((r) =>
      `${r.epoch} ${r.visible_id} ${r.ttl_sequence.join(",")}`.toLowerCase().includes(q),
    );
  }, [signatureRows, search]);

  const pagination = useMemo(
    () => paginateRows(filteredRows, page, pageSize),
    [filteredRows, page, pageSize],
  );

  const nonZeroIntervals = useMemo(
    () => intervals.filter((v) => Math.abs(v) > 1e-9).length,
    [intervals],
  );

  const isLoading =
    (useMultiEpochInv && (createInvQuery.isLoading || invQuery.isLoading)) ||
    ((isCustomMode || !isObserver) && simViewQuery.isLoading);
  const queryError = ((useMultiEpochInv ? createInvQuery.error ?? invQuery.error : null) ??
    (!isCustomMode && !isObserver ? createSimQuery.error : null) ??
    (isCustomMode || !isObserver ? simViewQuery.error : null)) as Error | null;

  return (
    <div className="wb-exp-content">
      <CustomSimulationSelectorBar
        requirementNote={
          customScope === "single_run"
            ? "Single-run mode uses exact transmission events from the selected csim_* run (single burst may report 0 Δt intervals)."
            : "Multi-epoch timing runs ≥ 2 epochs on the exact selected custom topology."
        }
        onSelectRunMeta={handleSelectCustomRunMeta}
      />

      {/* Grouped Parameter Strip */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          {isCustomMode ? (
            <div className="wb-ttl-config-group">
              <span className="wb-ttl-group-tag">Custom Scope</span>
              <div className="wb-pill-toggle-group" role="group" aria-label="Custom timing scope">
                <button
                  type="button"
                  className={`wb-btn ${customScope === "single_run" ? "is-active" : ""}`}
                  onClick={() => setCustomScope("single_run")}
                >
                  Single-Run Events
                </button>
                <button
                  type="button"
                  className={`wb-btn ${customScope === "multi_epoch" ? "is-active" : ""}`}
                  onClick={() => setCustomScope("multi_epoch")}
                >
                  Multi-Epoch (≥2 Epochs)
                </button>
              </div>
            </div>
          ) : null}

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Topology</span>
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
                style={{ width: 56 }}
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
                style={{ width: 56 }}
                value={draft.seed}
                onChange={(e) => setDraft({ ...draft, seed: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Timing</span>
            <label className="wb-field">
              <span>Epochs</span>
              <input
                type="text"
                className="wb-input mono"
                style={{ width: 100 }}
                value={epochsRaw}
                onChange={(e) => setEpochsRaw(e.target.value)}
              />
            </label>
            <label className="wb-field">
              <span>Delay</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 56 }}
                min={0}
                step={0.1}
                value={draft.transmission_delay}
                onChange={(e) => setDraft({ ...draft, transmission_delay: Number(e.target.value) })}
              />
            </label>
            <label className="wb-field">
              <span>Jitter</span>
              <input
                type="number"
                className="wb-input mono"
                style={{ width: 56 }}
                min={0}
                step={0.05}
                value={draft.timing_jitter}
                onChange={(e) => setDraft({ ...draft, timing_jitter: Number(e.target.value) })}
              />
            </label>
          </div>

          <div className="wb-ttl-config-actions">
            <button
              type="button"
              className="wb-btn is-primary"
              disabled={errors.length > 0 || isLoading}
              onClick={applyConfig}
            >
              <Play size={11} aria-hidden="true" />
              <span>{isLoading ? "Running..." : "Analyze Timing"}</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={filteredRows.length === 0}
              onClick={() =>
                downloadCsv(
                  `dconn_timing_signatures_${storedCfg.scenario}_n${storedCfg.node_count}.csv`,
                  filteredRows.map((r) => ({
                    epoch: r.epoch,
                    visible_id: r.visible_id,
                    tx_count: r.tx_count,
                    ttl_sequence: r.ttl_sequence.join(";"),
                    timestamps: r.timestamps.join(";"),
                    intervals: r.intervals.join(";"),
                  })),
                )
              }
            >
              <Download size={11} aria-hidden="true" />
              <span>CSV</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={!inv}
              onClick={() => inv && downloadJson("dconn_timing_investigation.json", inv)}
            >
              <Download size={11} aria-hidden="true" />
              <span>JSON</span>
            </button>
          </div>
        </div>
        {errors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {errors.join(" · ")}
          </div>
        ) : null}
      </div>

      {/* Explicit Timing Concept Distinction Strip */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left" style={{ gap: 10 }}>
          <span>
            <Clock size={11} style={{ marginRight: 4, verticalAlign: "middle" }} aria-hidden="true" />
            <strong>SimPy Time:</strong> Abstract discrete-event units (NOT physical BLE timing)
          </span>
          <span>
            <strong>Base Delay:</strong> {storedCfg.transmission_delay}
          </span>
          <span>
            <strong>Jitter:</strong> ±{storedCfg.timing_jitter}
          </span>
          <span>
            <strong>UI Speed:</strong> {replaySpeed}x (playback only)
          </span>
        </div>
        <div className="wb-exp-status-right">
          {isObserver ? (
            <span className="wb-prov-badge is-obs">
              <Eye size={11} aria-hidden="true" /> Observer Timestamps & Intervals Only
            </span>
          ) : (
            <span className="wb-prov-badge is-eval">
              <ShieldAlert size={11} aria-hidden="true" /> Evaluator Latency Included
            </span>
          )}
        </div>
      </div>

      <div className="wb-exp-scroll">
        {queryError ? (
          <div className="wb-state-banner is-error" role="alert">
            Timing telemetry request failed: {queryError.message}
          </div>
        ) : isLoading ? (
          <div className="wb-state-banner" role="status">
            Running discrete-event timing telemetry simulation...
          </div>
        ) : null}

        {/* Telemetry Summary KPI Tiles */}
        <div className="wb-id-collision-kpis">
          <div className="wb-id-kpi-tile">
            <span className="wb-id-kpi-label">Observed TX Events</span>
            <span className="wb-id-kpi-val mono">{txTimestamps.length}</span>
          </div>
          <div className="wb-id-kpi-tile">
            <span className="wb-id-kpi-label">Sender-Epoch Sigs</span>
            <span className="wb-id-kpi-val mono">{signatureRows.length}</span>
          </div>
          <div className="wb-id-kpi-tile">
            <span className="wb-id-kpi-label">Non-Zero Δt / Total</span>
            <span className="wb-id-kpi-val mono">
              {nonZeroIntervals} / {intervals.length}
            </span>
          </div>
          <div className="wb-id-kpi-tile">
            <span className="wb-id-kpi-label">
              {isObserver ? "Eval Mean Latency" : `Eval Mean Latency (Ep ${simConfig.epoch})`}
            </span>
            <span className="wb-id-kpi-val mono">
              {isObserver
                ? "Withheld (Observer)"
                : formatMetric4(evalSim?.latency_stats.mean_latency)}
            </span>
          </div>
        </div>

        {/* Charts Row: Timestamps + Intervals + Evaluator Delivery Latency */}
        <div className="wb-exp-charts-grid">
          <GroupedBarChart
            title="Recorded Transmission Timestamp Distribution"
            subtitle={`Bin counts across simulation time units (${txTimestamps.length} events, ${storedCfg.epochs.length} epochs)`}
            items={txHistItems}
            maxValue={Math.max(1, ...txHistItems.map((x) => x.values[0].value ?? 0))}
          />

          <GroupedBarChart
            title="Inter-Transmission Interval Distribution (Δt)"
            subtitle="Single-burst nodes record Δt = 0.0 when forwarding happens at one simulation timestamp"
            items={intHistItems}
            maxValue={Math.max(1, ...intHistItems.map((x) => x.values[0].value ?? 0))}
            emptyMessage="No multi-transmission intervals recorded in single-burst mode."
          />

          {!isObserver && evalSim ? (
            <GroupedBarChart
              title={`Delivery Latency Distribution (Ep ${simConfig.epoch})`}
              subtitle={`Mean=${evalSim.latency_stats.mean_latency?.toFixed(4) ?? "N/A"} · Median=${evalSim.latency_stats.median_latency?.toFixed(4) ?? "N/A"} · P95=${evalSim.latency_stats.p95_latency?.toFixed(4) ?? "N/A"} (sim units)`}
              items={latencyHistItems}
              maxValue={Math.max(1, ...latencyHistItems.map((x) => x.values[0].value ?? 0))}
            />
          ) : (
            <div className="wb-notice-box">
              <strong>Delivery Latency Withheld in Observer Mode:</strong> Per-node receiver
              delivery timestamps and flood latency statistics (<code>mean_latency</code>,{" "}
              <code>median_latency</code>, <code>p95_latency</code>) are internal network evaluator
              measurements and are never fetched under Observer perspective. Switch to{" "}
              <strong>Evaluator Truth</strong> to inspect delivery latency histograms.
            </div>
          )}
        </div>

        {/* Searchable Observed Signature Timing Table */}
        <div className="wb-custom-toolbar">
          <label className="wb-field" style={{ flex: 1, maxWidth: 320 }}>
            <Search size={12} aria-hidden="true" />
            <span className="wb-sr-only">Filter signature table</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Filter visible_id, epoch, or TTL sequence..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </label>
          <span className="mono wb-subtle-meta">
            {pagination.totalRows === 0
              ? `0 / ${signatureRows.length} matching signatures`
              : `Rows ${pagination.startRowDisplay}–${pagination.endRowDisplay} of ${pagination.totalRows} filtered (${signatureRows.length} total)`}
          </span>
        </div>

        <div className="wb-table-frame wb-table-frame-scroll">
          <table className="wb-research-table">
            <thead>
              <tr>
                <th className="wb-sticky-col">Epoch</th>
                <th>Visible Sender ID</th>
                <th>TX Count</th>
                <th>Recorded Timestamps (exact)</th>
                <th>Inter-TX Intervals (Δt)</th>
                <th>TTL Sequence</th>
              </tr>
            </thead>
            <tbody>
              {pagination.pageRows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="mono wb-empty-table-cell">
                    No sender-epoch signatures match &ldquo;{search}&rdquo;.
                  </td>
                </tr>
              ) : (
                pagination.pageRows.map((r, i) => (
                  <tr key={`${r.epoch}-${r.visible_id}-${i}`}>
                    <td className="mono num wb-sticky-col">{r.epoch}</td>
                    <td className="mono" title={r.visible_id}>
                      {r.visible_id}
                    </td>
                    <td className="mono num">{r.tx_count}</td>
                    <td className="mono">[{r.timestamps.join(", ")}]</td>
                    <td className="mono">
                      {r.intervals.length > 0 ? `[${r.intervals.join(", ")}]` : "[]"}
                    </td>
                    <td className="mono">[{r.ttl_sequence.join(", ")}]</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {pagination.totalRows > 0 ? (
          <div className="wb-pagination-bar mono" role="navigation" aria-label="Telemetry table pagination">
            <span className="wb-pagination-info">
              Showing {pagination.startRowDisplay}–{pagination.endRowDisplay} of {pagination.totalRows}
            </span>
            <div className="wb-pagination-controls">
              <label className="wb-field">
                <span>Per page</span>
                <select
                  className="wb-select"
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                >
                  <option value={25}>25</option>
                  <option value={50}>50</option>
                  <option value={100}>100</option>
                  <option value={250}>250</option>
                </select>
              </label>
              <button
                type="button"
                className="wb-btn"
                disabled={pagination.safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Previous telemetry page"
              >
                <ChevronLeft size={12} aria-hidden="true" />
                <span>Prev</span>
              </button>
              <span className="wb-pill">
                Page {pagination.safePage} / {pagination.totalPages}
              </span>
              <button
                type="button"
                className="wb-btn"
                disabled={pagination.safePage >= pagination.totalPages}
                onClick={() => setPage((p) => Math.min(pagination.totalPages, p + 1))}
                aria-label="Next telemetry page"
              >
                <span>Next</span>
                <ChevronRight size={12} aria-hidden="true" />
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
