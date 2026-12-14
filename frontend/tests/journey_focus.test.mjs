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

function makeEvaluatorFixture(overrides = {}) {
  return {
    run_id: "sim_jf_1",
    perspective: "evaluator_truth",
    source_id: 1,
    destination_id: 10,
    destination_reached: true,
    destination_delivery_time: 3.0,
    message_id: "msg-1-10",
    payload_label: "probe",
    // Simulate JSON string-keyed dict returned by FastAPI plus off-path branch 1-12-13
    first_arrival_parent: { 4: 1, 7: 4, 10: 7, 12: 1, 13: 12 },
    first_arrival_tree_edges: [
      [1, 4],
      [4, 7],
      [7, 10],
      [1, 12],
      [12, 13],
    ],
    journey_events: [
      {
        seq: 1,
        event_type: "transmission",
        message_id: "msg-1-10",
        node: 1,
        sender: 1,
        receiver: 4,
        sender_visible: "v1",
        ttl: 5,
        time: 0.0,
        is_destination: false,
      },
      {
        seq: 2,
        event_type: "transmission",
        message_id: "msg-1-10",
        node: 1,
        sender: 1,
        receiver: 12,
        sender_visible: "v1",
        ttl: 5,
        time: 0.0,
        is_destination: false,
      },
      {
        seq: 3,
        event_type: "reception",
        message_id: "msg-1-10",
        node: 4,
        sender: 1,
        receiver: 4,
        sender_visible: "v1",
        ttl: 5,
        time: 1.0,
        is_destination: false,
      },
      {
        seq: 4,
        event_type: "forwarding",
        message_id: "msg-1-10",
        node: 4,
        sender: 4,
        receiver: 7,
        sender_visible: "v4",
        ttl: 4,
        time: 1.0,
        is_destination: false,
      },
      {
        seq: 5,
        event_type: "suppression",
        message_id: "msg-1-10",
        node: 12,
        sender: 4,
        receiver: 12,
        sender_visible: "v4",
        ttl: 4,
        time: 2.0,
        is_destination: false,
      },
      {
        seq: 6,
        event_type: "delivery",
        message_id: "msg-1-10",
        node: 10,
        sender: 7,
        receiver: 10,
        sender_visible: "v7",
        ttl: 3,
        time: 3.0,
        is_destination: true,
      },
    ],
    config: {
      scenario: "B0",
      node_count: 6,
      seed: 11,
      epoch: 1,
      ttl: 6,
      transmission_delay: 1.0,
      timing_jitter: 0.0,
      extra_edge_probability: 0.15,
    },
    nodes: [
      { id: 1, x: 0.1, y: 0.5, degree: 2, visible_id: "v1", short_id: "v1", delivered: true, delivery_time: 0.0, neighbours: [4, 12], inferred_neighbours: [], tx_count: 2, announcement: null },
      { id: 4, x: 0.4, y: 0.3, degree: 3, visible_id: "v4", short_id: "v4", delivered: true, delivery_time: 1.0, neighbours: [1, 7, 12], inferred_neighbours: [], tx_count: 2, announcement: null },
      { id: 7, x: 0.7, y: 0.3, degree: 2, visible_id: "v7", short_id: "v7", delivered: true, delivery_time: 2.0, neighbours: [4, 10], inferred_neighbours: [], tx_count: 1, announcement: null },
      { id: 10, x: 0.9, y: 0.5, degree: 2, visible_id: "v10", short_id: "v10", delivered: true, delivery_time: 3.0, neighbours: [7, 13], inferred_neighbours: [], tx_count: 0, announcement: null },
      { id: 12, x: 0.4, y: 0.8, degree: 3, visible_id: "v12", short_id: "v12", delivered: true, delivery_time: 1.0, neighbours: [1, 4, 13], inferred_neighbours: [], tx_count: 1, announcement: null },
      { id: 13, x: 0.7, y: 0.8, degree: 2, visible_id: "v13", short_id: "v13", delivered: true, delivery_time: 2.0, neighbours: [10, 12], inferred_neighbours: [], tx_count: 0, announcement: null },
    ],
    ground_truth_edges: [
      [1, 4],
      [4, 7],
      [7, 10],
      [1, 12],
      [4, 12],
      [12, 13],
      [10, 13],
    ],
    inferred_edges: [[1, 4], [4, 7], [7, 10], [1, 99]],
    edge_classifications: [
      { u: 1, v: 4, status: "tp" },
      { u: 4, v: 7, status: "tp" },
      { u: 7, v: 10, status: "tp" },
      { u: 1, v: 12, status: "fn" },
      { u: 4, v: 12, status: "fn" },
      { u: 12, v: 13, status: "fn" },
      { u: 10, v: 13, status: "fn" },
      { u: 1, v: 99, status: "fp" },
    ],
    selected_edge: null,
    transmissions: [
      { event_idx: 1, sender: 1, receiver: 4, sender_visible: "v1", ttl: 5, time: 0.0, delivery_time: 1.0, message_id: "msg-1-10" },
      { event_idx: 2, sender: 1, receiver: 12, sender_visible: "v1", ttl: 5, time: 0.0, delivery_time: 1.0, message_id: "msg-1-10" },
    ],
    metrics: { true_positives: 3, false_positives: 1, false_negatives: 4, precision: 0.75, recall: 0.42, f1_score: 0.54, jaccard: 0.37 },
    delivery_ratio: 1.0,
    latency_stats: { delivered_messages: 6, mean_latency: 1.5, median_latency: 1.5, p95_latency: 3.0 },
    overhead: { transmissions: 6, estimated_bytes: null },
    duplicate_drops: 1,
    ...overrides,
  };
}

