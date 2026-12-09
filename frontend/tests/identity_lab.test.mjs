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

const SAMPLE_EVAL_RESPONSE = {
  investigation_id: "inv_test_1",
  perspective: "evaluator_truth",
  config: {
    scenario: "B1",
    node_count: 3,
    seed: 11,
    epochs: [0, 1],
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.0,
    timing_tolerance: 0.45,
  },
  epochs: [
    {
      epoch: 0,
      observed_events: [],
      signatures: [
        { visible_id: "aaaa0000aaaa0000", tx_count: 2, ttl_sequence: [9, 8], timestamps: [1.0, 2.0], intervals: [1.0] },
        { visible_id: "bbbb0000bbbb0000", tx_count: 1, ttl_sequence: [7], timestamps: [3.0], intervals: [] },
        { visible_id: "cccc0000cccc0000", tx_count: 1, ttl_sequence: [7], timestamps: [3.0], intervals: [] },
      ],
      identity_to_node: {
        aaaa0000aaaa0000: 0,
        bbbb0000bbbb0000: 1,
        cccc0000cccc0000: 2,
      },
    },
    {
      epoch: 1,
      observed_events: [],
      signatures: [
        { visible_id: "1111aaaa1111aaaa", tx_count: 2, ttl_sequence: [9, 8], timestamps: [1.0, 2.0], intervals: [1.0] },
        { visible_id: "2222bbbb2222bbbb", tx_count: 1, ttl_sequence: [7], timestamps: [3.0], intervals: [] },
        { visible_id: "3333cccc3333cccc", tx_count: 1, ttl_sequence: [7], timestamps: [3.0], intervals: [] },
      ],
      identity_to_node: {
        "1111aaaa1111aaaa": 0,
        "2222bbbb2222bbbb": 1,
        "3333cccc3333cccc": 2,
      },
    },
  ],
  transitions: [
    {
      previous_epoch: 0,
      current_epoch: 1,
      direct_predicted_links: [],
      exact_predicted_links: [
        ["aaaa0000aaaa0000", "1111aaaa1111aaaa"],
        ["bbbb0000bbbb0000", "3333cccc3333cccc"], // intentional FP for test
      ],
      approximate_predicted_links: [["aaaa0000aaaa0000", "1111aaaa1111aaaa"]],
      true_links: [
        ["aaaa0000aaaa0000", "1111aaaa1111aaaa"],
        ["bbbb0000bbbb0000", "2222bbbb2222bbbb"],
        ["cccc0000cccc0000", "3333cccc3333cccc"],
      ],
      direct_metrics: { true_positives: 0, false_positives: 0, false_negatives: 3, precision: 0, recall: 0, f1_score: 0 },
      exact_metrics: { true_positives: 1, false_positives: 1, false_negatives: 2, precision: 0.5, recall: 1 / 3, f1_score: 0.4 },
      approximate_metrics: { true_positives: 1, false_positives: 0, false_negatives: 2, precision: 1, recall: 1 / 3, f1_score: 0.5 },
    },
  ],
};

test("buildEvaluatorTruthTimeline renders ground-truth continuity without attacker TP/FP/FN overlay", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const truthView = tl.buildEvaluatorTruthTimeline(SAMPLE_EVAL_RESPONSE, "");
  assert.equal(truthView.lanes.length, 3);
  assert.deepEqual(
    truthView.lanes.map((l) => l.laneLabel),
    ["node-0", "node-1", "node-2"],
  );
  assert.equal(truthView.connectors.length, 3);
  assert.equal(
    truthView.connectors.every((c) => c.status === "truth"),
    true,
  );

  // Compare Overlay timeline keeps TP/FP/FN attacker classification
  const overlayView = tl.buildEvaluatorTimeline(SAMPLE_EVAL_RESPONSE, "exact_traffic", "");
  assert.equal(overlayView.connectors.filter((c) => c.status === "tp").length, 1);
  assert.equal(overlayView.connectors.filter((c) => c.status === "fp").length, 1);
  assert.equal(overlayView.connectors.filter((c) => c.status === "fn").length, 2);

  // Summary & trajectory helpers
  const trSum = tl.summarizeEvaluatorTruthTransition(SAMPLE_EVAL_RESPONSE.transitions[0]);
  assert.equal(trSum.trueLinkCount, 3);
  assert.equal(trSum.rotatedCount, 3);
  assert.equal(trSum.staticCount, 0);

  const hist0 = tl.getEvaluatorNodeHistory(SAMPLE_EVAL_RESPONSE, 0);
  assert.equal(hist0.length, 2);
  assert.equal(hist0[0].sig.visible_id, "aaaa0000aaaa0000");
  assert.equal(hist0[1].sig.visible_id, "1111aaaa1111aaaa");
});

