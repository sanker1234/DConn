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

test("Observer candidate edge classification separates unique vs ambiguous edges and filters observations", async () => {
  const utils = await loadTsModule("src/components/workspaces/graph/ttlForensicsUtils.ts");

  const obsScenario = {
    scenario: "B3",
    disclosure_mode: "minimum_disclosure_token",
    observed_nodes: 4,
    observed_tx_count: 4,
    observed_announcements: 4,
    nodes: [
      { slot: 0, x: 0.1, y: 0.1, visible_id: "id-a", short_id: "id-a", tx_count: 1, announcement: null },
      { slot: 1, x: 0.4, y: 0.2, visible_id: "id-b", short_id: "id-b", tx_count: 1, announcement: null },
      { slot: 2, x: 0.4, y: 0.8, visible_id: "id-c", short_id: "id-c", tx_count: 1, announcement: null },
      { slot: 3, x: 0.8, y: 0.5, visible_id: "id-d", short_id: "id-d", tx_count: 1, announcement: null },
    ],
    announcements: [],
    transmissions: [],
    resolved_max_parent_candidates: 2,
    min_delay: 0.8,
    max_delay: 1.2,
    diagnostics: {
      evaluated_child_events: 4,
      no_candidate_events: 1,
      unique_candidate_events: 2,
      ambiguous_events: 1,
      mean_candidate_set_size: 1.0,
      max_candidate_set_size: 2,
      unique_candidate_fraction: 0.5,
    },
    candidate_observations: [
      {
        message_id: "m0",
        child_slot: 0,
        child_visible: "id-a",
        child_ttl: 10,
        child_time: 0.0,
        candidate_parent_slots: [],
        candidate_parents: [],
        candidate_count: 0,
      },
      {
        message_id: "m0",
        child_slot: 1,
        child_visible: "id-b",
        child_ttl: 9,
        child_time: 1.0,
        candidate_parent_slots: [0],
        candidate_parents: ["id-a"],
        candidate_count: 1,
      },
      {
        message_id: "m0",
        child_slot: 2,
        child_visible: "id-c",
        child_ttl: 9,
        child_time: 1.0,
        candidate_parent_slots: [0],
        candidate_parents: ["id-a"],
        candidate_count: 1,
      },
      {
        message_id: "m0",
        child_slot: 3,
        child_visible: "id-d",
        child_ttl: 8,
        child_time: 2.0,
        candidate_parent_slots: [1, 2],
        candidate_parents: ["id-b", "id-c"],
        candidate_count: 2,
      },
    ],
    candidate_edges: [
      {
        u_slot: 0,
        v_slot: 1,
        u_visible: "id-a",
        v_visible: "id-b",
        support: 1,
        fractional_weight: 1.0,
        supporting_observation_indices: [1],
      },
      {
        u_slot: 1,
        v_slot: 3,
        u_visible: "id-b",
        v_visible: "id-d",
        support: 1,
        fractional_weight: 0.5,
        supporting_observation_indices: [3],
      },
    ],
    announcement_inferred_edges: [],
    selected_edge: null,
  };

  const renderedEdges = utils.buildObserverTTLEdges(obsScenario);
  assert.equal(renderedEdges.length, 2);
  assert.equal(renderedEdges[0].status, "unique");
  assert.equal(renderedEdges[0].fractionalWeight, 1.0);
  assert.equal(renderedEdges[1].status, "ambiguous");
  assert.equal(renderedEdges[1].fractionalWeight, 0.5);
  assert.deepEqual(renderedEdges[1].supportingObservationIndices, [3]);

  // Observation filtering: unique, ambiguous, zero-parent, and edge-highlighted
  assert.equal(utils.filterTTLObservations(obsScenario.candidate_observations, "all", "").length, 4);
  assert.equal(utils.filterTTLObservations(obsScenario.candidate_observations, "unique", "").length, 2);
  assert.equal(utils.filterTTLObservations(obsScenario.candidate_observations, "ambiguous", "").length, 1);
  assert.equal(utils.filterTTLObservations(obsScenario.candidate_observations, "none", "").length, 1);

  const edgeHighlighted = utils.filterTTLObservations(
    obsScenario.candidate_observations,
    "all",
    "",
    new Set(renderedEdges[1].supportingObservationIndices),
  );
  assert.equal(edgeHighlighted.length, 1);
  assert.equal(edgeHighlighted[0].index, 3);
  assert.deepEqual(edgeHighlighted[0].obs.candidate_parents, ["id-b", "id-c"]);

  const positioned = utils.positionTTLNodes(obsScenario.nodes, true, obsScenario.candidate_observations);
  assert.equal(positioned.find((n) => n.key === 0).hasZeroParentEvent, true);
  assert.equal(positioned.find((n) => n.key === 3).hasAmbiguousEvent, true);
});

