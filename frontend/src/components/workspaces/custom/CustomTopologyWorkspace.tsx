import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import {
  ArrowLeft,
  FolderOpen,
  GitBranch,
  Link2,
  Maximize2,
  MousePointer,
  PanelBottom,
  PanelLeft,
  PanelRight,
  Play,
  PlusCircle,
  Save,
  Sparkles,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  ApiHttpError,
  createCustomTopologySimulation,
  deleteCustomTopology,
  fetchCustomTopologies,
  fetchSimulation,
  saveCustomTopology,
} from "../../../api/client";
import { SCENARIO_CODES, useWorkbenchStore } from "../../../store/workbenchStore";
import { SCENARIO_LABELS, type CustomTopologyRecord, type ScenarioCode } from "../../../types/api";
import {
  addCustomEdge,
  addCustomNode,
  canonicalEdgePair,
  clearCustomDraft,
  createSampleCustomTopologyDraft,
  loadRecordIntoDraft,
  moveCustomNode,
  removeCustomEdge,
  removeCustomNode,
  renameCustomNode,
  setCustomSourceNode,
  validateCustomTopologyForSave,
  validateCustomTopologyForSimulation,
  type CustomTopologyTool,
} from "../../../utils/customTopologyEditor";
import { MeshSimulatorWorkspace } from "../MeshSimulatorWorkspace";

const SVG_W = 800;
const SVG_H = 540;
const PAD_X = 48;
const PAD_Y = 44;

function toSvgCoords(x: number, y: number): { sx: number; sy: number } {
  return {
    sx: PAD_X + x * (SVG_W - PAD_X * 2),
    sy: PAD_Y + y * (SVG_H - PAD_Y * 2),
  };
}

function formatApiOperationError(operation: string, err: unknown): string {
  if (err instanceof ApiHttpError) {
    return `${operation} failed (HTTP ${err.status}): ${err.message}`;
  }
  if (err instanceof Error) {
    return `${operation} failed: ${err.message}`;
  }
  return `${operation} failed`;
}

