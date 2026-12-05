import { create } from "zustand";
import type {
  ComparisonConfig,
  CorrelationAttackKind,
  ElevationMode,
  IdentityInvestigationConfig,
  Perspective,
  ProjectionMode,
  ScenarioCode,
  SimulationConfig,
  TimingSweepConfig,
  WorkspaceId,
} from "../types/api";

export interface LayerVisibility {
  links: boolean;
  activity: boolean;
  labels: boolean;
  grid: boolean;
}

export type InspectorTab = "selection" | "announcements" | "telemetry";
export type EventStatusFilter = "all" | "active" | "done" | "wait";
export type ExperimentSubView = "matrix" | "sweeps" | "custom";
export type TimingSubView = "telemetry" | "sweeps" | "explorer";

interface WorkbenchState {
  workspace: WorkspaceId;
  config: SimulationConfig;
  perspective: Perspective;
  projection: ProjectionMode;
  elevationMode: ElevationMode;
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
  graphConfig: SimulationConfig;
  graphSelectedNodeKey: number | null;
  graphSelectedEdge: [number, number] | null;
  timingSubView: TimingSubView;
  timingSweepConfig: TimingSweepConfig;

  setWorkspace: (ws: WorkspaceId) => void;
  updateConfig: (patch: Partial<SimulationConfig>) => void;
  setPerspective: (perspective: Perspective) => void;
  setProjection: (projection: ProjectionMode) => void;
  setElevationMode: (mode: ElevationMode) => void;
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

  // Stage 4 Actions
  setGraphConfig: (cfg: SimulationConfig) => void;
  setGraphSelectedNodeKey: (nodeKey: number | null) => void;
  setGraphSelectedEdge: (edge: [number, number] | null) => void;
  setTimingSubView: (view: TimingSubView) => void;
  setTimingSweepConfig: (cfg: TimingSweepConfig) => void;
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
  },
  perspective: "observer",
  projection: "2.5d",
  elevationMode: "synthetic_tx",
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

  setWorkspace: (workspace) => set({ workspace }),

  updateConfig: (patch) =>
    set((state) => {
      const next = { ...state.config, ...patch };
      if (next.timing_jitter > next.transmission_delay) {
        next.timing_jitter = next.transmission_delay;
      }
      return {
        config: next,
        selectedNodeId: 0,
        selectedEdge: null,
        selectedEventIdx: null,
        simTime: 0,
        playing: true,
        eventTtlFilter: "all",
      };
    }),

  setPerspective: (perspective) =>
    set((state) => ({
      perspective,
      // Switching to Observer must never carry Evaluator-only edge selection or degree elevation
      selectedEdge: perspective === "observer" ? null : state.selectedEdge,
      selectedNodeId: perspective === "observer" ? 0 : state.selectedNodeId,
      graphSelectedEdge: perspective === "observer" ? null : state.graphSelectedEdge,
      graphSelectedNodeKey: perspective === "observer" ? null : state.graphSelectedNodeKey,
      selectedEventIdx: null,
      elevationMode:
        perspective === "observer" && state.elevationMode === "eval_degree"
          ? "synthetic_tx"
          : state.elevationMode,
    })),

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

  setPlaying: (playing) => set({ playing }),
  setSimTime: (simTime) => set({ simTime }),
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
  setTimingSubView: (timingSubView) => set({ timingSubView }),
  setTimingSweepConfig: (timingSweepConfig) => set({ timingSweepConfig }),
}));

export const SCENARIO_CODES: ScenarioCode[] = ["B0", "B1", "B2", "B3"];
