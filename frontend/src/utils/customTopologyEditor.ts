import type {
  CustomTopologyEdge,
  CustomTopologyNode,
  CustomTopologyRecord,
  CustomTopologySimConfig,
} from "../types/api";

export type CustomTopologyTool = "select" | "add_node" | "connect" | "delete";

export interface CustomTopologyDraft {
  topologyId: string | null;
  name: string;
  nodes: CustomTopologyNode[];
  edges: CustomTopologyEdge[];
  sourceNodeId: number;
  dirty: boolean;
}

export interface EditorMutationResult {
  draft: CustomTopologyDraft;
  addedNodeId?: number;
  addedEdge?: [number, number];
  error?: string;
}

export function clampCoord(v: number): number {
  if (!Number.isFinite(v)) return 0.5;
  return Math.round(Math.min(0.96, Math.max(0.04, v)) * 10000) / 10000;
}

export function canonicalEdgePair(u: number, v: number): [number, number] {
  return u <= v ? [u, v] : [v, u];
}

export function createEmptyCustomTopologyDraft(): CustomTopologyDraft {
  return {
    topologyId: null,
    name: "Untitled Mesh",
    nodes: [],
    edges: [],
    sourceNodeId: 0,
    dirty: false,
  };
}

export function createSampleCustomTopologyDraft(): CustomTopologyDraft {
  return {
    topologyId: null,
    name: "Sample 4-Node Mesh",
    nodes: [
      { id: 0, label: "N0", x: 0.22, y: 0.34 },
      { id: 1, label: "N1", x: 0.48, y: 0.24 },
      { id: 2, label: "N2", x: 0.52, y: 0.68 },
      { id: 3, label: "N3", x: 0.78, y: 0.48 },
    ],
    edges: [
      { u: 0, v: 1 },
      { u: 0, v: 2 },
      { u: 1, v: 2 },
      { u: 1, v: 3 },
      { u: 2, v: 3 },
    ],
    sourceNodeId: 0,
    dirty: true,
  };
}

export function nextAvailableNodeId(nodes: CustomTopologyNode[]): number {
  let maxId = -1;
  for (const n of nodes) {
    if (n.id > maxId) maxId = n.id;
  }
  return maxId + 1;
}

export function addCustomNode(
  draft: CustomTopologyDraft,
  opts: { x: number; y: number; label?: string },
): EditorMutationResult {
  if (draft.nodes.length >= 100) {
    return { draft, error: "Maximum custom topology size is 100 nodes." };
  }
  const id = nextAvailableNodeId(draft.nodes);
  const rawLabel = opts.label?.trim();
  const label = rawLabel ? rawLabel.slice(0, 40) : `N${id}`;
  const nextNode: CustomTopologyNode = {
    id,
    label,
    x: clampCoord(opts.x),
    y: clampCoord(opts.y),
  };
  const nodes = [...draft.nodes, nextNode];
  const hasSource = nodes.some((n) => n.id === draft.sourceNodeId);
  return {
    draft: {
      ...draft,
      nodes,
      sourceNodeId: hasSource ? draft.sourceNodeId : id,
      dirty: true,
    },
    addedNodeId: id,
  };
}

export function moveCustomNode(
  draft: CustomTopologyDraft,
  nodeId: number,
  x: number,
  y: number,
): CustomTopologyDraft {
  const cx = clampCoord(x);
  const cy = clampCoord(y);
  let changed = false;
  const nodes = draft.nodes.map((n) => {
    if (n.id !== nodeId) return n;
    if (n.x === cx && n.y === cy) return n;
    changed = true;
    return { ...n, x: cx, y: cy };
  });
  return changed ? { ...draft, nodes, dirty: true } : draft;
}

export function renameCustomNode(
  draft: CustomTopologyDraft,
  nodeId: number,
  label: string,
): EditorMutationResult {
  const cleaned = label.trim().slice(0, 40);
  if (!cleaned) {
    return { draft, error: "Node label cannot be blank." };
  }
  const nodes = draft.nodes.map((n) => (n.id === nodeId ? { ...n, label: cleaned } : n));
  return { draft: { ...draft, nodes, dirty: true } };
}

export function setCustomSourceNode(
  draft: CustomTopologyDraft,
  nodeId: number,
): EditorMutationResult {
  if (!draft.nodes.some((n) => n.id === nodeId)) {
    return { draft, error: `Node ${nodeId} does not exist in topology.` };
  }
  return {
    draft: {
      ...draft,
      sourceNodeId: nodeId,
      dirty: true,
    },
  };
}

export function removeCustomNode(
  draft: CustomTopologyDraft,
  nodeId: number,
): CustomTopologyDraft {
  const nodes = draft.nodes.filter((n) => n.id !== nodeId);
  const edges = draft.edges.filter((e) => e.u !== nodeId && e.v !== nodeId);
  const hasSource = nodes.some((n) => n.id === draft.sourceNodeId);
  const sourceNodeId = hasSource ? draft.sourceNodeId : (nodes[0]?.id ?? 0);
  return {
    ...draft,
    nodes,
    edges,
    sourceNodeId,
    dirty: true,
  };
}

export function addCustomEdge(
  draft: CustomTopologyDraft,
  u: number,
  v: number,
): EditorMutationResult {
  if (u === v) {
    return { draft, error: "Self-connections are not allowed." };
  }
  const idSet = new Set(draft.nodes.map((n) => n.id));
  if (!idSet.has(u) || !idSet.has(v)) {
    return { draft, error: "Both endpoints must exist in the topology." };
  }
  const [cu, cv] = canonicalEdgePair(u, v);
  const duplicate = draft.edges.some((e) => {
    const [eu, ev] = canonicalEdgePair(e.u, e.v);
    return eu === cu && ev === cv;
  });
  if (duplicate) {
    return { draft, error: `Connection ${cu} ↔ ${cv} already exists.` };
  }
  if (draft.edges.length >= 1500) {
    return { draft, error: "Maximum custom topology limit is 1500 connections." };
  }
  return {
    draft: {
      ...draft,
      edges: [...draft.edges, { u: cu, v: cv }],
      dirty: true,
    },
    addedEdge: [cu, cv],
  };
}

