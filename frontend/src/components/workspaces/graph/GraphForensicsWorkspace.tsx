import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import {
  Eye,
  GitCompare,
  Maximize2,
  Network,
  Play,
  Search,
  ShieldAlert,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  createComparison,
  createSimulation,
  fetchComparison,
  fetchSimulation,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import type {
  EvaluatorComparisonResponse,
  EvaluatorNode,
  EvaluatorSimulationResponse,
  ObserverAnnouncement,
  ObserverComparisonResponse,
  ObserverSimulationResponse,
  ScenarioCode,
  SimulationConfig,
} from "../../../types/api";
import { SCENARIO_LABELS } from "../../../types/api";
import { computePositionedNodes, formatCompactId } from "../../../utils/topologyLayout";
import { validateSimulationConfig } from "../../../utils/validation";

type EdgeFilterKind = "all" | "tp" | "fp" | "fn" | "inferred";

interface ForensicEdge {
  u: number;
  v: number;
  key: string;
  status: "tp" | "fp" | "fn" | "inferred";
}

function fmt4(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "N/A";
  return v.toFixed(4);
}

function pairKey(a: number, b: number): string {
  return `${Math.min(a, b)}-${Math.max(a, b)}`;
}

export function GraphForensicsWorkspace() {
  const perspective = useWorkbenchStore((s) => s.perspective);
  const storedCfg = useWorkbenchStore((s) => s.graphConfig);
  const setStoredCfg = useWorkbenchStore((s) => s.setGraphConfig);
  const selectedNodeKey = useWorkbenchStore((s) => s.graphSelectedNodeKey);
  const setSelectedNodeKey = useWorkbenchStore((s) => s.setGraphSelectedNodeKey);
  const selectedEdge = useWorkbenchStore((s) => s.graphSelectedEdge);
  const setSelectedEdge = useWorkbenchStore((s) => s.setGraphSelectedEdge);
  const openScenarioInSimulator = useWorkbenchStore((s) => s.openScenarioInSimulator);

  const [draft, setDraft] = useState<SimulationConfig>(storedCfg);
  const [edgeFilter, setEdgeFilter] = useState<EdgeFilterKind>("all");
  const [showTp, setShowTp] = useState(true);
  const [showFp, setShowFp] = useState(true);
  const [showFn, setShowFn] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [leftTab, setLeftTab] = useState<"edges" | "nodes">("edges");
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragState, setDragState] = useState<{
    startX: number;
    startY: number;
    origX: number;
    origY: number;
  } | null>(null);

  const errors = useMemo(() => validateSimulationConfig(draft), [draft]);
  const isObserver = perspective === "observer";

  // 1. Run primary scenario graph simulation
  const createSimQuery = useQuery({
    queryKey: ["graph-forensics-sim-create", storedCfg],
    queryFn: () => createSimulation(storedCfg),
    staleTime: Infinity,
  });

  const runId = createSimQuery.data?.run_id;

  const simDataQuery = useQuery({
    queryKey: ["graph-forensics-sim-view", runId, perspective],
    queryFn: () => fetchSimulation(runId as string, perspective),
    enabled: Boolean(runId),
    staleTime: Infinity,
  });

  // 2. Run B0-B3 comparison under exact same node_count/seed/epoch/ttl (strictly perspective-scoped)
  const cmpConfig = useMemo(
    () => ({
      node_count: storedCfg.node_count,
      seed: storedCfg.seed,
      epoch: storedCfg.epoch,
      ttl: storedCfg.ttl,
      transmission_delay: storedCfg.transmission_delay,
      timing_jitter: storedCfg.timing_jitter,
    }),
    [storedCfg],
  );

  const createCmpQuery = useQuery({
    queryKey: ["graph-forensics-cmp-create", cmpConfig],
    queryFn: () => createComparison(cmpConfig),
    staleTime: Infinity,
  });

  const cmpId = createCmpQuery.data?.comparison_id;

  const cmpDataQuery = useQuery({
    queryKey: ["graph-forensics-cmp-view", cmpId, perspective],
    queryFn: () => fetchComparison(cmpId as string, perspective),
    enabled: Boolean(cmpId),
    staleTime: Infinity,
  });

  const data = simDataQuery.data;
  const obsData =
    data && data.perspective === "observer" ? (data as ObserverSimulationResponse) : null;
  const evalData =
    data && data.perspective !== "observer" ? (data as EvaluatorSimulationResponse) : null;

  const cmpData = cmpDataQuery.data;
  const obsCmp =
    cmpData && cmpData.perspective === "observer" ? (cmpData as ObserverComparisonResponse) : null;
  const evalCmp =
    cmpData && cmpData.perspective !== "observer" ? (cmpData as EvaluatorComparisonResponse) : null;

  // Position nodes in 2D forensic plane
  const positionedNodes = useMemo(
    () => (data ? computePositionedNodes(data, "2d", "flat") : []),
    [data],
  );
  const nodeByKey = useMemo(
    () => new Map(positionedNodes.map((n) => [n.key, n])),
    [positionedNodes],
  );

  // Build forensic edges strictly respecting perspective
  const allEdges = useMemo<ForensicEdge[]>(() => {
    if (!data) return [];
    if (data.perspective === "observer") {
      return data.inferred_edges.map(([u, v]) => ({
        u: Math.min(u, v),
        v: Math.max(u, v),
        key: pairKey(u, v),
        status: "inferred",
      }));
    }
    const ev = data as EvaluatorSimulationResponse;
    if (ev.perspective === "evaluator_overlay") {
      return ev.edge_classifications
        .filter((e): e is { u: number; v: number; status: "tp" | "fp" | "fn" } =>
          e.status === "tp" || e.status === "fp" || e.status === "fn",
        )
        .map((e) => ({
          u: Math.min(e.u, e.v),
          v: Math.max(e.u, e.v),
          key: pairKey(e.u, e.v),
          status: e.status,
        }));
    }
    // evaluator_truth: derive TP / FP / FN directly from returned ground_truth_edges & inferred_edges
    const gtSet = new Set(ev.ground_truth_edges.map(([u, v]) => pairKey(u, v)));
    const infSet = new Set(ev.inferred_edges.map(([u, v]) => pairKey(u, v)));
    const unionKeys = Array.from(new Set([...gtSet, ...infSet])).sort();
    return unionKeys.map((k) => {
      const [uStr, vStr] = k.split("-");
      const u = Number(uStr);
      const v = Number(vStr);
      const inGt = gtSet.has(k);
      const inInf = infSet.has(k);
      const status: "tp" | "fp" | "fn" = inGt && inInf ? "tp" : inInf ? "fp" : "fn";
      return { u, v, key: k, status };
    });
  }, [data]);

  const edgeByKey = useMemo(() => new Map(allEdges.map((e) => [e.key, e])), [allEdges]);

  const visibleCanvasEdges = useMemo(() => {
    return allEdges.filter((e) => {
      if (e.status === "tp" && !showTp) return false;
      if (e.status === "fp" && !showFp) return false;
      if (e.status === "fn" && !showFn) return false;
      return true;
    });
  }, [allEdges, showTp, showFp, showFn]);

  const q = searchQuery.trim().toLowerCase();

  const filteredEdgeList = useMemo(() => {
    return allEdges.filter((e) => {
      if (edgeFilter !== "all" && e.status !== edgeFilter) return false;
      if (!q) return true;
      const a = nodeByKey.get(e.u);
      const b = nodeByKey.get(e.v);
      const label = `${a?.visibleId ?? e.u} ${b?.visibleId ?? e.v} node-${e.u} node-${e.v} ${e.status}`.toLowerCase();
      return label.includes(q);
    });
  }, [allEdges, edgeFilter, q, nodeByKey]);

  const filteredNodeList = useMemo(() => {
    if (!q) return positionedNodes;
    return positionedNodes.filter((n) =>
      `${n.visibleId} node-${n.key} slot-${n.key}`.toLowerCase().includes(q),
    );
  }, [positionedNodes, q]);

  const selectedEdgeKey = selectedEdge ? pairKey(selectedEdge[0], selectedEdge[1]) : null;
  const activeForensicEdge = selectedEdgeKey ? edgeByKey.get(selectedEdgeKey) ?? null : null;
  const activeNode = selectedNodeKey !== null ? nodeByKey.get(selectedNodeKey) ?? null : null;

  // Announcement evidence extraction for selected edge (strictly from backend payload)
  const edgeAnnouncementProof = useMemo(() => {
    if (!activeForensicEdge || !data) return null;
    const nodeA = nodeByKey.get(activeForensicEdge.u);
    const nodeB = nodeByKey.get(activeForensicEdge.v);
    if (!nodeA || !nodeB) return null;

    const getAnnouncement = (nKey: number, visibleId: string): ObserverAnnouncement | Record<string, unknown> | null => {
      if (data.perspective === "observer") {
        const obsNode = (data as ObserverSimulationResponse).nodes.find((x) => x.slot === nKey);
        if (obsNode?.announcement) return obsNode.announcement;
        return (
          (data as ObserverSimulationResponse).announcements.find(
            (a) => a.identity === visibleId,
          ) ?? null
        );
      }
      const evNode = (data as EvaluatorSimulationResponse).nodes.find((x) => x.id === nKey);
      return evNode?.announcement ?? null;
    };

    const annA = getAnnouncement(activeForensicEdge.u, nodeA.visibleId);
    const annB = getAnnouncement(activeForensicEdge.v, nodeB.visibleId);

    const hasNeighbour = (
      ann: ObserverAnnouncement | Record<string, unknown> | null,
      targetVisibleId: string,
    ): "yes" | "no" | "omitted" => {
      if (!ann) return "omitted";
      const nb = (ann as { neighbours?: unknown }).neighbours;
      if (!Array.isArray(nb)) return "omitted";
      return nb.includes(targetVisibleId) ? "yes" : "no";
    };

    return {
      nodeA,
      nodeB,
      annA,
      annB,
      aListsB: hasNeighbour(annA, nodeB.visibleId),
      bListsA: hasNeighbour(annB, nodeA.visibleId),
    };
  }, [activeForensicEdge, data, nodeByKey]);

  const applyConfig = () => {
    if (errors.length > 0) return;
    setStoredCfg(draft);
  };

  const SVG_W = 820;
  const SVG_H = 460;
  const PAD_X = 68;
  const PAD_Y = 44;

  const isLoading = createSimQuery.isLoading || simDataQuery.isLoading;
  const queryError = (createSimQuery.error ?? simDataQuery.error) as Error | null;

  return (
    <div className="wb-workspace-fill">
      {/* Top Forensic Toolbar */}
      <div className="wb-exp-param-strip">
        <div className="wb-exp-param-row">
          <label className="wb-field">
            <span>Scenario</span>
            <select
              className="wb-select"
              value={draft.scenario}
              onChange={(e) => setDraft({ ...draft, scenario: e.target.value as ScenarioCode })}
            >
              {SCENARIO_CODES.map((sc) => (
                <option key={sc} value={sc}>
                  {sc} · {SCENARIO_LABELS[sc].name}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Nodes</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              min={2}
              max={500}
              value={draft.node_count}
              onChange={(e) => setDraft({ ...draft, node_count: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 60 }}
              value={draft.seed}
              onChange={(e) => setDraft({ ...draft, seed: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Epoch</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 54 }}
              min={0}
              value={draft.epoch}
              onChange={(e) => setDraft({ ...draft, epoch: Number(e.target.value) })}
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
              value={draft.ttl}
              onChange={(e) => setDraft({ ...draft, ttl: Number(e.target.value) })}
            />
          </label>

          <label className="wb-field">
            <span>Extra Edge P</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 62 }}
              min={0}
              max={1}
              step={0.05}
              value={draft.extra_edge_probability}
              onChange={(e) =>
                setDraft({ ...draft, extra_edge_probability: Number(e.target.value) })
              }
            />
          </label>

          <button
            type="button"
            className="wb-btn is-primary"
            disabled={errors.length > 0 || isLoading}
            onClick={applyConfig}
          >
            <Play size={11} />
            <span>{isLoading ? "Analyzing..." : "Analyze Graph"}</span>
          </button>

          <button
            type="button"
            className="wb-btn"
            onClick={() => openScenarioInSimulator(storedCfg)}
            title="Open this topology and epoch in the 2.5D/3D Mesh Simulator"
          >
            <Network size={11} />
            <span>Open in Simulator</span>
          </button>

          <div className="wb-exp-status-right">
            {isObserver ? (
              <span className="wb-prov-badge is-obs">
                <Eye size={11} /> Observer Graph Only — Truth Edges & TP/FP/FN Stripped
              </span>
            ) : (
              <span className="wb-prov-badge is-eval">
                <ShieldAlert size={11} /> Evaluator Forensic View ({perspective})
              </span>
            )}
          </div>
        </div>

        <div className="wb-id-subbar">
          <div className="wb-field" style={{ flex: 1, maxWidth: 260 }}>
            <Search size={12} />
            <input
              type="text"
              className="wb-input mono"
              style={{ width: "100%" }}
              placeholder="Filter node ID or edge..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>

          {!isObserver ? (
            <div className="wb-toolbar-group" style={{ gap: 10 }}>
              <label className="wb-field">
                <input
                  type="checkbox"
                  checked={showTp}
                  onChange={(e) => setShowTp(e.target.checked)}
                />
                <span style={{ color: "#7cc0a5" }}>TP (Correct)</span>
              </label>
              <label className="wb-field">
                <input
                  type="checkbox"
                  checked={showFp}
                  onChange={(e) => setShowFp(e.target.checked)}
                />
                <span style={{ color: "#e4a399" }}>FP (False Inference)</span>
              </label>
              <label className="wb-field">
                <input
                  type="checkbox"
                  checked={showFn}
                  onChange={(e) => setShowFn(e.target.checked)}
                />
                <span style={{ color: "#e4bc80" }}>FN (Missed Truth)</span>
              </label>
            </div>
          ) : (
            <div className="mono" style={{ fontSize: 10.5, color: "#9aa3b2" }}>
              Disclosure Mode:{" "}
              <strong>{obsData?.telemetry.disclosure_mode ?? "..."}</strong>
            </div>
          )}
        </div>

        {errors.length > 0 ? (
          <div className="wb-inline-error mono" role="alert">
            {errors.join(" · ")}
          </div>
        ) : null}
        {queryError ? (
          <div className="wb-inline-error mono" role="alert">
            API Error: {queryError.message}
          </div>
        ) : null}
      </div>

      {/* Main 3-Pane Forensic Workbench */}
      <div className="wb-id-main-body">
        <PanelGroup direction="horizontal" autoSaveId="dconn-graph-forensics-v1">
          {/* Left Dock: Edge Classification & Node Browser */}
          <Panel defaultSize={21} minSize={15} maxSize={32} className="wb-panel">
            <div className="wb-panel-head">
              <span className="wb-panel-title">Topology Entities</span>
              <span className="wb-pill mono">
                {leftTab === "edges"
                  ? `${filteredEdgeList.length} edges`
                  : `${filteredNodeList.length} nodes`}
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
                  borderBottom: "1px solid #282e3a",
                  background: "#14171d",
                }}
              >
                {(["all", "tp", "fp", "fn"] as EdgeFilterKind[]).map((f) => (
                  <button
                    key={f}
                    type="button"
                    className={`wb-btn ${edgeFilter === f ? "is-active" : ""}`}
                    style={{ height: 20, padding: "0 6px", fontSize: 9.5 }}
                    onClick={() => setEdgeFilter(f)}
                  >
                    {f.toUpperCase()}
                  </button>
                ))}
              </div>
            ) : null}

            <div className="wb-panel-body">
              {leftTab === "edges" ? (
                filteredEdgeList.length > 0 ? (
                  filteredEdgeList.map((e) => {
                    const a = nodeByKey.get(e.u);
                    const b = nodeByKey.get(e.v);
                    const labelA = isObserver
                      ? formatCompactId(a?.visibleId ?? String(e.u), "label")
                      : `n${e.u}`;
                    const labelB = isObserver
                      ? formatCompactId(b?.visibleId ?? String(e.v), "label")
                      : `n${e.v}`;
                    const isSel = selectedEdgeKey === e.key;
                    return (
                      <button
                        key={e.key}
                        type="button"
                        className={`wb-tree-item ${isSel ? "is-selected" : ""}`}
                        onClick={() => setSelectedEdge([e.u, e.v])}
                        title={`${a?.visibleId ?? e.u} <-> ${b?.visibleId ?? e.v}`}
                      >
                        <span>
                          {labelA} ↔ {labelB}
                        </span>
                        <span className={`wb-verdict-badge is-${e.status === "inferred" ? "candidate" : e.status}`}>
                          {e.status.toUpperCase()}
                        </span>
                      </button>
                    );
                  })
                ) : (
                  <div className="wb-note">
                    {isObserver && (storedCfg.scenario === "B2" || storedCfg.scenario === "B3")
                      ? "0 links inferred: minimum-disclosure tokens omit neighbour lists."
                      : "No matching edges."}
                  </div>
                )
              ) : (
                filteredNodeList.map((n) => (
                  <button
                    key={n.key}
                    type="button"
                    className={`wb-tree-item ${selectedNodeKey === n.key ? "is-selected" : ""}`}
                    onClick={() => setSelectedNodeKey(n.key)}
                    title={n.visibleId}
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

          {/* Center Canvas + B0-B3 Graph Comparison */}
          <Panel defaultSize={50} minSize={34} className="wb-id-left-panel">
            <PanelGroup direction="vertical" autoSaveId="dconn-graph-vsplit-v1">
              <Panel defaultSize={66} minSize={35} className="wb-panel" style={{ border: "none" }}>
                <div className="wb-panel-head">
                  <span className="wb-panel-title">
                    <GitCompare size={12} style={{ marginRight: 6, verticalAlign: "middle" }} />
                    SIERRA Link-Analysis Canvas ({storedCfg.scenario} · N={storedCfg.node_count} ·
                    Ep {storedCfg.epoch})
                  </span>
                  <div className="wb-toolbar-group" style={{ gap: 4 }}>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(2))))}
                      title="Zoom in"
                    >
                      <ZoomIn size={11} />
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.2).toFixed(2))))}
                      title="Zoom out"
                    >
                      <ZoomOut size={11} />
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => {
                        setZoom(1);
                        setPan({ x: 0, y: 0 });
                      }}
                      title="Reset view"
                    >
                      <Maximize2 size={11} />
                    </button>
                  </div>
                </div>

                <div
                  className="wb-forensic-canvas-wrap"
                  onPointerDown={(ev) => {
                    if ((ev.target as HTMLElement).closest("[data-interactive='true']")) return;
                    setDragState({
                      startX: ev.clientX,
                      startY: ev.clientY,
                      origX: pan.x,
                      origY: pan.y,
                    });
                  }}
                  onPointerMove={(ev) => {
                    if (!dragState) return;
                    setPan({
                      x: dragState.origX + (ev.clientX - dragState.startX),
                      y: dragState.origY + (ev.clientY - dragState.startY),
                    });
                  }}
                  onPointerUp={() => setDragState(null)}
                  onPointerLeave={() => setDragState(null)}
                >
                  {isObserver && (storedCfg.scenario === "B2" || storedCfg.scenario === "B3") ? (
                    <div className="wb-canvas-banner mono">
                      Observer View ({storedCfg.scenario}): 0 inferred edges — restricted disclosure
                      withholds neighbour lists while nodes still transmit observable bursts.
                    </div>
                  ) : null}

                  <svg
                    viewBox={`0 0 ${SVG_W} ${SVG_H}`}
                    className="wb-forensic-svg"
                    role="img"
                    aria-label="Graph reconstruction link analysis canvas"
                  >
                    <defs>
                      <pattern
                        id="dconnForensicGrid"
                        width="28"
                        height="28"
                        patternUnits="userSpaceOnUse"
                      >
                        <circle cx="1" cy="1" r="0.9" fill="#232934" />
                      </pattern>
                    </defs>
                    <rect width={SVG_W} height={SVG_H} fill="url(#dconnForensicGrid)" />

                    <g
                      transform={`translate(${SVG_W / 2 + pan.x}, ${SVG_H / 2 + pan.y}) scale(${zoom}) translate(${-SVG_W / 2}, ${-SVG_H / 2})`}
                    >
                      {/* Forensic Edges */}
                      {visibleCanvasEdges.map((e) => {
                        const a = nodeByKey.get(e.u);
                        const b = nodeByKey.get(e.v);
                        if (!a || !b) return null;
                        const x1 = PAD_X + a.x2d * (SVG_W - PAD_X * 2);
                        const y1 = PAD_Y + a.y2d * (SVG_H - PAD_Y * 2);
                        const x2 = PAD_X + b.x2d * (SVG_W - PAD_X * 2);
                        const y2 = PAD_Y + b.y2d * (SVG_H - PAD_Y * 2);

                        const isSelected = selectedEdgeKey === e.key;
                        const isIncident =
                          selectedNodeKey !== null &&
                          (e.u === selectedNodeKey || e.v === selectedNodeKey);
                        const dimmed =
                          (selectedEdgeKey !== null && !isSelected) ||
                          (selectedNodeKey !== null && !isIncident);

                        const stroke = isSelected
                          ? "#f0c98a"
                          : e.status === "tp"
                            ? "#4a9a7e"
                            : e.status === "fp"
                              ? "#b85c5c"
                              : e.status === "fn"
                                ? "#c7934b"
                                : "#5b82a6";

                        return (
                          <g
                            key={e.key}
                            data-interactive="true"
                            style={{ cursor: "pointer" }}
                            onClick={() => setSelectedEdge([e.u, e.v])}
                          >
                            <line
                              x1={x1}
                              y1={y1}
                              x2={x2}
                              y2={y2}
                              stroke="transparent"
                              strokeWidth={12}
                            />
                            <line
                              x1={x1}
                              y1={y1}
                              x2={x2}
                              y2={y2}
                              stroke={stroke}
                              strokeWidth={isSelected || isIncident ? 2.6 : e.status === "fn" ? 1.5 : 1.9}
                              strokeOpacity={dimmed ? 0.2 : isSelected ? 1 : 0.85}
                              strokeDasharray={e.status === "fn" ? "5 3" : undefined}
                            >
                              <title>{`${e.u} <-> ${e.v} [${e.status.toUpperCase()}]`}</title>
                            </line>
                          </g>
                        );
                      })}

                      {/* SIERRA-inspired Structured Entity Capsules */}
                      {positionedNodes.map((n) => {
                        const cx = PAD_X + n.x2d * (SVG_W - PAD_X * 2);
                        const cy = PAD_Y + n.y2d * (SVG_H - PAD_Y * 2);
                        const isSelNode = selectedNodeKey === n.key;
                        const isEdgeEndpoint =
                          selectedEdge !== null &&
                          (selectedEdge[0] === n.key || selectedEdge[1] === n.key);
                        const boxW = 72;
                        const boxH = 26;
                        const titleText = isObserver
                          ? formatCompactId(n.visibleId, "label")
                          : `node-${n.key}`;
                        const subText = isObserver
                          ? `tx:${n.txCount}`
                          : `deg:${(n.rawEvaluator as EvaluatorNode | undefined)?.degree ?? 0} tx:${n.txCount}`;

                        return (
                          <g
                            key={n.key}
                            data-interactive="true"
                            style={{ cursor: "pointer" }}
                            onClick={() => setSelectedNodeKey(n.key)}
                          >
                            <rect
                              x={cx - boxW / 2}
                              y={cy - boxH / 2}
                              width={boxW}
                              height={boxH}
                              rx={3}
                              fill={isSelNode ? "#282218" : "#171b22"}
                              stroke={
                                isSelNode || isEdgeEndpoint
                                  ? "#c7934b"
                                  : n.key === 0 && !isObserver
                                    ? "#4a9a7e"
                                    : "#394252"
                              }
                              strokeWidth={isSelNode || isEdgeEndpoint ? 1.8 : 1.1}
                            />
                            <text
                              x={cx}
                              y={cy - 1}
                              textAnchor="middle"
                              fill="#d6dce6"
                              fontSize="9.5"
                              fontWeight={600}
                              fontFamily="IBM Plex Mono, monospace"
                            >
                              {titleText}
                            </text>
                            <text
                              x={cx}
                              y={cy + 9.5}
                              textAnchor="middle"
                              fill="#8993a4"
                              fontSize="8"
                              fontFamily="IBM Plex Mono, monospace"
                            >
                              {subText}
                            </text>
                          </g>
                        );
                      })}
                    </g>
                  </svg>
                </div>
              </Panel>

              <PanelResizeHandle className="wb-resize-handle-h" />

              {/* Bottom Center: B0-B3 Scenario Graph Reconstruction Comparison */}
              <Panel defaultSize={34} minSize={20} className="wb-console-shell">
                <div className="wb-panel-head">
                  <span className="wb-panel-title">
                    B0–B3 Graph Disclosure Matrix (N={storedCfg.node_count}, Seed={storedCfg.seed},
                    Ep {storedCfg.epoch})
                  </span>
                  <span className="wb-pill mono">
                    {isObserver ? "Observer Surface Only" : "Evaluator Metrics"}
                  </span>
                </div>

                <div style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
                  {isObserver && obsCmp ? (
                    <table className="wb-research-table">
                      <thead>
                        <tr>
                          <th>Scenario</th>
                          <th>Disclosure Mode</th>
                          <th>Observed Nodes</th>
                          <th>Inferred Links</th>
                          <th>Observed TX</th>
                        </tr>
                      </thead>
                      <tbody>
                        {SCENARIO_CODES.map((sc) => {
                          const s = obsCmp.scenarios[sc];
                          return (
                            <tr
                              key={sc}
                              className={storedCfg.scenario === sc ? "is-row-selected" : ""}
                              style={{ cursor: "pointer" }}
                              onClick={() => {
                                setDraft({ ...draft, scenario: sc });
                                setStoredCfg({ ...storedCfg, scenario: sc });
                              }}
                            >
                              <td className="mono">
                                <strong>{sc}</strong> · {SCENARIO_LABELS[sc].name}
                              </td>
                              <td className="mono">{s.telemetry.disclosure_mode}</td>
                              <td className="mono num">{s.telemetry.observed_nodes}</td>
                              <td className="mono num">{s.telemetry.inferred_link_count}</td>
                              <td className="mono num">{s.telemetry.observed_tx_count}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  ) : evalCmp ? (
                    <table className="wb-research-table">
                      <thead>
                        <tr>
                          <th>Scenario</th>
                          <th>Reconstructed / GT Edges</th>
                          <th>TP / FP / FN</th>
                          <th>Precision</th>
                          <th>Recall</th>
                          <th>F1</th>
                          <th>Jaccard</th>
                        </tr>
                      </thead>
                      <tbody>
                        {SCENARIO_CODES.map((sc) => {
                          const s = evalCmp.scenarios[sc];
                          return (
                            <tr
                              key={sc}
                              className={storedCfg.scenario === sc ? "is-row-selected" : ""}
                              style={{ cursor: "pointer" }}
                              onClick={() => {
                                setDraft({ ...draft, scenario: sc });
                                setStoredCfg({ ...storedCfg, scenario: sc });
                              }}
                            >
                              <td className="mono">
                                <strong>{sc}</strong> · {SCENARIO_LABELS[sc].name}
                              </td>
                              <td className="mono num">
                                {s.inferred_edges.length} / {s.ground_truth_edges.length}
                              </td>
                              <td className="mono num">
                                {s.metrics.true_positives} / {s.metrics.false_positives} /{" "}
                                {s.metrics.false_negatives}
                              </td>
                              <td className="mono num" title={String(s.metrics.precision)}>
                                {fmt4(s.metrics.precision)}
                              </td>
                              <td className="mono num" title={String(s.metrics.recall)}>
                                {fmt4(s.metrics.recall)}
                              </td>
                              <td
                                className={`mono num ${s.metrics.f1_score > 0.5 ? "is-leak-high" : "is-leak-low"}`}
                                title={String(s.metrics.f1_score)}
                              >
                                {fmt4(s.metrics.f1_score)}
                              </td>
                              <td className="mono num" title={String(s.metrics.jaccard)}>
                                {fmt4(s.metrics.jaccard)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  ) : (
                    <div className="wb-note" style={{ padding: 10 }}>
                      Loading B0–B3 comparison...
                    </div>
                  )}
                </div>
              </Panel>
            </PanelGroup>
          </Panel>

          <PanelResizeHandle className="wb-resize-handle-v" />

          {/* Right Dock: Forensic Evidence & Metrics Inspector */}
          <Panel defaultSize={29} minSize={22} maxSize={42} className="wb-panel">
            <div className="wb-panel-head">
              <span className="wb-panel-title">Forensic Inspector</span>
              <span className="wb-pill mono">{storedCfg.scenario}</span>
            </div>

            <div className="wb-panel-body">
              {/* Graph Metrics / Surface Summary */}
              {isObserver && obsData ? (
                <div className="wb-kv-section">
                  <div className="wb-kv-sec-head">
                    <span className="wb-panel-title">Observer Graph Surface</span>
                    <span className="wb-prov-badge is-obs">Public View</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Disclosure Mode</span>
                    <span className="wb-kv-v">{obsData.telemetry.disclosure_mode}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Observed Senders</span>
                    <span className="wb-kv-v">{obsData.telemetry.observed_nodes}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Inferred Links</span>
                    <span className="wb-kv-v">{obsData.telemetry.inferred_link_count}</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Announcements</span>
                    <span className="wb-kv-v">{obsData.announcements.length}</span>
                  </div>
                  <div className="wb-note">
                    Ground-truth edges, TP/FP/FN counts, and Precision/Recall/F1/Jaccard are stripped
                    server-side in Observer mode.
                  </div>
                </div>
              ) : evalData ? (
                <div className="wb-kv-section">
                  <div className="wb-kv-sec-head">
                    <span className="wb-panel-title">Graph Reconstruction Metrics</span>
                    <span className="wb-prov-badge is-eval">Evaluator</span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Reconstructed / GT Edges</span>
                    <span className="wb-kv-v">
                      {evalData.inferred_edges.length} / {evalData.ground_truth_edges.length}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">TP / FP / FN</span>
                    <span className="wb-kv-v">
                      {evalData.metrics.true_positives} / {evalData.metrics.false_positives} /{" "}
                      {evalData.metrics.false_negatives}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Graph Precision</span>
                    <span className="wb-kv-v" title={String(evalData.metrics.precision)}>
                      {fmt4(evalData.metrics.precision)}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Graph Recall</span>
                    <span className="wb-kv-v" title={String(evalData.metrics.recall)}>
                      {fmt4(evalData.metrics.recall)}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Graph F1</span>
                    <span className="wb-kv-v" title={String(evalData.metrics.f1_score)}>
                      {fmt4(evalData.metrics.f1_score)}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Jaccard Similarity</span>
                    <span className="wb-kv-v" title={String(evalData.metrics.jaccard)}>
                      {fmt4(evalData.metrics.jaccard)}
                    </span>
                  </div>
                  <div className="wb-note">
                    <strong>Interpretation:</strong> Precision measures fraction of inferred edges in
                    ground truth; Recall measures fraction of real edges recovered; Jaccard =
                    TP / (TP + FP + FN). Under restricted disclosure (B2/B3), neighbour lists are
                    withheld so announcement-based Recall drops to 0.
                  </div>
                </div>
              ) : null}

              {/* Selected Edge Evidence Inspector */}
              {activeForensicEdge && edgeAnnouncementProof ? (
                <div className="wb-kv-section">
                  <div className="wb-kv-sec-head">
                    <span className="wb-panel-title">Edge Evidence</span>
                    <span
                      className={`wb-verdict-badge is-${
                        activeForensicEdge.status === "inferred"
                          ? "candidate"
                          : activeForensicEdge.status
                      }`}
                    >
                      {activeForensicEdge.status === "tp"
                        ? "TP · Correctly Inferred"
                        : activeForensicEdge.status === "fp"
                          ? "FP · False Edge"
                          : activeForensicEdge.status === "fn"
                            ? "FN · Missed Truth"
                            : "Observer Inferred"}
                    </span>
                  </div>

                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Endpoint A</span>
                    <span className="wb-kv-v">
                      <button
                        type="button"
                        className="wb-link-btn mono"
                        onClick={() => setSelectedNodeKey(activeForensicEdge.u)}
                      >
                        {isObserver
                          ? formatCompactId(edgeAnnouncementProof.nodeA.visibleId, "list")
                          : `node-${activeForensicEdge.u}`}
                      </button>
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Endpoint B</span>
                    <span className="wb-kv-v">
                      <button
                        type="button"
                        className="wb-link-btn mono"
                        onClick={() => setSelectedNodeKey(activeForensicEdge.v)}
                      >
                        {isObserver
                          ? formatCompactId(edgeAnnouncementProof.nodeB.visibleId, "list")
                          : `node-${activeForensicEdge.v}`}
                      </button>
                    </span>
                  </div>

                  <div className="wb-tree-group-label" style={{ paddingLeft: 0, marginTop: 8 }}>
                    BACKEND ANNOUNCEMENT DISCLOSURE CHECK
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">A lists B in neighbours[]</span>
                    <span className="wb-kv-v">
                      {edgeAnnouncementProof.aListsB === "yes"
                        ? "YES (disclosed)"
                        : edgeAnnouncementProof.aListsB === "omitted"
                          ? "OMITTED (token mode)"
                          : "NO"}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">B lists A in neighbours[]</span>
                    <span className="wb-kv-v">
                      {edgeAnnouncementProof.bListsA === "yes"
                        ? "YES (disclosed)"
                        : edgeAnnouncementProof.bListsA === "omitted"
                          ? "OMITTED (token mode)"
                          : "NO"}
                    </span>
                  </div>

                  {edgeAnnouncementProof.annA ? (
                    <div className="wb-note">
                      <strong>Endpoint A Ann.:</strong>{" "}
                      <span className="mono">
                        {JSON.stringify(edgeAnnouncementProof.annA)}
                      </span>
                    </div>
                  ) : null}

                  <div className="wb-note" style={{ marginTop: 6 }}>
                    <strong>Backend Limitation:</strong> <code>dconn.observer</code> infers
                    undirected edges solely from presence announcements&apos;{" "}
                    <code>neighbours</code> lists and retains no signal-strength, timing-correlation
                    edge weights, or edge confidence scores.
                  </div>
                </div>
              ) : null}

              {/* Selected Node Inspector */}
              {activeNode ? (
                <div className="wb-kv-section">
                  <div className="wb-kv-sec-head">
                    <span className="wb-panel-title">Node Evidence</span>
                    <span className="wb-pill mono">
                      {isObserver ? `slot-${activeNode.key}` : `node-${activeNode.key}`}
                    </span>
                  </div>
                  <div className="wb-kv-row">
                    <span className="wb-kv-k">Visible ID</span>
                    <span className="wb-kv-v">{activeNode.visibleId}</span>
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
                        <span className="wb-kv-k">Delivered / Time</span>
                        <span className="wb-kv-v">
                          {activeNode.rawEvaluator.delivered
                            ? `YES (${activeNode.rawEvaluator.delivery_time ?? "0"})`
                            : "NO"}
                        </span>
                      </div>
                      <div className="wb-kv-row">
                        <span className="wb-kv-k">True Neighbours</span>
                        <span className="wb-kv-v">
                          [{activeNode.rawEvaluator.neighbours.join(", ")}]
                        </span>
                      </div>
                      <div className="wb-kv-row">
                        <span className="wb-kv-k">Inferred Neighbours</span>
                        <span className="wb-kv-v">
                          [{activeNode.rawEvaluator.inferred_neighbours.join(", ")}]
                        </span>
                      </div>
                    </>
                  ) : activeNode.rawObserver?.announcement ? (
                    <div className="wb-kv-row">
                      <span className="wb-kv-k">Disclosed Neighbours</span>
                      <span className="wb-kv-v">
                        {activeNode.rawObserver.announcement.neighbours?.length ?? 0} IDs
                      </span>
                    </div>
                  ) : (
                    <div className="wb-note">
                      Announcement neighbour list unavailable in restricted-disclosure Observer view.
                    </div>
                  )}
                </div>
              ) : null}

              {!activeForensicEdge && !activeNode ? (
                <div className="wb-note">
                  Click any node or edge in the topology browser or interactive forensic canvas to
                  inspect its backend disclosure evidence.
                </div>
              ) : null}
            </div>
          </Panel>
        </PanelGroup>
      </div>
    </div>
  );
}