test("extractFirstArrivalPath derives exact path, hop count, delivery time, and excludes off-path links", async () => {
  const jf = await loadTsModule("src/utils/journeyFocus.ts");
  const evalData = makeEvaluatorFixture();

  const res = jf.extractFirstArrivalPath(evalData);
  assert.equal(res.available, true);
  assert.equal(res.reason, "ok");
  assert.deepEqual(res.pathNodes, [1, 4, 7, 10]);
  assert.deepEqual(res.directedEdges, [
    [1, 4],
    [4, 7],
    [7, 10],
  ]);
  assert.equal(res.hopCount, 3);
  assert.equal(res.deliveryTime, 3.0);

  // Off-path edges (1-12, 4-12, 12-13, 10-13) must NOT appear in pathEdgeKeys
  assert.equal(res.pathEdgeKeys.has("1-4"), true);
  assert.equal(res.pathEdgeKeys.has("4-7"), true);
  assert.equal(res.pathEdgeKeys.has("7-10"), true);
  assert.equal(res.pathEdgeKeys.has("1-12"), false);
  assert.equal(res.pathEdgeKeys.has("10-13"), false);
  assert.equal(res.pathNodeSet.has(12), false);

  // Same check works under evaluator_overlay without touching TP/FP/FN data
  const overlayRes = jf.extractFirstArrivalPath({
    ...evalData,
    perspective: "evaluator_overlay",
  });
  assert.equal(overlayRes.available, true);
  assert.deepEqual(overlayRes.pathNodes, [1, 4, 7, 10]);
});

test("extractFirstArrivalPath rejects unreachable destinations and strictly blocks Observer leakage", async () => {
  const jf = await loadTsModule("src/utils/journeyFocus.ts");

  const unreachable = makeEvaluatorFixture({
    destination_reached: false,
    destination_delivery_time: null,
    first_arrival_parent: { 4: 1, 12: 1 },
    nodes: makeEvaluatorFixture().nodes.map((n) =>
      n.id === 10 ? { ...n, delivered: false, delivery_time: null } : n,
    ),
  });
  const unreachRes = jf.extractFirstArrivalPath(unreachable);
  assert.equal(unreachRes.available, false);
  assert.equal(unreachRes.reason, "unreachable");
  assert.deepEqual(unreachRes.pathNodes, []);
  assert.equal(unreachRes.pathEdgeKeys.size, 0);
  assert.equal(unreachRes.hopCount, null);
  assert.equal(unreachRes.deliveryTime, null);

  // Observer perspective NEVER extracts or fabricates a path even if untrusted extra props exist
  const obsRes = jf.extractFirstArrivalPath({
    run_id: "sim_obs",
    perspective: "observer",
    config: {
      scenario: "B3",
      node_count: 6,
      seed: 11,
      epoch: 1,
      ttl: 6,
      transmission_delay: 1.0,
      timing_jitter: 0.0,
      extra_edge_probability: 0.15,
    },
    nodes: [],
    inferred_edges: [],
    selected_edge: null,
    transmissions: [
      {
        event_idx: 1,
        sender_slot: 0,
        sender_visible: "tok-a",
        ttl: 5,
        time: 0.0,
        message_id: "msg-1-10",
      },
    ],
    announcements: [],
    telemetry: {
      observed_nodes: 1,
      inferred_link_count: 0,
      observed_tx_count: 1,
      disclosure_mode: "minimum_disclosure_token",
    },
  });
  assert.equal(obsRes.available, false);
  assert.equal(obsRes.reason, "observer");
  assert.deepEqual(obsRes.pathNodes, []);
  assert.equal(obsRes.sourceId, null);
  assert.equal(obsRes.destinationId, null);
});