test("buildObserverTimeline constructs Observer-only candidate chains without true node IDs", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const obsRes = {
    investigation_id: SAMPLE_EVAL_RESPONSE.investigation_id,
    perspective: "observer",
    config: SAMPLE_EVAL_RESPONSE.config,
    epochs: SAMPLE_EVAL_RESPONSE.epochs.map((ep) => ({
      epoch: ep.epoch,
      observed_events: ep.observed_events,
      signatures: ep.signatures,
    })),
    transitions: SAMPLE_EVAL_RESPONSE.transitions.map((tr) => ({
      previous_epoch: tr.previous_epoch,
      current_epoch: tr.current_epoch,
      direct_predicted_links: tr.direct_predicted_links,
      exact_predicted_links: tr.exact_predicted_links,
      approximate_predicted_links: tr.approximate_predicted_links,
    })),
  };

  const view = tl.buildObserverTimeline(obsRes, "exact_traffic", "");
  assert.equal(
    view.lanes.every((l) => l.nodeId === null),
    true,
  );
  assert.equal(
    view.connectors.every((c) => c.status === "candidate"),
    true,
  );
  assert.equal(
    view.lanes.some((l) => l.laneLabel.startsWith("chain-")),
    true,
  );
  assert.equal(
    tl.getIdentitySearchPlaceholder("observer"),
    "Search visible identity or chain...",
  );
  assert.equal(
    tl.getIdentitySearchPlaceholder("evaluator_truth"),
    "Search visible identity or node...",
  );
  assert.equal(
    tl.getIdentitySearchPlaceholder("evaluator_overlay"),
    "Search visible identity or node...",
  );
});

test("workbenchStore clears identitySearch on Observer/Evaluator boundary without clearing Evaluator->Evaluator state", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");
  const st0 = useWorkbenchStore.getState();

  st0.setPerspective("evaluator_overlay");
  st0.setIdentityConfig({ ...st0.identityConfig, scenario: "B3", node_count: 10 });
  st0.setIdentitySearch("node-2");
  st0.selectEdge([1, 2]);
  st0.setGraphSelectedEdge([0, 3]);

  // Evaluator -> Evaluator preserves identitySearch and config
  useWorkbenchStore.getState().setPerspective("evaluator_truth");
  let st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "evaluator_truth");
  assert.equal(st.identitySearch, "node-2");
  assert.equal(st.identityConfig.scenario, "B3");
  assert.deepEqual(st.selectedEdge, [1, 2]);
  assert.deepEqual(st.graphSelectedEdge, [0, 3]);

  // Evaluator -> Observer clears identitySearch and incompatible Mesh/Graph selections while preserving scenario config
  st.setPerspective("observer");
  st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "observer");
  assert.equal(st.identitySearch, "");
  assert.equal(st.identityConfig.scenario, "B3");
  assert.equal(st.identityConfig.node_count, 10);
  assert.equal(st.selectedEdge, null);
  assert.equal(st.graphSelectedEdge, null);

  // Observer search is also cleared when switching Observer -> Evaluator
  st.setIdentitySearch("chain-1");
  st.setPerspective("evaluator_overlay");
  assert.equal(useWorkbenchStore.getState().identitySearch, "");
});

test("validateInvestigationConfig and parseIntList enforce multi-epoch and timing bounds", async () => {
  const v = await loadTsModule("src/utils/validation.ts");

  assert.deepEqual(v.parseIntList("0, 1, 2, 3"), [0, 1, 2, 3]);
  assert.equal(v.parseIntList("0, abc"), null);

  const valid = {
    scenario: "B1",
    node_count: 14,
    seed: 11,
    epochs: [0, 1, 2],
    ttl: 10,
    transmission_delay: 1.0,
    timing_jitter: 0.2,
    timing_tolerance: 0.45,
  };
  assert.deepEqual(v.validateInvestigationConfig(valid), []);
  assert.ok(v.validateInvestigationConfig({ ...valid, epochs: [0] }).length > 0);
  assert.ok(v.validateInvestigationConfig({ ...valid, epochs: [0, 0] }).length > 0);
  assert.ok(v.validateInvestigationConfig({ ...valid, epochs: [-1, 1] }).length > 0);
  assert.ok(v.validateInvestigationConfig({ ...valid, timing_tolerance: -0.1 }).length > 0);
  assert.ok(v.validateInvestigationConfig({ ...valid, timing_jitter: 1.5 }).length > 0);
});

