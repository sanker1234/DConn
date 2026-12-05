import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Filter, ShieldAlert } from "lucide-react";
import { fetchAnalyticsSummary, fetchDataset, fetchMetadata } from "../../../api/client";
import type {
  CorrelationAttackKind,
  CorrelationSeedMeanRow,
  CorrelationSummaryRow,
  GraphRunRow,
  GraphSummaryRow,
  ScenarioCode,
} from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

type SweepDomain = "correlation" | "graph";
type Granularity = "summary" | "per_seed";

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

export function ParameterSweepPane() {
  const [domain, setDomain] = useState<SweepDomain>("correlation");
  const [granularity, setGranularity] = useState<Granularity>("summary");
  const [scenario, setScenario] = useState<"ALL" | ScenarioCode>("ALL");
  const [nodeCount, setNodeCount] = useState<string>("ALL");
  const [seed, setSeed] = useState<string>("ALL");
  const [jitter, setJitter] = useState<string>("ALL");
  const [attack, setAttack] = useState<"ALL" | CorrelationAttackKind>("ALL");

  const metadataQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  // Automatically switch to per-seed granularity if the user selects a specific seed
  const effectiveGranularity: Granularity = seed !== "ALL" ? "per_seed" : granularity;

  const corrSummaryQuery = useQuery({
    queryKey: ["ds-corr-summary", scenario, nodeCount, jitter, attack],
    enabled: domain === "correlation" && effectiveGranularity === "summary",
    staleTime: Infinity,
    queryFn: () =>
      fetchDataset<CorrelationSummaryRow>("correlation_summary", {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        timing_jitter: jitter === "ALL" ? undefined : Number(jitter),
        attack: attack === "ALL" ? undefined : attack,
      }),
  });

  const corrSeedQuery = useQuery({
    queryKey: ["ds-corr-seeds", scenario, nodeCount, jitter, attack, seed],
    enabled: domain === "correlation" && effectiveGranularity === "per_seed",
    staleTime: Infinity,
    queryFn: () =>
      fetchDataset<CorrelationSeedMeanRow>("correlation_seed_means", {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        timing_jitter: jitter === "ALL" ? undefined : Number(jitter),
        attack: attack === "ALL" ? undefined : attack,
        seed: seed === "ALL" ? undefined : Number(seed),
      }),
  });

  const graphSummaryQuery = useQuery({
    queryKey: ["ds-graph-summary", scenario, nodeCount],
    enabled: domain === "graph" && effectiveGranularity === "summary",
    staleTime: Infinity,
    queryFn: () =>
      fetchDataset<GraphSummaryRow>("graph_summary", {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
      }),
  });

  const graphRunsQuery = useQuery({
    queryKey: ["ds-graph-runs", scenario, nodeCount, seed],
    enabled: domain === "graph" && effectiveGranularity === "per_seed",
    staleTime: Infinity,
    queryFn: () =>
      fetchDataset<GraphRunRow>("graph_runs", {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        seed: seed === "ALL" ? undefined : Number(seed),
      }),
  });

  const analyticsQuery = useQuery({
    queryKey: ["analytics-summary", nodeCount, jitter],
    staleTime: Infinity,
    queryFn: () =>
      fetchAnalyticsSummary({
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        timing_jitter: jitter === "ALL" ? 0.0 : Number(jitter),
      }),
  });

  // Always load full summary dataset once for accurate scaling curve comparison
  const scalingBaselineQuery = useQuery({
    queryKey: ["ds-corr-summary-all-for-charts"],
    staleTime: Infinity,
    queryFn: () => fetchDataset<CorrelationSummaryRow>("correlation_summary"),
  });

  const scalingChartSeries = useMemo(() => {
    const rows = scalingBaselineQuery.data?.rows ?? [];
    const targetScenario: ScenarioCode = scenario === "ALL" ? "B3" : scenario;
    const filtered = rows.filter((r) => r.scenario === targetScenario);
    const configs: {
      key: string;
      label: string;
      attack: CorrelationAttackKind;
      jitter: number;
      color: string;
      dashed?: boolean;
    }[] = [
      {
        key: "direct_0",
        label: "Direct ID (j=0.0)",
        attack: "direct",
        jitter: 0.0,
        color: "#b85c5c",
      },
      {
        key: "exact_0",
        label: "Exact Traffic (j=0.0)",
        attack: "exact_traffic",
        jitter: 0.0,
        color: "#5b82a6",
      },
      {
        key: "exact_02",
        label: "Exact Traffic (j=0.2)",
        attack: "exact_traffic",
        jitter: 0.2,
        color: "#c7934b",
        dashed: true,
      },
      {
        key: "approx_02",
        label: "Approx Traffic (j=0.2)",
        attack: "approximate_traffic",
        jitter: 0.2,
        color: "#4a9a7e",
      },
    ];

    return configs.map((cfg) => ({
      key: cfg.key,
      label: cfg.label,
      color: cfg.color,
      dashed: cfg.dashed,
      points: filtered
        .filter(
          (r) =>
            r.attack === cfg.attack && Math.abs(Number(r.timing_jitter) - cfg.jitter) < 1e-9,
        )
        .sort((a, b) => a.node_count - b.node_count)
        .map((r) => ({
          x: r.node_count,
          xLabel: `${r.node_count}N`,
          y: r.f1_mean,
        })),
    }));
  }, [scalingBaselineQuery.data, scenario]);

  const graphBarItems = useMemo(() => {
    const matrix = analyticsQuery.data?.scenario_matrix ?? [];
    return matrix.map((m) => ({
      label: m.scenario,
      values: [
        { key: "graph_f1", label: "Graph F1", value: m.graph_f1, color: "#c7934b" },
        { key: "graph_j", label: "Graph Jaccard", value: m.graph_jaccard, color: "#5b82a6" },
        {
          key: "approx_f1",
          label: "Approx Corr F1",
          value: m.approximate_traffic_f1,
          color: "#4a9a7e",
        },
        { key: "direct_f1", label: "Direct ID F1", value: m.direct_f1, color: "#b85c5c" },
      ],
    }));
  }, [analyticsQuery.data]);

  const activeRows =
    domain === "correlation"
      ? effectiveGranularity === "summary"
        ? corrSummaryQuery.data?.rows ?? []
        : corrSeedQuery.data?.rows ?? []
      : effectiveGranularity === "summary"
        ? graphSummaryQuery.data?.rows ?? []
        : graphRunsQuery.data?.rows ?? [];

  const activeFilename =
    domain === "correlation"
      ? effectiveGranularity === "summary"
        ? corrSummaryQuery.data?.filename ?? "correlation_study_summary.csv"
        : corrSeedQuery.data?.filename ?? "correlation_study_seed_means.csv"
      : effectiveGranularity === "summary"
        ? graphSummaryQuery.data?.filename ?? "graph_reconstruction_study_summary.csv"
        : graphRunsQuery.data?.filename ?? "graph_reconstruction_study_runs.csv";

  const totalRows =
    domain === "correlation"
      ? effectiveGranularity === "summary"
        ? corrSummaryQuery.data?.total_rows ?? 0
        : corrSeedQuery.data?.total_rows ?? 0
      : effectiveGranularity === "summary"
        ? graphSummaryQuery.data?.total_rows ?? 0
        : graphRunsQuery.data?.total_rows ?? 0;

  const isFetching =
    corrSummaryQuery.isFetching ||
    corrSeedQuery.isFetching ||
    graphSummaryQuery.isFetching ||
    graphRunsQuery.isFetching;

  const meta = metadataQuery.data;

  return (
    <div className="wb-exp-content">
      {/* Parameter Sweep Filter Matrix */}
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <div className="wb-pill-toggle-group" role="group" aria-label="Study Domain">
            <button
              type="button"
              className={`wb-btn ${domain === "correlation" ? "is-active" : ""}`}
              onClick={() => setDomain("correlation")}
            >
              Identity Correlation Sweeps
            </button>
            <button
              type="button"
              className={`wb-btn ${domain === "graph" ? "is-active" : ""}`}
              onClick={() => setDomain("graph")}
            >
              Graph Reconstruction Sweeps
            </button>
          </div>

          <div className="wb-pill-toggle-group" role="group" aria-label="Granularity">
            <button
              type="button"
              className={`wb-btn ${effectiveGranularity === "summary" ? "is-active" : ""}`}
              onClick={() => {
                setSeed("ALL");
                setGranularity("summary");
              }}
            >
              Mean Summary
            </button>
            <button
              type="button"
              className={`wb-btn ${effectiveGranularity === "per_seed" ? "is-active" : ""}`}
              onClick={() => setGranularity("per_seed")}
            >
              Per-Seed Matrix
            </button>
          </div>

          <label className="wb-field">
            <Filter size={11} />
            <span>Scenario</span>
            <select
              className="wb-select"
              value={scenario}
              onChange={(e) => setScenario(e.target.value as "ALL" | ScenarioCode)}
            >
              <option value="ALL">All (B0–B3)</option>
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
              <option value="ALL">All Sizes</option>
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
              <option value="ALL">All Seeds</option>
              {(meta?.seeds ?? [11, 22, 33, 44, 55]).map((s) => (
                <option key={s} value={String(s)}>
                  {s}
                </option>
              ))}
            </select>
          </label>

          {domain === "correlation" ? (
            <>
              <label className="wb-field">
                <span>Jitter</span>
                <select
                  className="wb-select"
                  value={jitter}
                  onChange={(e) => setJitter(e.target.value)}
                >
                  <option value="ALL">All Jitters</option>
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
                  onChange={(e) => setAttack(e.target.value as "ALL" | CorrelationAttackKind)}
                >
                  <option value="ALL">All Attacks</option>
                  <option value="direct">direct</option>
                  <option value="exact_traffic">exact_traffic</option>
                  <option value="approximate_traffic">approximate_traffic</option>
                </select>
              </label>
            </>
          ) : null}

          <button
            type="button"
            className="wb-btn"
            disabled={activeRows.length === 0}
            onClick={() =>
              downloadCsv(
                `dconn_sweep_${activeFilename}`,
                activeRows as unknown as Record<string, unknown>[],
              )
            }
          >
            <Download size={11} />
            <span>CSV</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={activeRows.length === 0}
            onClick={() => downloadJson(`dconn_sweep_${domain}.json`, activeRows)}
          >
            <Download size={11} />
            <span>JSON</span>
          </button>
        </div>
      </div>

      {/* Status & Provenance Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">results/{activeFilename}</span>
          <span>
            Showing {activeRows.length} / {totalRows} rows · {isFetching ? "Querying..." : "Ready"}
          </span>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} /> Canonical Evaluator Study Archive (Read-Only CSV)
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {/* Parameter Sweep Results Table */}
        <div className="wb-table-frame">
          {domain === "correlation" && effectiveGranularity === "summary" ? (
            <table className="wb-research-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={4}>Parameter Matrix</th>
                  <th colSpan={7} className="is-sage">
                    Privacy Leakage: Identity Correlation (Aggregated Across Seeds)
                  </th>
                </tr>
                <tr>
                  <th>Scenario</th>
                  <th>Nodes</th>
                  <th>Jitter</th>
                  <th>Attack</th>
                  <th>Prec. Mean</th>
                  <th>Prec. Std</th>
                  <th>Recall Mean</th>
                  <th>Recall Std</th>
                  <th>F1 Mean</th>
                  <th>F1 Std</th>
                  <th>Seeds</th>
                </tr>
              </thead>
              <tbody>
                {(corrSummaryQuery.data?.rows ?? []).map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${r.timing_jitter}-${r.attack}-${i}`}>
                    <td className="mono">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.timing_jitter}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num" title={String(r.precision_mean)}>
                      {fmt4(r.precision_mean)}
                    </td>
                    <td className="mono num" title={String(r.precision_std)}>
                      {fmt4(r.precision_std)}
                    </td>
                    <td className="mono num" title={String(r.recall_mean)}>
                      {fmt4(r.recall_mean)}
                    </td>
                    <td className="mono num" title={String(r.recall_std)}>
                      {fmt4(r.recall_std)}
                    </td>
                    <td
                      className={`mono num ${r.f1_mean > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                      title={String(r.f1_mean)}
                    >
                      {fmt4(r.f1_mean)}
                    </td>
                    <td className="mono num" title={String(r.f1_std)}>
                      {fmt4(r.f1_std)}
                    </td>
                    <td className="mono num">{r.seed_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {domain === "correlation" && effectiveGranularity === "per_seed" ? (
            <table className="wb-research-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={5}>Parameter Matrix (Per Seed)</th>
                  <th colSpan={4} className="is-sage">
                    Privacy Leakage: Identity Correlation
                  </th>
                </tr>
                <tr>
                  <th>Scenario</th>
                  <th>Nodes</th>
                  <th>Seed</th>
                  <th>Jitter</th>
                  <th>Attack</th>
                  <th>Precision</th>
                  <th>Recall</th>
                  <th>F1 Score</th>
                  <th>Transitions</th>
                </tr>
              </thead>
              <tbody>
                {(corrSeedQuery.data?.rows ?? []).map((r, i) => (
                  <tr
                    key={`${r.scenario}-${r.node_count}-${r.seed}-${r.timing_jitter}-${r.attack}-${i}`}
                  >
                    <td className="mono">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.seed}</td>
                    <td className="mono num">{r.timing_jitter}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num" title={String(r.precision)}>
                      {fmt4(r.precision)}
                    </td>
                    <td className="mono num" title={String(r.recall)}>
                      {fmt4(r.recall)}
                    </td>
                    <td
                      className={`mono num ${r.f1_score > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                      title={String(r.f1_score)}
                    >
                      {fmt4(r.f1_score)}
                    </td>
                    <td className="mono num">{r.transitions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {domain === "graph" && effectiveGranularity === "summary" ? (
            <table className="wb-research-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={3}>Parameter Matrix</th>
                  <th colSpan={9} className="is-ochre">
                    Privacy Leakage: Announcement-Based Graph Reconstruction
                  </th>
                </tr>
                <tr>
                  <th>Scenario</th>
                  <th>Nodes</th>
                  <th>Attack</th>
                  <th>Prec. Mean</th>
                  <th>Prec. Std</th>
                  <th>Recall Mean</th>
                  <th>Recall Std</th>
                  <th>F1 Mean</th>
                  <th>F1 Std</th>
                  <th>Jaccard Mean</th>
                  <th>Jaccard Std</th>
                  <th>Seeds</th>
                </tr>
              </thead>
              <tbody>
                {(graphSummaryQuery.data?.rows ?? []).map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${i}`}>
                    <td className="mono">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num">{fmt4(r.precision_mean)}</td>
                    <td className="mono num">{fmt4(r.precision_std)}</td>
                    <td className="mono num">{fmt4(r.recall_mean)}</td>
                    <td className="mono num">{fmt4(r.recall_std)}</td>
                    <td
                      className={`mono num ${r.f1_mean > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                    >
                      {fmt4(r.f1_mean)}
                    </td>
                    <td className="mono num">{fmt4(r.f1_std)}</td>
                    <td className="mono num">{fmt4(r.jaccard_mean)}</td>
                    <td className="mono num">{fmt4(r.jaccard_std)}</td>
                    <td className="mono num">{r.seed_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}

          {domain === "graph" && effectiveGranularity === "per_seed" ? (
            <table className="wb-research-table">
              <thead>
                <tr className="wb-group-head">
                  <th colSpan={5}>Parameter Matrix (Per Run)</th>
                  <th colSpan={9} className="is-ochre">
                    Graph Reconstruction Confusion & Similarity
                  </th>
                </tr>
                <tr>
                  <th>Scenario</th>
                  <th>Nodes</th>
                  <th>Seed</th>
                  <th>Epoch</th>
                  <th>Attack</th>
                  <th>TP</th>
                  <th>FP</th>
                  <th>FN</th>
                  <th>Precision</th>
                  <th>Recall</th>
                  <th>F1 Score</th>
                  <th>Jaccard</th>
                  <th>Inf. Edges</th>
                  <th>GT Edges</th>
                </tr>
              </thead>
              <tbody>
                {(graphRunsQuery.data?.rows ?? []).map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${r.seed}-${i}`}>
                    <td className="mono">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.seed}</td>
                    <td className="mono num">{r.epoch}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num">{r.true_positives}</td>
                    <td className="mono num">{r.false_positives}</td>
                    <td className="mono num">{r.false_negatives}</td>
                    <td className="mono num">{fmt4(r.precision)}</td>
                    <td className="mono num">{fmt4(r.recall)}</td>
                    <td className="mono num">{fmt4(r.f1_score)}</td>
                    <td className="mono num">{fmt4(r.jaccard)}</td>
                    <td className="mono num">{r.inferred_edges}</td>
                    <td className="mono num">{r.ground_truth_edges}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>

        {/* Comparative Sweep Charts */}
        <div className="wb-exp-charts-grid">
          <MultiLineChart
            title={`Identity Correlation Scaling (${scenario === "ALL" ? "B3" : scenario})`}
            subtitle="Node Count vs Mean Correlation F1 across Attack & Timing Jitter"
            series={scalingChartSeries}
            xAxisLabel="Network Size (Nodes)"
            yMax={1.0}
          />
          <GroupedBarChart
            title={`Canonical Scenario Summary (${nodeCount === "ALL" ? "All Sizes" : `${nodeCount} Nodes`}, Jitter=${jitter === "ALL" ? "0.0" : jitter})`}
            subtitle="Graph vs Identity Correlation Privacy F1 across B0–B3"
            items={graphBarItems}
            maxValue={1.0}
          />
        </div>

        {/* Canonical Analytical Findings Strip */}
        {analyticsQuery.data?.findings?.length ? (
          <div className="wb-findings-strip">
            {analyticsQuery.data.findings.map((f) => (
              <div key={f.title} className="wb-finding-item">
                <div className="wb-finding-head">
                  <span className="wb-finding-title">{f.title}</span>
                  <span className="wb-pill mono">{f.metric}</span>
                </div>
                <div className="wb-note">{f.detail}</div>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