test("resolveActiveStepEvent steps chronologically including tied timestamps and isolates Observer steps", async () => {
  const jf = await loadTsModule("src/utils/journeyFocus.ts");
  const evalData = makeEvaluatorFixture();

  const ordered = jf.getOrderedTimelineEvents(evalData);
  assert.deepEqual(
    ordered.map((e) => e.seq),
    [1, 2, 3, 4, 5, 6],
  );

  // Selected timeline event (seq #5 suppression on node-12) highlights exact node and edge
  const step5 = jf.resolveActiveStepEvent(evalData, 2.0, 5);
  assert.equal(step5.currentEvent.seq, 5);
  assert.equal(step5.currentEvent.eventType, "suppression");
  assert.equal(step5.activeNodeKey, 12);
  assert.equal(step5.activeEdgeKey, "4-12");

  // Time progression picks latest reached event when selectedEventIdx is null
  const atZero = jf.resolveActiveStepEvent(evalData, 0.0, null);
  assert.equal(atZero.currentEvent.seq, 1);
  assert.equal(atZero.activeNodeKey, 1);

  const atT3 = jf.resolveActiveStepEvent(evalData, 3.0, null);
  assert.equal(atT3.currentEvent.seq, 6);
  assert.equal(atT3.activeNodeKey, 10);

  // Observer step resolution reveals zero receiver/path info
  const obsStep = jf.resolveActiveStepEvent(
    {
      run_id: "sim_obs",
      perspective: "observer",
      config: evalData.config,
      nodes: [],
      inferred_edges: [],
      selected_edge: null,
      transmissions: [
        {
          event_idx: 1,
          sender_slot: 2,
          sender_visible: "tok-2",
          ttl: 5,
          time: 0.0,
          message_id: "msg-1-10",
        },
      ],
      announcements: [],
      telemetry: {
        observed_nodes: 1,
        inferred_link_count: 0,
        observed_tx_count: 1,
        disclosure_mode: "minimum_disclosure_token",
      },
    },
    0.0,
    1,
  );
  assert.equal(obsStep.activeNodeKey, 2);
  assert.equal(obsStep.activeEdgeKey, null);
  assert.equal(obsStep.traversedEdgeKeys.size, 0);
  assert.equal(obsStep.currentEvent.senderKey, null);
  assert.equal(obsStep.currentEvent.receiverKey, null);
});

test("workbenchStore defaults to Destination Path and synchronizes Play/Select/Reset state", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  assert.equal(useWorkbenchStore.getState().journeyFocus, "destination_path");

  useWorkbenchStore.getState().selectEvent(4, 1.0, 4);
  assert.equal(useWorkbenchStore.getState().selectedEventIdx, 4);
  assert.equal(useWorkbenchStore.getState().selectedNodeId, 4);
  assert.equal(useWorkbenchStore.getState().playing, false);

  useWorkbenchStore.getState().setJourneyFocus("step_by_step");
  assert.equal(useWorkbenchStore.getState().journeyFocus, "step_by_step");

  // Pressing Play unpins selectedEventIdx cleanly
  useWorkbenchStore.getState().setPlaying(true);
  assert.equal(useWorkbenchStore.getState().selectedEventIdx, null);

  useWorkbenchStore.getState().selectEvent(6, 3.0, 10);
  useWorkbenchStore.getState().resetPlayback();
  assert.equal(useWorkbenchStore.getState().simTime, 0);
  assert.equal(useWorkbenchStore.getState().selectedEventIdx, null);
  assert.equal(useWorkbenchStore.getState().playing, false);
});

