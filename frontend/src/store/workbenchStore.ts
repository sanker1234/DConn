import { create } from "zustand";
import type {
  ComparisonConfig,
  CorrelationAttackKind,
  CustomTopologySimConfig,
  ElevationMode,
  GraphAttackMode,
  IdentityInvestigationConfig,
  Perspective,
  ProjectionMode,
  ScenarioCode,
  SimulationConfig,
  TTLInferenceConfig,
  TTLInferenceTarget,
  TimingSweepConfig,
  WorkspaceId,
} from "../types/api";
import {
  createEmptyCustomTopologyDraft,
  type CustomTopologyDraft,
  type CustomTopologyTool,
} from "../utils/customTopologyEditor";
import type { JourneyFocusMode } from "../utils/journeyFocus";

export interface LayerVisibility {
  links: boolean;
  activity: boolean;
  labels: boolean;
  grid: boolean;
}

export type InspectorTab = "selection" | "announcements" | "telemetry";
export type EventStatusFilter = "all" | "active" | "done" | "wait";
export type ExperimentSubView = "matrix" | "sweeps" | "stage4" | "custom";
export type TimingSubView = "telemetry" | "sweeps" | "explorer";

interface WorkbenchState {
  workspace: WorkspaceId;
  config: SimulationConfig;
  perspective: Perspective;
  projection: ProjectionMode;
  elevationMode: ElevationMode;
  journeyFocus: JourneyFocusMode;
  layers: LayerVisibility;

  navigatorOpen: boolean;
  inspectorOpen: boolean;
  consoleOpen: boolean;
  inspectorTab: InspectorTab;

  selectedNodeId: number | null;
  selectedEdge: [number, number] | null;
  selectedEventIdx: number | null;

  playing: boolean;
  simTime: number;
  speed: number;
  cameraCommand: { action: "zoom_in" | "zoom_out" | "reset"; seq: number };

  eventSearch: string;
  eventTtlFilter: string;
  eventStatusFilter: EventStatusFilter;

  // Stage 3: Experiment Manager shared state
  expSubView: ExperimentSubView;
  expComparisonConfig: ComparisonConfig;
  expIncludeCorrelation: boolean;
  expSelectedCustomRunId: string | null;

  // Stage 3: Identity Investigation Lab shared state
  identityConfig: IdentityInvestigationConfig;
  identitySelectedAttack: CorrelationAttackKind;
  identitySelectedEpoch: number;
  identitySelectedVisibleId: string | null;
  identitySelectedTransitionIdx: number;
  identitySearch: string;

  // Stage 4: Graph Forensics & Timing Lab shared state
  graphAttackMode: GraphAttackMode;
  graphConfig: SimulationConfig;
  graphSelectedNodeKey: number | null;
  graphSelectedEdge: [number, number] | null;
  ttlConfig: TTLInferenceConfig;
  ttlInferenceId: string | null;
  ttlEvalTarget: TTLInferenceTarget;
  timingSubView: TimingSubView;
  timingSweepConfig: TimingSweepConfig;

  // Custom Topology workspace state (kept separate from Mesh Simulator automatic topology)
  customDraft: CustomTopologyDraft;
  customTool: CustomTopologyTool;
  customEditorSelectedNodeId: number | null;
  customEditorSelectedEdge: [number, number] | null;
  customPendingConnectFrom: number | null;
  customViewMode: "editor" | "results";
  customSimConfig: CustomTopologySimConfig;
  customSimRunId: string | null;

  // Stage 2: Cross-workspace analysis source (standard Mesh Generator vs Custom Simulation Run)
  analysisSourceMode: "standard" | "custom";
  selectedCustomAnalysisRunId: string | null;

  setWorkspace: (ws: WorkspaceId) => void;
  updateConfig: (patch: Partial<SimulationConfig>) => void;
  setPerspective: (perspective: Perspective) => void;
  setProjection: (projection: ProjectionMode) => void;
  setElevationMode: (mode: ElevationMode) => void;
  setJourneyFocus: (mode: JourneyFocusMode) => void;
  toggleLayer: (layer: keyof LayerVisibility) => void;
  toggleDock: (dock: "navigatorOpen" | "inspectorOpen" | "consoleOpen") => void;
  setInspectorTab: (tab: InspectorTab) => void;

  selectNode: (nodeId: number | null) => void;
  selectEdge: (edge: [number, number] | null) => void;
  selectEvent: (eventIdx: number, seekTime?: number, senderId?: number) => void;

