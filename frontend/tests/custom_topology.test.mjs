import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const require = createRequire(import.meta.url);
const esbuild = require(path.join(frontendRoot, "node_modules/esbuild"));

async function loadTsModule(relPath) {
  const entry = path.join(frontendRoot, relPath);
  const res = await esbuild.build({
    entryPoints: [entry],
    bundle: true,
    write: false,
    format: "esm",
    platform: "browser",
  });
  const code = res.outputFiles[0].text;
  const dataUrl = `data:text/javascript;base64,${Buffer.from(code, "utf-8").toString("base64")}`;
  return import(dataUrl);
}

test("Custom topology editor supports node creation, drag, rename, source selection, and cascade deletion", async () => {
  const ed = await loadTsModule("src/utils/customTopologyEditor.ts");

  let draft = ed.createEmptyCustomTopologyDraft();
  assert.equal(draft.nodes.length, 0);
  assert.equal(draft.edges.length, 0);

  // Add 3 nodes with coordinate clamping
  const n0 = ed.addCustomNode(draft, { x: 0.2, y: 0.3 });
  assert.equal(n0.error, undefined);
  assert.equal(n0.addedNodeId, 0);
  draft = n0.draft;

  const n1 = ed.addCustomNode(draft, { x: 1.5, y: -0.2, label: "Gateway" });
  assert.equal(n1.addedNodeId, 1);
  assert.equal(n1.draft.nodes[1].x, 0.96);
  assert.equal(n1.draft.nodes[1].y, 0.04);
  assert.equal(n1.draft.nodes[1].label, "Gateway");
  draft = n1.draft;

  const n2 = ed.addCustomNode(draft, { x: 0.6, y: 0.7 });
  assert.equal(n2.addedNodeId, 2);
  draft = n2.draft;

  // Move node 0
  draft = ed.moveCustomNode(draft, 0, 0.25, 0.35);
  assert.deepEqual(
    { x: draft.nodes[0].x, y: draft.nodes[0].y },
    { x: 0.25, y: 0.35 },
  );

  // Rename rejects blank label
  const badRename = ed.renameCustomNode(draft, 0, "   ");
  assert.ok(badRename.error);
  const okRename = ed.renameCustomNode(draft, 0, "RootNode");
  assert.equal(okRename.error, undefined);
  draft = okRename.draft;
  assert.equal(draft.nodes[0].label, "RootNode");

  // Connect edges (0-1 and 1-2) and set source = 1
  draft = ed.addCustomEdge(draft, 0, 1).draft;
  draft = ed.addCustomEdge(draft, 2, 1).draft;
  assert.equal(draft.edges.length, 2);
  draft = ed.setCustomSourceNode(draft, 1).draft;
  assert.equal(draft.sourceNodeId, 1);

  // Deleting node 1 also removes both incident edges and promotes remaining source node
  draft = ed.removeCustomNode(draft, 1);
  assert.equal(draft.nodes.length, 2);
  assert.equal(draft.edges.length, 0);
  assert.equal(draft.sourceNodeId, 0);

  // Clear entire topology
  draft = ed.clearCustomDraft(draft);
  assert.equal(draft.nodes.length, 0);
  assert.equal(draft.edges.length, 0);
});

test("Custom topology editor rejects duplicate edges and self-connections and supports edge deletion", async () => {
  const ed = await loadTsModule("src/utils/customTopologyEditor.ts");

  let draft = ed.createEmptyCustomTopologyDraft();
  draft = ed.addCustomNode(draft, { x: 0.2, y: 0.2 }).draft;
  draft = ed.addCustomNode(draft, { x: 0.8, y: 0.8 }).draft;

  // Self-connection rejected
  const selfRes = ed.addCustomEdge(draft, 0, 0);
  assert.match(selfRes.error, /Self-connections/i);
  assert.equal(selfRes.draft.edges.length, 0);

  // Undirected edge creation normalizes endpoints
  const e1 = ed.addCustomEdge(draft, 1, 0);
  assert.equal(e1.error, undefined);
  assert.deepEqual(e1.addedEdge, [0, 1]);
  draft = e1.draft;
  assert.equal(draft.edges.length, 1);

  // Duplicate edge rejected in both directions
  const dupForward = ed.addCustomEdge(draft, 0, 1);
  assert.match(dupForward.error, /already exists/i);
  assert.equal(dupForward.draft.edges.length, 1);

  const dupReverse = ed.addCustomEdge(draft, 1, 0);
  assert.match(dupReverse.error, /already exists/i);
  assert.equal(dupReverse.draft.edges.length, 1);

  // Unknown node rejected
  const unknownRes = ed.addCustomEdge(draft, 0, 99);
  assert.match(unknownRes.error, /must exist/i);

  // Remove edge cleanly
  draft = ed.removeCustomEdge(draft, 1, 0);
  assert.equal(draft.edges.length, 0);
});