test("IdentityInvestigationWorkspace preserves Light Studio tokens and distinct Evaluator Truth vs Overlay UI", () => {
  const wsPath = path.join(
    frontendRoot,
    "src/components/workspaces/identity/IdentityInvestigationWorkspace.tsx",
  );
  const src = fs.readFileSync(wsPath, "utf-8");

  // Removed legacy dark / low-contrast hardcoded hex colors
  for (const forbiddenHex of ["#e08787", "#9aa3b2", "#282e3a", "#5b82a6", "#4a9a7e", "#b85c5c", "#c7934b"]) {
    assert.equal(src.includes(forbiddenHex), false, `Found legacy color ${forbiddenHex}`);
  }

  // Distinct Evaluator Truth vs Compare Overlay branches and scientific framing
  assert.match(src, /buildEvaluatorTruthTimeline/);
  assert.match(src, /buildEvaluatorTimeline/);
  assert.match(src, /Ground-Truth Continuity/);
  assert.match(src, /HMAC-SHA256/);
  assert.match(src, /getIdentitySearchPlaceholder/);
  assert.match(src, /IdentityComparisonPanel/);
  assert.match(src, /IdentityCollisionPanel/);
  assert.match(src, /IdentityInspectorPanel/);
  assert.match(src, /ALL \(/);
  assert.match(src, /TP \(/);
  assert.match(src, /FP \(/);
  assert.match(src, /FN \(/);
});

test("computeStaticDynamicComparison computes real deltas across B0/B1 and Observer candidate counts", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  assert.deepEqual(tl.getPairedScenarioPair("B0"), {
    staticScenario: "B0",
    dynamicScenario: "B1",
    disclosureLabel: "Full neighbour disclosure (ordinary_list)",
  });
  assert.deepEqual(tl.getPairedScenarioPair("B3"), {
    staticScenario: "B2",
    dynamicScenario: "B3",
    disclosureLabel: "Restricted neighbour disclosure (minimum_disclosure_token)",
  });

  const staticEval = {
    ...SAMPLE_EVAL_RESPONSE,
    config: { ...SAMPLE_EVAL_RESPONSE.config, scenario: "B0" },
    transitions: [
      {
        ...SAMPLE_EVAL_RESPONSE.transitions[0],
        direct_metrics: { true_positives: 3, false_positives: 0, false_negatives: 0, precision: 1, recall: 1, f1_score: 1 },
      },
    ],
  };
  const dynamicEval = SAMPLE_EVAL_RESPONSE;

  const cmp = tl.computeStaticDynamicComparison(staticEval, dynamicEval);
  const directRow = cmp.find((r) => r.attack === "direct");
  assert.equal(directRow.staticMetrics.f1, 1);
  assert.equal(directRow.dynamicMetrics.f1, 0);
  assert.equal(directRow.deltaF1, -1);
  assert.equal(directRow.deltaTp, -3);
  assert.equal(directRow.deltaFn, 3);

  const staticObs = {
    investigation_id: "inv_s",
    perspective: "observer",
    config: staticEval.config,
    epochs: [],
    transitions: [
      {
        previous_epoch: 0,
        current_epoch: 1,
        direct_predicted_links: [["a", "a"], ["b", "b"]],
        exact_predicted_links: [["a", "a"]],
        approximate_predicted_links: [["a", "a"]],
      },
    ],
  };
  const dynamicObs = {
    investigation_id: "inv_d",
    perspective: "observer",
    config: dynamicEval.config,
    epochs: [],
    transitions: [
      {
        previous_epoch: 0,
        current_epoch: 1,
        direct_predicted_links: [],
        exact_predicted_links: [["a", "x"]],
        approximate_predicted_links: [["a", "x"], ["b", "y"]],
      },
    ],
  };
  const obsCmp = tl.computeObserverStaticDynamicComparison(staticObs, dynamicObs);
  assert.equal(obsCmp.deltaDirect, -2);
  assert.equal(obsCmp.deltaExact, 0);
  assert.equal(obsCmp.deltaApproximate, 1);
});

test("analyzeEpochSignatureCollisions classifies singletons and collision groups accurately", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const sigs = SAMPLE_EVAL_RESPONSE.epochs[0].signatures;
  const exact = tl.analyzeEpochSignatureCollisions(0, sigs, "exact_timestamps");
  assert.equal(exact.totalIdentities, 3);
  assert.equal(exact.distinctGroups, 2);
  assert.equal(exact.singletonGroupCount, 1);
  assert.equal(exact.collisionGroupCount, 1);
  assert.equal(exact.collidingIdentityCount, 2);
  assert.equal(exact.groups[0].size, 2);
  assert.equal(exact.groups[0].isCollision, true);
  assert.deepEqual(exact.groups[0].memberVisibleIds, ["bbbb0000bbbb0000", "cccc0000cccc0000"]);

  const empty = tl.analyzeEpochSignatureCollisions(0, [], "interval_structure");
  assert.equal(empty.totalIdentities, 0);
  assert.equal(empty.distinctGroups, 0);
  assert.equal(empty.groups.length, 0);
});

test("buildDetailedNodeEpochHistory & buildObserverChainHistory track changes without Evaluator leaks", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const histEval = tl.buildDetailedNodeEpochHistory(SAMPLE_EVAL_RESPONSE, 0);
  assert.equal(histEval.length, 2);
  assert.equal(histEval[0].changedFromPrevious, null);
  assert.equal(histEval[0].identityType, "dynamic_hmac");
  assert.equal(histEval[1].changedFromPrevious, true);

  const staticEval = {
    ...SAMPLE_EVAL_RESPONSE,
    config: { ...SAMPLE_EVAL_RESPONSE.config, scenario: "B0" },
    epochs: [
      {
        epoch: 0,
        observed_events: [],
        signatures: [{ visible_id: "stable-node-0", tx_count: 1, ttl_sequence: [9], timestamps: [1], intervals: [] }],
        identity_to_node: { "stable-node-0": 0 },
      },
      {
        epoch: 1,
        observed_events: [],
        signatures: [{ visible_id: "stable-node-0", tx_count: 1, ttl_sequence: [9], timestamps: [1], intervals: [] }],
        identity_to_node: { "stable-node-0": 0 },
      },
    ],
  };
  const histStatic = tl.buildDetailedNodeEpochHistory(staticEval, 0);
  assert.equal(histStatic[1].identityType, "static");
  assert.equal(histStatic[1].changedFromPrevious, false);

  const obsRes = {
    investigation_id: "inv_obs",
    perspective: "observer",
    config: SAMPLE_EVAL_RESPONSE.config,
    epochs: SAMPLE_EVAL_RESPONSE.epochs.map((ep) => ({
      epoch: ep.epoch,
      observed_events: ep.observed_events,
      signatures: ep.signatures,
    })),
    transitions: SAMPLE_EVAL_RESPONSE.transitions.map((tr) => ({
      previous_epoch: tr.previous_epoch,
      current_epoch: tr.current_epoch,
      direct_predicted_links: tr.direct_predicted_links,
      exact_predicted_links: tr.exact_predicted_links,
      approximate_predicted_links: tr.approximate_predicted_links,
    })),
  };
  const obsChain = tl.buildObserverChainHistory(obsRes, "exact_traffic", 0, "aaaa0000aaaa0000");
  assert.equal(obsChain.length, 2);
  assert.equal(obsChain[0].visibleId, "aaaa0000aaaa0000");
  assert.equal(obsChain[1].visibleId, "1111aaaa1111aaaa");
  assert.equal("nodeId" in obsChain[0], false);
});

test("analyzeSignatureIntervalComparison handles tolerance boundaries, empty intervals, and unequal lengths", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const prev = { visible_id: "a", tx_count: 3, ttl_sequence: [9, 8, 7], timestamps: [1.0, 2.0, 3.2], intervals: [1.0, 1.2] };
  const currPass = { visible_id: "b", tx_count: 3, ttl_sequence: [9, 8, 7], timestamps: [1.5, 2.9, 4.15], intervals: [1.4, 1.25] };
  const currFail = { visible_id: "c", tx_count: 3, ttl_sequence: [9, 8, 7], timestamps: [1.0, 2.6, 3.8], intervals: [1.6, 1.2] };
  const singleTx = { visible_id: "d", tx_count: 1, ttl_sequence: [9], timestamps: [1.0], intervals: [] };

  const resPass = tl.analyzeSignatureIntervalComparison(prev, currPass, 0.45);
  assert.equal(resPass.eligibleForApproximateMatch, true);
  assert.equal(resPass.rows[0].absDiff, 0.4);
  assert.equal(resPass.rows[0].withinTolerance, true);

  const resFail = tl.analyzeSignatureIntervalComparison(prev, currFail, 0.45);
  assert.equal(resFail.eligibleForApproximateMatch, false);
  assert.equal(resFail.rows[0].absDiff, 0.6);
  assert.equal(resFail.rows[0].withinTolerance, false);

  const resUnequal = tl.analyzeSignatureIntervalComparison(prev, singleTx, 0.45);
  assert.equal(resUnequal.lengthMatch, false);
  assert.equal(resUnequal.eligibleForApproximateMatch, false);

  const resEmpty = tl.analyzeSignatureIntervalComparison(singleTx, singleTx, 0.45);
  assert.equal(resEmpty.hasIntervals, false);
  assert.equal(resEmpty.eligibleForApproximateMatch, true);
});

