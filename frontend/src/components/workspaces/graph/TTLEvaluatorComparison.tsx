import { SCENARIO_CODES } from "../../../store/workbenchStore";
import type {
  EvaluatorTTLInferenceResponse,
  ObserverTTLInferenceResponse,
  ScenarioCode,
} from "../../../types/api";
import { SCENARIO_LABELS } from "../../../types/api";

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

const SHORT_SCENARIO: Record<ScenarioCode, string> = {
  B0: "Baseline",
  B1: "Dynamic ID",
  B2: "Restr. Disc.",
  B3: "Combined",
};

interface TTLEvaluatorComparisonProps {
  activeScenario: ScenarioCode;
  isObserver: boolean;
  obsData: ObserverTTLInferenceResponse | null;
  evalData: EvaluatorTTLInferenceResponse | null;
  onSelectScenario: (sc: ScenarioCode) => void;
}

export function TTLEvaluatorComparison({
  activeScenario,
  isObserver,
  obsData,
  evalData,
  onSelectScenario,
}: TTLEvaluatorComparisonProps) {
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0 }}>
      <div className="wb-panel-head" style={{ flexWrap: "nowrap" }}>
        <span className="wb-panel-title" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          B0–B3 TTL vs. Announcement
        </span>
        <span className="wb-pill mono">
          {isObserver ? "Observer Surface" : "Dual-Target Matrix"}
        </span>
      </div>

      <div style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
        {isObserver && obsData ? (
          <table className="wb-research-table wb-ttl-matrix-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Disclosure</th>
                <th className="num">Obs / TX</th>
                <th className="num">Edges</th>
                <th className="num">Uniq / Amb / P=0</th>
                <th className="num">Mean |P|</th>
                <th className="num">Uniq Frac</th>
              </tr>
            </thead>
            <tbody>
              {SCENARIO_CODES.map((sc) => {
                const s = obsData.scenarios[sc];
                const d = s.diagnostics;
                return (
                  <tr
                    key={sc}
                    className={activeScenario === sc ? "is-row-selected" : ""}
                    style={{ cursor: "pointer" }}
                    onClick={() => onSelectScenario(sc)}
                    title={`${sc} · ${SCENARIO_LABELS[sc].name}`}
                  >
                    <td className="mono">
                      <strong>{sc}</strong> · {SHORT_SCENARIO[sc]}
                    </td>
                    <td className="mono">
                      {s.disclosure_mode === "minimum_disclosure_token"
                        ? "min_token"
                        : "ordinary_list"}
                    </td>
                    <td className="mono num">
                      {s.observed_nodes} / {s.observed_tx_count}
                    </td>
                    <td className="mono num">{s.candidate_edges.length}</td>
                    <td className="mono num">
                      {d.unique_candidate_events} / {d.ambiguous_events} / {d.no_candidate_events}
                    </td>
                    <td className="mono num">{d.mean_candidate_set_size.toFixed(3)}</td>
                    <td className="mono num">{fmt4(d.unique_candidate_fraction)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : evalData ? (
          <table className="wb-research-table wb-ttl-matrix-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th className="num">Cand.</th>
                <th className="num">|P| · Uniq</th>
                <th className="num wb-col-t1">T1 Forward</th>
                <th className="num wb-col-t2">T2 Physical</th>
                <th className="num wb-col-ann">Ann. F1</th>
              </tr>
            </thead>
            <tbody>
              {SCENARIO_CODES.map((sc) => {
                const s = evalData.scenarios[sc];
                const d = s.diagnostics;
                const t1 = s.first_arrival_target.metrics;
                const t2 = s.physical_target.metrics;
                const annF1 = s.announcement_only_metrics.f1_score;
                return (
                  <tr
                    key={sc}
                    className={activeScenario === sc ? "is-row-selected" : ""}
                    style={{ cursor: "pointer" }}
                    onClick={() => onSelectScenario(sc)}
                    title={`${sc} · ${SCENARIO_LABELS[sc].name}`}
                  >
                    <td className="mono">
                      <div>
                        <strong>{sc}</strong>
                      </div>
                      <div className="wb-cell-sub">{SHORT_SCENARIO[sc]}</div>
                    </td>
                    <td className="mono num">{s.candidate_edges.length}</td>
                    <td className="mono num">
                      <div>{d.mean_candidate_set_size.toFixed(2)}</div>
                      <div className="wb-cell-sub">{fmt4(d.unique_candidate_fraction)}</div>
                    </td>
                    <td className="mono num">
                      <div>
                        <strong>{fmt4(t1.f1_score)}</strong>
                      </div>
                      <div className="wb-cell-sub">
                        {fmt4(t1.precision)}/{fmt4(t1.recall)}
                      </div>
                    </td>
                    <td className="mono num">
                      <div>
                        <strong>{fmt4(t2.f1_score)}</strong>
                      </div>
                      <div className="wb-cell-sub">
                        {fmt4(t2.precision)}/{fmt4(t2.recall)}
                      </div>
                    </td>
                    <td
                      className={`mono num ${annF1 > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                    >
                      {fmt4(annF1)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <div className="wb-note" style={{ padding: 10 }}>
            Loading B0–B3 TTL comparison...
          </div>
        )}
      </div>

      <div
        className="wb-note"
        style={{
          padding: "4px 8px",
          borderTop: "1px solid var(--border)",
          background: "var(--bg-subtle)",
          fontSize: 10,
          marginTop: 0,
        }}
      >
        B2/B3 eliminates announcement-only links (F1 = 0.0000), while TTL-causality retains uniform candidate leakage across B0–B3.
      </div>
    </div>
  );
}