export function CustomTopologyWorkspace() {
  const queryClient = useQueryClient();

  const perspective = useWorkbenchStore((s) => s.perspective);
  const navigatorOpen = useWorkbenchStore((s) => s.navigatorOpen);
  const inspectorOpen = useWorkbenchStore((s) => s.inspectorOpen);
  const consoleOpen = useWorkbenchStore((s) => s.consoleOpen);
  const toggleDock = useWorkbenchStore((s) => s.toggleDock);

  const draft = useWorkbenchStore((s) => s.customDraft);
  const tool = useWorkbenchStore((s) => s.customTool);
  const selectedNodeId = useWorkbenchStore((s) => s.customEditorSelectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.customEditorSelectedEdge);
  const pendingConnectFrom = useWorkbenchStore((s) => s.customPendingConnectFrom);
  const viewMode = useWorkbenchStore((s) => s.customViewMode);
  const simConfig = useWorkbenchStore((s) => s.customSimConfig);
  const simRunId = useWorkbenchStore((s) => s.customSimRunId);

  const setDraft = useWorkbenchStore((s) => s.setCustomDraft);
  const setTool = useWorkbenchStore((s) => s.setCustomTool);
  const setSelectedNodeId = useWorkbenchStore((s) => s.setCustomEditorSelectedNodeId);
  const setSelectedEdge = useWorkbenchStore((s) => s.setCustomEditorSelectedEdge);
  const setPendingConnectFrom = useWorkbenchStore((s) => s.setCustomPendingConnectFrom);
  const setViewMode = useWorkbenchStore((s) => s.setCustomViewMode);
  const openCustomRunInWorkspace = useWorkbenchStore((s) => s.openCustomRunInWorkspace);
  const updateSimConfig = useWorkbenchStore((s) => s.updateCustomSimConfig);
  const setSimRunId = useWorkbenchStore((s) => s.setCustomSimRunId);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [hoveredNodeId, setHoveredNodeId] = useState<number | null>(null);
  const [hoveredEdgeKey, setHoveredEdgeKey] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ kind: "info" | "error"; text: string } | null>(null);
  const [labelEdit, setLabelEdit] = useState("");

  const wrapRef = useRef<HTMLDivElement | null>(null);
  const dragStateRef = useRef<
    | { kind: "pan"; startX: number; startY: number; baseX: number; baseY: number; moved: boolean }
    | { kind: "node"; nodeId: number; moved: boolean }
    | null
  >(null);

  const savedQuery = useQuery({
    queryKey: ["custom-topologies"],
    queryFn: fetchCustomTopologies,
  });

  const simDataQuery = useQuery({
    queryKey: ["simulation-view", simRunId, perspective],
    queryFn: () => fetchSimulation(simRunId as string, perspective),
    enabled: Boolean(simRunId) && viewMode === "results",
    staleTime: Infinity,
  });

  const saveMutation = useMutation({
    mutationFn: saveCustomTopology,
    onSuccess: (saved) => {
      setDraft({
        ...draft,
        topologyId: saved.topology_id,
        name: saved.name,
        dirty: false,
      });
      setNotice({
        kind: "info",
        text: `Saved "${saved.name}" (${saved.node_count} nodes, ${saved.edge_count} links).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["custom-topologies"] });
    },
    onError: (err: Error) => {
      setNotice({
        kind: "error",
        text: formatApiOperationError("Save topology (POST /api/v1/custom-topologies)", err),
      });
    },
  });

  const deleteTopoMutation = useMutation({
    mutationFn: deleteCustomTopology,
    onSuccess: (res) => {
      if (draft.topologyId === res.topology_id) {
        setDraft({ ...draft, topologyId: null, dirty: true });
      }
      setNotice({ kind: "info", text: "Deleted saved topology." });
      void queryClient.invalidateQueries({ queryKey: ["custom-topologies"] });
    },
    onError: (err: Error) => {
      setNotice({
        kind: "error",
        text: formatApiOperationError("Delete saved topology (DELETE /api/v1/custom-topologies)", err),
      });
    },
  });

  const runSimMutation = useMutation({
    mutationFn: createCustomTopologySimulation,
    onSuccess: (created) => {
      setSimRunId(created.run_id);
      setViewMode("results");
      setNotice({
        kind: "info",
        text: `Simulation ${created.cached ? "loaded from cache" : "completed"} (${simConfig.scenario}, ${draft.nodes.length} nodes).`,
      });
    },
    onError: (err: Error) => {
      setNotice({
        kind: "error",
        text: formatApiOperationError(
          "Run custom simulation (POST /api/v1/custom-topologies/simulations)",
          err,
        ),
      });
    },
  });

  const nodeMap = useMemo(() => {
    const m = new Map<number, (typeof draft.nodes)[number]>();
    for (const n of draft.nodes) m.set(n.id, n);
    return m;
  }, [draft.nodes]);

  const selectedNode = selectedNodeId !== null ? nodeMap.get(selectedNodeId) ?? null : null;

  useEffect(() => {
    setLabelEdit(selectedNode ? selectedNode.label : "");
  }, [selectedNode?.id, selectedNode?.label]);

  // Attach non-passive wheel listener to zoom smoothly inside canvas without scrolling page
  useEffect(() => {
    const el = wrapRef.current;
    if (!el || viewMode !== "editor") return;
    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const factor = ev.deltaY < 0 ? 1.1 : 1 / 1.1;
      setZoom((z) => Math.min(2.6, Math.max(0.4, Math.round(z * factor * 100) / 100)));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [viewMode]);

  const clientToNormalized = (clientX: number, clientY: number): { nx: number; ny: number } | null => {
    const el = wrapRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;

    // PreserveAspectRatio="xMidYMid meet" maps SVG viewBox into rect
    const scale = Math.min(rect.width / SVG_W, rect.height / SVG_H);
    const drawnW = SVG_W * scale;
    const drawnH = SVG_H * scale;
    const offsetX = rect.left + (rect.width - drawnW) / 2;
    const offsetY = rect.top + (rect.height - drawnH) / 2;

    const svgX = (clientX - offsetX) / scale;
    const svgY = (clientY - offsetY) / scale;

    // Invert transform: translate(W/2 + pan.x, H/2 + pan.y) scale(zoom) translate(-W/2, -H/2)
    const worldX = (svgX - (SVG_W / 2 + pan.x)) / zoom + SVG_W / 2;
    const worldY = (svgY - (SVG_H / 2 + pan.y)) / zoom + SVG_H / 2;

    const nx = (worldX - PAD_X) / (SVG_W - PAD_X * 2);
    const ny = (worldY - PAD_Y) / (SVG_H - PAD_Y * 2);
    return { nx, ny };
  };

  const resetViewport = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleSave = () => {
    const errs = validateCustomTopologyForSave(draft);
    if (errs.length > 0) {
      setNotice({ kind: "error", text: errs[0] });
      return;
    }
    saveMutation.mutate({
      name: draft.name.trim(),
      nodes: draft.nodes,
      edges: draft.edges,
      source_node_id: draft.sourceNodeId,
    });
  };

  const handleRunSimulation = () => {
    const errs = validateCustomTopologyForSimulation(draft, simConfig);
    if (errs.length > 0) {
      setNotice({ kind: "error", text: errs[0] });
      return;
    }
    runSimMutation.mutate({
      topology_name: draft.name.trim() || undefined,
      nodes: draft.nodes,
      edges: draft.edges,
      source_node_id: draft.sourceNodeId,
      destination_node_id: simConfig.destination_node_id ?? null,
      message_id: simConfig.message_id?.trim() || undefined,
      payload_label: simConfig.payload_label?.trim() || undefined,
      scenario: simConfig.scenario,
      seed: simConfig.seed,
      epoch: simConfig.epoch,
      ttl: simConfig.ttl,
      transmission_delay: simConfig.transmission_delay,
      timing_jitter: simConfig.timing_jitter,
    });
  };

  const handleLoadRecord = (record: CustomTopologyRecord) => {
    setDraft(loadRecordIntoDraft(record));
    if (
      simConfig.destination_node_id !== null &&
      simConfig.destination_node_id !== undefined &&
      !record.nodes.some((n) => n.id === simConfig.destination_node_id)
    ) {
      updateSimConfig({ destination_node_id: null });
    }
    setSelectedNodeId(null);
    setSelectedEdge(null);
    setPendingConnectFrom(null);
    setViewMode("editor");
    setNotice({
      kind: "info",
      text: `Loaded "${record.name}" (${record.node_count} nodes, ${record.edge_count} links).`,
    });
  };

  const handleNodeAction = (nodeId: number) => {
    if (tool === "delete") {
      setDraft(removeCustomNode(draft, nodeId));
      if (simConfig.destination_node_id === nodeId) {
        updateSimConfig({ destination_node_id: null });
      }
      if (selectedNodeId === nodeId) setSelectedNodeId(null);
      if (selectedEdge && (selectedEdge[0] === nodeId || selectedEdge[1] === nodeId)) {
        setSelectedEdge(null);
      }
      if (pendingConnectFrom === nodeId) setPendingConnectFrom(null);
      setNotice({ kind: "info", text: `Deleted node ${nodeId} and its connected edges.` });
      return;
    }

    if (tool === "connect") {
      if (pendingConnectFrom === null) {
        setPendingConnectFrom(nodeId);
        setSelectedNodeId(nodeId);
        setNotice({
          kind: "info",
          text: `Select destination node to connect from node-${nodeId}.`,
        });
        return;
      }
      const res = addCustomEdge(draft, pendingConnectFrom, nodeId);
      if (res.error) {
        setNotice({ kind: "error", text: res.error });
        setPendingConnectFrom(null);
        return;
      }
      setDraft(res.draft);
      if (res.addedEdge) setSelectedEdge(res.addedEdge);
      setPendingConnectFrom(null);
      setNotice({
        kind: "info",
        text: `Connected node-${pendingConnectFrom} ↔ node-${nodeId}.`,
      });
      return;
    }

    setSelectedNodeId(nodeId);
  };

  const handleEdgeAction = (u: number, v: number) => {
    const [cu, cv] = canonicalEdgePair(u, v);
    if (tool === "delete") {
      setDraft(removeCustomEdge(draft, cu, cv));
      if (selectedEdge && selectedEdge[0] === cu && selectedEdge[1] === cv) {
        setSelectedEdge(null);
      }
      setNotice({ kind: "info", text: `Deleted connection ${cu} ↔ ${cv}.` });
      return;
    }
    setSelectedEdge([cu, cv]);
  };

  const handleDeleteSelected = () => {
    if (selectedNodeId !== null) {
      setDraft(removeCustomNode(draft, selectedNodeId));
      setSelectedNodeId(null);
      setPendingConnectFrom(null);
      setNotice({ kind: "info", text: `Deleted node ${selectedNodeId} and incident edges.` });
      return;
    }
    if (selectedEdge !== null) {
      const [u, v] = selectedEdge;
      setDraft(removeCustomEdge(draft, u, v));
      setSelectedEdge(null);
      setNotice({ kind: "info", text: `Deleted connection ${u} ↔ ${v}.` });
    }
  };

  const handleCanvasPointerDown = (ev: React.PointerEvent<HTMLDivElement>) => {
    if (ev.button === 1 || (ev.button === 0 && tool === "select")) {
      dragStateRef.current = {
        kind: "pan",
        startX: ev.clientX,
        startY: ev.clientY,
        baseX: pan.x,
        baseY: pan.y,
        moved: false,
      };
      return;
    }

    if (ev.button === 0 && tool === "add_node") {
      const coords = clientToNormalized(ev.clientX, ev.clientY);
      if (!coords) return;
      const res = addCustomNode(draft, { x: coords.nx, y: coords.ny });
      if (res.error) {
        setNotice({ kind: "error", text: res.error });
        return;
      }
      setDraft(res.draft);
      if (res.addedNodeId !== undefined) {
        setSelectedNodeId(res.addedNodeId);
        setNotice({ kind: "info", text: `Added node N${res.addedNodeId}.` });
      }
    }
  };

  const handleCanvasPointerMove = (ev: React.PointerEvent<HTMLDivElement>) => {
    const active = dragStateRef.current;
    if (!active) return;
    if (active.kind === "pan") {
      const dx = ev.clientX - active.startX;
      const dy = ev.clientY - active.startY;
      if (Math.hypot(dx, dy) > 2) active.moved = true;
      setPan({ x: active.baseX + dx, y: active.baseY + dy });
      return;
    }
    if (active.kind === "node") {
      const coords = clientToNormalized(ev.clientX, ev.clientY);
      if (!coords) return;
      active.moved = true;
      setDraft(moveCustomNode(draft, active.nodeId, coords.nx, coords.ny));
    }
  };

  const handleCanvasPointerUp = () => {
    const active = dragStateRef.current;
    dragStateRef.current = null;
    if (active && active.kind === "pan" && !active.moved && tool === "select") {
      setSelectedNodeId(null);
      setSelectedEdge(null);
    }
  };

  const handleEditorKeyDown = (ev: React.KeyboardEvent<HTMLDivElement>) => {
    const targetTag = (ev.target as HTMLElement | null)?.tagName;
    if (targetTag === "INPUT" || targetTag === "SELECT" || targetTag === "TEXTAREA") return;
    if (ev.key === "Delete" || ev.key === "Backspace") {
      if (selectedNodeId !== null || selectedEdge !== null) {
        ev.preventDefault();
        handleDeleteSelected();
      }
    } else if (ev.key === "Escape") {
      setPendingConnectFrom(null);
      setSelectedNodeId(null);
      setSelectedEdge(null);
    }
  };

  const selectedEdgeKey = selectedEdge
    ? `${selectedEdge[0]}-${selectedEdge[1]}`
    : null;

  const isObserver = perspective === "observer";
  const savedList = savedQuery.data ?? [];
  const simData = simDataQuery.data;

  const incidentEdges = useMemo(() => {
    if (selectedNodeId === null) return [];
    return draft.edges.filter((e) => e.u === selectedNodeId || e.v === selectedNodeId);
  }, [draft.edges, selectedNodeId]);

  const TOOLS: { id: CustomTopologyTool; label: string; Icon: typeof MousePointer; title: string }[] = [
    { id: "select", label: "Select", Icon: MousePointer, title: "Select & drag nodes, or drag background to pan" },
    { id: "add_node", label: "Add Node", Icon: PlusCircle, title: "Click canvas to place a network node" },
    { id: "connect", label: "Connect", Icon: Link2, title: "Click source node then target node to create an edge" },
    { id: "delete", label: "Delete", Icon: Trash2, title: "Click a node or connection to delete it" },
  ];

  return (
    <div className="wb-ct-workspace" onKeyDown={handleEditorKeyDown}>
      {/* Compact Qtenv Action & Mode Strip */}
      <div className="wb-exp-subtabs-bar">
        <div className="wb-exp-subtabs" role="tablist" aria-label="Custom Topology views">
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === "editor"}
            className={`wb-exp-subtab ${viewMode === "editor" ? "is-active" : ""}`}
            onClick={() => setViewMode("editor")}
          >
            <GitBranch size={12} />
            <span>Topology Editor</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === "results"}
            className={`wb-exp-subtab ${viewMode === "results" ? "is-active" : ""}`}
            onClick={() => setViewMode("results")}
            disabled={!simRunId}
            title={simRunId ? "Inspect simulation output on custom topology" : "Run a simulation first"}
          >
            <Play size={12} />
            <span>Simulation Results</span>
          </button>
        </div>

        <div className="wb-ct-counts mono">
          <span className="wb-status-pill">Nodes: {draft.nodes.length}</span>
          <span className="wb-status-pill">Links: {draft.edges.length}</span>
          {draft.nodes.length > 0 && (
            <span className="wb-status-pill">
              Source: N{draft.sourceNodeId}
            </span>
          )}
          {viewMode === "results" && (
            <div className="wb-toolbar-group" style={{ marginLeft: 4 }}>
              <button
                type="button"
                className="wb-btn"
                onClick={() => setViewMode("editor")}
              >
                <ArrowLeft size={11} />
                <span>Editor</span>
              </button>
              <button
                type="button"
                className={`wb-btn ${navigatorOpen ? "is-active" : ""}`}
                onClick={() => toggleDock("navigatorOpen")}
              >
                <PanelLeft size={11} />
                <span>Navigator</span>
              </button>
              <button
                type="button"
                className={`wb-btn ${inspectorOpen ? "is-active" : ""}`}
                onClick={() => toggleDock("inspectorOpen")}
              >
                <PanelRight size={11} />
                <span>Inspector</span>
              </button>
              <button
                type="button"
                className={`wb-btn ${consoleOpen ? "is-active" : ""}`}
                onClick={() => toggleDock("consoleOpen")}
              >
                <PanelBottom size={11} />
                <span>Console</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {viewMode === "results" ? (
        <div className="wb-ct-results-wrap">
          <div className="wb-exp-status-bar">
            <div className="wb-exp-status-left">
              <span className={`wb-prov-badge ${isObserver ? "is-obs" : "is-eval"}`}>
                {isObserver ? "Observer (Public)" : "Evaluator Truth / Overlay"}
              </span>
              <span className="mono">
                {isObserver
                  ? `Custom Topology Run · Scenario ${simConfig.scenario} · Seed ${simConfig.seed} · Epoch ${simConfig.epoch}`
                  : `Custom Run "${draft.name}" (${draft.nodes.length} nodes, ${draft.edges.length} edges, src node-${draft.sourceNodeId}${
                      simConfig.destination_node_id !== null && simConfig.destination_node_id !== undefined
                        ? ` → dst node-${simConfig.destination_node_id}`
                        : ""
                    }) · ${simConfig.scenario}`}
              </span>
            </div>
            <div className="wb-exp-status-right">
              {simRunId ? (
                <div className="wb-toolbar-group" role="group" aria-label="Analyze run in research workspace">
                  <span className="mono wb-subtle-meta">Analyze in:</span>
                  <button
                    type="button"
                    className="wb-btn"
                    onClick={() => openCustomRunInWorkspace("experiments", simRunId)}
                  >
                    Experiments
                  </button>
                  <button
                    type="button"
                    className="wb-btn"
                    onClick={() => openCustomRunInWorkspace("identity", simRunId)}
                  >
                    Identity Lab
                  </button>
                  <button
                    type="button"
                    className="wb-btn"
                    onClick={() => openCustomRunInWorkspace("graph", simRunId)}
                  >
                    Graph Forensics
                  </button>
                  <button
                    type="button"
                    className="wb-btn"
                    onClick={() => openCustomRunInWorkspace("timing", simRunId)}
                  >
                    Timing & Data
                  </button>
                </div>
              ) : null}
              <button
                type="button"
                className="wb-btn is-primary"
                onClick={handleRunSimulation}
                disabled={runSimMutation.isPending}
              >
                <Play size={11} />
                <span>{runSimMutation.isPending ? "Running..." : "Re-run Sim"}</span>
              </button>
            </div>
          </div>

          {!simRunId ? (
            <div className="wb-notice-box" style={{ margin: 12 }}>
              Build a custom topology in Topology Editor and click Run Simulation to view the trace.
            </div>
          ) : (
            <MeshSimulatorWorkspace
              data={simData}
              isLoading={simDataQuery.isLoading || runSimMutation.isPending}
              error={(simDataQuery.error ?? runSimMutation.error) as Error | null}
            />
          )}
        </div>
      ) : (
        <div className="wb-ct-body">
          <PanelGroup direction="horizontal" style={{ flex: 1, minHeight: 0 }}>
            {/* Left Dock: Save / Load Custom Topologies */}
            <Panel defaultSize={22} minSize={17} maxSize={32}>
              <aside className="wb-dock" aria-label="Saved Topologies">
                <div className="wb-dock-head">
                  <span className="wb-dock-title">Saved Topologies</span>
                  <span className="wb-scope-tag">{savedList.length} stored</span>
                </div>
                <div className="wb-dock-scroll">
                  <div className="wb-kv-section">
                    <div className="wb-kv-sec-head">
                      <span>Active Topology</span>
                      {draft.dirty ? (
                        <span className="mono" style={{ fontSize: 10, color: "var(--warning-text)" }}>
                          Unsaved
                        </span>
                      ) : draft.topologyId ? (
                        <span className="mono" style={{ fontSize: 10, color: "var(--accent-secondary-text)" }}>
                          Saved
                        </span>
                      ) : null}
                    </div>
                    <div className="wb-ct-form-stack">
                      <label className="wb-field" style={{ justifyContent: "space-between" }}>
                        <span>Name</span>
                        <input
                          type="text"
                          className="wb-input"
                          style={{ flex: 1, minWidth: 0 }}
                          value={draft.name}
                          maxLength={80}
                          placeholder="Topology name"
                          aria-label="Topology name"
                          onChange={(e) => setDraft({ ...draft, name: e.target.value, dirty: true })}
                        />
                      </label>
                      <button
                        type="button"
                        className="wb-btn is-primary"
                        onClick={handleSave}
                        disabled={saveMutation.isPending}
                      >
                        <Save size={11} />
                        <span>{saveMutation.isPending ? "Saving..." : "Save Topology"}</span>
                      </button>
                    </div>
                  </div>

                  <div className="wb-kv-section" style={{ marginTop: 8 }}>
                    <div className="wb-kv-sec-head">
                      <span>Saved Library</span>
                      <button
                        type="button"
                        className="wb-btn"
                        onClick={() => savedQuery.refetch()}
                        disabled={savedQuery.isFetching}
                      >
                        Refresh
                      </button>
                    </div>
                    {savedQuery.isLoading ? (
                      <div className="wb-note">Loading saved topologies...</div>
                    ) : savedQuery.isError ? (
                      <div className="wb-inline-error" role="alert">
                        {formatApiOperationError(
                          "Load saved topologies (GET /api/v1/custom-topologies)",
                          savedQuery.error,
                        )}
                      </div>
                    ) : savedList.length === 0 ? (
                      <div className="wb-note">
                        No saved topologies yet. Build at least 2 nodes and click Save Topology.
                      </div>
                    ) : (
                      <div className="wb-ct-saved-list">
                        {savedList.map((rec) => {
                          const isCurrent = draft.topologyId === rec.topology_id;
                          return (
                            <div
                              key={rec.topology_id}
                              className={`wb-ct-saved-card ${isCurrent ? "is-current" : ""}`}
                            >
                              <div className="wb-ct-saved-head">
                                <strong className="wb-ct-saved-name" title={rec.name}>
                                  {rec.name}
                                </strong>
                                <span className="mono wb-subtle-meta">
                                  {rec.node_count}N · {rec.edge_count}E
                                </span>
                              </div>
                              <div className="wb-ct-saved-actions">
                                <button
                                  type="button"
                                  className="wb-btn"
                                  onClick={() => handleLoadRecord(rec)}
                                  aria-label={`Load ${rec.name}`}
                                >
                                  <FolderOpen size={11} />
                                  <span>Load</span>
                                </button>
                                <button
                                  type="button"
                                  className="wb-btn"
                                  onClick={() => deleteTopoMutation.mutate(rec.topology_id)}
                                  disabled={deleteTopoMutation.isPending}
                                  aria-label={`Delete ${rec.name}`}
                                >
                                  <Trash2 size={11} />
                                  <span>Delete</span>
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              </aside>
            </Panel>

            <PanelResizeHandle className="wb-resize-h" />

            {/* Center: Editor Toolbar + Light Engineering Graph Canvas */}
            <Panel minSize={38}>
              <div className="wb-ct-canvas-shell">
                <div className="wb-ct-editor-toolbar" role="toolbar" aria-label="Topology editing tools">
                  <div className="wb-toolbar-group">
                    {TOOLS.map(({ id, label, Icon, title }) => (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={tool === id}
                        title={title}
                        className={`wb-btn ${tool === id ? "is-active" : ""}`}
                        onClick={() => {
                          setTool(id);
                          setNotice(null);
                        }}
                      >
                        <Icon size={12} />
                        <span>{label}</span>
                      </button>
                    ))}
                  </div>

                  <div className="wb-toolbar-group">
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={handleDeleteSelected}
                      disabled={selectedNodeId === null && selectedEdge === null}
                      title="Delete selected node or edge (Del)"
                    >
                      <Trash2 size={11} />
                      <span>Delete Selected</span>
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => {
                        setDraft(clearCustomDraft(draft));
                        setSelectedNodeId(null);
                        setSelectedEdge(null);
                        setPendingConnectFrom(null);
                        setNotice({ kind: "info", text: "Cleared custom topology." });
                      }}
                      disabled={draft.nodes.length === 0 && draft.edges.length === 0}
                    >
                      Clear
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => {
                        setDraft(createSampleCustomTopologyDraft());
                        setSelectedNodeId(0);
                        setSelectedEdge(null);
                        setPendingConnectFrom(null);
                        setNotice({ kind: "info", text: "Loaded starter 4-node mesh sample." });
                      }}
                      title="Populate a 4-node starter mesh"
                    >
                      <Sparkles size={11} />
                      <span>Sample 4N</span>
                    </button>
                  </div>

                  <div className="wb-toolbar-group" style={{ marginLeft: "auto" }}>
                    <span className="mono wb-zoom-pill">{Math.round(zoom * 100)}%</span>
                    <button
                      type="button"
                      className="wb-btn"
                      aria-label="Zoom in"
                      onClick={() => setZoom((z) => Math.min(2.6, Math.round(z * 1.18 * 100) / 100))}
                    >
                      <ZoomIn size={11} />
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      aria-label="Zoom out"
                      onClick={() => setZoom((z) => Math.max(0.4, Math.round((z / 1.18) * 100) / 100))}
                    >
                      <ZoomOut size={11} />
                    </button>
                    <button
                      type="button"
                      className="wb-btn"
                      aria-label="Reset viewport"
                      title="Reset zoom and pan"
                      onClick={resetViewport}
                    >
                      <Maximize2 size={11} />
                    </button>
                  </div>
                </div>

                {notice ? (
                  <div
                    className={`wb-ct-notice ${notice.kind === "error" ? "is-error" : ""}`}
                    role="status"
                    aria-live="polite"
                  >
                    <span>{notice.text}</span>
                    <button
                      type="button"
                      className="wb-btn"
                      onClick={() => setNotice(null)}
                      aria-label="Dismiss notice"
                    >
                      ×
                    </button>
                  </div>
                ) : null}

                <div
                  ref={wrapRef}
                  className={`wb-forensic-canvas-wrap wb-ct-canvas-wrap tool-${tool}`}
                  onPointerDown={handleCanvasPointerDown}
                  onPointerMove={handleCanvasPointerMove}
                  onPointerUp={handleCanvasPointerUp}
                  onPointerLeave={handleCanvasPointerUp}
                >
                  {draft.nodes.length === 0 ? (
                    <div className="wb-ct-empty-hint">
                      <strong>Empty Custom Topology Canvas</strong>
                      <span>
                        Choose <em>Add Node</em> and click anywhere on the grid to place nodes, then switch to{" "}
                        <em>Connect</em> to link pairs — or load a saved topology from the left dock.
                      </span>
                    </div>
                  ) : null}

                  <svg
                    viewBox={`0 0 ${SVG_W} ${SVG_H}`}
                    className="wb-forensic-svg"
                    role="img"
                    aria-label="Custom topology graph editor canvas"
                  >
                    <defs>
                      <pattern
                        id="dconnCustomTopoGrid"
                        width="28"
                        height="28"
                        patternUnits="userSpaceOnUse"
                      >
                        <circle cx="1" cy="1" r="0.9" fill="#CBD4DF" opacity="0.75" />
                      </pattern>
                    </defs>
                    <rect width={SVG_W} height={SVG_H} fill="url(#dconnCustomTopoGrid)" />

                    <g
                      transform={`translate(${SVG_W / 2 + pan.x}, ${SVG_H / 2 + pan.y}) scale(${zoom}) translate(${-SVG_W / 2}, ${-SVG_H / 2})`}
                    >
                      <rect
                        x={PAD_X - 18}
                        y={PAD_Y - 18}
                        width={SVG_W - PAD_X * 2 + 36}
                        height={SVG_H - PAD_Y * 2 + 36}
                        fill="none"
                        stroke="#CFD6E0"
                        strokeDasharray="4 4"
                        strokeWidth={1}
                      />

                      {/* Edges */}
                      {draft.edges.map((edge) => {
                        const a = nodeMap.get(edge.u);
                        const b = nodeMap.get(edge.v);
                        if (!a || !b) return null;
                        const p1 = toSvgCoords(a.x, a.y);
                        const p2 = toSvgCoords(b.x, b.y);
                        const ek = `${Math.min(edge.u, edge.v)}-${Math.max(edge.u, edge.v)}`;
                        const isSel = selectedEdgeKey === ek;
                        const isHov = hoveredEdgeKey === ek;
                        const stroke = isSel
                          ? "#B45309"
                          : isHov
                            ? tool === "delete"
                              ? "#D34C55"
                              : "#0F766E"
                            : "#64748B";
                        return (
                          <g
                            key={`ct-e-${ek}`}
                            data-interactive="true"
                            tabIndex={0}
                            role="button"
                            aria-label={`Connection ${a.label} to ${b.label}`}
                            style={{ cursor: tool === "delete" ? "not-allowed" : "pointer" }}
                            onPointerDown={(ev) => ev.stopPropagation()}
                            onClick={(ev) => {
                              ev.stopPropagation();
                              handleEdgeAction(edge.u, edge.v);
                            }}
                            onKeyDown={(ev) => {
                              if (ev.key === "Enter" || ev.key === " ") {
                                ev.preventDefault();
                                handleEdgeAction(edge.u, edge.v);
                              }
                            }}
                            onPointerEnter={() => setHoveredEdgeKey(ek)}
                            onPointerLeave={() => setHoveredEdgeKey((cur) => (cur === ek ? null : cur))}
                          >
                            <line
                              x1={p1.sx}
                              y1={p1.sy}
                              x2={p2.sx}
                              y2={p2.sy}
                              stroke="transparent"
                              strokeWidth={14}
                            />
                            {(isSel || isHov) && (
                              <line
                                x1={p1.sx}
                                y1={p1.sy}
                                x2={p2.sx}
                                y2={p2.sy}
                                stroke={
                                  isSel
                                    ? "rgba(180, 83, 9, 0.22)"
                                    : tool === "delete"
                                      ? "rgba(211, 76, 85, 0.2)"
                                      : "rgba(15, 118, 110, 0.18)"
                                }
                                strokeWidth={6}
                                strokeLinecap="round"
                              />
                            )}
                            <line
                              x1={p1.sx}
                              y1={p1.sy}
                              x2={p2.sx}
                              y2={p2.sy}
                              stroke={stroke}
                              strokeWidth={isSel || isHov ? 2.6 : 1.7}
                              strokeLinecap="round"
                            />
                          </g>
                        );
                      })}

                      {/* Nodes */}
                      {draft.nodes.map((node) => {
                        const { sx, sy } = toSvgCoords(node.x, node.y);
                        const isSel = selectedEdge === null && selectedNodeId === node.id;
                        const isPending = pendingConnectFrom === node.id;
                        const isHov = hoveredNodeId === node.id;
                        const isSrc = draft.sourceNodeId === node.id;
                        const isDst = simConfig.destination_node_id === node.id;
                        const deg = draft.edges.filter((e) => e.u === node.id || e.v === node.id).length;

                        const boxW = 82;
                        const boxH = 30;
                        const fill = isSel
                          ? "#FEF3C7"
                          : isPending || isHov
                            ? "#EBF5F4"
                            : isDst
                              ? "#EEF2FF"
                              : "#FFFFFF";
                        const stroke = isPending
                          ? "#0F766E"
                          : isSel
                            ? "#B45309"
                            : isHov && tool === "delete"
                              ? "#D34C55"
                              : isSrc
                                ? "#0F766E"
                                : isDst
                                  ? "#4F46E5"
                                  : "#AEB8C6";

                        return (
                          <g
                            key={`ct-n-${node.id}`}
                            data-interactive="true"
                            tabIndex={0}
                            role="button"
                            aria-label={`Node ${node.label} (id ${node.id}, degree ${deg}${isSrc ? ", flood source" : ""}${isDst ? ", intended destination" : ""})`}
                            style={{
                              cursor:
                                tool === "select"
                                  ? "grab"
                                  : tool === "delete"
                                    ? "not-allowed"
                                    : "pointer",
                            }}
                            onPointerDown={(ev) => {
                              ev.stopPropagation();
                              if (ev.button === 0 && tool === "select") {
                                dragStateRef.current = {
                                  kind: "node",
                                  nodeId: node.id,
                                  moved: false,
                                };
                              }
                            }}
                            onClick={(ev) => {
                              ev.stopPropagation();
                              handleNodeAction(node.id);
                            }}
                            onKeyDown={(ev) => {
                              if (ev.key === "Enter" || ev.key === " ") {
                                ev.preventDefault();
                                handleNodeAction(node.id);
                              }
                            }}
                            onPointerEnter={() => setHoveredNodeId(node.id)}
                            onPointerLeave={() => setHoveredNodeId((cur) => (cur === node.id ? null : cur))}
                          >
                            {isPending && (
                              <rect
                                x={sx - boxW / 2 - 4}
                                y={sy - boxH / 2 - 4}
                                width={boxW + 8}
                                height={boxH + 8}
                                rx={3}
                                fill="none"
                                stroke="#0F766E"
                                strokeDasharray="3 2"
                                strokeWidth={1.6}
                              />
                            )}
                            <rect
                              x={sx - boxW / 2}
                              y={sy - boxH / 2}
                              width={boxW}
                              height={boxH}
                              rx={2}
                              fill={fill}
                              stroke={stroke}
                              strokeWidth={isSel || isPending || isSrc ? 1.8 : 1.2}
                            />
                            <text
                              x={sx}
                              y={sy - 2}
                              textAnchor="middle"
                              fill="#151B26"
                              fontSize="10.5"
                              fontWeight={600}
                              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                            >
                              {node.label.slice(0, 12)}
                            </text>
                            <text
                              x={sx}
                              y={sy + 10}
                              textAnchor="middle"
                              fill={isSrc ? "#0D5C56" : isDst ? "#4338CA" : "#64748B"}
                              fontSize="8.5"
                              fontWeight={isSrc || isDst ? 600 : 400}
                              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                            >
                              {isSrc && isDst
                                ? `SRC+DST · id:${node.id}`
                                : isSrc
                                  ? `SRC · id:${node.id} d:${deg}`
                                  : isDst
                                    ? `DST · id:${node.id} d:${deg}`
                                    : `id:${node.id} · d:${deg}`}
                            </text>
                          </g>
                        );
                      })}
                    </g>
                  </svg>
                </div>

                <div className="wb-forensic-legend" aria-label="Custom topology legend">
                  <div className="wb-forensic-legend-items">
                    <span>
                      <i className="wb-leg-box" style={{ borderColor: "#0F766E", background: "#FFFFFF" }} />
                      Source (SRC)
                    </span>
                    <span>
                      <i className="wb-leg-box" style={{ borderColor: "#4F46E5", background: "#EEF2FF" }} />
                      Destination (DST)
                    </span>
                    <span>
                      <i className="wb-leg-box" style={{ borderColor: "#AEB8C6", background: "#FFFFFF" }} />
                      Mesh Node
                    </span>
                    <span>
                      <i className="wb-leg-box" style={{ borderColor: "#B45309", background: "#FEF3C7" }} />
                      Selected
                    </span>
                    <span>
                      <i className="wb-leg-line" style={{ background: "#64748B" }} />
                      Undirected Link
                    </span>
                  </div>
                  <span style={{ color: "var(--text-muted)" }}>
                    {tool === "connect" && pendingConnectFrom !== null
                      ? `Pending link from N${pendingConnectFrom}`
                      : "Drag nodes in Select mode · Wheel to zoom · Del to remove selected"}
                  </span>
                </div>
              </div>
            </Panel>

            <PanelResizeHandle className="wb-resize-h" />

            {/* Right Dock: Element Inspector & Custom Simulation Runner */}
            <Panel defaultSize={25} minSize={20} maxSize={36}>
              <aside className="wb-dock" aria-label="Topology Inspector & Simulation">
                <div className="wb-dock-head">
                  <span className="wb-dock-title">Properties & Simulation</span>
                  <span className="wb-scope-tag">Custom Path</span>
                </div>
                <div className="wb-dock-scroll">
                  {/* Selection Properties */}
                  <div className="wb-kv-section">
                    <div className="wb-kv-sec-head">
                      <span>Selected Element</span>
                    </div>
                    {selectedNode ? (
                      <div className="wb-ct-form-stack">
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Node ID</span>
                          <span className="wb-kv-v">node-{selectedNode.id}</span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Coords</span>
                          <span className="wb-kv-v">
                            ({selectedNode.x.toFixed(2)}, {selectedNode.y.toFixed(2)})
                          </span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Degree</span>
                          <span className="wb-kv-v">{incidentEdges.length}</span>
                        </div>
                        <label className="wb-field" style={{ justifyContent: "space-between", marginTop: 4 }}>
                          <span>Label</span>
                          <input
                            type="text"
                            className="wb-input"
                            style={{ flex: 1, minWidth: 0 }}
                            value={labelEdit}
                            maxLength={40}
                            aria-label="Selected node label"
                            onChange={(e) => {
                              setLabelEdit(e.target.value);
                              const res = renameCustomNode(draft, selectedNode.id, e.target.value);
                              if (!res.error) setDraft(res.draft);
                            }}
                          />
                        </label>
                        <div className="wb-ct-btn-pair">
                          <button
                            type="button"
                            className={`wb-btn ${draft.sourceNodeId === selectedNode.id ? "is-active" : ""}`}
                            onClick={() => {
                              const res = setCustomSourceNode(draft, selectedNode.id);
                              if (!res.error) {
                                setDraft(res.draft);
                                setNotice({ kind: "info", text: `Set node-${selectedNode.id} as flood source.` });
                              }
                            }}
                          >
                            {draft.sourceNodeId === selectedNode.id ? "Flood Source" : "Set as Source"}
                          </button>
                          <button
                            type="button"
                            className={`wb-btn ${simConfig.destination_node_id === selectedNode.id ? "is-active" : ""}`}
                            onClick={() => {
                              const nextDst =
                                simConfig.destination_node_id === selectedNode.id ? null : selectedNode.id;
                              updateSimConfig({ destination_node_id: nextDst });
                              setNotice({
                                kind: "info",
                                text:
                                  nextDst === null
                                    ? "Cleared intended destination."
                                    : `Set node-${selectedNode.id} as intended destination.`,
                              });
                            }}
                          >
                            {simConfig.destination_node_id === selectedNode.id ? "Clear Dest" : "Set as Dest"}
                          </button>
                          <button
                            type="button"
                            className="wb-btn"
                            onClick={handleDeleteSelected}
                          >
                            <Trash2 size={11} />
                            <span>Delete Node</span>
                          </button>
                        </div>
                      </div>
                    ) : selectedEdge ? (
                      <div className="wb-ct-form-stack">
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Endpoints</span>
                          <span className="wb-kv-v">
                            node-{selectedEdge[0]} ↔ node-{selectedEdge[1]}
                          </span>
                        </div>
                        <div className="wb-kv-row">
                          <span className="wb-kv-k">Type</span>
                          <span className="wb-kv-v">Undirected Link</span>
                        </div>
                        <button type="button" className="wb-btn" onClick={handleDeleteSelected}>
                          <Trash2 size={11} />
                          <span>Delete Connection</span>
                        </button>
                      </div>
                    ) : (
                      <div className="wb-note">
                        Select a node or edge on the canvas to edit labels, change flood source, or delete.
                      </div>
                    )}
                  </div>

                  {/* Simulation Runner Configuration */}
                  <div className="wb-kv-section" style={{ marginTop: 8 }}>
                    <div className="wb-kv-sec-head">
                      <span>Run Simulation</span>
                      <span className="mono" style={{ fontSize: 10, color: "var(--text-muted)" }}>
                        Explicit Input
                      </span>
                    </div>

                    <div className="wb-ct-form-stack">
                      <label className="wb-field" style={{ justifyContent: "space-between" }}>
                        <span>Scenario</span>
                        <select
                          className="wb-select"
                          aria-label="Custom topology simulation scenario"
                          value={simConfig.scenario}
                          onChange={(e) =>
                            updateSimConfig({ scenario: e.target.value as ScenarioCode })
                          }
                        >
                          {SCENARIO_CODES.map((sc) => (
                            <option key={sc} value={sc}>
                              {sc} — {SCENARIO_LABELS[sc].name}
                            </option>
                          ))}
                        </select>
                      </label>

                      <label className="wb-field" style={{ justifyContent: "space-between" }}>
                        <span>Source Node</span>
                        <select
                          className="wb-select"
                          aria-label="Flood source node"
                          value={draft.sourceNodeId}
                          disabled={draft.nodes.length === 0}
                          onChange={(e) => {
                            const res = setCustomSourceNode(draft, Number(e.target.value));
                            if (!res.error) setDraft(res.draft);
                          }}
                        >
                          {draft.nodes.length === 0 ? (
                            <option value={0}>No nodes</option>
                          ) : (
                            draft.nodes.map((n) => (
                              <option key={n.id} value={n.id}>
                                {n.label} (node-{n.id})
                              </option>
                            ))
                          )}
                        </select>
                      </label>

                      <label className="wb-field" style={{ justifyContent: "space-between" }}>
                        <span>Destination Node</span>
                        <select
                          className="wb-select"
                          aria-label="Intended destination node"
                          value={
                            simConfig.destination_node_id !== null &&
                            simConfig.destination_node_id !== undefined
                              ? String(simConfig.destination_node_id)
                              : ""
                          }
                          disabled={draft.nodes.length === 0}
                          onChange={(e) =>
                            updateSimConfig({
                              destination_node_id: e.target.value === "" ? null : Number(e.target.value),
                            })
                          }
                        >
                          <option value="">None (Broadcast Only)</option>
                          {draft.nodes.map((n) => (
                            <option key={`dst-${n.id}`} value={String(n.id)}>
                              {n.label} (node-{n.id})
                            </option>
                          ))}
                        </select>
                      </label>

                      <div className="wb-ct-grid-2">
                        <label className="wb-field">
                          <span>Msg ID</span>
                          <input
                            type="text"
                            className="wb-input"
                            style={{ width: 82 }}
                            maxLength={64}
                            placeholder="Auto"
                            aria-label="Custom message identifier"
                            value={simConfig.message_id ?? ""}
                            onChange={(e) => updateSimConfig({ message_id: e.target.value || null })}
                          />
                        </label>
                        <label className="wb-field">
                          <span>Payload</span>
                          <input
                            type="text"
                            className="wb-input"
                            style={{ width: 82 }}
                            maxLength={120}
                            placeholder="Optional"
                            aria-label="Custom message payload label"
                            value={simConfig.payload_label ?? ""}
                            onChange={(e) => updateSimConfig({ payload_label: e.target.value || null })}
                          />
                        </label>
                      </div>

                      <div className="wb-ct-grid-2">
                        <label className="wb-field">
                          <span>Seed</span>
                          <input
                            type="number"
                            className="wb-input"
                            style={{ width: 64 }}
                            value={simConfig.seed}
                            onChange={(e) =>
                              updateSimConfig({ seed: Number(e.target.value) || 0 })
                            }
                          />
                        </label>
                        <label className="wb-field">
                          <span>Epoch</span>
                          <input
                            type="number"
                            min={0}
                            className="wb-input"
                            style={{ width: 64 }}
                            value={simConfig.epoch}
                            onChange={(e) =>
                              updateSimConfig({ epoch: Math.max(0, Math.floor(Number(e.target.value) || 0)) })
                            }
                          />
                        </label>
                        <label className="wb-field">
                          <span>TTL</span>
                          <input
                            type="number"
                            min={1}
                            max={100}
                            className="wb-input"
                            style={{ width: 64 }}
                            value={simConfig.ttl}
                            onChange={(e) =>
                              updateSimConfig({
                                ttl: Math.max(1, Math.min(100, Math.floor(Number(e.target.value) || 1))),
                              })
                            }
                          />
                        </label>
                        <label className="wb-field">
                          <span>Delay</span>
                          <input
                            type="number"
                            min={0}
                            step={0.1}
                            className="wb-input"
                            style={{ width: 64 }}
                            value={simConfig.transmission_delay}
                            onChange={(e) =>
                              updateSimConfig({
                                transmission_delay: Math.max(0, Number(e.target.value) || 0),
                              })
                            }
                          />
                        </label>
                      </div>

                      <label className="wb-field" style={{ justifyContent: "space-between" }}>
                        <span>Timing Jitter</span>
                        <input
                          type="number"
                          min={0}
                          max={simConfig.transmission_delay}
                          step={0.05}
                          className="wb-input"
                          style={{ width: 80 }}
                          value={simConfig.timing_jitter}
                          onChange={(e) =>
                            updateSimConfig({
                              timing_jitter: Math.max(
                                0,
                                Math.min(simConfig.transmission_delay, Number(e.target.value) || 0),
                              ),
                            })
                          }
                        />
                      </label>

                      <button
                        type="button"
                        className="wb-btn is-primary"
                        onClick={handleRunSimulation}
                        disabled={runSimMutation.isPending}
                      >
                        <Play size={11} />
                        <span>
                          {runSimMutation.isPending ? "Running Simulation..." : "Run Simulation"}
                        </span>
                      </button>

                      <div className="wb-note">
                        Uses <code>POST /api/v1/custom-topologies/simulations</code> without modifying Mesh Simulator&apos;s automatic generator or B0–B3 definitions.
                      </div>
                    </div>
                  </div>
                </div>
              </aside>
            </Panel>
          </PanelGroup>
        </div>
      )}
    </div>
  );
}
