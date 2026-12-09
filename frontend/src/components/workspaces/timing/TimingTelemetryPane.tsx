import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Clock, Download, Eye, Play, Search, ShieldAlert } from "lucide-react";
import {
  createIdentityInvestigation,
  createSimulation,
  fetchIdentityInvestigation,
  fetchSimulation,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  EvaluatorSimulationResponse,
  IdentityInvestigationConfig,
  ScenarioCode,
} from "../../../types/api";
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

  const [draft, setDraft] = useState<IdentityInvestigationConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState(storedCfg.epochs.join(", "));
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

  const isObserver = perspective === "observer";
  const parsedEpochs = useMemo(() => parseIntList(epochsRaw), [epochsRaw]);
  const errors = useMemo(() => {
    if (parsedEpochs === null) return ["Epochs must be comma-separated integers."];
    return validateInvestigationConfig({ ...draft, epochs: parsedEpochs });
  }, [draft, parsedEpochs]);

  // 1. Multi-epoch identity investigation -> gives recorded timestamps + inter-tx intervals (Observer & Evaluator)
  const createInvQuery = useQuery({
    queryKey: ["timing-tel-inv-create", storedCfg],
    queryFn: () => createIdentityInvestigation(storedCfg),
    staleTime: Infinity,
  });

  const invId = createInvQuery.data?.investigation_id;
  const invQuery = useQuery({
    queryKey: ["timing-tel-inv-view", invId, perspective],
    queryFn: () => fetchIdentityInvestigation(invId as string, perspective),
    enabled: Boolean(invId),
    staleTime: Infinity,
  });

  // 2. Evaluator-only simulation latency distribution (NEVER fetched when perspective === "observer")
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
    enabled: !isObserver,
    staleTime: Infinity,
  });

  const simRunId = createSimQuery.data?.run_id;
  const evalSimQuery = useQuery({
    queryKey: ["timing-tel-sim-eval", simRunId, perspective],
    queryFn: () => fetchSimulation(simRunId as string, perspective),
    enabled: !isObserver && Boolean(simRunId),
    staleTime: Infinity,
  });

  const applyConfig = () => {
    if (errors.length > 0 || !parsedEpochs) return;
    setPage(1);
    setStoredCfg({ ...draft, epochs: parsedEpochs });
  };

  const inv = invQuery.data;
  const evalSim =
    !isObserver && evalSimQuery.data && evalSimQuery.data.perspective !== "observer"
      ? (evalSimQuery.data as EvaluatorSimulationResponse)
      : null;

  const { txTimestamps, intervals, signatureRows } = useMemo(() => {
    if (!inv) return { txTimestamps: [], intervals: [], signatureRows: [] };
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
  }, [inv]);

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
    const latencies = evalSim.nodes
      .filter((n) => n.id !== 0 && n.delivery_time !== null)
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

  const isLoading = createInvQuery.isLoading || invQuery.isLoading || (!isObserver && evalSimQuery.isLoading);
  const queryError = (createInvQuery.error ?? invQuery.error ?? (!isObserver ? createSimQuery.error ?? evalSimQuery.error : null)) as Error | null;

  return (
    <div className="wb-exp-content">
      {/* Grouped Parameter Strip */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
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
