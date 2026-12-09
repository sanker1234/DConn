import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Image as ImageIcon, ShieldAlert, X, ZoomIn } from "lucide-react";
import { fetchStage4Dataset, fetchStage4Figures } from "../../../api/client";
import type { ScenarioCode, Stage4FigureInfo } from "../../../types/api";
import { STUDIO_CHART_COLORS } from "../../../utils/workspaceHelpers";
import { GroupedBarChart, MultiLineChart } from "../../charts/ResearchCharts";

const SCENARIOS: ScenarioCode[] = ["B0", "B1", "B2", "B3"];

export function Stage4GalleryPane() {
  const [selectedN, setSelectedN] = useState<number>(50);
  const [selectedJitter, setSelectedJitter] = useState<number>(0.2);
  const [lineView, setLineView] = useState<"workload" | "ttl">("workload");
  const [zoomedFigure, setZoomedFigure] = useState<Stage4FigureInfo | null>(null);

  useEffect(() => {
    if (!zoomedFigure) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setZoomedFigure(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [zoomedFigure]);

  const figuresQuery = useQuery({
    queryKey: ["stage4-figures"],
    queryFn: fetchStage4Figures,
    staleTime: Infinity,
  });

  const wcSummaryQuery = useQuery({
    queryKey: ["stage4-gallery-wc-summary"],
    queryFn: () => fetchStage4Dataset("workload_correlation_summary"),
    staleTime: Infinity,
  });

  const ttlSummaryQuery = useQuery({
    queryKey: ["stage4-gallery-ttl-summary"],
    queryFn: () => fetchStage4Dataset("ttl_inference_summary"),
    staleTime: Infinity,
  });

  const overviewBars = useMemo(() => {
    const wcRows = wcSummaryQuery.data?.rows ?? [];
    const ttlRows = ttlSummaryQuery.data?.rows ?? [];
    if (wcRows.length === 0 || ttlRows.length === 0) return [];

    return SCENARIOS.map((sc) => {
      const findWc = (attack: string, tol?: number) => {
        const row = wcRows.find(
          (r) =>
            r.workload_regime === "stationary" &&
            r.scenario === sc &&
            Number(r.node_count) === selectedN &&
            Math.abs(Number(r.timing_jitter) - selectedJitter) < 1e-9 &&
            r.attack === attack &&
            (tol === undefined
              ? r.timing_tolerance === null
              : r.timing_tolerance !== null && Math.abs(Number(r.timing_tolerance) - tol) < 1e-9),
        );
        return row ? Number(row.f1_mean) : null;
      };

      const annRow = ttlRows.find(
        (r) =>
          r.scenario === sc &&
          Number(r.node_count) === selectedN &&
          r.attack_method === "announcement_only",
      );

      const findTtl = (target: string) => {
        const row = ttlRows.find(
          (r) =>
            r.scenario === sc &&
            Number(r.node_count) === selectedN &&
            Number(r.num_messages) === 6 &&
            r.timing_jitter !== null &&
            Math.abs(Number(r.timing_jitter) - selectedJitter) < 1e-9 &&
            r.attack_method === "ttl_causality" &&
            r.inference_mode === "unique_candidate_only" &&
            r.evaluation_target === target,
        );
        return row ? Number(row.f1_mean) : null;
      };

      return {
        label: sc,
        values: [
          { key: "direct", label: "Direct ID", value: findWc("direct"), color: STUDIO_CHART_COLORS.red },
          {
            key: "approx",
            label: "Msg-Aware Approx δ=0.45",
            value: findWc("approximate_message_aware", 0.45),
            color: STUDIO_CHART_COLORS.blue,
          },
          {
            key: "ann",
            label: "Announcement-Only",
            value: annRow ? Number(annRow.f1_mean) : null,
            color: STUDIO_CHART_COLORS.amber,
          },
          {
            key: "ttl_fwd",
            label: "TTL Unique (Forwarding)",
            value: findTtl("first_arrival_forwarding_edges"),
            color: STUDIO_CHART_COLORS.teal,
          },
          {
            key: "ttl_phys",
            label: "TTL Unique (Physical)",
            value: findTtl("physical_graph_edges"),
            color: STUDIO_CHART_COLORS.slate,
          },
        ],
      };
    });
  }, [wcSummaryQuery.data, ttlSummaryQuery.data, selectedN, selectedJitter]);

  const scalingSeries = useMemo(() => {
    if (lineView === "workload") {
      const wcRows = wcSummaryQuery.data?.rows ?? [];
      const b3 = wcRows.filter((r) => r.scenario === "B3");
      const specs = [
        {
          key: "stat_exact_0",
          label: "Stationary Exact (j=0.0)",
          regime: "stationary",
          attack: "exact_message_aware",
          jitter: 0.0,
          tol: null as number | null,
          color: STUDIO_CHART_COLORS.blue,
        },
        {
          key: "stat_approx_02",
          label: "Stationary Approx δ=0.45 (j=0.2)",
          regime: "stationary",
          attack: "approximate_message_aware",
          jitter: 0.2,
          tol: 0.45,
          color: STUDIO_CHART_COLORS.teal,
        },
        {
          key: "var_approx_02",
          label: "Varying-Sources Approx δ=0.45 (j=0.2)",
          regime: "varying_sources",
          attack: "approximate_message_aware",
          jitter: 0.2,
          tol: 0.45,
          color: STUDIO_CHART_COLORS.amber,
          dashed: true,
        },
        {
          key: "stat_direct",
          label: "Direct ID (j=0.2)",
          regime: "stationary",
          attack: "direct",
          jitter: 0.2,
          tol: null as number | null,
          color: STUDIO_CHART_COLORS.red,
          dashed: true,
        },
      ];
      return specs.map((s) => ({
        key: s.key,
        label: s.label,
        color: s.color,
        dashed: s.dashed,
        points: b3
          .filter(
            (r) =>
              r.workload_regime === s.regime &&
              r.attack === s.attack &&
              Math.abs(Number(r.timing_jitter) - s.jitter) < 1e-9 &&
              (s.tol === null
                ? r.timing_tolerance === null
                : r.timing_tolerance !== null &&
                  Math.abs(Number(r.timing_tolerance) - s.tol) < 1e-9),
          )
          .sort((a, b) => Number(a.node_count) - Number(b.node_count))
          .map((r) => ({
            x: Number(r.node_count),
            xLabel: `${r.node_count}N`,
            y: Number(r.f1_mean),
          })),
      }));
    }

    const ttlRows = ttlSummaryQuery.data?.rows ?? [];
    const b3 = ttlRows.filter(
      (r) =>
        r.scenario === "B3" &&
        r.attack_method === "ttl_causality" &&
        Number(r.num_messages) === 6 &&
        r.timing_jitter !== null &&
        Math.abs(Number(r.timing_jitter) - selectedJitter) < 1e-9,
    );
    const specs = [
      {
        key: "uniq_fwd",
        label: "Unique Cand. -> Forwarding",
        mode: "unique_candidate_only",
        target: "first_arrival_forwarding_edges",
        color: STUDIO_CHART_COLORS.teal,
      },
      {
        key: "uniq_phys",
        label: "Unique Cand. -> Physical",
        mode: "unique_candidate_only",
        target: "physical_graph_edges",
        color: STUDIO_CHART_COLORS.blue,
        dashed: true,
      },
      {
        key: "bnd_fwd",
        label: "Bounded K=2 -> Forwarding",
        mode: "ambiguity_bounded",
        target: "first_arrival_forwarding_edges",
        color: STUDIO_CHART_COLORS.amber,
      },
      {
        key: "all_phys",
        label: "All Cand. -> Physical",
        mode: "all_candidates",
        target: "physical_graph_edges",
        color: STUDIO_CHART_COLORS.red,
        dashed: true,
      },
    ];
    return specs.map((s) => ({
      key: s.key,
      label: s.label,
      color: s.color,
      dashed: s.dashed,
      points: b3
        .filter((r) => r.inference_mode === s.mode && r.evaluation_target === s.target)
        .sort((a, b) => Number(a.node_count) - Number(b.node_count))
        .map((r) => ({
          x: Number(r.node_count),
          xLabel: `${r.node_count}N`,
          y: Number(r.f1_mean),
        })),
    }));
  }, [lineView, wcSummaryQuery.data, ttlSummaryQuery.data, selectedJitter]);

  const figures = figuresQuery.data ?? [];
  const dataLoading = wcSummaryQuery.isLoading || ttlSummaryQuery.isLoading;
  const dataError = (wcSummaryQuery.error ?? ttlSummaryQuery.error) as Error | null;

  return (
    <div className="wb-exp-content">
      {/* Grouped Stage 4 Controls */}
      <div className="wb-exp-param-strip">
        <div className="wb-ttl-config-row">
          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Benchmark Slice</span>
            <label className="wb-field">
              <span>Scale (N)</span>
              <select
                className="wb-select"
                value={selectedN}
                onChange={(e) => setSelectedN(Number(e.target.value))}
              >
                <option value={10}>10 nodes</option>
                <option value={50}>50 nodes</option>
                <option value={100}>100 nodes</option>
              </select>
            </label>

            <label className="wb-field">
              <span>Timing Jitter</span>
              <select
                className="wb-select"
                value={selectedJitter}
                onChange={(e) => setSelectedJitter(Number(e.target.value))}
              >
                <option value={0.0}>0.0 u</option>
                <option value={0.2}>0.2 u</option>
              </select>
            </label>
          </div>

          <div className="wb-ttl-config-group">
            <span className="wb-ttl-group-tag">Scaling View</span>
            <div className="wb-pill-toggle-group" role="group" aria-label="Scaling Chart Domain">
              <button
                type="button"
                className={`wb-btn ${lineView === "workload" ? "is-active" : ""}`}
                onClick={() => setLineView("workload")}
              >
                Workload Scaling (B3)
              </button>
              <button
                type="button"
                className={`wb-btn ${lineView === "ttl" ? "is-active" : ""}`}
                onClick={() => setLineView("ttl")}
              >
                TTL Targets Scaling (B3)
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Status Bar */}
      <div className="wb-exp-status-bar mono">
        <div className="wb-exp-status-left">
          <span className="wb-pill">results/stage4/</span>
          <span>
            {figures.length} publication figures · Dynamic charts built from Stage 4 summary CSVs
          </span>
        </div>
        <div className="wb-exp-status-right">
          <span className="wb-prov-badge is-eval">
            <ShieldAlert size={11} aria-hidden="true" /> Accepted Stage 4 Artifacts (Read-Only)
          </span>
        </div>
      </div>

      <div className="wb-exp-scroll">
        {dataError ? (
          <div className="wb-state-banner is-error" role="alert">
            Failed to load Stage 4 summary datasets: {dataError.message}
          </div>
        ) : dataLoading ? (
          <div className="wb-state-banner" role="status">
            Loading Stage 4 summary charts from API...
          </div>
        ) : (
          <div className="wb-exp-charts-grid">
            <GroupedBarChart
              title={`Stage 4 Attack Comparison Across B0–B3 (N=${selectedN}, M=6, jitter=${selectedJitter})`}
              subtitle="Live series computed from workload_correlation_summary.csv & ttl_inference_summary.csv"
              items={overviewBars}
              maxValue={1.0}
            />
            <MultiLineChart
              title={
                lineView === "workload"
                  ? "B3 Multi-Message Correlation Scaling (Stationary vs Varying Sources)"
                  : `B3 TTL-Causality Target Comparison (M=6, jitter=${selectedJitter})`
              }
              subtitle={
                lineView === "workload"
                  ? "Mean F1 across 5 seeds from workload_correlation_summary.csv"
                  : "Separate Forwarding vs Physical targets from ttl_inference_summary.csv"
              }
              series={scalingSeries}
              xAxisLabel="Network Size (Nodes)"
              yMax={1.0}
            />
          </div>
        )}

        {/* Responsive 5-Figure Stage 4 Gallery */}
        <section className="wb-exp-detail-strip" aria-label="Stage 4 figure gallery">
          <div className="wb-exp-detail-head">
            <span className="wb-dock-title wb-title-with-icon">
              <ImageIcon size={12} aria-hidden="true" /> Stage 4 Research Figures (results/stage4/figures/)
            </span>
            <span className="mono wb-subtle-meta">
              Click or press Enter on any figure to inspect full resolution
            </span>
          </div>

          {figuresQuery.error ? (
            <div className="wb-state-banner is-error" role="alert">
              Failed to load Stage 4 figures: {(figuresQuery.error as Error).message}
            </div>
          ) : figuresQuery.isLoading ? (
            <div className="wb-state-banner" role="status">
              Loading Stage 4 figure gallery...
            </div>
          ) : figures.length === 0 ? (
            <div className="wb-state-banner" role="status">
              No Stage 4 figures available.
            </div>
          ) : (
            <div className="wb-stage4-gallery">
              {figures.map((fig) => (
                <article key={fig.filename} className="wb-stage4-card">
                  <div className="wb-stage4-card-head">
                    <div className="wb-stage4-card-meta">
                      <h3 className="wb-stage4-card-title">{fig.title}</h3>
                      <div className="mono wb-subtle-meta">
                        {fig.filename} · {(fig.size_bytes / 1024).toFixed(1)} KB
                      </div>
                    </div>
                    <div className="wb-row-actions">
                      <button
                        type="button"
                        className="wb-btn"
                        onClick={() => setZoomedFigure(fig)}
                        aria-label={`Inspect full resolution figure ${fig.title}`}
                        title="Inspect full resolution"
                      >
                        <ZoomIn size={11} aria-hidden="true" />
                        <span>Zoom</span>
                      </button>
                      <a
                        className="wb-btn"
                        href={fig.url}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`Open ${fig.title} PNG in new tab`}
                        title="Open PNG in new tab"
                      >
                        <ExternalLink size={11} aria-hidden="true" />
                      </a>
                    </div>
                  </div>
                  <p className="wb-stage4-card-desc">{fig.description}</p>
                  <button
                    type="button"
                    className="wb-stage4-img-wrap"
                    onClick={() => setZoomedFigure(fig)}
                    aria-label={`Enlarge ${fig.title}`}
                  >
                    <img
                      src={fig.url}
                      alt={fig.title}
                      className="wb-stage4-img"
                      loading="lazy"
                    />
                  </button>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      {zoomedFigure ? (
        <div
          className="wb-lightbox-backdrop"
          onClick={() => setZoomedFigure(null)}
          role="dialog"
          aria-modal="true"
          aria-label={zoomedFigure.title}
        >
          <div className="wb-lightbox-panel" onClick={(e) => e.stopPropagation()}>
            <div className="wb-stage4-card-head">
              <div>
                <h2 className="wb-stage4-card-title">{zoomedFigure.title}</h2>
                <div className="wb-stage4-card-desc">{zoomedFigure.description}</div>
              </div>
              <button
                type="button"
                className="wb-btn"
                onClick={() => setZoomedFigure(null)}
                aria-label="Close enlarged figure"
                autoFocus
              >
                <X size={12} aria-hidden="true" />
                <span>Close</span>
              </button>
            </div>
            <img
              src={zoomedFigure.url}
              alt={zoomedFigure.title}
              className="wb-lightbox-img"
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