  setPlaying: (playing: boolean) => void;
  setSimTime: (time: number) => void;
  advanceSimTime: (dt: number, maxTime: number) => void;
  setSpeed: (speed: number) => void;
  resetPlayback: () => void;
  triggerCamera: (action: "zoom_in" | "zoom_out" | "reset") => void;

  setEventSearch: (q: string) => void;
  setEventTtlFilter: (ttl: string) => void;
  setEventStatusFilter: (st: EventStatusFilter) => void;

  // Stage 3 Actions
  setExpSubView: (view: ExperimentSubView) => void;
  setExpComparisonConfig: (cfg: ComparisonConfig) => void;
  setExpIncludeCorrelation: (enabled: boolean) => void;
  setExpSelectedCustomRunId: (runId: string | null) => void;

  setIdentityConfig: (cfg: IdentityInvestigationConfig) => void;
  setIdentitySelectedAttack: (attack: CorrelationAttackKind) => void;
  setIdentitySelection: (epoch: number, visibleId: string | null) => void;
  setIdentitySelectedTransitionIdx: (idx: number) => void;
  setIdentitySearch: (q: string) => void;

  openScenarioInSimulator: (patch: Partial<SimulationConfig>) => void;
  openScenarioInIdentityLab: (patch: Partial<IdentityInvestigationConfig>) => void;

  // Stage 4 & Priority 2 Actions
  setGraphAttackMode: (mode: GraphAttackMode) => void;
  setGraphConfig: (cfg: SimulationConfig) => void;
  setGraphSelectedNodeKey: (nodeKey: number | null) => void;
  setGraphSelectedEdge: (edge: [number, number] | null) => void;
  setTtlConfig: (cfg: TTLInferenceConfig) => void;
  setTtlInferenceId: (inferenceId: string | null) => void;
  setTtlEvalTarget: (target: TTLInferenceTarget) => void;
  setTimingSubView: (view: TimingSubView) => void;
  setTimingSweepConfig: (cfg: TimingSweepConfig) => void;

  setCustomDraft: (draft: CustomTopologyDraft) => void;
  setCustomTool: (tool: CustomTopologyTool) => void;
  setCustomEditorSelectedNodeId: (nodeId: number | null) => void;
  setCustomEditorSelectedEdge: (edge: [number, number] | null) => void;
  setCustomPendingConnectFrom: (nodeId: number | null) => void;
  setCustomViewMode: (mode: "editor" | "results") => void;
  updateCustomSimConfig: (patch: Partial<CustomTopologySimConfig>) => void;
  setCustomSimRunId: (runId: string | null) => void;
  setAnalysisSourceMode: (mode: "standard" | "custom") => void;
  setSelectedCustomAnalysisRunId: (runId: string | null) => void;
  openCustomRunInWorkspace: (
    workspace: "experiments" | "identity" | "graph" | "timing",
    runId: string,
    opts?: {
      expSubView?: ExperimentSubView;
      graphAttackMode?: GraphAttackMode;
      timingSubView?: TimingSubView;
    },
  ) => void;
}

