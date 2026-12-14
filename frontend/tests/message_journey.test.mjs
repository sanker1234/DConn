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

test("workbenchStore clamps source/destination bounds and separates customSimConfig message fields", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  const s = useWorkbenchStore.getState();

  s.updateConfig({
    node_count: 16,
    source_node_id: 12,
    destination_node_id: 14,
    message_id: "msg-42",
    payload_label: "route-probe",
  });
  assert.equal(useWorkbenchStore.getState().config.source_node_id, 12);
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, 14);

  // Shrinking node_count clamps source_node_id and clears out-of-range destination_node_id
  useWorkbenchStore.getState().updateConfig({ node_count: 8 });
  assert.equal(useWorkbenchStore.getState().config.source_node_id, 7);
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, null);

  // Custom simulation config stores destination/message/payload independently
  useWorkbenchStore.getState().updateCustomSimConfig({
    destination_node_id: 3,
    message_id: "ct-msg-1",
    payload_label: "custom-hop",
  });
  const st = useWorkbenchStore.getState();
  assert.equal(st.customSimConfig.destination_node_id, 3);
  assert.equal(st.customSimConfig.message_id, "ct-msg-1");
  assert.equal(st.customSimConfig.payload_label, "custom-hop");
  assert.equal(st.config.destination_node_id, null);
});

test("validateCustomTopologyForSimulation rejects non-existent destination_node_id", async () => {
  const ed = await loadTsModule("src/utils/customTopologyEditor.ts");
  const draft = ed.createSampleCustomTopologyDraft();
  const baseSim = {
    scenario: "B0",
    seed: 11,
    epoch: 1,
    ttl: 5,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
  };

  assert.deepEqual(
    ed.validateCustomTopologyForSimulation(draft, { ...baseSim, destination_node_id: 3 }),
    [],
  );
  const errs = ed.validateCustomTopologyForSimulation(draft, {
    ...baseSim,
    destination_node_id: 99,
  });
  assert.ok(errs.some((e) => /destination node does not exist/i.test(e)));
});

test("Message Journey frontend components wire config, timeline events, and Observer isolation", () => {
  const read = (rel) => fs.readFileSync(path.join(frontendRoot, rel), "utf-8");

  const toolbar = read("src/components/layout/SimulationToolbar.tsx");
  assert.match(toolbar, /Message source node/);
  assert.match(toolbar, /Intended destination node/);
  assert.match(toolbar, /Message identifier/);
  assert.match(toolbar, /Optional payload label/);

  const customWs = read("src/components/workspaces/custom/CustomTopologyWorkspace.tsx");
  assert.match(customWs, /Set as Dest|Clear Dest/);
  assert.match(customWs, /Destination Node/);
  assert.match(customWs, /Destination \(DST\)/);

  const eventConsole = read("src/components/console/EventConsole.tsx");
  assert.match(eventConsole, /Message Journey Timeline/);
  assert.match(eventConsole, /Event Console \(Observer-Visible\)/);
  assert.match(eventConsole, /Hidden \(Observer\)/);
  assert.match(eventConsole, /Filter by journey event type/);

  const meshScene = read("src/components/viewport/MeshScene.tsx");
  assert.match(meshScene, /first_arrival_tree_edges/);
  assert.match(meshScene, /suppression/);
  assert.match(meshScene, /if \(isObserver\)/);

  const inspector = read("src/components/inspector/ContextualInspector.tsx");
  assert.match(inspector, /Message Journey Summary/);
  assert.match(inspector, /Perspective Separation/);
});