export function removeCustomEdge(
  draft: CustomTopologyDraft,
  u: number,
  v: number,
): CustomTopologyDraft {
  const [cu, cv] = canonicalEdgePair(u, v);
  const edges = draft.edges.filter((e) => {
    const [eu, ev] = canonicalEdgePair(e.u, e.v);
    return !(eu === cu && ev === cv);
  });
  if (edges.length === draft.edges.length) return draft;
  return { ...draft, edges, dirty: true };
}

export function clearCustomDraft(draft: CustomTopologyDraft): CustomTopologyDraft {
  return {
    ...draft,
    nodes: [],
    edges: [],
    sourceNodeId: 0,
    dirty: true,
  };
}

export function loadRecordIntoDraft(record: CustomTopologyRecord): CustomTopologyDraft {
  const nodes = record.nodes.map((n) => ({
    id: n.id,
    label: n.label,
    x: clampCoord(n.x),
    y: clampCoord(n.y),
  }));
  const edges = record.edges.map((e) => {
    const [u, v] = canonicalEdgePair(e.u, e.v);
    return { u, v };
  });
  const hasSource = nodes.some((n) => n.id === record.source_node_id);
  return {
    topologyId: record.topology_id,
    name: record.name,
    nodes,
    edges,
    sourceNodeId: hasSource ? record.source_node_id : (nodes[0]?.id ?? 0),
    dirty: false,
  };
}

export function validateCustomTopologyForSave(draft: CustomTopologyDraft): string[] {
  const errors: string[] = [];
  const trimmedName = draft.name.trim();
  if (!trimmedName) {
    errors.push("Topology name is required before saving.");
  } else if (trimmedName.length > 80) {
    errors.push("Topology name must be at most 80 characters.");
  }
  if (draft.nodes.length < 2) {
    errors.push("At least 2 nodes are required to save a topology.");
  }
  const idSet = new Set(draft.nodes.map((n) => n.id));
  if (idSet.size !== draft.nodes.length) {
    errors.push("Node IDs must be unique.");
  }
  if (draft.nodes.length > 0 && !idSet.has(draft.sourceNodeId)) {
    errors.push("Selected flood source node must exist in the topology.");
  }
  const seenEdges = new Set<string>();
  for (const e of draft.edges) {
    if (e.u === e.v) {
      errors.push(`Self-connection on node ${e.u} is invalid.`);
      break;
    }
    if (!idSet.has(e.u) || !idSet.has(e.v)) {
      errors.push(`Connection (${e.u}, ${e.v}) references a missing node.`);
      break;
    }
    const [cu, cv] = canonicalEdgePair(e.u, e.v);
    const key = `${cu}-${cv}`;
    if (seenEdges.has(key)) {
      errors.push(`Duplicate connection (${cu}, ${cv}) detected.`);
      break;
    }
    seenEdges.add(key);
  }
  return errors;
}

export function validateCustomTopologyForSimulation(
  draft: CustomTopologyDraft,
  simConfig: CustomTopologySimConfig,
): string[] {
  const errors: string[] = [];
  if (draft.nodes.length < 2) {
    errors.push("At least 2 nodes are required to run a simulation.");
  }
  if (draft.edges.length < 1) {
    errors.push("Connect at least 2 nodes (minimum 1 connection) before running a simulation.");
  }
  const idSet = new Set(draft.nodes.map((n) => n.id));
  if (draft.nodes.length > 0 && !idSet.has(draft.sourceNodeId)) {
    errors.push("Select an existing flood source node before running.");
  }
  if (
    simConfig.destination_node_id !== null &&
    simConfig.destination_node_id !== undefined &&
    !idSet.has(simConfig.destination_node_id)
  ) {
    errors.push("Selected intended destination node does not exist in this topology.");
  }
  const seenEdges = new Set<string>();
  for (const e of draft.edges) {
    if (e.u === e.v) {
      errors.push(`Self-connection on node ${e.u} is invalid.`);
      break;
    }
    if (!idSet.has(e.u) || !idSet.has(e.v)) {
      errors.push(`Connection (${e.u}, ${e.v}) references an unknown node.`);
      break;
    }
    const [cu, cv] = canonicalEdgePair(e.u, e.v);
    const key = `${cu}-${cv}`;
    if (seenEdges.has(key)) {
      errors.push(`Duplicate connection (${cu}, ${cv}) is invalid.`);
      break;
    }
    seenEdges.add(key);
  }
  if (!Number.isInteger(simConfig.ttl) || simConfig.ttl < 0 || simConfig.ttl > 1000) {
    errors.push("TTL must be an integer between 0 and 1000.");
  }
  if (!Number.isInteger(simConfig.epoch) || simConfig.epoch < 0) {
    errors.push("Epoch must be a non-negative integer.");
  }
  if (!Number.isFinite(simConfig.transmission_delay) || simConfig.transmission_delay < 0) {
    errors.push("Transmission delay must be a non-negative number.");
  }
  if (
    !Number.isFinite(simConfig.timing_jitter) ||
    simConfig.timing_jitter < 0 ||
    simConfig.timing_jitter > simConfig.transmission_delay
  ) {
    errors.push("Timing jitter must satisfy 0 <= jitter <= transmission delay.");
  }
  return errors;
}