test("buildIdentityExportPayload & buildIdentityCsvRows enforce strict Observer/Evaluator separation", async () => {
  const tl = await loadTsModule("src/utils/identityTimeline.ts");

  const obsRes = {
    investigation_id: "inv_test_obs",
    perspective: "observer",
    config: SAMPLE_EVAL_RESPONSE.config,
    epochs: SAMPLE_EVAL_RESPONSE.epochs.map((ep) => ({
      epoch: ep.epoch,
      observed_events: ep.observed_events,
      signatures: ep.signatures,
    })),
    transitions: SAMPLE_EVAL_RESPONSE.transitions.map((tr) => ({
      previous_epoch: tr.previous_epoch,
      current_epoch: tr.current_epoch,
      direct_predicted_links: tr.direct_predicted_links,
      exact_predicted_links: tr.exact_predicted_links,
      approximate_predicted_links: tr.approximate_predicted_links,
    })),
  };

  const obsJson = JSON.stringify(tl.buildIdentityExportPayload(obsRes, "observer", "exact_traffic"));
  for (const forbidden of [
    "identity_to_node",
    "true_links",
    "true_positives",
    "false_positives",
    "false_negatives",
    "precision",
    "recall",
    "f1_score",
    "node_secrets",
  ]) {
    assert.equal(obsJson.includes(forbidden), false, `Observer JSON leaked ${forbidden}`);
  }

  const obsRows = tl.buildIdentityCsvRows(obsRes, "observer", "exact_traffic");
  assert.ok(obsRows.length > 0);
  const obsCsvText = JSON.stringify(obsRows);
  assert.equal(obsCsvText.includes("true_node"), false);
  assert.equal(obsCsvText.includes("precision"), false);
  assert.equal(obsCsvText.includes("f1_score"), false);

  // Empty epochs produce empty CSV rows safely
  const emptyRows = tl.buildIdentityCsvRows({ ...obsRes, epochs: [], transitions: [] }, "observer", "direct");
  assert.deepEqual(emptyRows, []);

  // Evaluator Truth export carries true_links & identity_to_node without attacker overlay metrics
  const truthPayload = tl.buildIdentityExportPayload(SAMPLE_EVAL_RESPONSE, "evaluator_truth", "exact_traffic");
  assert.equal(truthPayload.export_perspective, "evaluator_truth");
  assert.equal("true_links" in truthPayload.transitions[0], true);
  assert.equal("exact_metrics" in truthPayload.transitions[0], false);

  // Evaluator Overlay export preserves full metrics and TP/FP/FN CSV rows
  const overlayRows = tl.buildIdentityCsvRows(SAMPLE_EVAL_RESPONSE, "evaluator_overlay", "exact_traffic");
  assert.equal(overlayRows.some((r) => r.outcome === "TP"), true);
  assert.equal(overlayRows.some((r) => r.outcome === "FP"), true);
  assert.equal(overlayRows.some((r) => r.outcome === "FN"), true);
  assert.equal(
    tl.buildIdentityExportFilename({ scenario: "B1", nodeCount: 14, seed: 11, perspective: "observer" }, "csv"),
    "dconn-identity-B1-n14-s11-observer.csv",
  );
});
