import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Database,
  Download,
  RotateCcw,
  Search,
  ShieldAlert,
} from "lucide-react";
import {
  fetchAnalyticsSummary,
  fetchDataset,
  fetchMetadata,
  fetchStage4Dataset,
  fetchStage4Datasets,
} from "../../../api/client";
import type {
  CorrelationSummaryRow,
  DatasetKey,
  ScenarioCode,
  Stage4DatasetKey,
} from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { STUDIO_CHART_COLORS, paginateRows } from "../../../utils/workspaceHelpers";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

const STAGE4_DATASET_OPTIONS: { key: Stage4DatasetKey; label: string }[] = [
  { key: "workload_correlation_summary", label: "workload_correlation_summary.csv" },
  { key: "workload_correlation_seed_means", label: "workload_correlation_seed_means.csv" },
  { key: "workload_correlation_transitions", label: "workload_correlation_transitions.csv" },
  { key: "ttl_inference_summary", label: "ttl_inference_summary.csv" },
  { key: "ttl_inference_seed_means", label: "ttl_inference_seed_means.csv" },
  { key: "ttl_inference_runs", label: "ttl_inference_runs.csv" },
];

const CANONICAL_DATASET_OPTIONS: { key: DatasetKey; label: string }[] = [
  { key: "correlation_summary", label: "correlation_study_summary.csv" },
  { key: "correlation_seed_means", label: "correlation_study_seed_means.csv" },
  { key: "correlation_transitions", label: "correlation_study_transitions.csv" },
  { key: "graph_summary", label: "graph_reconstruction_study_summary.csv" },
  { key: "graph_runs", label: "graph_reconstruction_study_runs.csv" },
];