export const useWorkbenchStore = create<WorkbenchState>((set) => ({
  workspace: "simulator",
  config: {
    scenario: "B0",
    node_count: 18,
    seed: 11,
    epoch: 1,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
    extra_edge_probability: 0.15,
    source_node_id: 0,
    destination_node_id: null,
    message_id: null,
    payload_label: null,
  },
  perspective: "observer",
  projection: "2.5d",
  elevationMode: "synthetic_tx",
  journeyFocus: "destination_path",
  layers: {
    links: true,
    activity: true,
    labels: true,
    grid: true,
  },

  navigatorOpen: true,
  inspectorOpen: true,
  consoleOpen: true,
  inspectorTab: "selection",

  selectedNodeId: 0,
  selectedEdge: null,
  selectedEventIdx: null,

  playing: true,
  simTime: 0,
  speed: 1,
  cameraCommand: { action: "reset", seq: 0 },

  eventSearch: "",
  eventTtlFilter: "all",
  eventStatusFilter: "all",

  expSubView: "matrix",
  expComparisonConfig: {
    node_count: 16,
    seed: 11,
    epoch: 1,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
  },
  expIncludeCorrelation: true,
  expSelectedCustomRunId: null,

  identityConfig: {
    scenario: "B1",
    node_count: 14,
    seed: 11,
    epochs: [0, 1, 2, 3, 4],
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
    timing_tolerance: 0.45,
  },
  identitySelectedAttack: "exact_traffic",
  identitySelectedEpoch: 0,
  identitySelectedVisibleId: null,
  identitySelectedTransitionIdx: 0,
  identitySearch: "",

  graphAttackMode: "announcement_only",
  graphConfig: {
    scenario: "B0",
    node_count: 16,
    seed: 11,
    epoch: 1,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
    extra_edge_probability: 0.15,
  },
  graphSelectedNodeKey: null,
  graphSelectedEdge: null,
  ttlConfig: {
    scenario: "B3",
    node_count: 16,
    seed: 11,
    epoch: 1,
    num_messages: 6,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.2,
    delay_padding: 0.0,
    extra_edge_probability: 0.15,
    timing_seed: 1000,
    workload_seed: 2000,
    mode: "unique_candidate_only",
    max_parent_candidates: null,
  },
  ttlInferenceId: null,
  ttlEvalTarget: "first_arrival_forwarding_edges",
  timingSubView: "telemetry",
  timingSweepConfig: {
    node_count: 30,
    seed: 11,
    timing_jitter: 0.2,
    tolerances: [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8],
    epochs: [0, 1, 2, 3, 4],
    ttl: 10,
    transmission_delay: 1.0,
  },

  customDraft: createEmptyCustomTopologyDraft(),
  customTool: "select",
  customEditorSelectedNodeId: null,
  customEditorSelectedEdge: null,
  customPendingConnectFrom: null,
  customViewMode: "editor",
  customSimConfig: {
    scenario: "B0",
    seed: 11,
    epoch: 1,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
    destination_node_id: null,
    message_id: null,
    payload_label: null,
  },
  customSimRunId: null,
  analysisSourceMode: "standard",
  selectedCustomAnalysisRunId: null,

  setWorkspace: (workspace) => set({ workspace }),

  updateConfig: (patch) =>
    set((state) => {
      const next = { ...state.config, ...patch };
      if (next.timing_jitter > next.transmission_delay) {
        next.timing_jitter = next.transmission_delay;
      }
      const nodeCount =
        typeof next.node_count === "number" && Number.isFinite(next.node_count)
          ? Math.max(2, Math.floor(next.node_count))
          : 18;
      next.node_count = nodeCount;
      const maxId = Math.max(0, nodeCount - 1);
      const src =
        typeof next.source_node_id === "number" && Number.isFinite(next.source_node_id)
          ? Math.max(0, Math.min(maxId, Math.floor(next.source_node_id)))
          : 0;
      next.source_node_id = src;
      if (next.destination_node_id !== null && next.destination_node_id !== undefined) {
        const dst = Number(next.destination_node_id);
        if (!Number.isInteger(dst) || dst < 0 || dst > maxId) {
          next.destination_node_id = null;
        } else {
          next.destination_node_id = dst;
        }
      } else {
        next.destination_node_id = null;
      }
      return {
        config: next,
        selectedNodeId: state.perspective === "observer" ? 0 : src,
        selectedEdge: null,
        selectedEventIdx: null,
        simTime: 0,
        playing: true,
        eventTtlFilter: "all",
      };
    }),

  setPerspective: (perspective) =>
    set((state) => {
      const toObserver = perspective === "observer";
      const crossesObserverBoundary = (state.perspective === "observer") !== toObserver;
      return {
        perspective,
        // Crossing Observer <-> Evaluator changes node/edge indexing (pseudonym slot vs internal physical ID)
        // and lane naming (chain-X vs node-X), so perspective-specific selections and search are cleared
        // without discarding shared scenario configs or evaluator-to-evaluator state.
        selectedEdge: crossesObserverBoundary ? null : state.selectedEdge,
        selectedNodeId: crossesObserverBoundary ? (toObserver ? 0 : null) : state.selectedNodeId,
        graphSelectedEdge: crossesObserverBoundary ? null : state.graphSelectedEdge,
        graphSelectedNodeKey: crossesObserverBoundary ? null : state.graphSelectedNodeKey,
        identitySearch: crossesObserverBoundary ? "" : state.identitySearch,
        ttlEvalTarget: toObserver ? "first_arrival_forwarding_edges" : state.ttlEvalTarget,
        selectedEventIdx: null,
        elevationMode:
          toObserver && state.elevationMode === "eval_degree"
            ? "synthetic_tx"
            : state.elevationMode,
      };
    }),

  setProjection: (projection) =>
    set((state) => ({
      projection,
      elevationMode:
        projection === "2d"
          ? "flat"
          : state.elevationMode === "flat"
          ? "synthetic_tx"
          : state.elevationMode,
    })),

  setElevationMode: (mode) =>
    set((state) => ({
      elevationMode:
        state.perspective === "observer" && mode === "eval_degree"
          ? "synthetic_tx"
          : mode,
    })),

  setJourneyFocus: (journeyFocus) => set({ journeyFocus }),

  toggleLayer: (layer) =>
    set((state) => ({
      layers: { ...state.layers, [layer]: !state.layers[layer] },
    })),

  toggleDock: (dock) =>
    set((state) => ({
      [dock]: !state[dock],
    })),

  setInspectorTab: (inspectorTab) => set({ inspectorTab }),

  selectNode: (nodeId) =>
    set({
      selectedNodeId: nodeId,
      selectedEdge: null,
      inspectorTab: "selection",
    }),

  selectEdge: (edge) =>
    set({
      selectedEdge: edge ? [Math.min(edge[0], edge[1]), Math.max(edge[0], edge[1])] : null,
      inspectorTab: "selection",
    }),

  selectEvent: (eventIdx, seekTime, senderId) =>
    set((state) => ({
      selectedEventIdx: eventIdx,
      playing: seekTime !== undefined ? false : state.playing,
      simTime: seekTime !== undefined ? seekTime : state.simTime,
      selectedNodeId: senderId !== undefined ? senderId : state.selectedNodeId,
      selectedEdge: null,
    })),

  setPlaying: (playing) =>
    set((state) => ({
      playing,
      selectedEventIdx: playing ? null : state.selectedEventIdx,
    })),
  setSimTime: (simTime) => set({ simTime, selectedEventIdx: null }),
  advanceSimTime: (dt, maxTime) =>
    set((state) => {
      if (!state.playing) return state;
      let next = state.simTime + dt * state.speed * 0.9;
      if (next > maxTime) next = 0;
      return { simTime: next };
    }),
  setSpeed: (speed) => set({ speed }),
  resetPlayback: () => set({ playing: false, simTime: 0, selectedEventIdx: null }),
  triggerCamera: (action) =>
    set((state) => ({
      cameraCommand: { action, seq: state.cameraCommand.seq + 1 },
    })),

  setEventSearch: (eventSearch) => set({ eventSearch }),
  setEventTtlFilter: (eventTtlFilter) => set({ eventTtlFilter }),
  setEventStatusFilter: (eventStatusFilter) => set({ eventStatusFilter }),

  setExpSubView: (expSubView) => set({ expSubView }),
  setExpComparisonConfig: (expComparisonConfig) => set({ expComparisonConfig }),
  setExpIncludeCorrelation: (expIncludeCorrelation) => set({ expIncludeCorrelation }),
  setExpSelectedCustomRunId: (expSelectedCustomRunId) => set({ expSelectedCustomRunId }),

  setIdentityConfig: (identityConfig) =>
    set({
      identityConfig,
      identitySelectedEpoch: identityConfig.epochs[0] ?? 0,
      identitySelectedVisibleId: null,
      identitySelectedTransitionIdx: 0,
    }),
  setIdentitySelectedAttack: (identitySelectedAttack) => set({ identitySelectedAttack }),
  setIdentitySelection: (identitySelectedEpoch, identitySelectedVisibleId) =>
    set({ identitySelectedEpoch, identitySelectedVisibleId }),
  setIdentitySelectedTransitionIdx: (identitySelectedTransitionIdx) =>
    set({ identitySelectedTransitionIdx }),
  setIdentitySearch: (identitySearch) => set({ identitySearch }),

  openScenarioInSimulator: (patch) =>
    set((state) => {
      const next = { ...state.config, ...patch };
      if (next.timing_jitter > next.transmission_delay) {
        next.timing_jitter = next.transmission_delay;
      }
      return {
        workspace: "simulator",
        config: next,
        selectedNodeId: 0,
        selectedEdge: null,
        selectedEventIdx: null,
        simTime: 0,
        playing: false,
        eventTtlFilter: "all",
      };
    }),

  openScenarioInIdentityLab: (patch) =>
    set((state) => {
      const next = { ...state.identityConfig, ...patch };
      if (next.timing_jitter > next.transmission_delay) {
        next.timing_jitter = next.transmission_delay;
      }
      return {
        workspace: "identity",
        identityConfig: next,
        identitySelectedEpoch: next.epochs[0] ?? 0,
        identitySelectedVisibleId: null,
        identitySelectedTransitionIdx: 0,
      };
    }),

  setGraphAttackMode: (graphAttackMode) =>
    set({
      graphAttackMode,
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
    }),
  setGraphConfig: (graphConfig) =>
    set({
      graphConfig,
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
    }),
  setGraphSelectedNodeKey: (graphSelectedNodeKey) =>
    set({
      graphSelectedNodeKey,
      graphSelectedEdge: null,
    }),
  setGraphSelectedEdge: (graphSelectedEdge) =>
    set({
      graphSelectedEdge: graphSelectedEdge
        ? [
            Math.min(graphSelectedEdge[0], graphSelectedEdge[1]),
            Math.max(graphSelectedEdge[0], graphSelectedEdge[1]),
          ]
        : null,
      graphSelectedNodeKey: null,
    }),
  setTtlConfig: (ttlConfig) =>
    set({
      ttlConfig,
      ttlInferenceId: null,
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
    }),
  setTtlInferenceId: (ttlInferenceId) => set({ ttlInferenceId }),
  setTtlEvalTarget: (ttlEvalTarget) =>
    set((state) => ({
      ttlEvalTarget:
        state.perspective === "observer"
          ? "first_arrival_forwarding_edges"
          : ttlEvalTarget,
      graphSelectedEdge: null,
    })),
  setTimingSubView: (timingSubView) => set({ timingSubView }),
  setTimingSweepConfig: (timingSweepConfig) => set({ timingSweepConfig }),

  setCustomDraft: (customDraft) => set({ customDraft }),
  setCustomTool: (customTool) =>
    set({
      customTool,
      customPendingConnectFrom: null,
    }),
  setCustomEditorSelectedNodeId: (customEditorSelectedNodeId) =>
    set({
      customEditorSelectedNodeId,
      customEditorSelectedEdge: null,
    }),
  setCustomEditorSelectedEdge: (customEditorSelectedEdge) =>
    set({
      customEditorSelectedEdge: customEditorSelectedEdge
        ? [
            Math.min(customEditorSelectedEdge[0], customEditorSelectedEdge[1]),
            Math.max(customEditorSelectedEdge[0], customEditorSelectedEdge[1]),
          ]
        : null,
      customEditorSelectedNodeId: null,
    }),
  setCustomPendingConnectFrom: (customPendingConnectFrom) => set({ customPendingConnectFrom }),
  setCustomViewMode: (customViewMode) => set({ customViewMode }),
  updateCustomSimConfig: (patch) =>
    set((state) => {
      const next = { ...state.customSimConfig, ...patch };
      if (next.timing_jitter > next.transmission_delay) {
        next.timing_jitter = next.transmission_delay;
      }
      return { customSimConfig: next };
    }),
  setCustomSimRunId: (customSimRunId) =>
    set((state) => ({
      customSimRunId,
      selectedCustomAnalysisRunId: customSimRunId ?? state.selectedCustomAnalysisRunId,
      selectedNodeId: null,
      selectedEdge: null,
      selectedEventIdx: null,
      simTime: 0,
      playing: true,
      eventTtlFilter: "all",
    })),
  setAnalysisSourceMode: (analysisSourceMode) =>
    set({
      analysisSourceMode,
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
    }),
  setSelectedCustomAnalysisRunId: (selectedCustomAnalysisRunId) =>
    set({
      selectedCustomAnalysisRunId,
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
    }),
  openCustomRunInWorkspace: (workspace, runId, opts) =>
    set((state) => ({
      workspace,
      analysisSourceMode: "custom",
      selectedCustomAnalysisRunId: runId,
      expSubView: opts?.expSubView ?? (workspace === "experiments" ? "matrix" : state.expSubView),
      graphAttackMode:
        opts?.graphAttackMode ?? (workspace === "graph" ? "announcement_only" : state.graphAttackMode),
      timingSubView: opts?.timingSubView ?? (workspace === "timing" ? "telemetry" : state.timingSubView),
      graphSelectedNodeKey: null,
      graphSelectedEdge: null,
      identitySelectedVisibleId: null,
      playing: false,
    })),
}));

export const SCENARIO_CODES: ScenarioCode[] = ["B0", "B1", "B2", "B3"];
