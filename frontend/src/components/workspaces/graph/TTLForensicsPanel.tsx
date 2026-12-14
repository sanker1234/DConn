import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Search } from "lucide-react";
import {
  createCustomTopologyTTLInference,
  createTTLInference,
  fetchTTLInference,
} from "../../../api/client";
import { useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  EvaluatorTTLCandidateObservation,
  EvaluatorTTLInferenceResponse,
  EvaluatorTTLScenarioView,
  ObserverTTLCandidateObservation,
  ObserverTTLInferenceResponse,
  ObserverTTLScenarioView,
  ScenarioCode,
  TTLInferenceConfig,
} from "../../../types/api";
import { formatCompactId } from "../../../utils/topologyLayout";
import { validateTTLInferenceConfig } from "../../../utils/validation";
import { TTLCandidateGraph } from "./TTLCandidateGraph";
import { TTLConfigurationPanel } from "./TTLConfigurationPanel";
import { TTLEvaluatorComparison } from "./TTLEvaluatorComparison";
import { TTLObservationInspector } from "./TTLObservationInspector";
import {
  TTL_OBS_FILTER_LABELS,
  buildEvaluatorTTLEdges,
  buildObserverTTLEdges,
  describeTTLObservationScope,
  filterTTLObservations,
  positionTTLNodes,
  ttlPairKey,
  type TTLEvalEdgeFilter,
  type TTLObservationFilter,
} from "./ttlForensicsUtils";