test("Custom topology validation & save/load round-trip enforce invariants", async () => {
  const ed = await loadTsModule("src/utils/customTopologyEditor.ts");

  const empty = ed.createEmptyCustomTopologyDraft();
  assert.ok(ed.validateCustomTopologyForSave(empty).length > 0);

  const simConfig = {
    scenario: "B0",
    seed: 11,
    epoch: 1,
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
  };
  assert.ok(ed.validateCustomTopologyForSimulation(empty, simConfig).length > 0);

  // 2 nodes with 0 edges: valid to save, invalid for simulation
  let draft = ed.addCustomNode(empty, { x: 0.2, y: 0.4 }).draft;
  draft = ed.addCustomNode(draft, { x: 0.7, y: 0.6 }).draft;
  assert.deepEqual(ed.validateCustomTopologyForSave(draft), []);
  assert.ok(ed.validateCustomTopologyForSimulation(draft, simConfig).length > 0);

  // Invalid jitter > delay fails simulation validation
  draft = ed.addCustomEdge(draft, 0, 1).draft;
  assert.deepEqual(ed.validateCustomTopologyForSimulation(draft, simConfig), []);
  assert.ok(
    ed.validateCustomTopologyForSimulation(draft, { ...simConfig, timing_jitter: 1.5 }).length > 0,
  );

  // Save/load record round-trip
  const loaded = ed.loadRecordIntoDraft({
    topology_id: "topo_20261214T160000Z_abc12345",
    name: "Saved Linear Mesh",
    created_at: "2026-12-14T16:00:00Z",
    node_count: 2,
    edge_count: 1,
    source_node_id: 1,
    nodes: [
      { id: 0, label: "N0", x: 0.2, y: 0.5 },
      { id: 1, label: "N1", x: 0.8, y: 0.5 },
    ],
    edges: [{ u: 1, v: 0 }],
  });
  assert.equal(loaded.topologyId, "topo_20261214T160000Z_abc12345");
  assert.equal(loaded.name, "Saved Linear Mesh");
  assert.equal(loaded.sourceNodeId, 1);
  assert.equal(loaded.dirty, false);
  assert.deepEqual(loaded.edges, [{ u: 0, v: 1 }]);
});

test("workbenchStore keeps Mesh Simulator and Custom Topology state strictly separate", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  const st = useWorkbenchStore.getState();

  const defaultConfigBefore = { ...st.config };
  st.setWorkspace("custom_topology");
  st.setCustomTool("add_node");
  st.setCustomDraft({
    topologyId: null,
    name: "Isolated Graph",
    nodes: [
      { id: 0, label: "A", x: 0.2, y: 0.2 },
      { id: 1, label: "B", x: 0.8, y: 0.8 },
    ],
    edges: [{ u: 0, v: 1 }],
    sourceNodeId: 0,
    dirty: true,
  });
  st.updateCustomSimConfig({ scenario: "B3", seed: 55 });

  const after = useWorkbenchStore.getState();
  assert.equal(after.workspace, "custom_topology");
  assert.deepEqual(after.config, defaultConfigBefore);
  assert.equal(after.customSimConfig.scenario, "B3");
  assert.equal(after.customDraft.nodes.length, 2);

  // Switching back to simulator preserves customDraft untouched
  after.setWorkspace("simulator");
  assert.equal(useWorkbenchStore.getState().customDraft.name, "Isolated Graph");
});