export function DataExplorerPane() {
  const [archive, setArchive] = useState<"stage4" | "canonical">("stage4");
  const [stage4Key, setStage4Key] = useState<Stage4DatasetKey>("workload_correlation_summary");
  const [canonicalKey, setCanonicalKey] = useState<DatasetKey>("correlation_summary");

  const [scenario, setScenario] = useState<"ALL" | ScenarioCode>("ALL");
  const [nodeCount, setNodeCount] = useState<string>("ALL");
  const [workloadRegime, setWorkloadRegime] = useState<string>("ALL");
  const [seed, setSeed] = useState<string>("ALL");
  const [jitter, setJitter] = useState<string>("ALL");
  const [numMessages, setNumMessages] = useState<string>("ALL");
  const [attack, setAttack] = useState<string>("ALL");
  const [attackMethod, setAttackMethod] = useState<string>("ALL");
  const [inferenceMode, setInferenceMode] = useState<string>("ALL");
  const [evaluationTarget, setEvaluationTarget] = useState<string>("ALL");
  const [search, setSearch] = useState<string>("");
  const [rawNumbers, setRawNumbers] = useState<boolean>(false);

  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(50);

  const resetFilters = () => {
    setScenario("ALL");
    setNodeCount("ALL");
    setWorkloadRegime("ALL");
    setSeed("ALL");
    setJitter("ALL");
    setNumMessages("ALL");
    setAttack("ALL");
    setAttackMethod("ALL");
    setInferenceMode("ALL");
    setEvaluationTarget("ALL");
    setSearch("");
    setPage(1);
  };

  const metaQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  const stage4CatalogQuery = useQuery({
    queryKey: ["stage4-datasets-catalog"],
    queryFn: fetchStage4Datasets,
    staleTime: Infinity,
  });

  const activeStage4Info = useMemo(
    () => stage4CatalogQuery.data?.find((d) => d.dataset_key === stage4Key),
    [stage4CatalogQuery.data, stage4Key],
  );

  const stage4Avail = activeStage4Info?.available_filters;

  const stage4Query = useQuery({
    queryKey: [
      "stage4-explorer-ds",
      stage4Key,
      scenario,
      nodeCount,
      workloadRegime,
      seed,
      jitter,
      numMessages,
      attack,
      attackMethod,
      inferenceMode,
      evaluationTarget,
    ],
    enabled: archive === "stage4",
    staleTime: Infinity,
    queryFn: () =>
      fetchStage4Dataset(stage4Key, {
        scenario: scenario === "ALL" ? undefined : scenario,
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        workload_regime:
          workloadRegime !== "ALL" && stage4Avail?.workload_regime ? workloadRegime : undefined,
        attack: attack !== "ALL" && stage4Avail?.attack ? attack : undefined,
        attack_method:
          attackMethod !== "ALL" && stage4Avail?.attack_method ? attackMethod : undefined,
        inference_mode:
          inferenceMode !== "ALL" && stage4Avail?.inference_mode ? inferenceMode : undefined,
        evaluation_target:
          evaluationTarget !== "ALL" && stage4Avail?.evaluation_target
            ? evaluationTarget
            : undefined,
        timing_jitter:
          jitter !== "ALL" && stage4Avail?.timing_jitter ? Number(jitter) : undefined,
        num_messages:
          numMessages !== "ALL" && stage4Avail?.num_messages ? Number(numMessages) : undefined,
        seed: seed !== "ALL" && stage4Avail?.seed ? Number(seed) : undefined,
      }),
  });

  const stage4WcChartQuery = useQuery({
    queryKey: ["stage4-wc-summary-for-charts"],
    enabled: archive === "stage4",
    staleTime: Infinity,
    queryFn: () => fetchStage4Dataset("workload_correlation_summary"),
  });

  const stage4TtlChartQuery = useQuery({
    queryKey: ["stage4-ttl-summary-for-charts"],
    enabled: archive === "stage4",
    staleTime: Infinity,
    queryFn: () => fetchStage4Dataset("ttl_inference_summary"),
  });

  // Canonical dataset queries (preserved unchanged)
  const dsQuery = useQuery({
    queryKey: ["data-explorer-ds", canonicalKey, scenario, nodeCount, seed, jitter, attack],
    enabled: archive === "canonical",
    queryFn: () =>
      fetchDataset(canonicalKey, {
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
    enabled: archive === "canonical",
    queryFn: () => fetchDataset<CorrelationSummaryRow>("correlation_summary"),
    staleTime: Infinity,
  });

  const analyticsQuery = useQuery({
    queryKey: ["analytics-summary-explorer", nodeCount],
    enabled: archive === "canonical",
    queryFn: () =>
      fetchAnalyticsSummary({
        node_count: nodeCount === "ALL" ? undefined : Number(nodeCount),
        timing_jitter: 0.0,
      }),
    staleTime: Infinity,
  });

  const activeQuery = archive === "stage4" ? stage4Query : dsQuery;
  const activeKey = archive === "stage4" ? stage4Key : canonicalKey;
  const columns = useMemo(() => activeQuery.data?.columns ?? [], [activeQuery.data?.columns]);
  const rawRows = useMemo(() => activeQuery.data?.rows ?? [], [activeQuery.data?.rows]);
  const totalArchiveRows = activeQuery.data?.total_rows ?? 0;

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rawRows;
    return rawRows.filter((row) =>
      columns.some((c) => String(row[c] ?? "").toLowerCase().includes(q)),
    );
  }, [rawRows, columns, search]);

  const pagination = useMemo(
    () => paginateRows(filteredRows, page, pageSize),
    [filteredRows, page, pageSize],
  );

  // Dynamic charts driven by Stage 4 summary CSVs or Canonical summary CSVs
  const jitterComparisonBars = useMemo(() => {
    if (archive === "stage4") {
      const targetSize = nodeCount === "ALL" ? 50 : Number(nodeCount);
      const targetSc: ScenarioCode = scenario === "ALL" ? "B3" : scenario;
      if (stage4Key.startsWith("ttl_inference")) {
        const rows = stage4TtlChartQuery.data?.rows ?? [];
        const sub = rows.filter(
          (r) =>
            r.scenario === targetSc &&
            Number(r.node_count) === targetSize &&
            r.attack_method === "ttl_causality" &&
            Number(r.num_messages) === 6,
        );
        return [0.0, 0.2].map((j) => {
          const valFor = (mode: string, target: string) => {
            const match = sub.find(
              (r) =>
                r.inference_mode === mode &&
                r.evaluation_target === target &&
                r.timing_jitter !== null &&
                Math.abs(Number(r.timing_jitter) - j) < 1e-9,
            );
            return match ? Number(match.f1_mean) : null;
          };
          return {
            label: `jitter=${j}`,
            values: [
              {
                key: "uniq_fwd",
                label: "Unique -> Forwarding",
                value: valFor("unique_candidate_only", "first_arrival_forwarding_edges"),
                color: STUDIO_CHART_COLORS.teal,
              },
              {
                key: "uniq_phys",
                label: "Unique -> Physical",
                value: valFor("unique_candidate_only", "physical_graph_edges"),
                color: STUDIO_CHART_COLORS.blue,
              },
              {
                key: "bnd_fwd",
                label: "Bounded K=2 -> Forwarding",
                value: valFor("ambiguity_bounded", "first_arrival_forwarding_edges"),
                color: STUDIO_CHART_COLORS.amber,
              },
              {
                key: "all_phys",
                label: "All Cand. -> Physical",
                value: valFor("all_candidates", "physical_graph_edges"),
                color: STUDIO_CHART_COLORS.red,
              },
            ],
          };
        });
      }

      const rows = stage4WcChartQuery.data?.rows ?? [];
      const regime = workloadRegime === "varying_sources" ? "varying_sources" : "stationary";
      const sub = rows.filter(
        (r) =>
          r.workload_regime === regime &&
          r.scenario === targetSc &&
          Number(r.node_count) === targetSize,
      );
      return [0.0, 0.2].map((j) => {
        const byAtk = (atk: string, tol?: number) => {
          const match = sub.find(
            (r) =>
              r.attack === atk &&
              Math.abs(Number(r.timing_jitter) - j) < 1e-9 &&
              (tol === undefined
                ? r.timing_tolerance === null
                : r.timing_tolerance !== null && Math.abs(Number(r.timing_tolerance) - tol) < 1e-9),
          );
          return match ? Number(match.f1_mean) : null;
        };
        return {
          label: `jitter=${j}`,
          values: [
            { key: "direct", label: "Direct ID F1", value: byAtk("direct"), color: STUDIO_CHART_COLORS.red },
            {
              key: "exact_ma",
              label: "Exact Msg-Aware F1",
              value: byAtk("exact_message_aware"),
              color: STUDIO_CHART_COLORS.blue,
            },
            {
              key: "approx_ma",
              label: "Approx Msg-Aware (δ=0.45)",
              value: byAtk("approximate_message_aware", 0.45),
              color: STUDIO_CHART_COLORS.teal,
            },
          ],
        };
      });
    }

    const rows = corrSummaryAllQuery.data?.rows ?? [];
    const targetSize = nodeCount === "ALL" ? 50 : Number(nodeCount);
    const sub = rows.filter(
      (r) => r.scenario === (scenario === "ALL" ? "B3" : scenario) && r.node_count === targetSize,
    );
    return [0.0, 0.2].map((j) => {
      const byAtk = (atk: string) =>
        sub.find((r) => r.attack === atk && Math.abs(r.timing_jitter - j) < 1e-9)?.f1_mean ?? null;
      return {
        label: `jitter=${j}`,
        values: [
          { key: "direct", label: "Direct F1", value: byAtk("direct"), color: STUDIO_CHART_COLORS.red },
          { key: "exact", label: "Exact Traffic F1", value: byAtk("exact_traffic"), color: STUDIO_CHART_COLORS.blue },
          {
            key: "approx",
            label: "Approx Traffic F1",
            value: byAtk("approximate_traffic"),
            color: STUDIO_CHART_COLORS.teal,
          },
        ],
      };
    });
  }, [
    archive,
    stage4Key,
    stage4WcChartQuery.data,
    stage4TtlChartQuery.data,
    corrSummaryAllQuery.data,
    nodeCount,
    scenario,
    workloadRegime,
  ]);

  const scalingLines = useMemo(() => {
    if (archive === "stage4") {
      const sc: ScenarioCode = scenario === "ALL" ? "B3" : scenario;
      if (stage4Key.startsWith("ttl_inference")) {
        const rows = stage4TtlChartQuery.data?.rows ?? [];
        const sub = rows.filter(
          (r) =>
            r.scenario === sc &&
            r.attack_method === "ttl_causality" &&
            Number(r.num_messages) === 6,
        );
        const defs = [
          {
            key: "uniq_fwd_02",
            label: "Unique -> Forwarding (j=0.2)",
            mode: "unique_candidate_only",
            target: "first_arrival_forwarding_edges",
            j: 0.2,
            color: STUDIO_CHART_COLORS.teal,
          },
          {
            key: "uniq_phys_02",
            label: "Unique -> Physical (j=0.2)",
            mode: "unique_candidate_only",
            target: "physical_graph_edges",
            j: 0.2,
            color: STUDIO_CHART_COLORS.blue,
            dashed: true,
          },
          {
            key: "all_fwd_02",
            label: "All Cand. -> Forwarding (j=0.2)",
            mode: "all_candidates",
            target: "first_arrival_forwarding_edges",
            j: 0.2,
            color: STUDIO_CHART_COLORS.amber,
          },
          {
            key: "all_phys_02",
            label: "All Cand. -> Physical (j=0.2)",
            mode: "all_candidates",
            target: "physical_graph_edges",
            j: 0.2,
            color: STUDIO_CHART_COLORS.red,
            dashed: true,
          },
        ];
        return defs.map((d) => ({
          key: d.key,
          label: d.label,
          color: d.color,
          dashed: d.dashed,
          points: sub
            .filter(
              (r) =>
                r.inference_mode === d.mode &&
                r.evaluation_target === d.target &&
                r.timing_jitter !== null &&
                Math.abs(Number(r.timing_jitter) - d.j) < 1e-9,
            )
            .sort((a, b) => Number(a.node_count) - Number(b.node_count))
            .map((r) => ({
              x: Number(r.node_count),
              xLabel: `${r.node_count}N`,
              y: Number(r.f1_mean),
            })),
        }));
      }

      const rows = stage4WcChartQuery.data?.rows ?? [];
      const sub = rows.filter((r) => r.scenario === sc);
      const defs = [
        {
          key: "stat_exact0",
          label: "Stationary Exact (j=0.0)",
          regime: "stationary",
          atk: "exact_message_aware",
          j: 0.0,
          tol: null as number | null,
          color: STUDIO_CHART_COLORS.blue,
        },
        {
          key: "stat_approx02",
          label: "Stationary Approx δ=0.45 (j=0.2)",
          regime: "stationary",
          atk: "approximate_message_aware",
          j: 0.2,
          tol: 0.45,
          color: STUDIO_CHART_COLORS.teal,
        },
        {
          key: "var_approx02",
          label: "Varying-Sources Approx δ=0.45 (j=0.2)",
          regime: "varying_sources",
          atk: "approximate_message_aware",
          j: 0.2,
          tol: 0.45,
          color: STUDIO_CHART_COLORS.amber,
          dashed: true,
        },
        {
          key: "direct02",
          label: "Direct (j=0.2)",
          regime: "stationary",
          atk: "direct",
          j: 0.2,
          tol: null as number | null,
          color: STUDIO_CHART_COLORS.red,
          dashed: true,
        },
      ];
      return defs.map((d) => ({
        key: d.key,
        label: d.label,
        color: d.color,
        dashed: d.dashed,
        points: sub
          .filter(
            (r) =>
              r.workload_regime === d.regime &&
              r.attack === d.atk &&
              Math.abs(Number(r.timing_jitter) - d.j) < 1e-9 &&
              (d.tol === null
                ? r.timing_tolerance === null
                : r.timing_tolerance !== null &&
                  Math.abs(Number(r.timing_tolerance) - d.tol) < 1e-9),
          )
          .sort((a, b) => Number(a.node_count) - Number(b.node_count))
          .map((r) => ({
            x: Number(r.node_count),
            xLabel: `${r.node_count}N`,
            y: Number(r.f1_mean),
          })),
      }));
    }

    const rows = corrSummaryAllQuery.data?.rows ?? [];
    const sc = scenario === "ALL" ? "B1" : scenario;
    const sub = rows.filter((r) => r.scenario === sc);
    const defs = [
      { key: "direct0", label: "Direct (j=0.0)", atk: "direct", j: 0.0, color: STUDIO_CHART_COLORS.red },
      { key: "exact0", label: "Exact (j=0.0)", atk: "exact_traffic", j: 0.0, color: STUDIO_CHART_COLORS.blue },
      {
        key: "exact02",
        label: "Exact (j=0.2)",
        atk: "exact_traffic",
        j: 0.2,
        color: STUDIO_CHART_COLORS.amber,
        dashed: true,
      },
      {
        key: "approx02",
        label: "Approx (j=0.2)",
        atk: "approximate_traffic",
        j: 0.2,
        color: STUDIO_CHART_COLORS.teal,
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
  }, [
    archive,
    stage4Key,
    stage4WcChartQuery.data,
    stage4TtlChartQuery.data,
    corrSummaryAllQuery.data,
    scenario,
  ]);

  const formatCell = (val: unknown): string => {
    if (val === null || val === undefined) return "null";
    if (typeof val === "number") {
      if (Number.isInteger(val)) return String(val);
      return rawNumbers ? String(val) : val.toFixed(6);
    }
    return String(val);
  };

  const meta = metaQuery.data;
  const effectiveScenarioOpts =
    archive === "stage4"
      ? (stage4Avail?.scenario ?? ["B0", "B1", "B2", "B3"])
      : (meta?.scenarios ?? ["B0", "B1", "B2", "B3"]);
  const effectiveNodeOpts =
    archive === "stage4"
      ? (stage4Avail?.node_count ?? [10, 50, 100])
      : (meta?.node_counts ?? [10, 50, 100]);
  const effectiveSeedOpts =
    archive === "stage4"
      ? (stage4Avail?.seed ?? [11, 22, 33, 44, 55])
      : (meta?.seeds ?? [11, 22, 33, 44, 55]);
  const effectiveJitterOpts =
    archive === "stage4"
      ? (stage4Avail?.timing_jitter ?? [0.0, 0.2])
      : (meta?.timing_jitters ?? [0.0, 0.2]);

  return (
    <div className="wb-exp-content">
      {/* Grouped Data Explorer Filters */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Archive</span>
            <div className="wb-pill-toggle-group" role="group" aria-label="Dataset Archive">
              <button
                type="button"
                className={`wb-btn ${archive === "stage4" ? "is-active" : ""}`}
                onClick={() => {
                  setArchive("stage4");
                  resetFilters();
                }}
              >
                Stage 4 Results (6)
              </button>
              <button
                type="button"
                className={`wb-btn ${archive === "canonical" ? "is-active" : ""}`}
                onClick={() => {
                  setArchive("canonical");
                  resetFilters();
                }}
              >
                Canonical Baseline (5)
              </button>
            </div>

            <label className="wb-field">
              <Database size={11} aria-hidden="true" />
              <span>Dataset</span>
              {archive === "stage4" ? (
                <select
                  className="wb-select"
                  value={stage4Key}
                  onChange={(e) => {
                    setStage4Key(e.target.value as Stage4DatasetKey);
                    resetFilters();
                  }}
                >
                  {STAGE4_DATASET_OPTIONS.map((d) => (
                    <option key={d.key} value={d.key}>
                      {d.label}
                    </option>
                  ))}
                </select>
              ) : (
                <select
                  className="wb-select"
                  value={canonicalKey}
                  onChange={(e) => {
                    setCanonicalKey(e.target.value as DatasetKey);
                    setPage(1);
                  }}
                >
                  {CANONICAL_DATASET_OPTIONS.map((d) => (
                    <option key={d.key} value={d.key}>
                      {d.label}
                    </option>
                  ))}
                </select>
              )}
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Slice</span>
            <label className="wb-field">
              <span>Scenario</span>
              <select
                className="wb-select"
                value={scenario}
                onChange={(e) => {
                  setScenario(e.target.value as "ALL" | ScenarioCode);
                  setPage(1);
                }}
              >
                <option value="ALL">All</option>
                {effectiveScenarioOpts.map((sc) => (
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
                <option value="ALL">All</option>
                {effectiveNodeOpts.map((n) => (
                  <option key={n} value={String(n)}>
                    {n}
                  </option>
                ))}
              </select>
            </label>

            {archive === "stage4" && stage4Avail?.workload_regime ? (
              <label className="wb-field">
                <span>Regime</span>
                <select
                  className="wb-select"
                  value={workloadRegime}
                  onChange={(e) => {
                    setWorkloadRegime(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {stage4Avail.workload_regime.map((reg) => (
                    <option key={reg} value={reg}>
                      {reg}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {archive === "canonical" || stage4Avail?.attack ? (
              <label className="wb-field">
                <span>Attack</span>
                <select
                  className="wb-select"
                  value={attack}
                  onChange={(e) => {
                    setAttack(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {(archive === "stage4"
                    ? (stage4Avail?.attack ?? [])
                    : (meta?.all_attacks ?? [
                        "direct",
                        "exact_traffic",
                        "approximate_traffic",
                        "announcement_only",
                      ])
                  ).map((a) => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {archive === "stage4" && stage4Avail?.attack_method ? (
              <label className="wb-field">
                <span>Method</span>
                <select
                  className="wb-select"
                  value={attackMethod}
                  onChange={(e) => {
                    setAttackMethod(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {stage4Avail.attack_method.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {archive === "stage4" && stage4Avail?.inference_mode ? (
              <label className="wb-field">
                <span>Mode</span>
                <select
                  className="wb-select"
                  value={inferenceMode}
                  onChange={(e) => {
                    setInferenceMode(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {stage4Avail.inference_mode.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {archive === "stage4" && stage4Avail?.evaluation_target ? (
              <label className="wb-field">
                <span>Target</span>
                <select
                  className="wb-select"
                  value={evaluationTarget}
                  onChange={(e) => {
                    setEvaluationTarget(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {stage4Avail.evaluation_target.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {archive === "stage4" && stage4Avail?.num_messages ? (
              <label className="wb-field">
                <span>Messages</span>
                <select
                  className="wb-select"
                  value={numMessages}
                  onChange={(e) => {
                    setNumMessages(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="ALL">All</option>
                  {stage4Avail.num_messages.map((m) => (
                    <option key={m} value={String(m)}>
                      {m}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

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
                <option value="ALL">All</option>
                {effectiveJitterOpts.map((j) => (
                  <option key={j} value={String(j)}>
                    {j}
                  </option>
                ))}
              </select>
            </label>

            {archive === "canonical" || stage4Avail?.seed ? (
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
                  <option value="ALL">All</option>
                  {effectiveSeedOpts.map((s) => (
                    <option key={s} value={String(s)}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
          </div>
        </div>

        <div className="wb-id-subbar">
          <label className="wb-field wb-id-search-field">
            <Search size={12} aria-hidden="true" />
            <span className="wb-sr-only">Search table rows</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Search across all filtered table rows..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </label>

          <button type="button" className="wb-btn" onClick={resetFilters} title="Reset filters">
            <RotateCcw size={11} aria-hidden="true" />
            <span>Reset</span>
          </button>

          <label className="wb-field">
            <input
              type="checkbox"
              checked={rawNumbers}
              onChange={(e) => setRawNumbers(e.target.checked)}
            />
            <span>Full IEEE floats</span>
          </label>

          <div className="wb-ttl-config-actions">
            <button
              type="button"
              className="wb-btn"
              disabled={filteredRows.length === 0}
              onClick={() => downloadCsv(`${activeKey}_filtered.csv`, filteredRows, columns)}
            >
              <Download size={11} aria-hidden="true" />
              <span>Export CSV</span>
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={filteredRows.length === 0}
              onClick={() =>
                downloadJson(`${activeKey}_filtered.json`, {
                  archive,
                  dataset_key: activeKey,
                  filename: activeQuery.data?.filename,
                  row_count: filteredRows.length,
                  rows: filteredRows,
                })
              }
            >
              <Download size={11} aria-hidden="true" />
              <span>Export JSON</span>
            </button>
          </div>
        </div>
      </div>

      {/* Status Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">
            {archive === "stage4" ? "results/stage4/" : "results/"}
            {activeQuery.data?.filename ?? "..."}
          </span>
          <span>
            {activeQuery.isLoading
              ? "Loading dataset..."
              : pagination.totalRows === 0
                ? `0 matching rows (${totalArchiveRows} total ${archive === "stage4" ? "Stage 4" : "canonical"} records)`
                : `Rows ${pagination.startRowDisplay}–${pagination.endRowDisplay} of ${pagination.totalRows} filtered (${totalArchiveRows} total)`}
            {archive === "canonical" && analyticsQuery.data
              ? ` · ${analyticsQuery.data.timing_deltas.length} jitter delta rows`
              : ""}
          </span>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} aria-hidden="true" /> Read-Only Archive · Unrounded Exports
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {activeQuery.error ? (
          <div className="wb-state-banner is-error" role="alert">
            Failed to load dataset ({activeKey}): {(activeQuery.error as Error).message}
          </div>
        ) : activeQuery.isLoading ? (
          <div className="wb-state-banner" role="status">
            Querying {archive === "stage4" ? `/api/v1/stage4/datasets/${stage4Key}` : canonicalKey}...
          </div>
        ) : null}

        <div className="wb-exp-charts-grid">
          <GroupedBarChart
            title={
              archive === "stage4"
                ? stage4Key.startsWith("ttl_inference")
                  ? `Stage 4 TTL Inference Modes (${scenario === "ALL" ? "B3" : scenario}, N=${nodeCount === "ALL" ? "50" : nodeCount}, M=6)`
                  : `Stage 4 Workload Correlation (${scenario === "ALL" ? "B3" : scenario}, N=${nodeCount === "ALL" ? "50" : nodeCount}, ${workloadRegime === "varying_sources" ? "varying_sources" : "stationary"})`
                : `Jitter vs Correlation Performance (${scenario === "ALL" ? "B3" : scenario}, N=${nodeCount === "ALL" ? "50" : nodeCount})`
            }
            subtitle={
              archive === "stage4"
                ? "Series computed live from Stage 4 summary CSV endpoints"
                : "Jitter sharply reduces Exact matching while Approximate drops absolute start times"
            }
            items={jitterComparisonBars}
            maxValue={1.0}
          />
          <MultiLineChart
            title={
              archive === "stage4"
                ? stage4Key.startsWith("ttl_inference")
                  ? `Stage 4 TTL Scaling Across Targets (${scenario === "ALL" ? "B3" : scenario}, M=6)`
                  : `Stage 4 Multi-Message Scaling (${scenario === "ALL" ? "B3" : scenario})`
                : `Node-Count Scaling Curves (${scenario === "ALL" ? "B1" : scenario})`
            }
            subtitle={
              archive === "stage4"
                ? "Mean F1 across 5 seeds from Stage 4 summary datasets"
                : "Identity Correlation Mean F1 across 10, 50, and 100 mesh nodes"
            }
            series={scalingLines}
            xAxisLabel="Network Size (Nodes)"
            yMax={1.0}
          />
        </div>

        {/* Paginated Dataset Table Container (scrolls strictly within frame) */}
        <div className="wb-table-frame wb-table-frame-scroll">
          <table className="wb-research-table">
            <thead>
              <tr>
                {columns.map((col, idx) => (
                  <th key={col} className={idx === 0 ? "wb-sticky-col" : undefined}>
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pagination.pageRows.map((row, idx) => (
                <tr key={pagination.startIndex + idx}>
                  {columns.map((col, colIdx) => {
                    const raw = row[col];
                    const isNull = raw === null || raw === undefined;
                    const isNum = typeof raw === "number";
                    return (
                      <td
                        key={col}
                        className={`mono ${isNum ? "num" : ""} ${isNull ? "wb-null-cell" : ""} ${
                          colIdx === 0 ? "wb-sticky-col" : ""
                        }`}
                        title={isNull ? "null (not applicable)" : String(raw)}
                      >
                        {formatCell(raw)}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {!activeQuery.isLoading && pagination.totalRows === 0 ? (
                <tr>
                  <td colSpan={Math.max(1, columns.length)} className="mono wb-empty-table-cell">
                    No rows match the active dataset filters.{" "}
                    <button type="button" className="wb-link-btn" onClick={resetFilters}>
                      Reset filters
                    </button>
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>

        {/* Full Dataset Pagination Bar */}
        <div className="wb-pagination-bar mono" role="navigation" aria-label="Dataset table pagination">
          <span className="wb-pagination-info">
            {pagination.totalRows === 0
              ? `0 of ${totalArchiveRows} total rows`
              : `Visible ${pagination.startRowDisplay}–${pagination.endRowDisplay} of ${pagination.totalRows} filtered (${totalArchiveRows} total rows)`}
          </span>
          <div className="wb-pagination-controls">
            <label className="wb-field">
              <span>Rows/page</span>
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
              onClick={() => setPage(1)}
              aria-label="First page"
              title="First page"
            >
              <ChevronsLeft size={12} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={pagination.safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              aria-label="Previous page"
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
              aria-label="Next page"
            >
              <span>Next</span>
              <ChevronRight size={12} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="wb-btn"
              disabled={pagination.safePage >= pagination.totalPages}
              onClick={() => setPage(pagination.totalPages)}
              aria-label="Last page"
              title="Last page"
            >
              <ChevronsRight size={12} aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
