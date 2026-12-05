import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Database, Download, Search, ShieldAlert } from "lucide-react";
import { fetchAnalyticsSummary, fetchDataset, fetchMetadata } from "../../../api/client";
import type { CorrelationSummaryRow, DatasetKey, ScenarioCode } from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

const DATASET_OPTIONS: { key: DatasetKey; label: string }[] = [
  { key: "correlation_summary", label: "correlation_study_summary.csv" },
  { key: "correlation_seed_means", label: "correlation_study_seed_means.csv" },
  { key: "correlation_transitions", label: "correlation_study_transitions.csv" },
  { key: "graph_summary", label: "graph_reconstruction_study_summary.csv" },
  { key: "graph_runs", label: "graph_reconstruction_study_runs.csv" },
];

export function DataExplorerPane() {
  const [datasetKey, setDatasetKey] = useState<DatasetKey>("correlation_summary");
  const [scenario, setScenario] = useState<"ALL" | ScenarioCode>("ALL");
  const [nodeCount, setNodeCount] = useState<string>("ALL");
  const [seed, setSeed] = useState<string>("ALL");
  const [jitter, setJitter] = useState<string>("ALL");
  const [attack, setAttack] = useState<string>("ALL");
  const [search, setSearch] = useState<string>("");
  const [rawNumbers, setRawNumbers] = useState<boolean>(false);

  const metaQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  const dsQuery = useQuery({
    queryKey: ["data-explorer-ds", datasetKey, scenario, nodeCount, seed, jitter, attack],
    queryFn: () =>
      fetchDataset(datasetKey, {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        seed: seed === "ALL" ? undefined : Number(seed),
        timing_jitter: jitter === "ALL" ? undefined : Number(jitter),
        attack: attack === "ALL" ? undefined : attack,
      }),
    staleTime: Infinity,
  });

  const corrSummaryAllQuery = useQuery({
    queryKey: ["ds-corr-summary-all-for-charts"],
    queryFn: () => fetchDataset<CorrelationSummaryRow>("correlation_summary"),
    staleTime: Infinity,
  });

  const analyticsQuery = useQuery({
    queryKey: ["analytics-summary-explorer", nodeCount],
    queryFn: () =>
      fetchAnalyticsSummary({
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        timing_jitter: 0.0,
      }),
    staleTime: Infinity,
  });

  const columns = dsQuery.data?.columns ?? [];
  const rawRows = dsQuery.data?.rows ?? [];

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rawRows;
    return rawRows.filter((row) =>
      columns.some((c) => String(row[c] ?? "").toLowerCase().includes(q)),
    );
  }, [rawRows, columns, search]);

  // Jitter vs Correlation performance chart data
  const jitterComparisonBars = useMemo(() => {
    const rows = corrSummaryAllQuery.data?.rows ?? [];
    const targetSize = nodeCount === "ALL" ? 50 : Number(nodeCount);
    const sub = rows.filter((r) => r.scenario === (scenario === "ALL" ? "B3" : scenario) && r.node_count === targetSize);
    return [0.0, 0.2].map((j) => {
      const byAtk = (atk: string) =>
        sub.find((r) => r.attack === atk && Math.abs(r.timing_jitter - j) < 1e-9)?.f1_mean ?? null;
      return {
        label: `jitter=${j}`,
        values: [
          { key: "direct", label: "Direct F1", value: byAtk("direct"), color: "#b85c5c" },
          { key: "exact", label: "Exact Traffic F1", value: byAtk("exact_traffic"), color: "#5b82a6" },
          {
            key: "approx",
            label: "Approx Traffic F1",
            value: byAtk("approximate_traffic"),
            color: "#4a9a7e",
          },
        ],
      };
    });
  }, [corrSummaryAllQuery.data, nodeCount, scenario]);

  const scalingLines = useMemo(() => {
    const rows = corrSummaryAllQuery.data?.rows ?? [];
    const sc = scenario === "ALL" ? "B1" : scenario;
    const sub = rows.filter((r) => r.scenario === sc);
    const defs = [
      { key: "direct0", label: "Direct (j=0.0)", atk: "direct", j: 0.0, color: "#b85c5c" },
      { key: "exact0", label: "Exact (j=0.0)", atk: "exact_traffic", j: 0.0, color: "#5b82a6" },
      {
        key: "exact02",
        label: "Exact (j=0.2)",
        atk: "exact_traffic",
        j: 0.2,
        color: "#c7934b",
        dashed: true,
      },
      {
        key: "approx02",
        label: "Approx (j=0.2)",
        atk: "approximate_traffic",
        j: 0.2,
        color: "#4a9a7e",
      },
    ];
    return defs.map((d) => ({
      key: d.key,
      label: d.label,
      color: d.color,
      dashed: d.dashed,
      points: sub
        .filter((r) => r.attack === d.atk && Math.abs(r.timing_jitter - d.j) < 1e-9)
        .sort((a, b) => a.node_count - b.node_count)
        .map((r) => ({ x: r.node_count, xLabel: `${r.node_count}N`, y: r.f1_mean })),
    }));
  }, [corrSummaryAllQuery.data, scenario]);

  const formatCell = (val: unknown): string => {
    if (val === null || val === undefined) return "";
    if (typeof val === "number") {
      if (Number.isInteger(val)) return String(val);
      return rawNumbers ? String(val) : val.toFixed(6);
    }
    return String(val);
  };

  const meta = metaQuery.data;

  return (
    <div className="wb-exp-content">
      {/* Multi-Filter Data Explorer Toolbar */}
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <label className="wb-field">
            <Database size={11} />
            <span>Dataset</span>
            <select
              className="wb-select"
              value={datasetKey}
              onChange={(e) => setDatasetKey(e.target.value as DatasetKey)}
            >
              {DATASET_OPTIONS.map((d) => (
                <option key={d.key} value={d.key}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Scenario</span>
            <select
              className="wb-select"
              value={scenario}
              onChange={(e) => setScenario(e.target.value as "ALL" | ScenarioCode)}
            >
              <option value="ALL">All</option>
              {(meta?.scenarios ?? ["B0", "B1", "B2", "B3"]).map((sc) => (
                <option key={sc} value={sc}>
                  {sc}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Nodes</span>
            <select
              className="wb-select"
              value={nodeCount}
              onChange={(e) => setNodeCount(e.target.value)}
            >
              <option value="ALL">All</option>
              {(meta?.node_counts ?? [10, 50, 100]).map((n) => (
                <option key={n} value={String(n)}>
                  {n}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Seed</span>
            <select
              className="wb-select"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            >
              <option value="ALL">All</option>
              {(meta?.seeds ?? [11, 22, 33, 44, 55]).map((s) => (
                <option key={s} value={String(s)}>
                  {s}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Jitter</span>
            <select
              className="wb-select"
              value={jitter}
              onChange={(e) => setJitter(e.target.value)}
            >
              <option value="ALL">All</option>
              {(meta?.timing_jitters ?? [0.0, 0.2]).map((j) => (
                <option key={j} value={String(j)}>
                  {j}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Attack</span>
            <select
              className="wb-select"
              value={attack}
              onChange={(e) => setAttack(e.target.value)}
            >
              <option value="ALL">All</option>
              {(meta?.all_attacks ?? ["direct", "exact_traffic", "approximate_traffic", "announcement_only"]).map(
                (a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ),
              )}
            </select>
          </label>
        </div>

        <div className="wb-id-subbar">
          <div className="wb-field" style={{ flex: 1, maxWidth: 280 }}>
            <Search size={12} />
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Search across table rows..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <label className="wb-field">
            <input
              type="checkbox"
              checked={rawNumbers}
              onChange={(e) => setRawNumbers(e.target.checked)}
            />
            <span>Display full IEEE float precision</span>
          </label>

          <button
            type="button"
            className="wb-btn"
            disabled={filteredRows.length === 0}
            onClick={() => downloadCsv(`${datasetKey}_filtered.csv`, filteredRows, columns)}
          >
            <Download size={11} />
            <span>Export CSV (Unrounded)</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={filteredRows.length === 0}
            onClick={() =>
              downloadJson(`${datasetKey}_filtered.json`, {
                dataset_key: datasetKey,
                filename: dsQuery.data?.filename,
                row_count: filteredRows.length,
                rows: filteredRows,
              })
            }
          >
            <Download size={11} />
            <span>Export JSON (Unrounded)</span>
          </button>
        </div>
      </div>

      {/* Status Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">results/{dsQuery.data?.filename ?? "..."}</span>
          <span>
            Showing {filteredRows.length} / {dsQuery.data?.total_rows ?? 0} canonical records
            {analyticsQuery.data
              ? ` · ${analyticsQuery.data.timing_deltas.length} jitter delta rows`
              : ""}
          </span>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} /> Read-Only Canonical CSV Archive · Unrounded Exports
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        <div className="wb-exp-charts-grid">
          <GroupedBarChart
            title={`Jitter vs Correlation Performance (${scenario === "ALL" ? "B3" : scenario}, N=${nodeCount === "ALL" ? "50" : nodeCount})`}
            subtitle="Jitter sharply reduces Exact matching while Approximate drops absolute start times"
            items={jitterComparisonBars}
            maxValue={1.0}
          />
          <MultiLineChart
            title={`Node-Count Scaling Curves (${scenario === "ALL" ? "B1" : scenario})`}
            subtitle="Identity Correlation Mean F1 across 10, 50, and 100 mesh nodes"
            series={scalingLines}
            xAxisLabel="Network Size (Nodes)"
            yMax={1.0}
          />
        </div>

        <div className="wb-table-frame">
          <table className="wb-research-table">
            <thead>
              <tr>
                {columns.map((col) => (
                  <th key={col}>{col}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filteredRows.slice(0, 300).map((row, idx) => (
                <tr key={idx}>
                  {columns.map((col) => {
                    const raw = row[col];
                    const isNum = typeof raw === "number";
                    return (
                      <td
                        key={col}
                        className={`mono ${isNum ? "num" : ""}`}
                        title={raw === null || raw === undefined ? "" : String(raw)}
                      >
                        {formatCell(raw)}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={Math.max(1, columns.length)} className="mono" style={{ color: "#707989" }}>
                    No rows match the active dataset filters.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