test("TopGlobalBar, App, and CustomTopologyWorkspace wire independent Custom Topology UI", () => {
  const topBar = fs.readFileSync(
    path.join(frontendRoot, "src/components/layout/TopGlobalBar.tsx"),
    "utf-8",
  );
  const appSrc = fs.readFileSync(path.join(frontendRoot, "src/App.tsx"), "utf-8");
  const wsSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/custom/CustomTopologyWorkspace.tsx"),
    "utf-8",
  );
  const clientSrc = fs.readFileSync(path.join(frontendRoot, "src/api/client.ts"), "utf-8");

  assert.match(topBar, /custom_topology/);
  assert.match(topBar, /Custom Topology/);
  assert.match(appSrc, /CustomTopologyWorkspace/);
  assert.match(wsSrc, /Select/);
  assert.match(wsSrc, /Add Node/);
  assert.match(wsSrc, /Connect/);
  assert.match(wsSrc, /Delete/);
  assert.match(wsSrc, /Save Topology/);
  assert.match(wsSrc, /Run Simulation/);
  assert.match(clientSrc, /\/api\/v1\/custom-topologies\/simulations/);
});

test("Stage 2 cross-workspace selector, store actions, and workspace integrations are wired cleanly", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  const st = useWorkbenchStore.getState();

  const stdCfg = { ...st.config };
  st.setGraphSelectedNodeKey(5);
  st.setIdentitySelection(0, "id-old");

  st.openCustomRunInWorkspace("graph", "csim_abc123", { graphAttackMode: "ttl_causality" });
  const after = useWorkbenchStore.getState();
  assert.equal(after.workspace, "graph");
  assert.equal(after.analysisSourceMode, "custom");
  assert.equal(after.selectedCustomAnalysisRunId, "csim_abc123");
  assert.equal(after.graphAttackMode, "ttl_causality");
  assert.equal(after.graphSelectedNodeKey, null);
  assert.equal(after.identitySelectedVisibleId, null);
  assert.deepEqual(after.config, stdCfg);

  // Verify research workspaces use CustomSimulationSelectorBar while canonical panes stay untouched
  const files = {
    selector: "src/components/workspaces/custom/CustomSimulationSelectorBar.tsx",
    expMatrix: "src/components/workspaces/experiments/ScenarioComparisonPane.tsx",
    expSweeps: "src/components/workspaces/experiments/ParameterSweepPane.tsx",
    expStage4: "src/components/workspaces/experiments/Stage4GalleryPane.tsx",
    identity: "src/components/workspaces/identity/IdentityInvestigationWorkspace.tsx",
    graph: "src/components/workspaces/graph/GraphForensicsWorkspace.tsx",
    ttl: "src/components/workspaces/graph/TTLForensicsPanel.tsx",
    timingTel: "src/components/workspaces/timing/TimingTelemetryPane.tsx",
    timingSwp: "src/components/workspaces/timing/TimingSweepPane.tsx",
    explorer: "src/components/workspaces/timing/DataExplorerPane.tsx",
    client: "src/api/client.ts",
  };

  const read = (rel) => fs.readFileSync(path.join(frontendRoot, rel), "utf-8");

  assert.match(read(files.selector), /Withheld \(Observer\)/);
  assert.match(read(files.expMatrix), /CustomSimulationSelectorBar/);
  assert.match(read(files.expMatrix), /createCustomTopologyComparison/);
  assert.match(read(files.identity), /CustomSimulationSelectorBar/);
  assert.match(read(files.identity), /createCustomTopologyInvestigation/);
  assert.match(read(files.graph), /CustomSimulationSelectorBar/);
  assert.match(read(files.graph), /createCustomTopologyComparison/);
  assert.match(read(files.ttl), /createCustomTopologyTTLInference/);
  assert.match(read(files.timingTel), /CustomSimulationSelectorBar/);
  assert.match(read(files.timingTel), /Single-Run Events/);
  assert.match(read(files.timingSwp), /CustomSimulationSelectorBar/);
  assert.match(read(files.timingSwp), /createCustomTopologyTimingSweep/);

  // Canonical-only panes must remain completely free of custom topology run hooks
  assert.equal(read(files.expSweeps).includes("custom_run_id"), false);
  assert.equal(read(files.expStage4).includes("custom_run_id"), false);
  assert.equal(read(files.explorer).includes("custom_run_id"), false);

  const clientSrc = read(files.client);
  for (const endpoint of [
    "/api/v1/custom-topologies/simulations",
    "/api/v1/custom-topologies/comparisons",
    "/api/v1/custom-topologies/investigations",
    "/api/v1/custom-topologies/ttl-inference",
    "/api/v1/custom-topologies/timing-sweeps",
  ]) {
    assert.ok(clientSrc.includes(endpoint), `Missing endpoint ${endpoint} in client.ts`);
  }
});
