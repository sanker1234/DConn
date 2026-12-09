import {
  computeObserverStaticDynamicComparison,
  computeStaticDynamicComparison,
  getPairedScenarioPair,
} from "../../../utils/identityTimeline";
import type {
  CorrelationAttackKind,
  EvaluatorIdentityInvestigationResponse,
  IdentityInvestigationConfig,
  ObserverIdentityInvestigationResponse,
} from "../../../types/api";

const ATTACK_LABELS: Record<CorrelationAttackKind, string> = {
  direct: "Direct Same-ID",
  exact_traffic: "Exact Traffic Fingerprint",
  approximate_traffic: "Approx. Traffic Fingerprint",
};

function fmt4(v: number): string {
  return Number.isFinite(v) ? v.toFixed(4) : "N/A";
}

function fmtSigned4(v: number): string {
  if (!Number.isFinite(v)) return "N/A";
  if (Math.abs(v) < 0.00005) return "0.0000";
  return `${v > 0 ? "+" : ""}${v.toFixed(4)}`;
}

function fmtSignedInt(v: number): string {
  if (v === 0) return "0";
  return `${v > 0 ? "+" : ""}${v}`;
}

interface IdentityComparisonPanelProps {
  config: IdentityInvestigationConfig;
  isObserver: boolean;
  primaryEvalData: EvaluatorIdentityInvestigationResponse | null;
  primaryObsData: ObserverIdentityInvestigationResponse | null;
  partnerEvalData: EvaluatorIdentityInvestigationResponse | null;
  partnerObsData: ObserverIdentityInvestigationResponse | null;
  isLoading: boolean;
  error: Error | null;
}

