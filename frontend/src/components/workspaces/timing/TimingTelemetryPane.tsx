import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Clock, Download, Eye, Play, Search, ShieldAlert } from "lucide-react";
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
import { GroupedBarChart } from "../../charts/ResearchCharts";

function buildHistogram(
  values: number[],
  bucketCount = 6,
): { label: string; count: number }[] {
  if (values.length === 0) return [];
  const minVal = Math.min(...values);
  const maxVal = Math.max(...values);
  if (Math.abs(maxVal - minVal) < 1e-9) {
    return [{ label: minVal.toFixed(2), count: values.length }];
  }
  const step = (maxVal - minVal) / bucketCount;
  const bins = Array.from({ length: bucketCount }, (_, i) => ({
    lo: minVal + i * step,
    hi: minVal + (i + 1) * step,
    count: 0,
  }));
  for (const v of values) {
    const rawIdx = Math.floor((v - minVal) / step);
    const idx = Math.min(bucketCount - 1, Math.max(0, rawIdx));
    bins[idx].count += 1;
  }
  return bins.map((b) => ({
    label: `${b.lo.toFixed(2)}..${b.hi.toFixed(2)}`,
    count: b.count,
  }));
}

export function TimingTelemetryPane() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const storedCfg = useWorkbenchStore((s) => s.identityConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setIdentityConfig);
  const replaySpeed = useWorkbenchStore((s) => s.speed);

  const [draft, setDraft] = useState<IdentityInvestigationConfig>(storedCfg);
  const [epochsRaw, setEpochsRaw] = useState(storedCfg.epochs.join(", "));
  const [search, setSearch] = useState("");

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
    const bins = buildHistogram(txTimestamps, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "tx_cnt", label: "TX Events", value: b.count, color: "#5b82a6" }],
    }));
  }, [txTimestamps]);

  const intHistItems = useMemo(() => {
    const bins = buildHistogram(intervals, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "int_cnt", label: "Intervals (Δt)", value: b.count, color: "#4a9a7e" }],
    }));
  }, [intervals]);

  const latencyHistItems = useMemo(() => {
    if (!evalSim) return [];
    const latencies = evalSim.nodes
      .filter((n) => n.id !== 0 && n.delivery_time !== null)
      .map((n) => n.delivery_time as number);
    const bins = buildHistogram(latencies, 6);
    return bins.map((b) => ({
      label: b.label,
      values: [{ key: "deliv_cnt", label: "Delivered Nodes", value: b.count, color: "#c7934b" }],
    }));
  }, [evalSim]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return signatureRows;
    return signatureRows.filter((r) =>
      `${r.epoch} ${r.visible_id} ${r.ttl_sequence.join(",")}`.toLowerCase().includes(q),
    );
  }, [signatureRows, search]);

  return (
    <div className="wb-exp-content">
      {/* Parameter Strip */}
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
              style={{ width: 108 }}
              value={epochsRaw}
              onChange={(e) => setEpochsRaw(e.target.value)}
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
              onChange={(e) => setDraft({ ...draft, transmission_delay: Number(e.target.value) })}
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
          <button
            type="button"
            className="wb-btn is-primary"
            disabled={errors.length > 0 || invQuery.isLoading}
            onClick={applyConfig}
          >
            <Play size={11} />
            <span>Analyze Timing</span>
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
            <Download size={11} />
            <span>CSV</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={!inv}
            onClick={() => inv && downloadJson("dconn_timing_investigation.json", inv)}
          >
            <Download size={11} />
            <span>JSON</span>
          </button>
        </div>
        {errors.length > 0 ? (
          <div className="wb-inline-error mono">{errors.join(" · ")}</div>
        ) : null}
      </div>

      {/* Explicit 4-Concept Timing Distinction Strip */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left" style={{ gap: 12 }}>
          <span>
            <Clock size={11} style={{ marginRight: 4, verticalAlign: "middle" }} />
            <strong>SimPy Time:</strong> Abstract discrete-event units (NOT physical BLE timing)
          </span>
          <span>
            <strong>Base Delay:</strong> {storedCfg.transmission_delay}
          </span>
          <span>
            <strong>Configured Jitter:</strong> ±{storedCfg.timing_jitter}
          </span>
          <span>
            <strong>Recorded Events:</strong> {txTimestamps.length}
          </span>
          <span>
            <strong>UI Replay Speed:</strong> {replaySpeed}x (visual only)
          </span>
        </div>
        <div className="wb-exp-status-right">
          {isObserver ? (
            <span className="wb-prov-badge is-obs">
              <Eye size={11} /> Observer Timestamps & Intervals Only
            </span>
          ) : (
            <span className="wb-prov-badge is-eval">
              <ShieldAlert size={11} /> Evaluator Latency Included
            </span>
          )}
        </div>
      </div>

      <div className="wb-exp-scroll">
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
          <div className="wb-field" style={{ flex: 1, maxWidth: 300 }}>
            <Search size={12} />
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Filter visible_id, epoch, or TTL sequence..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <span className="mono" style={{ fontSize: 10.5, color: "#9aa3b2" }}>
            Showing {filteredRows.length} / {signatureRows.length} sender-epoch signatures
          </span>
        </div>

        <div className="wb-table-frame">
          <table className="wb-research-table">
            <thead>
              <tr>
                <th>Epoch</th>
                <th>Visible Sender ID</th>
                <th>TX Count</th>
                <th>Recorded Timestamps (exact)</th>
                <th>Inter-TX Intervals (Δt)</th>
                <th>TTL Sequence</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.slice(0, 200).map((r, i) => (
                <tr key={`${r.epoch}-${r.visible_id}-${i}`}>
                  <td className="mono num">{r.epoch}</td>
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
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