export function TTLForensicsPanel() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const storedCfg = useWorkbenchStore((s) => s.ttlConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setTtlConfig);
  const setTtlInferenceId = useWorkbenchStore((s) => s.setTtlInferenceId);
  const evalTarget = useWorkbenchStore((s) => s.ttlEvalTarget);
  const setEvalTarget = useWorkbenchStore((s) => s.setTtlEvalTarget);
  const selectedNodeKey = useWorkbenchStore((s) => s.graphSelectedNodeKey);
  const setSelectedNodeKey = useWorkbenchStore((s) => s.setGraphSelectedNodeKey);
  const selectedEdge = useWorkbenchStore((s) => s.graphSelectedEdge);
  const setSelectedEdge = useWorkbenchStore((s) => s.setGraphSelectedEdge);
  const analysisSourceMode = useWorkbenchStore((s) => s.analysisSourceMode);
  const selectedCustomRunId = useWorkbenchStore((s) => s.selectedCustomAnalysisRunId);
  const isCustomMode = analysisSourceMode === "custom";

  const [draft, setDraft] = useState<TTLInferenceConfig>(storedCfg);
  const [leftTab, setLeftTab] = useState<"edges" | "events" | "nodes">("edges");
  const [obsFilter, setObsFilter] = useState<TTLObservationFilter>("all");
  const [evalEdgeFilter, setEvalEdgeFilter] = useState<TTLEvalEdgeFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedObsIndex, setSelectedObsIndex] = useState<number | null>(null);

  useEffect(() => {
    setDraft(storedCfg);
  }, [storedCfg]);

  const isObserver = perspective === "observer";
  const prevIsObserverRef = useRef(isObserver);

  // Clear perspective-specific observation selection and edge filter when crossing Observer <-> Evaluator in either direction
  useEffect(() => {
    if (prevIsObserverRef.current !== isObserver) {
      setEvalEdgeFilter("all");
      setSelectedObsIndex(null);
      prevIsObserverRef.current = isObserver;
    } else if (isObserver) {
      setEvalEdgeFilter("all");
    }
  }, [isObserver]);

  const errors = useMemo(() => validateTTLInferenceConfig(draft), [draft]);

  const createQuery = useQuery({
    queryKey: isCustomMode
      ? ["ttl-inference-custom-create", selectedCustomRunId, storedCfg]
      : ["ttl-inference-create", storedCfg],
    queryFn: () =>
      isCustomMode
        ? createCustomTopologyTTLInference({
            custom_run_id: selectedCustomRunId as string,
            scenario: storedCfg.scenario,
            seed: storedCfg.seed,
            epoch: storedCfg.epoch,
            num_messages: storedCfg.num_messages,
            ttl: storedCfg.ttl,
            transmission_delay: storedCfg.transmission_delay,
            timing_jitter: storedCfg.timing_jitter,
            delay_padding: storedCfg.delay_padding,
            timing_seed: storedCfg.timing_seed,
            workload_seed: storedCfg.workload_seed,
            mode: storedCfg.mode,
            max_parent_candidates: storedCfg.max_parent_candidates,
          })
        : createTTLInference(storedCfg),
    enabled: !isCustomMode || Boolean(selectedCustomRunId),
    staleTime: Infinity,
  });

  const inferenceId = createQuery.data?.inference_id;

  useEffect(() => {
    if (inferenceId) {
      setTtlInferenceId(inferenceId);
    }
  }, [inferenceId, setTtlInferenceId]);

  // Strictly scoped to active perspective: observer never requests evaluator endpoints
  const dataQuery = useQuery({
    queryKey: ["ttl-inference-view", inferenceId, perspective],
    queryFn: () => fetchTTLInference(inferenceId as string, perspective),
    enabled: Boolean(inferenceId),
    staleTime: Infinity,
  });

  const data = dataQuery.data;
  const obsData =
    isObserver && data && data.perspective === "observer"
      ? (data as ObserverTTLInferenceResponse)
      : null;
  const evalData =
    !isObserver && data && data.perspective !== "observer"
      ? (data as EvaluatorTTLInferenceResponse)
      : null;

  const activeScenarioCode: ScenarioCode = storedCfg.scenario;
  const obsScenario: ObserverTTLScenarioView | null = obsData
    ? obsData.scenarios[activeScenarioCode]
    : null;
  const evalScenario: EvaluatorTTLScenarioView | null = evalData
    ? evalData.scenarios[activeScenarioCode]
    : null;

  const positionedNodes = useMemo(() => {
    if (isObserver && obsScenario) {
      return positionTTLNodes(obsScenario.nodes, true, obsScenario.candidate_observations);
    }
    if (!isObserver && evalScenario) {
      return positionTTLNodes(evalScenario.nodes, false, evalScenario.candidate_observations);
    }
    return [];
  }, [isObserver, obsScenario, evalScenario]);

  const allEdges = useMemo(() => {
    if (isObserver && obsScenario) {
      return buildObserverTTLEdges(obsScenario);
    }
    if (!isObserver && evalScenario) {
      return buildEvaluatorTTLEdges(
        evalScenario,
        perspective === "evaluator_truth" ? "evaluator_truth" : "evaluator_overlay",
        evalTarget,
      );
    }
    return [];
  }, [isObserver, obsScenario, evalScenario, perspective, evalTarget]);

  const nodeByKey = useMemo(
    () => new Map(positionedNodes.map((n) => [n.key, n])),
    [positionedNodes],
  );

  const selectedEdgeKey = selectedEdge ? ttlPairKey(selectedEdge[0], selectedEdge[1]) : null;
  const highlightedObsIndices = useMemo(() => {
    if (!selectedEdgeKey) return undefined;
    const match = allEdges.find((e) => e.key === selectedEdgeKey);
    if (!match || match.supportingObservationIndices.length === 0) return undefined;
    return new Set(match.supportingObservationIndices);
  }, [allEdges, selectedEdgeKey]);

  const q = searchQuery.trim().toLowerCase();

  const filteredEdges = useMemo(() => {
    return allEdges.filter((e) => {
      if (!isObserver && evalEdgeFilter !== "all" && e.status !== evalEdgeFilter) return false;
      if (!q) return true;
      const a = nodeByKey.get(e.u);
      const b = nodeByKey.get(e.v);
      return `${a?.visibleId ?? e.u} ${b?.visibleId ?? e.v} node-${e.u} node-${e.v} ${e.status}`
        .toLowerCase()
        .includes(q);
    });
  }, [allEdges, isObserver, evalEdgeFilter, q, nodeByKey]);

  const rawObservations = useMemo<
    (ObserverTTLCandidateObservation | EvaluatorTTLCandidateObservation)[]
  >(
    () =>
      (isObserver
        ? obsScenario?.candidate_observations
        : evalScenario?.candidate_observations) ?? [],
    [isObserver, obsScenario, evalScenario],
  );

  const filteredObservations = useMemo(
    () => filterTTLObservations(rawObservations, obsFilter, searchQuery, highlightedObsIndices),
    [rawObservations, obsFilter, searchQuery, highlightedObsIndices],
  );

  const obsScope = useMemo(
    () =>
      describeTTLObservationScope(
        obsFilter,
        filteredObservations.length,
        rawObservations.length,
        highlightedObsIndices,
        searchQuery,
      ),
    [obsFilter, filteredObservations.length, rawObservations.length, highlightedObsIndices, searchQuery],
  );

  const filteredNodes = useMemo(() => {
    if (!q) return positionedNodes;
    return positionedNodes.filter((n) =>
      `${n.visibleId} node-${n.key} slot-${n.key}`.toLowerCase().includes(q),
    );
  }, [positionedNodes, q]);

  const isPending = createQuery.isFetching || dataQuery.isFetching;
  const queryError = (createQuery.error ?? dataQuery.error) as Error | null;

  const handleSubmit = () => {
    if (errors.length > 0 || isPending) return;
    setSelectedObsIndex(null);
    setStoredCfg(draft);
  };

  const handleSelectEdge = (edge: [number, number] | null) => {
    setSelectedEdge(edge);
    if (edge) {
      const k = ttlPairKey(edge[0], edge[1]);
      const match = allEdges.find((e) => e.key === k);
      if (match && match.supportingObservationIndices.length > 0) {
        setSelectedObsIndex(match.supportingObservationIndices[0]);
      } else {
        setSelectedObsIndex(null);
      }
    }
  };

  const handleSelectScenario = (sc: ScenarioCode) => {
    const next = { ...storedCfg, scenario: sc };
    setDraft(next);
    setSelectedObsIndex(null);
    setStoredCfg(next);
  };

  return (
    <div style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
      <TTLConfigurationPanel
        draft={draft}
        errors={errors}
        isPending={isPending}
        queryError={queryError}
        perspective={perspective}
        disclosureMode={obsScenario?.disclosure_mode}
        customModeActive={isCustomMode}
        customNodeCount={data?.config.node_count}
        onChangeDraft={setDraft}
        onSubmit={handleSubmit}
      />

      {/* Search Bar & Target Switcher */}
      <div className="wb-id-subbar" style={{ padding: "4px 10px" }}>
        <div className="wb-field" style={{ flex: 1, maxWidth: 280 }}>
          <Search size={12} />
          <input
            type="text"
            className="wb-input mono"
            style={{ width: "100%" }}
            placeholder="Filter IDs, message_id, candidate parents..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>

        <div className="wb-pill-toggle-group" role="group" aria-label="Child Event Filter">
          {(["all", "unique", "ambiguous", "none"] as TTLObservationFilter[]).map((fid) => (
            <button
              key={fid}
              type="button"
              className={`wb-btn ${obsFilter === fid ? "is-active" : ""}`}
              onClick={() => {
                setObsFilter(fid);
                setLeftTab("events");
              }}
            >
              {TTL_OBS_FILTER_LABELS[fid]}
            </button>
          ))}
        </div>

        {selectedEdge ? (
          <button
            type="button"
            className="wb-btn"
            onClick={() => handleSelectEdge(null)}
          >
            Clear Edge Filter
          </button>
        ) : null}
      </div>

      <div className="wb-id-main-body">
        <PanelGroup direction="horizontal" autoSaveId="dconn-ttl-forensics-v1">
          {/* Left Dock */}
          <Panel defaultSize={22} minSize={16} maxSize={34} className="wb-panel">
            <div className="wb-panel-head">
              <span className="wb-panel-title">TTL Inference Browser</span>
              <span className="wb-pill mono">
                {leftTab === "edges"
                  ? `${filteredEdges.length} edges`
                  : leftTab === "events"
                    ? obsScope.headerPillText
                    : `${filteredNodes.length} nodes`}
              </span>
            </div>

            <div className="wb-insp-tabs">
              <button
                type="button"
                className={`wb-insp-tab ${leftTab === "edges" ? "is-active" : ""}`}
                onClick={() => setLeftTab("edges")}
              >
                Edges ({allEdges.length})
              </button>
              <button
                type="button"
                className={`wb-insp-tab ${leftTab === "events" ? "is-active" : ""}`}
                onClick={() => setLeftTab("events")}
              >
                {obsScope.tabLabel}
              </button>
              <button
                type="button"
                className={`wb-insp-tab ${leftTab === "nodes" ? "is-active" : ""}`}
                onClick={() => setLeftTab("nodes")}
              >
                Nodes ({positionedNodes.length})
              </button>
            </div>

            {leftTab === "edges" && !isObserver ? (
              <div
                style={{
                  display: "flex",
                  gap: 3,
                  padding: "5px 6px",
                  borderBottom: "1px solid var(--border)",
                  background: "var(--bg-subtle)",
                }}
              >
                {(["all", "tp", "fp", "fn"] as TTLEvalEdgeFilter[]).map((f) => (
                  <button
                    key={f}
                    type="button"
                    className={`wb-btn ${evalEdgeFilter === f ? "is-active" : ""}`}
                    style={{ height: 20, padding: "0 6px", fontSize: 9.5 }}
                    onClick={() => setEvalEdgeFilter(f)}
                  >
                    {f.toUpperCase()}
                  </button>
                ))}
              </div>
            ) : null}

            {leftTab === "events" ? (
              <div className="wb-scope-substrip">
                <div className="wb-scope-substrip-meta mono">
                  {obsScope.edgeScoped ? (
                    <>
                      <span>
                        Edge support: <strong>{obsScope.totalEdgeSupport}</strong> obs
                      </span>
                      <span>
                        Filter: <strong>{obsScope.filterLabel}</strong> · Shown:{" "}
                        <strong>{obsScope.visibleCount}</strong>
                      </span>
                    </>
                  ) : (
                    <span>
                      All observations · Filter: <strong>{obsScope.filterLabel}</strong> (
                      {obsScope.visibleCount})
                    </span>
                  )}
                </div>
                {obsScope.edgeScoped ? (
                  <button
                    type="button"
                    className="wb-link-btn mono"
                    style={{ padding: "1px 6px", fontSize: 9.5, flexShrink: 0 }}
                    onClick={() => handleSelectEdge(null)}
                  >
                    Show All
                  </button>
                ) : null}
              </div>
            ) : null}

            <div className="wb-panel-body">
              {leftTab === "edges" ? (
                filteredEdges.length > 0 ? (
                  filteredEdges.map((e) => {
                    const a = nodeByKey.get(e.u);
                    const b = nodeByKey.get(e.v);
                    const lblA = isObserver
                      ? formatCompactId(a?.visibleId ?? String(e.u), "label")
                      : `n${e.u}`;
                    const lblB = isObserver
                      ? formatCompactId(b?.visibleId ?? String(e.v), "label")
                      : `n${e.v}`;
                    const isSel = selectedEdgeKey === e.key;
                    return (
                      <button
                        key={e.key}
                        type="button"
                        className={`wb-tree-item ${isSel ? "is-selected" : ""}`}
                        onClick={() => handleSelectEdge([e.u, e.v])}
                      >
                        <span>
                          {lblA} ↔ {lblB}
                        </span>
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          {!isObserver && e.status !== "fn" ? (
                            <span className="wb-tree-meta">
                              s={e.support} w={e.fractionalWeight.toFixed(2)}
                            </span>
                          ) : null}
                          <span
                            className={`wb-verdict-badge is-${
                              e.status === "unique" || e.status === "ambiguous"
                                ? "candidate"
                                : e.status
                            }`}
                          >
                            {e.status === "unique"
                              ? `UNQ w=${e.fractionalWeight.toFixed(1)}`
                              : e.status === "ambiguous"
                                ? `AMB w=${e.fractionalWeight.toFixed(2)}`
                                : e.status.toUpperCase()}
                          </span>
                        </span>
                      </button>
                    );
                  })
                ) : (
                  <div className="wb-note">
                    {isPending ? "Running TTL inference..." : "No matching edges."}
                  </div>
                )
              ) : leftTab === "events" ? (
                filteredObservations.length > 0 ? (
                  filteredObservations.map(({ index, obs }) => {
                    const isSel = selectedObsIndex === index;
                    return (
                      <button
                        key={`obs-${index}`}
                        type="button"
                        className={`wb-tree-item ${isSel ? "is-selected" : ""}`}
                        onClick={() => {
                          setSelectedObsIndex(index);
                          setSelectedNodeKey(
                            "child_slot" in obs ? obs.child_slot : obs.child_id,
                          );
                        }}
                      >
                        <span>
                          {obs.message_id} · {formatCompactId(obs.child_visible, "label")}
                        </span>
                        <span className="wb-tree-meta">
                          ttl={obs.child_ttl} |P|={obs.candidate_count}
                        </span>
                      </button>
                    );
                  })
                ) : (
                  <div className="wb-empty-scope-note">
                    <div className="wb-note">
                      {obsScope.emptyStateDetail ?? "No child events match the active filter."}
                    </div>
                    {obsScope.edgeScoped ? (
                      <div className="wb-empty-scope-actions">
                        {obsFilter !== "all" ? (
                          <button
                            type="button"
                            className="wb-link-btn mono"
                            style={{ padding: "2px 6px", fontSize: 9.5 }}
                            onClick={() => setObsFilter("all")}
                          >
                            All Events ({obsScope.totalEdgeSupport})
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="wb-link-btn mono"
                          style={{ padding: "2px 6px", fontSize: 9.5 }}
                          onClick={() => handleSelectEdge(null)}
                        >
                          Show All
                        </button>
                      </div>
                    ) : null}
                  </div>
                )
              ) : (
                filteredNodes.map((n) => (
                  <button
                    key={n.key}
                    type="button"
                    className={`wb-tree-item ${selectedNodeKey === n.key ? "is-selected" : ""}`}
                    onClick={() => setSelectedNodeKey(n.key)}
                  >
                    <span>
                      {isObserver
                        ? formatCompactId(n.visibleId, "list")
                        : `node-${n.key} (${formatCompactId(n.visibleId, "label")})`}
                    </span>
                    <span className="wb-tree-meta">tx:{n.txCount}</span>
                  </button>
                ))
              )}
            </div>
          </Panel>

          <PanelResizeHandle className="wb-resize-handle-v" />

          {/* Center Canvas + B0-B3 Comparison */}
          <Panel defaultSize={49} minSize={34} className="wb-id-left-panel">
            <PanelGroup direction="vertical" autoSaveId="dconn-ttl-vsplit-v3">
              <Panel defaultSize={58} minSize={38} className="wb-panel" style={{ border: "none" }}>
                <TTLCandidateGraph
                  scenario={activeScenarioCode}
                  nodeCount={storedCfg.node_count}
                  epoch={storedCfg.epoch}
                  modeLabel={storedCfg.mode}
                  isObserver={isObserver}
                  evalTarget={evalTarget}
                  nodes={positionedNodes}
                  edges={allEdges}
                  selectedNodeKey={selectedNodeKey}
                  selectedEdge={selectedEdge}
                  minDelay={(isObserver ? obsScenario?.min_delay : evalScenario?.min_delay) ?? 0}
                  maxDelay={(isObserver ? obsScenario?.max_delay : evalScenario?.max_delay) ?? 1}
                  onSelectNode={setSelectedNodeKey}
                  onSelectEdge={handleSelectEdge}
                />
              </Panel>

              <PanelResizeHandle className="wb-resize-handle-h" />

              <Panel defaultSize={42} minSize={24} className="wb-console-shell">
                <TTLEvaluatorComparison
                  activeScenario={activeScenarioCode}
                  isObserver={isObserver}
                  obsData={obsData}
                  evalData={evalData}
                  onSelectScenario={handleSelectScenario}
                />
              </Panel>
            </PanelGroup>
          </Panel>

          <PanelResizeHandle className="wb-resize-handle-v" />

          {/* Right Inspector */}
          <Panel defaultSize={29} minSize={22} maxSize={42} className="wb-panel">
            <TTLObservationInspector
              scenario={activeScenarioCode}
              perspective={perspective}
              obsScenario={obsScenario}
              evalScenario={evalScenario}
              evalTarget={evalTarget}
              onChangeEvalTarget={setEvalTarget}
              nodes={positionedNodes}
              edges={allEdges}
              selectedNodeKey={selectedNodeKey}
              selectedEdge={selectedEdge}
              selectedObsIndex={selectedObsIndex}
              onSelectNode={setSelectedNodeKey}
              onSelectObservation={setSelectedObsIndex}
            />
          </Panel>
        </PanelGroup>
      </div>
    </div>
  );
}
