import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, FolderArchive, GitCompare, Play, RefreshCw, ShieldAlert } from "lucide-react";
import {
  fetchCustomStudyJob,
  fetchCustomStudyRun,
  listCustomStudies,
  startCustomStudy,
} from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  CorrelationAttackKind,
  CustomStudyConfig,
  CustomStudyJobResponse,
  ScenarioCode,
} from "../../../types/api";
import { downloadCsv, downloadJson } from "../../../utils/export";
import { parseFloatList, parseIntList, validateCustomStudyConfig } from "../../../utils/validation";
import { GroupedBarChart } from "../../charts/ResearchCharts";

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

export function CustomStudiesPane() {
  const queryClient = useQueryClient();
  const selectedRunId = useWorkbenchStore((s) => s.expSelectedCustomRunId);
  const setSelectedRunId = useWorkbenchStore((s) => s.setExpSelectedCustomRunId);

  const [nodeCountsRaw, setNodeCountsRaw] = useState("10, 16");
  const [seedsRaw, setSeedsRaw] = useState("11, 22");
  const [jittersRaw, setJittersRaw] = useState("0.0, 0.2");
  const [epochsRaw, setEpochsRaw] = useState("0, 1, 2, 3, 4");
  const [ttl, setTtl] = useState(10);
  const [delay, setDelay] = useState(1.0);
  const [tolerance, setTolerance] = useState(0.45);

  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [compareRunId, setCompareRunId] = useState<string>("NONE");
  const [detailTab, setDetailTab] = useState<"summary" | "transitions">("summary");
  const [scenarioFilter, setScenarioFilter] = useState<"ALL" | ScenarioCode>("ALL");
  const [seedFilter, setSeedFilter] = useState<string>("ALL");

  const parsedConfig = useMemo(() => {
    const node_counts = parseIntList(nodeCountsRaw);
    const seeds = parseIntList(seedsRaw);
    const timing_jitters = parseFloatList(jittersRaw);
    const epochs = parseIntList(epochsRaw);
    const parseErrors: string[] = [];
    if (node_counts === null) parseErrors.push("Node counts must be comma-separated integers.");
    if (seeds === null) parseErrors.push("Seeds must be comma-separated integers.");
    if (timing_jitters === null) parseErrors.push("Timing jitters must be numeric values.");
    if (epochs === null) parseErrors.push("Epochs must be comma-separated integers.");

    const cfg: CustomStudyConfig | null =
      node_counts !== null && seeds !== null && timing_jitters !== null && epochs !== null
        ? {
            node_counts,
            seeds,
            timing_jitters,
            epochs,
            ttl,
            transmission_delay: delay,
            approximate_timing_tolerance: tolerance,
          }
        : null;
    const schemaErrors = cfg ? validateCustomStudyConfig(cfg) : [];
    return {
      cfg,
      errors: [...parseErrors, ...schemaErrors],
    };
  }, [nodeCountsRaw, seedsRaw, jittersRaw, epochsRaw, ttl, delay, tolerance]);

  const runsQuery = useQuery({
    queryKey: ["custom-studies-list"],
    queryFn: listCustomStudies,
  });

  // Automatically pick the newest saved custom run if none selected yet
  useEffect(() => {
    if (!selectedRunId && runsQuery.data && runsQuery.data.length > 0) {
      setSelectedRunId(runsQuery.data[0].run_id);
    }
  }, [selectedRunId, runsQuery.data, setSelectedRunId]);

  const startMutation = useMutation({
    mutationFn: (cfg: CustomStudyConfig) => startCustomStudy(cfg),
    onSuccess: (job) => {
      setActiveJobId(job.job_id);
    },
  });

  const jobQuery = useQuery<CustomStudyJobResponse>({
    queryKey: ["custom-study-job", activeJobId],
    enabled: Boolean(activeJobId),
    queryFn: () => fetchCustomStudyJob(activeJobId as string),
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      if (state === "completed" || state === "failed") return false;
      return 350;
    },
  });

  // Refresh saved runs and auto-select when job completes
  useEffect(() => {
    const job = jobQuery.data;
    if (job?.state === "completed" && job.run_id) {
      void queryClient.invalidateQueries({ queryKey: ["custom-studies-list"] });
      void queryClient.invalidateQueries({ queryKey: ["health"] });
      setSelectedRunId(job.run_id);
    }
  }, [jobQuery.data?.state, jobQuery.data?.run_id, queryClient, setSelectedRunId]);

  const activeRunDetailQuery = useQuery({
    queryKey: ["custom-study-detail", selectedRunId],
    enabled: Boolean(selectedRunId),
    staleTime: Infinity,
    queryFn: () => fetchCustomStudyRun(selectedRunId as string),
  });

  const compareRunDetailQuery = useQuery({
    queryKey: ["custom-study-detail", compareRunId],
    enabled: compareRunId !== "NONE" && compareRunId !== selectedRunId,
    staleTime: Infinity,
    queryFn: () => fetchCustomStudyRun(compareRunId),
  });

  const handleSubmit = () => {
    if (!parsedConfig.cfg || parsedConfig.errors.length > 0) return;
    startMutation.mutate(parsedConfig.cfg);
  };

  const runs = runsQuery.data ?? [];
  const detail = activeRunDetailQuery.data;
  const compareDetail = compareRunDetailQuery.data;

  const filteredSummary = useMemo(() => {
    const rows = detail?.summary ?? [];
    return rows.filter((r) => scenarioFilter === "ALL" || r.scenario === scenarioFilter);
  }, [detail, scenarioFilter]);

  const filteredTransitions = useMemo(() => {
    const rows = detail?.transitions ?? [];
    return rows.filter((r) => {
      if (scenarioFilter !== "ALL" && r.scenario !== scenarioFilter) return false;
      if (seedFilter !== "ALL" && String(r.seed) !== seedFilter) return false;
      return true;
    });
  }, [detail, scenarioFilter, seedFilter]);

  // Build B0-B3 attack comparison bars (optionally side-by-side with Compare Run B)
  const chartItems = useMemo(() => {
    const scenarios: ScenarioCode[] = ["B0", "B1", "B2", "B3"];
    const sumA = detail?.summary ?? [];
    const sumB = compareDetail?.summary ?? [];

    const meanF1 = (rows: typeof sumA, sc: ScenarioCode, atk: CorrelationAttackKind) => {
      const sub = rows.filter((r) => r.scenario === sc && r.attack === atk);
      if (sub.length === 0) return null;
      return sub.reduce((a, r) => a + r.f1_mean, 0) / sub.length;
    };

    return scenarios.map((sc) => {
      const values = [
        {
          key: "a_direct",
          label: compareDetail ? "A Direct" : "Direct ID",
          value: meanF1(sumA, sc, "direct"),
          color: "#b85c5c",
        },
        {
          key: "a_exact",
          label: compareDetail ? "A Exact" : "Exact Traffic",
          value: meanF1(sumA, sc, "exact_traffic"),
          color: "#5b82a6",
        },
        {
          key: "a_approx",
          label: compareDetail ? "A Approx" : "Approx Traffic",
          value: meanF1(sumA, sc, "approximate_traffic"),
          color: "#4a9a7e",
        },
      ];
      if (compareDetail) {
        values.push(
          {
            key: "b_exact",
            label: "B Exact",
            value: meanF1(sumB, sc, "exact_traffic"),
            color: "#c7934b",
          },
          {
            key: "b_approx",
            label: "B Approx",
            value: meanF1(sumB, sc, "approximate_traffic"),
            color: "#8fa8c2",
          },
        );
      }
      return { label: sc, values };
    });
  }, [detail, compareDetail]);

  // Side-by-side comparison diff table when Compare Run B is active
  const comparisonDiffRows = useMemo(() => {
    if (!detail || !compareDetail) return [];
    const mapB = new Map(
      compareDetail.summary.map((r) => [
        `${r.scenario}|${r.node_count}|${r.timing_jitter}|${r.attack}`,
        r,
      ]),
    );
    return detail.summary
      .filter((r) => scenarioFilter === "ALL" || r.scenario === scenarioFilter)
      .map((r) => {
        const key = `${r.scenario}|${r.node_count}|${r.timing_jitter}|${r.attack}`;
        const matchB = mapB.get(key);
        return {
          scenario: r.scenario,
          node_count: r.node_count,
          timing_jitter: r.timing_jitter,
          attack: r.attack,
          f1_a: r.f1_mean,
          f1_b: matchB ? matchB.f1_mean : null,
          delta: matchB ? r.f1_mean - matchB.f1_mean : null,
        };
      });
  }, [detail, compareDetail, scenarioFilter]);

  const job = jobQuery.data;
  const isJobActive = job?.state === "queued" || job?.state === "running";
  const pct =
    job && job.total_steps > 0 ? Math.round((job.completed_steps / job.total_steps) * 100) : 0;

  return (
    <div className="wb-exp-content">
      {/* Custom Study Submission Strip */}
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <label className="wb-field">
            <span>Nodes List</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: 96 }}
              value={nodeCountsRaw}
              onChange={(e) => setNodeCountsRaw(e.target.value)}
            />
          </label>
          <label className="wb-field">
            <span>Seeds</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: 88 }}
              value={seedsRaw}
              onChange={(e) => setSeedsRaw(e.target.value)}
            />
          </label>
          <label className="wb-field">
            <span>Jitters</span>
            <input
              type="text"
              className="wb-input mono"
              style={{ width: 88 }}
              value={jittersRaw}
              onChange={(e) => setJittersRaw(e.target.value)}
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
            <span>TTL</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 54 }}
              min={0}
              max={1000}
              value={ttl}
              onChange={(e) => setTtl(Number(e.target.value))}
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

          <button
            type="button"
            className="wb-btn is-primary"
            disabled={parsedConfig.errors.length > 0 || startMutation.isPending || isJobActive}
            onClick={handleSubmit}
          >
            <Play size={11} />
            <span>{isJobActive ? "Executing..." : "Run Custom Study"}</span>
          </button>

          <button
            type="button"
            className="wb-btn"
            onClick={() => void runsQuery.refetch()}
            title="Refresh saved runs under results/processed/custom_runs/"
          >
            <RefreshCw size={11} />
          </button>
        </div>

        {parsedConfig.errors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {parsedConfig.errors.join(" · ")}
          </div>
        ) : null}
        {startMutation.error ? (
          <div className="wb-inline-error mono" role="alert">
            Submit failed: {(startMutation.error as Error).message}
          </div>
        ) : null}
      </div>

      {/* MATLAB-style Execution Progress & Provenance Strip */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">
            <FolderArchive size={10} style={{ marginRight: 4, verticalAlign: "middle" }} />
            Isolated: results/processed/custom_runs/
          </span>
          {job ? (
            <div className="wb-job-progress">
              <span className={`wb-state-badge ${job.state === "completed" ? "active" : ""}`}>
                {job.state.toUpperCase()}
              </span>
              <div className="wb-progress-track">
                <div className="wb-progress-fill" style={{ width: `${pct}%` }} />
              </div>
              <span>
                {job.completed_steps}/{job.total_steps} steps ({pct}%) · {job.status_message}
              </span>
              {job.error ? <span style={{ color: "#e08787" }}>{job.error}</span> : null}
            </div>
          ) : (
            <span>Saved custom runs: {runs.length} (Canonical CSVs never modified)</span>
          )}
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} /> Custom Study Archive (Evaluator Ground Truth)
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {/* Saved Custom Runs Selector + Compare Strip */}
        <div className="wb-custom-toolbar">
          <label className="wb-field">
            <span>Inspect Run</span>
            <select
              className="wb-select"
              value={selectedRunId ?? ""}
              onChange={(e) => setSelectedRunId(e.target.value || null)}
            >
              {runs.length === 0 ? (
                <option value="">No custom runs saved yet</option>
              ) : (
                runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · N=[{r.node_counts.join(",")}] · seeds=[{r.seeds.join(",")}]
                  </option>
                ))
              )}
            </select>
          </label>

          <label className="wb-field">
            <GitCompare size={11} />
            <span>Compare With</span>
            <select
              className="wb-select"
              value={compareRunId}
              onChange={(e) => setCompareRunId(e.target.value)}
            >
              <option value="NONE">None (Single Run)</option>
              {runs
                .filter((r) => r.run_id !== selectedRunId)
                .map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · N=[{r.node_counts.join(",")}]
                  </option>
                ))}
            </select>
          </label>

          <div className="wb-pill-toggle-group">
            <button
              type="button"
              className={`wb-btn ${detailTab === "summary" ? "is-active" : ""}`}
              onClick={() => setDetailTab("summary")}
            >
              Summary Table
            </button>
            <button
              type="button"
              className={`wb-btn ${detailTab === "transitions" ? "is-active" : ""}`}
              onClick={() => setDetailTab("transitions")}
            >
              Per-Transition Rows
            </button>
          </div>

          <label className="wb-field">
            <span>Scenario</span>
            <select
              className="wb-select"
              value={scenarioFilter}
              onChange={(e) => setScenarioFilter(e.target.value as "ALL" | ScenarioCode)}
            >
              <option value="ALL">All</option>
              <option value="B0">B0</option>
              <option value="B1">B1</option>
              <option value="B2">B2</option>
              <option value="B3">B3</option>
            </select>
          </label>

          {detailTab === "transitions" && detail ? (
            <label className="wb-field">
              <span>Seed</span>
              <select
                className="wb-select"
                value={seedFilter}
                onChange={(e) => setSeedFilter(e.target.value)}
              >
                <option value="ALL">All</option>
                {detail.metadata.seeds.map((s) => (
                  <option key={s} value={String(s)}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <button
            type="button"
            className="wb-btn"
            disabled={!detail}
            onClick={() =>
              detail &&
              downloadCsv(
                `${detail.metadata.run_id}_${detailTab}.csv`,
                (detailTab === "summary"
                  ? filteredSummary
                  : filteredTransitions) as unknown as Record<string, unknown>[],
              )
            }
          >
            <Download size={11} />
            <span>Export CSV</span>
          </button>
          <button
            type="button"
            className="wb-btn"
            disabled={!detail}
            onClick={() =>
              detail && downloadJson(`${detail.metadata.run_id}.json`, detail)
            }
          >
            <Download size={11} />
            <span>JSON</span>
          </button>
        </div>

        {detail ? (
          <>
            <div className="wb-custom-meta mono">
              <CheckCircle2 size={12} style={{ color: "#4a9a7e" }} />
              <span>
                Run <strong>{detail.metadata.run_id}</strong> · Created{" "}
                {detail.metadata.created_utc} · Epochs [{detail.metadata.epochs.join(", ")}] · TTL{" "}
                {detail.metadata.ttl} · Delay {detail.metadata.transmission_delay} · Tol δ=
                {detail.metadata.approximate_timing_tolerance}
              </span>
            </div>

            {compareDetail && comparisonDiffRows.length > 0 ? (
              <div className="wb-table-frame" style={{ marginBottom: 10 }}>
                <table className="wb-research-table">
                  <thead>
                    <tr className="wb-group-head">
                      <th colSpan={4}>Matched Configuration (Run A vs Run B)</th>
                      <th colSpan={3} className="is-steel">
                        Mean F1 Comparison ({detail.metadata.run_id} vs{" "}
                        {compareDetail.metadata.run_id})
                      </th>
                    </tr>
                    <tr>
                      <th>Scenario</th>
                      <th>Nodes</th>
                      <th>Jitter</th>
                      <th>Attack</th>
                      <th>Run A F1</th>
                      <th>Run B F1</th>
                      <th>Δ (A - B)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisonDiffRows.map((row, i) => (
                      <tr key={i}>
                        <td className="mono">
                          <strong>{row.scenario}</strong>
                        </td>
                        <td className="mono num">{row.node_count}</td>
                        <td className="mono num">{row.timing_jitter}</td>
                        <td className="mono">{row.attack}</td>
                        <td className="mono num">{fmt4(row.f1_a)}</td>
                        <td className="mono num">{fmt4(row.f1_b)}</td>
                        <td className="mono num">
                          {row.delta === null
                            ? "No match in B"
                            : `${row.delta >= 0 ? "+" : ""}${row.delta.toFixed(4)}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}

            <div className="wb-table-frame">
              {detailTab === "summary" ? (
                <table className="wb-research-table">
                  <thead>
                    <tr className="wb-group-head">
                      <th colSpan={4}>Custom Study Parameters</th>
                      <th colSpan={7} className="is-sage">
                        Privacy Leakage: Identity Correlation Summary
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
                    {filteredSummary.map((r, i) => (
                      <tr key={i}>
                        <td className="mono">
                          <strong>{r.scenario}</strong>
                        </td>
                        <td className="mono num">{r.node_count}</td>
                        <td className="mono num">{r.timing_jitter}</td>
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
                        <td className="mono num">{r.seed_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table className="wb-research-table">
                  <thead>
                    <tr className="wb-group-head">
                      <th colSpan={7}>Transition Trial</th>
                      <th colSpan={3} className="is-sage">
                        Per-Transition Correlation Metrics
                      </th>
                    </tr>
                    <tr>
                      <th>Scenario</th>
                      <th>Nodes</th>
                      <th>Seed</th>
                      <th>Jitter</th>
                      <th>Prev Ep</th>
                      <th>Curr Ep</th>
                      <th>Attack</th>
                      <th>Precision</th>
                      <th>Recall</th>
                      <th>F1 Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredTransitions.slice(0, 300).map((r, i) => (
                      <tr key={i}>
                        <td className="mono">
                          <strong>{r.scenario}</strong>
                        </td>
                        <td className="mono num">{r.node_count}</td>
                        <td className="mono num">{r.seed}</td>
                        <td className="mono num">{r.timing_jitter}</td>
                        <td className="mono num">{r.previous_epoch}</td>
                        <td className="mono num">{r.current_epoch}</td>
                        <td className="mono">{r.attack}</td>
                        <td className="mono num">{fmt4(r.precision)}</td>
                        <td className="mono num">{fmt4(r.recall)}</td>
                        <td className="mono num">{fmt4(r.f1_score)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="wb-exp-charts-grid">
              <GroupedBarChart
                title={
                  compareDetail
                    ? `Custom Run Comparison (${detail.metadata.run_id} vs ${compareDetail.metadata.run_id})`
                    : `Custom Run Mean F1 Across B0–B3 (${detail.metadata.run_id})`
                }
                subtitle="Mean correlation F1 aggregated across selected node counts, seeds, and jitters"
                items={chartItems}
                maxValue={1.0}
              />
            </div>
          </>
        ) : (
          <div className="wb-notice-box">
            No custom study runs found under <code>results/processed/custom_runs/</code>. Configure
            node counts, seeds, timing jitters, and epochs above and click{" "}
            <strong>Run Custom Study</strong> to execute an isolated custom experiment.
          </div>
        )}
      </div>
    </div>
  );
}