test("Evaluator edge builder keeps Target 1 and Target 2 strictly separated", async () => {
  const utils = await loadTsModule("src/components/workspaces/graph/ttlForensicsUtils.ts");

  const evalScenario = {
    scenario: "B3",
    nodes: [],
    identity_to_node: {},
    resolved_max_parent_candidates: 1,
    min_delay: 1.0,
    max_delay: 1.0,
    diagnostics: {
      evaluated_child_events: 0,
      no_candidate_events: 0,
      unique_candidate_events: 0,
      ambiguous_events: 0,
      mean_candidate_set_size: 0,
      max_candidate_set_size: 0,
      unique_candidate_fraction: 0,
    },
    candidate_observations: [],
    candidate_edges: [
      {
        u: 0,
        v: 1,
        u_visible: "a",
        v_visible: "b",
        support: 1,
        fractional_weight: 1.0,
        supporting_observation_indices: [],
      },
    ],
    first_arrival_target: {
      target: "first_arrival_forwarding_edges",
      target_edges: [[0, 1]],
      edge_classifications: [{ u: 0, v: 1, status: "tp" }],
      metrics: {
        target: "first_arrival_forwarding_edges",
        true_positives: 1,
        false_positives: 0,
        false_negatives: 0,
        precision: 1,
        recall: 1,
        f1_score: 1,
        jaccard: 1,
        inferred_edge_count: 1,
        target_edge_count: 1,
      },
    },
    physical_target: {
      target: "physical_graph_edges",
      target_edges: [[0, 1], [1, 2]],
      edge_classifications: [
        { u: 0, v: 1, status: "tp" },
        { u: 1, v: 2, status: "fn" },
      ],
      metrics: {
        target: "physical_graph_edges",
        true_positives: 1,
        false_positives: 0,
        false_negatives: 1,
        precision: 1,
        recall: 0.5,
        f1_score: 0.6667,
        jaccard: 0.5,
        inferred_edge_count: 1,
        target_edge_count: 2,
      },
    },
    announcement_only_metrics: {
      true_positives: 0,
      false_positives: 0,
      false_negatives: 2,
      precision: 0,
      recall: 0,
      f1_score: 0,
      jaccard: 0,
    },
    selected_edge: null,
  };

  const t1Overlay = utils.buildEvaluatorTTLEdges(
    evalScenario,
    "evaluator_overlay",
    "first_arrival_forwarding_edges",
  );
  const t2Overlay = utils.buildEvaluatorTTLEdges(
    evalScenario,
    "evaluator_overlay",
    "physical_graph_edges",
  );
  assert.equal(t1Overlay.length, 1);
  assert.equal(t2Overlay.length, 2);
  assert.equal(t2Overlay.find((e) => e.key === "1-2").status, "fn");

  const t2Truth = utils.buildEvaluatorTTLEdges(
    evalScenario,
    "evaluator_truth",
    "physical_graph_edges",
  );
  assert.equal(t2Truth.every((e) => e.status === "truth"), true);
});