export function IdentityComparisonPanel({
  config,
  isObserver,
  primaryEvalData,
  primaryObsData,
  partnerEvalData,
  partnerObsData,
  isLoading,
  error,
}: IdentityComparisonPanelProps) {
  const pair = getPairedScenarioPair(config.scenario);
  const activeIsStatic = config.scenario === pair.staticScenario;

  const staticEval = activeIsStatic ? primaryEvalData : partnerEvalData;
  const dynamicEval = activeIsStatic ? partnerEvalData : primaryEvalData;
  const staticObs = activeIsStatic ? primaryObsData : partnerObsData;
  const dynamicObs = activeIsStatic ? partnerObsData : primaryObsData;

  return (
    <div className="wb-id-analytics-pane">
      <div className="wb-id-analytics-explain mono">
        <strong>Matched Static ({pair.staticScenario}) vs Dynamic ({pair.dynamicScenario})</strong>{" "}
        · {pair.disclosureLabel} · Shared N={config.node_count}, seed={config.seed}, epochs=[
        {config.epochs.join(",")}], ttl={config.ttl}, delay={config.transmission_delay}, jitter=
        {config.timing_jitter}, tol δ={config.timing_tolerance}. Static uses{" "}
        <code>stable-node-X</code> across all epochs; Dynamic rotates 128-bit domain-separated{" "}
        <code>HMAC-SHA256</code> app pseudonyms every epoch.
      </div>

      {error ? (
        <div className="wb-inline-error mono" role="alert">
          Comparison API Error: {error.message}
        </div>
      ) : null}

      {isLoading ? (
        <div className="wb-note mono" style={{ padding: 10 }}>
          Loading paired {activeIsStatic ? pair.dynamicScenario : pair.staticScenario} scenario for
          matched Static vs Dynamic comparison...
        </div>
      ) : isObserver ? (
        staticObs && dynamicObs ? (
          (() => {
            const cmp = computeObserverStaticDynamicComparison(staticObs, dynamicObs);
            return (
              <div className="wb-id-table-scroll">
                <table className="wb-research-table wb-id-summary-table">
                  <thead>
                    <tr>
                      <th>Attack Method</th>
                      <th>{pair.staticScenario} · Static Candidates</th>
                      <th>{pair.dynamicScenario} · Dynamic Candidates</th>
                      <th>Delta (Dyn − Stat)</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="mono">Direct Same-ID</td>
                      <td className="mono num">{cmp.staticCounts.directCandidates}</td>
                      <td className="mono num">{cmp.dynamicCounts.directCandidates}</td>
                      <td className="mono num">{fmtSignedInt(cmp.deltaDirect)}</td>
                    </tr>
                    <tr>
                      <td className="mono">Exact Traffic Fingerprint</td>
                      <td className="mono num">{cmp.staticCounts.exactCandidates}</td>
                      <td className="mono num">{cmp.dynamicCounts.exactCandidates}</td>
                      <td className="mono num">{fmtSignedInt(cmp.deltaExact)}</td>
                    </tr>
                    <tr>
                      <td className="mono">Approx. Traffic Fingerprint</td>
                      <td className="mono num">{cmp.staticCounts.approximateCandidates}</td>
                      <td className="mono num">{cmp.dynamicCounts.approximateCandidates}</td>
                      <td className="mono num">{fmtSignedInt(cmp.deltaApproximate)}</td>
                    </tr>
                  </tbody>
                </table>
                <div className="wb-note mono" style={{ padding: "6px 8px" }}>
                  Observer Mode: Precision, Recall, F1, TP, FP, and FN remain withheld server-side;
                  candidate counts reflect deterministic attacker link proposals only.
                </div>
              </div>
            );
          })()
        ) : (
          <div className="wb-note mono" style={{ padding: 10 }}>
            No comparison observations available.
          </div>
        )
      ) : staticEval && dynamicEval ? (
        (() => {
          const rows = computeStaticDynamicComparison(staticEval, dynamicEval);
          return (
            <div className="wb-id-table-scroll">
              <table className="wb-research-table wb-id-summary-table">
                <thead>
                  <tr>
                    <th>Attack Method</th>
                    <th>{pair.staticScenario} (Static) P / R / F1</th>
                    <th>{pair.staticScenario} TP/FP/FN</th>
                    <th>{pair.dynamicScenario} (Dynamic) P / R / F1</th>
                    <th>{pair.dynamicScenario} TP/FP/FN</th>
                    <th>Δ F1 (Dyn − Stat)</th>
                    <th>Δ TP / FP / FN</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.attack}>
                      <td className="mono">{ATTACK_LABELS[r.attack]}</td>
                      <td className="mono">
                        {fmt4(r.staticMetrics.precision)} / {fmt4(r.staticMetrics.recall)} /{" "}
                        <strong>{fmt4(r.staticMetrics.f1)}</strong>
                      </td>
                      <td className="mono">
                        {r.staticMetrics.tp} / {r.staticMetrics.fp} / {r.staticMetrics.fn}
                      </td>
                      <td className="mono">
                        {fmt4(r.dynamicMetrics.precision)} / {fmt4(r.dynamicMetrics.recall)} /{" "}
                        <strong>{fmt4(r.dynamicMetrics.f1)}</strong>
                      </td>
                      <td className="mono">
                        {r.dynamicMetrics.tp} / {r.dynamicMetrics.fp} / {r.dynamicMetrics.fn}
                      </td>
                      <td className="mono">
                        <span
                          className={`wb-verdict-badge ${
                            r.deltaF1 < -0.0001
                              ? "is-tp"
                              : r.deltaF1 > 0.0001
                                ? "is-fp"
                                : "is-truth"
                          }`}
                        >
                          {fmtSigned4(r.deltaF1)}
                        </span>
                      </td>
                      <td className="mono">
                        {fmtSignedInt(r.deltaTp)} / {fmtSignedInt(r.deltaFp)} /{" "}
                        {fmtSignedInt(r.deltaFn)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        })()
      ) : (
        <div className="wb-note mono" style={{ padding: 10 }}>
          No evaluator comparison results available.
        </div>
      )}
    </div>
  );
}
