import type {
  EvaluatorTTLCandidateEdge,
  EvaluatorTTLCandidateObservation,
  EvaluatorTTLScenarioView,
  ObserverTTLCandidateEdge,
  ObserverTTLCandidateObservation,
  ObserverTTLScenarioView,
  Perspective,
  TTLInferenceTarget,
} from "../../../types/api";
import { formatCompactId } from "../../../utils/topologyLayout";
import { ttlPairKey, type PositionedTTLNode, type RenderedTTLEdge } from "./ttlForensicsUtils";

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

interface TTLObservationInspectorProps {
  scenario: string;
  perspective: Perspective;
  obsScenario: ObserverTTLScenarioView | null;
  evalScenario: EvaluatorTTLScenarioView | null;
  evalTarget: TTLInferenceTarget;
  onChangeEvalTarget: (target: TTLInferenceTarget) => void;
  nodes: PositionedTTLNode[];
  edges: RenderedTTLEdge[];
  selectedNodeKey: number | null;
  selectedEdge: [number, number] | null;
  selectedObsIndex: number | null;
  onSelectNode: (nodeKey: number | null) => void;
  onSelectObservation: (obsIndex: number) => void;
}

export function TTLObservationInspector({
  scenario,
  perspective,
  obsScenario,
  evalScenario,
  evalTarget,
  onChangeEvalTarget,
  nodes,
  edges,
  selectedNodeKey,
  selectedEdge,
  selectedObsIndex,
  onSelectNode,
  onSelectObservation,
}: TTLObservationInspectorProps) {
  const isObserver = perspective === "observer";
  const sc = isObserver ? obsScenario : evalScenario;
  const nodeByKey = new Map(nodes.map((n) => [n.key, n]));
  const selectedEdgeKey = selectedEdge ? ttlPairKey(selectedEdge[0], selectedEdge[1]) : null;
  const activeEdge = selectedEdgeKey
    ? edges.find((e) => e.key === selectedEdgeKey) ?? null
    : null;
  const activeNode = selectedNodeKey !== null ? nodeByKey.get(selectedNodeKey) ?? null : null;

  const diag = sc?.diagnostics;
  const activeObs:
    | ObserverTTLCandidateObservation
    | EvaluatorTTLCandidateObservation
    | null =
    sc && selectedObsIndex !== null
      ? sc.candidate_observations[selectedObsIndex] ?? null
      : null;

  const evalCandEdge: EvaluatorTTLCandidateEdge | undefined =
    !isObserver && evalScenario && selectedEdgeKey
      ? evalScenario.candidate_edges.find(
          (e) => ttlPairKey(e.u, e.v) === selectedEdgeKey,
        )
      : undefined;
  const obsCandEdge: ObserverTTLCandidateEdge | undefined =
    isObserver && obsScenario && selectedEdgeKey
      ? obsScenario.candidate_edges.find(
          (e) => ttlPairKey(e.u_slot, e.v_slot) === selectedEdgeKey,
        )
      : undefined;

  const activeTargetView = !isObserver && evalScenario
    ? evalTarget === "first_arrival_forwarding_edges"
      ? evalScenario.first_arrival_target
      : evalScenario.physical_target
    : null;

  const supportingIndices =
    activeEdge?.supportingObservationIndices.length
      ? activeEdge.supportingObservationIndices
      : evalCandEdge?.supporting_observation_indices ??
        obsCandEdge?.supporting_observation_indices ??
        [];

  const hasActiveSelection = Boolean(activeEdge || activeObs || activeNode);

  const selectionSection = (
    <>
      {/* Selected Candidate Edge Evidence & Supporting Child Observations */}
      {activeEdge ? (
        <div className="wb-kv-section wb-kv-section-priority">
          <div className="wb-kv-sec-head">
            <span className="wb-panel-title">Candidate Edge Evidence</span>
            <span
              className={`wb-verdict-badge is-${
                activeEdge.status === "ambiguous" || activeEdge.status === "unique"
                  ? "candidate"
                  : activeEdge.status
              }`}
            >
              {activeEdge.status.toUpperCase()}
            </span>
          </div>

          <div className="wb-kv-row">
            <span className="wb-kv-k">Endpoint A</span>
            <span className="wb-kv-v">
              <button
                type="button"
                className="wb-link-btn mono"
                onClick={() => onSelectNode(activeEdge.u)}
              >
                {isObserver
                  ? formatCompactId(nodeByKey.get(activeEdge.u)?.visibleId ?? String(activeEdge.u), "list")
                  : `node-${activeEdge.u}`}
              </button>
            </span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Endpoint B</span>
            <span className="wb-kv-v">
              <button
                type="button"
                className="wb-link-btn mono"
                onClick={() => onSelectNode(activeEdge.v)}
              >
                {isObserver
                  ? formatCompactId(nodeByKey.get(activeEdge.v)?.visibleId ?? String(activeEdge.v), "list")
                  : `node-${activeEdge.v}`}
              </button>
            </span>
          </div>

          <div className="wb-metric-grid" style={{ marginTop: 6 }}>
            <div className="wb-metric-tile">
              <span className="wb-metric-tile-k">Support Count</span>
              <span className="wb-metric-tile-v mono">{activeEdge.support}</span>
            </div>
            <div className="wb-metric-tile">
              <span className="wb-metric-tile-k">Fractional Weight</span>
              <span className="wb-metric-tile-v mono">{activeEdge.fractionalWeight.toFixed(4)}</span>
            </div>
          </div>

          <div className="wb-kv-row" style={{ marginTop: 4 }}>
            <span className="wb-kv-k">Fractional Weight Allocation</span>
            <span className="wb-kv-v">{activeEdge.fractionalWeight.toFixed(4)}</span>
          </div>
          <div className="wb-note">
            Fractional weight allocates <code>1/|P(v)|</code> across candidate parents for each supporting event — an ambiguity metric, <strong>not</strong> a statistical probability of physical adjacency.
          </div>

          <div className="wb-tree-group-label" style={{ paddingLeft: 0, marginTop: 6 }}>
            SUPPORTING CHILD OBSERVATIONS ({supportingIndices.length})
          </div>
          {supportingIndices.length === 0 ? (
            <div className="wb-note">No supporting observations emitted under active mode.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              {supportingIndices.map((obsIdx) => {
                const obs = sc?.candidate_observations[obsIdx];
                if (!obs) return null;
                const isSel = selectedObsIndex === obsIdx;
                return (
                  <button
                    key={`sup-${obsIdx}`}
                    type="button"
                    className={`wb-tree-item ${isSel ? "is-selected" : ""}`}
                    onClick={() => onSelectObservation(obsIdx)}
                  >
                    <span>
                      {obs.message_id} · {formatCompactId(obs.child_visible, "label")} (ttl={obs.child_ttl})
                    </span>
                    <span className="wb-tree-meta">|P|={obs.candidate_count}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      ) : null}

      {/* Selected Child Event P(v) Detail */}
      {activeObs ? (
        <div className="wb-kv-section wb-kv-section-priority">
          <div className="wb-kv-sec-head">
            <span className="wb-panel-title">Child Observation P(v)</span>
            <span className="wb-pill mono">|P(v)|={activeObs.candidate_count}</span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Message ID</span>
            <span className="wb-kv-v">{activeObs.message_id}</span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Child Visible ID</span>
            <span className="wb-kv-v" title={activeObs.child_visible}>
              {formatCompactId(activeObs.child_visible, "list")}
            </span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Child TTL / Time</span>
            <span className="wb-kv-v">
              ttl={activeObs.child_ttl} · {activeObs.child_time.toFixed(4)}u
            </span>
          </div>
          {!isObserver ? (
            <div className="wb-kv-row">
              <span className="wb-kv-k">True First-Arrival Parent</span>
              <span className="wb-kv-v">
                {(activeObs as EvaluatorTTLCandidateObservation).true_first_arrival_parent !== null
                  ? `node-${(activeObs as EvaluatorTTLCandidateObservation).true_first_arrival_parent}`
                  : "None (Root/Source)"}
              </span>
            </div>
          ) : null}

          <div className="wb-tree-group-label" style={{ paddingLeft: 0, marginTop: 6 }}>
            CANDIDATE PARENTS P(v) ({activeObs.candidate_count})
          </div>
          {activeObs.candidate_parents.length === 0 ? (
            <div className="wb-note">
              Zero candidates (<code>|P(v)| = 0</code>; source origin or no upstream TTL+1 within window).
            </div>
          ) : (
            <>
              <div className="wb-chip-wrap">
                {activeObs.candidate_parents.map((pVisible, i) => {
                  const parentKey = isObserver
                    ? (activeObs as ObserverTTLCandidateObservation).candidate_parent_slots[i]
                    : (activeObs as EvaluatorTTLCandidateObservation).candidate_parent_ids[i];
                  const isTruthParent =
                    !isObserver &&
                    (activeObs as EvaluatorTTLCandidateObservation).true_first_arrival_parent ===
                      parentKey;
                  const chipLabel = isObserver
                    ? formatCompactId(pVisible, "label")
                    : `n${parentKey} (${formatCompactId(pVisible, "label")})`;
                  return typeof parentKey === "number" ? (
                    <button
                      key={`pv-${pVisible}-${i}`}
                      type="button"
                      className={`wb-link-btn mono ${isTruthParent ? "is-truth-chip" : ""}`}
                      title={`${isObserver ? `slot-${parentKey}` : `node-${parentKey}`} · ${pVisible}`}
                      onClick={() => onSelectNode(parentKey)}
                    >
                      {chipLabel}
                      {isTruthParent ? " ✓" : ""}
                    </button>
                  ) : (
                    <span key={`pv-${pVisible}-${i}`} className="wb-pill mono" title={pVisible}>
                      {formatCompactId(pVisible, "list")}
                    </span>
                  );
                })}
              </div>
              {activeObs.candidate_count >= 2 ? (
                <div className="wb-note">
                  Multiple candidates can explain this event; causality alone cannot isolate one parent.
                </div>
              ) : null}
            </>
          )}
        </div>
      ) : null}

      {/* Selected Node Summary */}
      {activeNode ? (
        <div className="wb-kv-section wb-kv-section-priority">
          <div className="wb-kv-sec-head">
            <span className="wb-panel-title">Node Evidence</span>
            <span className="wb-pill mono">
              {isObserver ? `slot-${activeNode.key}` : `node-${activeNode.key}`}
            </span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Visible ID</span>
            <span className="wb-kv-v" title={activeNode.visibleId}>
              {formatCompactId(activeNode.visibleId, "list")}
            </span>
          </div>
          <div className="wb-kv-row">
            <span className="wb-kv-k">Observed TX Count</span>
            <span className="wb-kv-v">{activeNode.txCount}</span>
          </div>
          {!isObserver && activeNode.rawEvaluator ? (
            <>
              <div className="wb-kv-row">
                <span className="wb-kv-k">True Degree</span>
                <span className="wb-kv-v">{activeNode.rawEvaluator.degree}</span>
              </div>
              <div className="wb-kv-row">
                <span className="wb-kv-k">Candidate Neighbours</span>
                <span className="wb-kv-v">
                  [{activeNode.rawEvaluator.candidate_neighbours.join(", ")}]
                </span>
              </div>
            </>
          ) : null}
        </div>
      ) : null}
    </>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0 }}>
      <div className="wb-panel-head">
        <span className="wb-panel-title">TTL Forensic Inspector</span>
        <span className="wb-pill mono">{scenario}</span>
      </div>

      <div className="wb-panel-body">
        {hasActiveSelection ? selectionSection : null}

        {/* Evaluator-Only Separate Target Selector & Dual-Target Metrics */}
        {!isObserver && evalScenario && activeTargetView ? (
          <div className="wb-kv-section">
            <div className="wb-kv-sec-head">
              <span className="wb-panel-title">Evaluator Target Scoring</span>
              <span className="wb-prov-badge is-eval">Truth Grounded</span>
            </div>

            <div className="wb-pill-toggle-group" style={{ width: "100%", marginBottom: 6 }} role="group" aria-label="Evaluator Target Selector">
              <button
                type="button"
                className={`wb-btn ${
                  evalTarget === "first_arrival_forwarding_edges" ? "is-active" : ""
                }`}
                style={{ flex: 1 }}
                onClick={() => onChangeEvalTarget("first_arrival_forwarding_edges")}
              >
                Target 1: Forwarding
              </button>
              <button
                type="button"
                className={`wb-btn ${evalTarget === "physical_graph_edges" ? "is-active" : ""}`}
                style={{ flex: 1 }}
                onClick={() => onChangeEvalTarget("physical_graph_edges")}
              >
                Target 2: Physical Graph
              </button>
            </div>

            <div className="wb-kv-row">
              <span className="wb-kv-k">Selected Target</span>
              <span className="wb-kv-v is-code-tag">{activeTargetView.target}</span>
            </div>

            <div className="wb-metric-grid" style={{ marginTop: 4 }}>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Inferred / Target</span>
                <span className="wb-metric-tile-v mono">
                  {activeTargetView.metrics.inferred_edge_count} / {activeTargetView.metrics.target_edge_count}
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">TP / FP / FN</span>
                <span className="wb-metric-tile-v mono">
                  {activeTargetView.metrics.true_positives} / {activeTargetView.metrics.false_positives} /{" "}
                  {activeTargetView.metrics.false_negatives}
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Precision / Recall</span>
                <span className="wb-metric-tile-v mono">
                  {fmt4(activeTargetView.metrics.precision)} / {fmt4(activeTargetView.metrics.recall)}
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">F1 / Jaccard</span>
                <span className="wb-metric-tile-v mono">
                  {fmt4(activeTargetView.metrics.f1_score)} / {fmt4(activeTargetView.metrics.jaccard)}
                </span>
              </div>
            </div>

            <div className="wb-tree-group-label" style={{ paddingLeft: 0, marginTop: 6 }}>
              OTHER TARGET + BASELINE REFERENCE
            </div>
            <div className="wb-kv-row">
              <span className="wb-kv-k">
                {evalTarget === "first_arrival_forwarding_edges"
                  ? "Target 2 (Physical) F1 / J"
                  : "Target 1 (Forwarding) F1 / J"}
              </span>
              <span className="wb-kv-v">
                {evalTarget === "first_arrival_forwarding_edges"
                  ? `${fmt4(evalScenario.physical_target.metrics.f1_score)} / ${fmt4(evalScenario.physical_target.metrics.jaccard)}`
                  : `${fmt4(evalScenario.first_arrival_target.metrics.f1_score)} / ${fmt4(evalScenario.first_arrival_target.metrics.jaccard)}`}
              </span>
            </div>
            <div className="wb-kv-row">
              <span className="wb-kv-k">Announcement-Only F1 / J</span>
              <span className="wb-kv-v">
                {fmt4(evalScenario.announcement_only_metrics.f1_score)} /{" "}
                {fmt4(evalScenario.announcement_only_metrics.jaccard)}
              </span>
            </div>
            <div className="wb-note">
              Target 1 scores candidate causal edges against first-arrival forwarding tree edges; Target 2 scores against full NetworkX physical edges. Candidate links never prove physical adjacency.
            </div>
          </div>
        ) : null}

        {/* 7 Observer-Side TTL Diagnostics (Always Available) */}
        {diag ? (
          <div className="wb-kv-section">
            <div className="wb-kv-sec-head">
              <span className="wb-panel-title">TTL Ambiguity Diagnostics</span>
              <span className={`wb-prov-badge ${isObserver ? "is-obs" : "is-eval"}`}>
                {isObserver ? "Observer" : "Derived"}
              </span>
            </div>

            <div className="wb-metric-grid">
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Evaluated Events</span>
                <span className="wb-metric-tile-v mono">{diag.evaluated_child_events}</span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Mean / Max |P(v)|</span>
                <span className="wb-metric-tile-v mono">
                  {diag.mean_candidate_set_size.toFixed(3)} / {diag.max_candidate_set_size}
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Unique (|P|=1)</span>
                <span className="wb-metric-tile-v mono" style={{ color: "var(--accent-secondary-text)" }}>
                  {diag.unique_candidate_events} ({fmt4(diag.unique_candidate_fraction)})
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Ambiguous / P=0</span>
                <span className="wb-metric-tile-v mono">
                  <span style={{ color: "var(--accent-primary-text)" }}>{diag.ambiguous_events}</span>
                  {" / "}
                  {diag.no_candidate_events}
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Delay Window</span>
                <span className="wb-metric-tile-v mono">
                  [{sc?.min_delay.toFixed(2)}, {sc?.max_delay.toFixed(2)}] u
                </span>
              </div>
              <div className="wb-metric-tile">
                <span className="wb-metric-tile-k">Candidate Edges</span>
                <span className="wb-metric-tile-v mono">{sc?.candidate_edges.length ?? 0}</span>
              </div>
            </div>
          </div>
        ) : null}

        {!hasActiveSelection ? (
          <div className="wb-note">
            Click any candidate edge, child event, or node to inspect supporting observations and{" "}
            <code>P(v)</code> parent candidates.
          </div>
        ) : null}
      </div>
    </div>
  );
}
