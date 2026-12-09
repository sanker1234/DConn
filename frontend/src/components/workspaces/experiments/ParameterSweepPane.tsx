import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Download, Filter, ShieldAlert } from "lucide-react";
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
import {
  STUDIO_CHART_COLORS,
  formatMetric4,
  paginateRows,
} from "../../../utils/workspaceHelpers";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

type SweepDomain = "correlation" | "graph";
type Granularity = "summary" | "per_seed";

export function ParameterSweepPane() {
  const [domain, setDomain] = useState<SweepDomain>("correlation");
  const [granularity, setGranularity] = useState<Granularity>("summary");
  const [scenario, setScenario] = useState<"ALL" | ScenarioCode>("ALL");
  const [nodeCount, setNodeCount] = useState<string>("ALL");
  const [seed, setSeed] = useState<string>("ALL");
  const [jitter, setJitter] = useState<string>("ALL");
  const [attack, setAttack] = useState<"ALL" | CorrelationAttackKind>("ALL");
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(50);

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
        color: STUDIO_CHART_COLORS.red,
      },
      {
        key: "exact_0",
        label: "Exact Traffic (j=0.0)",
        attack: "exact_traffic",
        jitter: 0.0,
        color: STUDIO_CHART_COLORS.blue,
      },
      {
        key: "exact_02",
        label: "Exact Traffic (j=0.2)",
        attack: "exact_traffic",
        jitter: 0.2,
        color: STUDIO_CHART_COLORS.amber,
        dashed: true,
      },
      {
        key: "approx_02",
        label: "Approx Traffic (j=0.2)",
        attack: "approximate_traffic",
        jitter: 0.2,
        color: STUDIO_CHART_COLORS.teal,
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
        { key: "graph_f1", label: "Graph F1", value: m.graph_f1, color: STUDIO_CHART_COLORS.amber },
        { key: "graph_j", label: "Graph Jaccard", value: m.graph_jaccard, color: STUDIO_CHART_COLORS.blue },
        {
          key: "approx_f1",
          label: "Approx Corr F1",
          value: m.approximate_traffic_f1,
          color: STUDIO_CHART_COLORS.teal,
        },
        { key: "direct_f1", label: "Direct ID F1", value: m.direct_f1, color: STUDIO_CHART_COLORS.red },
      ],
    }));
  }, [analyticsQuery.data]);

  const activeQuery =
    domain === "correlation"
      ? effectiveGranularity === "summary"
        ? corrSummaryQuery
        : corrSeedQuery
      : effectiveGranularity === "summary"
        ? graphSummaryQuery
        : graphRunsQuery;

  const activeRows = useMemo(() => {
    if (domain === "correlation") {
      return effectiveGranularity === "summary"
        ? corrSummaryQuery.data?.rows ?? []
        : corrSeedQuery.data?.rows ?? [];
    }
    return effectiveGranularity === "summary"
      ? graphSummaryQuery.data?.rows ?? []
      : graphRunsQuery.data?.rows ?? [];
  }, [
    domain,
    effectiveGranularity,
    corrSummaryQuery.data,
    corrSeedQuery.data,
    graphSummaryQuery.data,
    graphRunsQuery.data,
  ]);

  const paginatedCorrSummary = useMemo(
    () =>
      paginateRows(corrSummaryQuery.data?.rows ?? [], page, pageSize),
    [corrSummaryQuery.data?.rows, page, pageSize],
  );
  const paginatedCorrSeed = useMemo(
    () =>
      paginateRows(corrSeedQuery.data?.rows ?? [], page, pageSize),
    [corrSeedQuery.data?.rows, page, pageSize],
  );
  const paginatedGraphSummary = useMemo(
    () =>
      paginateRows(graphSummaryQuery.data?.rows ?? [], page, pageSize),
    [graphSummaryQuery.data?.rows, page, pageSize],
  );
  const paginatedGraphRuns = useMemo(
    () =>
      paginateRows(graphRunsQuery.data?.rows ?? [], page, pageSize),
    [graphRunsQuery.data?.rows, page, pageSize],
  );

  const activePagination =
    domain === "correlation"
      ? effectiveGranularity === "summary"
        ? paginatedCorrSummary
        : paginatedCorrSeed
      : effectiveGranularity === "summary"
        ? paginatedGraphSummary
        : paginatedGraphRuns;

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

  const sweepKpis = useMemo(() => {
    if (activeRows.length === 0) return null;
    const f1Values = activeRows.map((r) =>
      "f1_mean" in r ? Number(r.f1_mean) : Number(r.f1_score),
    );
    const meanF1 = f1Values.reduce((acc, v) => acc + v, 0) / f1Values.length;
    const minF1 = Math.min(...f1Values);
    const maxF1 = Math.max(...f1Values);
    return {
      meanF1,
      minF1,
      maxF1,
    };
  }, [activeRows]);

  const meta = metadataQuery.data;
  const activeError = activeQuery.error as Error | null;

  return (
    <div className="wb-exp-content">
      {/* Grouped Parameter Sweep Filter Matrix */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Domain</span>
            <div className="wb-pill-toggle-group" role="group" aria-label="Study Domain">
              <button
                type="button"
                className={`wb-btn ${domain === "correlation" ? "is-active" : ""}`}
                onClick={() => {
                  setDomain("correlation");
                  setPage(1);
                }}
              >
                Identity Correlation
              </button>
              <button
                type="button"
                className={`wb-btn ${domain === "graph" ? "is-active" : ""}`}
                onClick={() => {
                  setDomain("graph");
                  setPage(1);
                }}
              >
                Graph Reconstruction
              </button>
            </div>

            <div className="wb-pill-toggle-group" role="group" aria-label="Granularity">
              <button
                type="button"
                className={`wb-btn ${effectiveGranularity === "summary" ? "is-active" : ""}`}
                onClick={() => {
                  setSeed("ALL");
                  setGranularity("summary");
                  setPage(1);
                }}
              >
                Mean Summary
              </button>
              <button
                type="button"
                className={`wb-btn ${effectiveGranularity === "per_seed" ? "is-active" : ""}`}
                onClick={() => {
                  setGranularity("per_seed");
                  setPage(1);
                }}
              >
                Per-Seed Matrix
              </button>
            </div>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Filters</span>
            <label className="wb-field">
              <Filter size={11} aria-hidden="true" />
              <span>Scenario</span>
              <select
                className="wb-select"
                value={scenario}
                onChange={(e) => {
                  setScenario(e.target.value as "ALL" | ScenarioCode);
                  setPage(1);
                }}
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
                onChange={(e) => {
                  setNodeCount(e.target.value);
                  setPage(1);
                }}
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
                onChange={(e) => {
                  setSeed(e.target.value);
                  setPage(1);
                }}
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
                    onChange={(e) => {
                      setJitter(e.target.value);
                      setPage(1);
                    }}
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
                    onChange={(e) => {
                      setAttack(e.target.value as "ALL" | CorrelationAttackKind);
                      setPage(1);
                    }}
                  >
                    <option value="ALL">All Attacks</option>
                    <option value="direct">direct</option>
                    <option value="exact_traffic">exact_traffic</option>
                    <option value="approximate_traffic">approximate_traffic</option>
                  </select>
                </label>
              </>
            ) : null}
          </div>

          <div className="wb-ttl-config-actions">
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
              <Download size={11} aria-hidden="true" />
              <span>CSV</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={activeRows.length === 0}
              onClick={() => downloadJson(`dconn_sweep_${domain}.json`, activeRows)}
            >
              <Download size={11} aria-hidden="true" />
              <span>JSON</span>
            </button>
          </div>
        </div>
      </div>

      {/* Status & Provenance Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">results/{activeFilename}</span>
          <span>
            {activeQuery.isLoading
              ? "Querying canonical dataset..."
              : `Matched ${activeRows.length} / ${totalRows} rows`}
          </span>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} aria-hidden="true" /> Canonical Evaluator Study Archive (Read-Only CSV)
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {activeError ? (
          <div className="wb-state-banner is-error" role="alert">
            Failed to load sweep dataset ({activeFilename}): {activeError.message}
          </div>
        ) : activeQuery.isLoading ? (
          <div className="wb-state-banner" role="status">
            Loading {activeFilename}...
          </div>
        ) : null}

        {/* Sweep Metric Summary Tiles */}
        {sweepKpis ? (
          <div className="wb-id-collision-kpis">
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Filtered / Total Rows</span>
              <span className="wb-id-kpi-val mono">
                {activeRows.length} / {totalRows}
              </span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Mean Slice F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepKpis.meanF1)}</span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Min Slice F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepKpis.minF1)}</span>
            </div>
            <div className="wb-id-kpi-tile">
              <span className="wb-id-kpi-label">Max Slice F1</span>
              <span className="wb-id-kpi-val mono">{formatMetric4(sweepKpis.maxF1)}</span>
            </div>
          </div>
        ) : null}

        {!activeQuery.isLoading && !activeError && activeRows.length === 0 ? (
          <div className="wb-state-banner" role="status">
            No sweep rows match the active filters ({scenario}, Nodes={nodeCount}, Seed={seed}).
          </div>
        ) : null}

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
                  <th className="wb-sticky-col">Scenario</th>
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
                {paginatedCorrSummary.pageRows.map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${r.timing_jitter}-${r.attack}-${i}`}>
                    <td className="mono wb-sticky-col">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.timing_jitter}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num" title={String(r.precision_mean)}>
                      {formatMetric4(r.precision_mean)}
                    </td>
                    <td className="mono num" title={String(r.precision_std)}>
                      {formatMetric4(r.precision_std)}
                    </td>
                    <td className="mono num" title={String(r.recall_mean)}>
                      {formatMetric4(r.recall_mean)}
                    </td>
                    <td className="mono num" title={String(r.recall_std)}>
                      {formatMetric4(r.recall_std)}
                    </td>
                    <td
                      className={`mono num ${r.f1_mean > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                      title={String(r.f1_mean)}
                    >
                      {formatMetric4(r.f1_mean)}
                    </td>
                    <td className="mono num" title={String(r.f1_std)}>
                      {formatMetric4(r.f1_std)}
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
                  <th className="wb-sticky-col">Scenario</th>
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
                {paginatedCorrSeed.pageRows.map((r, i) => (
                  <tr
                    key={`${r.scenario}-${r.node_count}-${r.seed}-${r.timing_jitter}-${r.attack}-${i}`}
                  >
                    <td className="mono wb-sticky-col">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.seed}</td>
                    <td className="mono num">{r.timing_jitter}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num" title={String(r.precision)}>
                      {formatMetric4(r.precision)}
                    </td>
                    <td className="mono num" title={String(r.recall)}>
                      {formatMetric4(r.recall)}
                    </td>
                    <td
                      className={`mono num ${r.f1_score > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                      title={String(r.f1_score)}
                    >
                      {formatMetric4(r.f1_score)}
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
                  <th className="wb-sticky-col">Scenario</th>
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
                {paginatedGraphSummary.pageRows.map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${i}`}>
                    <td className="mono wb-sticky-col">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num">{formatMetric4(r.precision_mean)}</td>
                    <td className="mono num">{formatMetric4(r.precision_std)}</td>
                    <td className="mono num">{formatMetric4(r.recall_mean)}</td>
                    <td className="mono num">{formatMetric4(r.recall_std)}</td>
                    <td
                      className={`mono num ${r.f1_mean > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                    >
                      {formatMetric4(r.f1_mean)}
                    </td>
                    <td className="mono num">{formatMetric4(r.f1_std)}</td>
                    <td className="mono num">{formatMetric4(r.jaccard_mean)}</td>
                    <td className="mono num">{formatMetric4(r.jaccard_std)}</td>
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
                  <th className="wb-sticky-col">Scenario</th>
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
                {paginatedGraphRuns.pageRows.map((r, i) => (
                  <tr key={`${r.scenario}-${r.node_count}-${r.seed}-${i}`}>
                    <td className="mono wb-sticky-col">
                      <strong>{r.scenario}</strong>
                    </td>
                    <td className="mono num">{r.node_count}</td>
                    <td className="mono num">{r.seed}</td>
                    <td className="mono num">{r.epoch}</td>
                    <td className="mono">{r.attack}</td>
                    <td className="mono num">{r.true_positives}</td>
                    <td className="mono num">{r.false_positives}</td>
                    <td className="mono num">{r.false_negatives}</td>
                    <td className="mono num">{formatMetric4(r.precision)}</td>
                    <td className="mono num">{formatMetric4(r.recall)}</td>
                    <td className="mono num">{formatMetric4(r.f1_score)}</td>
                    <td className="mono num">{formatMetric4(r.jaccard)}</td>
                    <td className="mono num">{r.inferred_edges}</td>
                    <td className="mono num">{r.ground_truth_edges}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>

        {/* Pagination Bar when rows > 25 */}
        {activePagination.totalRows > 25 ? (
          <div className="wb-pagination-bar mono" role="navigation" aria-label="Sweep table pagination">
            <span className="wb-pagination-info">
              Rows {activePagination.startRowDisplay}–{activePagination.endRowDisplay} of{" "}
              {activePagination.totalRows} filtered ({totalRows} total)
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
                </select>
              </label>
              <button
                type="button"
                className="wb-btn"
                disabled={activePagination.safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Previous sweep page"
              >
                <ChevronLeft size={12} aria-hidden="true" />
                <span>Prev</span>
              </button>
              <span className="wb-pill">
                Page {activePagination.safePage} / {activePagination.totalPages}
              </span>
              <button
                type="button"
                className="wb-btn"
                disabled={activePagination.safePage >= activePagination.totalPages}
                onClick={() => setPage((p) => Math.min(activePagination.totalPages, p + 1))}
                aria-label="Next sweep page"
              >
                <span>Next</span>
                <ChevronRight size={12} aria-hidden="true" />
              </button>
            </div>
          </div>
        ) : null}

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
