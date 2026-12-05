import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Play, ShieldAlert } from "lucide-react";
import { createTimingSweep, fetchTimingSweep } from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type { TimingSweepConfig } from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import {
  parseFloatList,
  parseIntList,
  validateTimingSweepConfig,
} from "../../../utils/validation";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

export function TimingSweepPane() {
  const storedCfg = useWorkbenchStore((s) => s.timingSweepConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setTimingSweepConfig);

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

  const createSweepQuery = useQuery({
    queryKey: ["timing-sweep-create", storedCfg],
    queryFn: () => createTimingSweep(storedCfg),
    staleTime: Infinity,
  });

  const sweepId = createSweepQuery.data?.sweep_id;

  const sweepQuery = useQuery({
    queryKey: ["timing-sweep-view", sweepId],
    queryFn: () => fetchTimingSweep(sweepId as string),
    enabled: Boolean(sweepId),
    staleTime: Infinity,
  });

  const rows = sweepQuery.data?.rows ?? [];

  const toleranceLineSeries = useMemo(() => {
    const b3Rows = rows.filter((r) => r.scenario === "B3");
    const b0Rows = rows.filter((r) => r.scenario === "B0");
    return [
      {
        key: "b3_approx",
        label: "B3 Approx F1",
        color: "#4a9a7e",
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.approximate_f1,
        })),
      },
      {
        key: "b3_exact",
        label: "B3 Exact F1",
        color: "#5b82a6",
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.exact_f1,
        })),
      },
      {
        key: "b3_direct",
        label: "B3 Direct F1",
        color: "#b85c5c",
        points: b3Rows.map((r) => ({
          x: r.timing_tolerance,
          xLabel: String(r.timing_tolerance),
          y: r.direct_f1,
        })),
      },
      {
        key: "b0_direct",
        label: "B0 Direct F1",
        color: "#c7934b",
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
        { key: "exact", label: "Exact F1", value: r.exact_f1, color: "#5b82a6" },
        { key: "approx", label: "Approx F1", value: r.approximate_f1, color: "#4a9a7e" },
        { key: "approx_r", label: "Approx Recall", value: r.approximate_recall, color: "#c7934b" },
      ],
    }));
  }, [rows]);

  const fmt = (v: number) => (showExactRaw ? String(v) : v.toFixed(4));

  return (
    <div className="wb-exp-content">
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <label className="wb-field">
            <span>Nodes</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              min={2}
              max={500}
              value={nodeCount}
              onChange={(e) => setNodeCount(Number(e.target.value))}
            />
          </label>
          <label className="wb-field">
            <span>Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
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
              value={delay}
              onChange={(e) => setDelay(Number(e.target.value))}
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
              value={jitter}
              onChange={(e) => setJitter(Number(e.target.value))}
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
              value={ttl}
              onChange={(e) => setTtl(Number(e.target.value))}
            />
          </label>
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
            <span>Tolerances δ</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: 210 }}
              value={tolerancesRaw}
              onChange={(e) => setTolerancesRaw(e.target.value)}
            />
          </label>
          <button
            type="button"
            className="wb-btn is-primary"
            disabled={
              parsedDraft.errors.length > 0 ||
              createSweepQuery.isFetching ||
              sweepQuery.isFetching
            }
            onClick={() => parsedDraft.cfg && setStoredCfg(parsedDraft.cfg)}
          >
            <Play size={11} />
            <span>{sweepQuery.isFetching ? "Sweeping..." : "Run Sweep"}</span>
          </button>
        </div>
        {parsedDraft.errors.length > 0 ? (
          <div className="wb-inline-error mono">{parsedDraft.errors.join(" · ")}</div>
        ) : null}
      </div>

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
            <Download size={11} />
            <span>CSV (Unrounded)</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={!sweepQuery.data}
            onClick={() => sweepQuery.data && downloadJson("dconn_timing_sweep.json", sweepQuery.data)}
          >
            <Download size={11} />
            <span>JSON</span>
          </button>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} /> Evaluator Sweep Output (POST /api/v1/timing/sweeps)
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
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
                <th>Scenario</th>
                <th>Tolerance δ</th>
                <th>Direct F1</th>
                <th>Exact Traffic F1</th>
                <th>Approx. Traffic F1</th>
                <th>Approx. Precision</th>
                <th>Approx. Recall</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={`${r.scenario}-${r.timing_tolerance}-${i}`}>
                  <td className="mono">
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
                    className={`mono num ${r.approximate_f1 > 0.5 ? "is-leak-low" : ""}`}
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
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