test("Journey Focus UI components wire all 3 modes and Custom Topology reuse", () => {
  const read = (rel) => fs.readFileSync(path.join(frontendRoot, rel), "utf-8");

  const vp = read("src/components/viewport/MeshViewport.tsx");
  assert.match(vp, /Journey Focus/);
  assert.match(vp, /Destination Path/);
  assert.match(vp, /Full Flooding/);
  assert.match(vp, /Step-by-Step/);
  assert.match(vp, /Destination Not Reached/);
  assert.match(vp, /First-arrival path/);

  const scene = read("src/components/viewport/MeshScene.tsx");
  assert.match(scene, /extractFirstArrivalPath/);
  assert.match(scene, /resolveActiveStepEvent/);
  assert.match(scene, /isFadedInDestFocus/);
  assert.match(scene, /stepResolution/);

  const pb = read("src/components/console/PlaybackBar.tsx");
  assert.match(pb, /getOrderedTimelineEvents/);
  assert.match(pb, /resolveActiveStepEvent/);

  const customWs = read("src/components/workspaces/custom/CustomTopologyWorkspace.tsx");
  assert.match(customWs, /<MeshSimulatorWorkspace/);
});

test("Destination dropdown state transitions, ErrorBoundary guards, and placeholderData isolation", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  const jf = await loadTsModule("src/utils/journeyFocus.ts");

  // 1. Initial state: Evaluator Truth with None (Broadcast) / clean initial destination
  useWorkbenchStore.setState({ perspective: "evaluator_truth" });
  useWorkbenchStore.getState().updateConfig({
    scenario: "B0",
    node_count: 18,
    source_node_id: 0,
    destination_node_id: null,
    seed: 11,
    epoch: 1,
    ttl: 10,
    timing_jitter: 0,
  });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, null);

  // 2. Select node-12
  useWorkbenchStore.getState().updateConfig({ destination_node_id: 12 });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, 12);
  assert.equal(useWorkbenchStore.getState().config.source_node_id, 0);

  // 3. Change node-12 -> node-5 -> None (Broadcast)
  useWorkbenchStore.getState().updateConfig({ destination_node_id: 5 });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, 5);
  useWorkbenchStore.getState().updateConfig({ destination_node_id: null });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, null);

  // Invalid / out-of-range / NaN values clamp cleanly to null without throwing
  useWorkbenchStore.getState().updateConfig({ destination_node_id: Number.NaN });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, null);
  useWorkbenchStore.getState().updateConfig({ destination_node_id: 99 });
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, null);

  // 4. Missing, null, undefined, or non-existent node data handled safely by extractFirstArrivalPath
  assert.equal(jf.extractFirstArrivalPath(null).reason, "observer");
  assert.equal(jf.extractFirstArrivalPath(undefined).reason, "observer");
  const missingNode = makeEvaluatorFixture({
    destination_id: 12,
    destination_reached: false,
    first_arrival_parent: {},
  });
  const missRes = jf.extractFirstArrivalPath(missingNode);
  assert.equal(missRes.available, false);
  assert.equal(missRes.reason, "unreachable");

  // 5. Switch perspective Observer <-> Evaluator Truth with destination_node_id: 12
  useWorkbenchStore.getState().updateConfig({ destination_node_id: 12 });
  useWorkbenchStore.getState().setPerspective("observer");
  assert.equal(useWorkbenchStore.getState().perspective, "observer");
  useWorkbenchStore.getState().setPerspective("evaluator_truth");
  assert.equal(useWorkbenchStore.getState().perspective, "evaluator_truth");
  assert.equal(useWorkbenchStore.getState().config.destination_node_id, 12);

  // 6. Verify CanvasErrorBoundary, WorkbenchErrorBoundary, and perspective-safe placeholderData wiring
  const read = (rel) => fs.readFileSync(path.join(frontendRoot, rel), "utf-8");
  const appSrc = read("src/App.tsx");
  assert.match(appSrc, /keepPreviousData/);
  assert.match(appSrc, /perspective !== "observer" \|\| prev\.perspective === "observer"/);

  const mainSrc = read("src/main.tsx");
  assert.match(mainSrc, /WorkbenchErrorBoundary/);

  const vpSrc = read("src/components/viewport/MeshViewport.tsx");
  assert.match(vpSrc, /CanvasErrorBoundary/);
  assert.match(vpSrc, /MeshFallback2D/);
  assert.match(vpSrc, /webglcontextlost/);
});