test("GraphForensicsWorkspace integrates TTL panel while preserving Announcement-Only regression path", () => {
  const gfPath = path.join(frontendRoot, "src/components/workspaces/graph/GraphForensicsWorkspace.tsx");
  const ttlPanelPath = path.join(frontendRoot, "src/components/workspaces/graph/TTLForensicsPanel.tsx");
  const cmpPath = path.join(frontendRoot, "src/components/workspaces/graph/TTLEvaluatorComparison.tsx");
  const inspPath = path.join(frontendRoot, "src/components/workspaces/graph/TTLObservationInspector.tsx");

  const gfSrc = fs.readFileSync(gfPath, "utf-8");
  const ttlSrc = fs.readFileSync(ttlPanelPath, "utf-8");
  const cmpSrc = fs.readFileSync(cmpPath, "utf-8");
  const inspSrc = fs.readFileSync(inspPath, "utf-8");

  assert.match(gfSrc, /Announcement-Only — Stage 1/);
  assert.match(gfSrc, /TTL-Causality — Stage 3/);
  assert.match(gfSrc, /AnnouncementOnlyForensicsPanel/);
  assert.match(gfSrc, /createSimulation/);
  assert.match(gfSrc, /createComparison/);

  assert.match(ttlSrc, /createTTLInference/);
  assert.match(ttlSrc, /fetchTTLInference/);
  assert.doesNotMatch(ttlSrc, /createSimulation/);
  assert.match(ttlSrc, /validateTTLInferenceConfig/);

  assert.match(cmpSrc, /SCENARIO_CODES\.map/);
  assert.match(inspSrc, /first_arrival_forwarding_edges/);
  assert.match(inspSrc, /physical_graph_edges/);
  assert.match(inspSrc, /not.*probability of physical adjacency/i);
  assert.match(ttlSrc, /prevIsObserverRef/);
  assert.match(ttlSrc, /setSelectedObsIndex\(null\)/);

  const htmlSrc = fs.readFileSync(path.join(frontendRoot, "index.html"), "utf-8");
  assert.match(htmlSrc, /<link[^>]+rel="icon"[^>]+href="\/favicon\.svg"/);
  assert.equal(fs.existsSync(path.join(frontendRoot, "public/favicon.svg")), true);
});

test("describeTTLObservationScope separates total edge support from filtered visible count", async () => {
  const utils = await loadTsModule("src/components/workspaces/graph/ttlForensicsUtils.ts");

  const edgeHighlight = new Set([1, 4]);

  const unfiltered = utils.describeTTLObservationScope("all", 2, 12, edgeHighlight, "");
  assert.equal(unfiltered.edgeScoped, true);
  assert.equal(unfiltered.totalEdgeSupport, 2);
  assert.equal(unfiltered.visibleCount, 2);
  assert.equal(unfiltered.tabLabel, "Supp. (2)");
  assert.equal(unfiltered.headerPillText, "2/2 edge obs");
  assert.equal(unfiltered.emptyStateDetail, null);

  const zeroParentZeroMatch = utils.describeTTLObservationScope("none", 0, 12, edgeHighlight, "");
  assert.equal(zeroParentZeroMatch.edgeScoped, true);
  assert.equal(zeroParentZeroMatch.totalEdgeSupport, 2);
  assert.equal(zeroParentZeroMatch.visibleCount, 0);
  assert.equal(zeroParentZeroMatch.filterLabel, "Zero Parent (P=0)");
  assert.equal(zeroParentZeroMatch.tabLabel, "Supp. (0/2)");
  assert.equal(zeroParentZeroMatch.headerPillText, "0/2 edge obs");
  assert.match(zeroParentZeroMatch.emptyStateDetail, /2 total supporting observations/i);
  assert.match(zeroParentZeroMatch.emptyStateDetail, /0 match Zero Parent \(P=0\)/i);

  const restoredGlobal = utils.describeTTLObservationScope("none", 1, 12, undefined, "");
  assert.equal(restoredGlobal.edgeScoped, false);
  assert.equal(restoredGlobal.tabLabel, "Events (1)");
  assert.equal(restoredGlobal.headerPillText, "1/12 events");
});
