import test from "node:test";
import assert from "node:assert/strict";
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

const VALID_BASE_TTL_CONFIG = {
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
};

test("API client serializes POST /api/v1/ttl-inference and encodes GET query params", async () => {
  const clientMod = await loadTsModule("src/api/client.ts");

  const calls = [];
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return {
      ok: true,
      status: 201,
      json: async () => ({
        inference_id: "ttl_abc123",
        created_at: "2026-12-08T00:00:00Z",
        cached: false,
        config: VALID_BASE_TTL_CONFIG,
      }),
    };
  };

  try {
    const created = await clientMod.createTTLInference(VALID_BASE_TTL_CONFIG);
    assert.equal(created.inference_id, "ttl_abc123");
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/v1/ttl-inference");
    assert.equal(calls[0].init.method, "POST");
    assert.equal(calls[0].init.headers["Content-Type"], "application/json");
    assert.deepEqual(JSON.parse(calls[0].init.body), VALID_BASE_TTL_CONFIG);

    await clientMod.fetchTTLInference("ttl/id+1", "observer");
    assert.equal(calls[1].url, "/api/v1/ttl-inference/ttl%2Fid%2B1?perspective=observer");

    await clientMod.fetchTTLInference("ttl_abc123", "evaluator_overlay", [2, 7]);
    assert.equal(
      calls[2].url,
      "/api/v1/ttl-inference/ttl_abc123?perspective=evaluator_overlay&selected_edge=2%2C7",
    );

    await clientMod.fetchTTLInference("ttl_abc123", "evaluator_truth", null);
    assert.equal(calls[3].url, "/api/v1/ttl-inference/ttl_abc123?perspective=evaluator_truth");

    // Existing simulation API client remains intact
    await clientMod.fetchSimulation("sim_1", "observer");
    assert.equal(calls[4].url, "/api/v1/simulations/sim_1?perspective=observer");
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("validateTTLInferenceConfig enforces all backend mode, K, timing, and finite numeric rules", async () => {
  const { validateTTLInferenceConfig } = await loadTsModule("src/utils/validation.ts");

  // Valid across all three modes
  assert.deepEqual(validateTTLInferenceConfig(VALID_BASE_TTL_CONFIG), []);
  assert.deepEqual(
    validateTTLInferenceConfig({ ...VALID_BASE_TTL_CONFIG, max_parent_candidates: 1 }),
    [],
  );
  assert.deepEqual(
    validateTTLInferenceConfig({
      ...VALID_BASE_TTL_CONFIG,
      mode: "ambiguity_bounded",
      max_parent_candidates: null,
    }),
    [],
  );
  assert.deepEqual(
    validateTTLInferenceConfig({
      ...VALID_BASE_TTL_CONFIG,
      mode: "ambiguity_bounded",
      max_parent_candidates: 3,
    }),
    [],
  );
  assert.deepEqual(
    validateTTLInferenceConfig({
      ...VALID_BASE_TTL_CONFIG,
      mode: "all_candidates",
      max_parent_candidates: null,
    }),
    [],
  );

  // Invalid mode & K combinations
  assert.ok(
    validateTTLInferenceConfig({ ...VALID_BASE_TTL_CONFIG, max_parent_candidates: 2 }).length > 0,
  );
  assert.ok(
    validateTTLInferenceConfig({
      ...VALID_BASE_TTL_CONFIG,
      mode: "ambiguity_bounded",
      max_parent_candidates: 0,
    }).length > 0,
  );
  assert.ok(
    validateTTLInferenceConfig({
      ...VALID_BASE_TTL_CONFIG,
      mode: "all_candidates",
      max_parent_candidates: 2,
    }).length > 0,
  );

  // Invalid counts, timing bounds, and non-finite numbers
  for (const patch of [
    { node_count: 1 },
    { node_count: 101 },
    { num_messages: 0 },
    { num_messages: 13 },
    { ttl: -1 },
    { ttl: 1001 },
    { transmission_delay: -0.1 },
    { transmission_delay: 0.5, timing_jitter: 0.6 },
    { delay_padding: -0.01 },
    { extra_edge_probability: -0.1 },
    { extra_edge_probability: 1.1 },
    { timing_jitter: Number.NaN },
    { delay_padding: Number.POSITIVE_INFINITY },
    { transmission_delay: Number.NaN },
  ]) {
    const errs = validateTTLInferenceConfig({ ...VALID_BASE_TTL_CONFIG, ...patch });
    assert.ok(errs.length > 0, `Expected validation error for ${JSON.stringify(patch)}`);
  }
});

test("workbenchStore manages TTL state and clears evaluator-only fields on Observer switch", async () => {
  const { useWorkbenchStore } = await loadTsModule("src/store/workbenchStore.ts");

  const initial = useWorkbenchStore.getState();
  assert.equal(initial.graphAttackMode, "announcement_only");
  assert.equal(initial.ttlInferenceId, null);
  assert.equal(initial.ttlEvalTarget, "first_arrival_forwarding_edges");

  // Enter Observer, select slot-based node/edge, and set TTL draft/id
  initial.setPerspective("observer");
  initial.setGraphAttackMode("ttl_causality");
  initial.setTtlConfig({ ...initial.ttlConfig, scenario: "B1", num_messages: 5 });
  initial.setTtlInferenceId("ttl_obs_1");
  initial.selectEdge([0, 2]);
  initial.setGraphSelectedNodeKey(3);
  initial.setGraphSelectedEdge([0, 1]);

  let st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "observer");
  assert.deepEqual(st.selectedEdge, [0, 2]);
  assert.deepEqual(st.graphSelectedEdge, [0, 1]);
  assert.equal(st.graphSelectedNodeKey, null); // cleared by setGraphSelectedEdge
  st.setGraphSelectedNodeKey(4);
  assert.equal(useWorkbenchStore.getState().graphSelectedNodeKey, 4);

  // Switching Observer -> Evaluator must clear slot-based graph/mesh selections while preserving configs & run id
  useWorkbenchStore.getState().setPerspective("evaluator_overlay");
  st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "evaluator_overlay");
  assert.equal(st.selectedEdge, null);
  assert.equal(st.selectedNodeId, null);
  assert.equal(st.graphSelectedEdge, null);
  assert.equal(st.graphSelectedNodeKey, null);
  assert.equal(st.ttlConfig.scenario, "B1");
  assert.equal(st.ttlConfig.num_messages, 5);
  assert.equal(st.ttlInferenceId, "ttl_obs_1");
  assert.equal(st.ttlEvalTarget, "first_arrival_forwarding_edges");

  // Switching between Evaluator perspectives (evaluator_overlay <-> evaluator_truth) preserves Evaluator selection & target
  st.setTtlEvalTarget("physical_graph_edges");
  st.setElevationMode("eval_degree");
  st.selectEdge([1, 4]);
  st.setGraphSelectedEdge([2, 5]);
  st.setPerspective("evaluator_truth");
  st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "evaluator_truth");
  assert.equal(st.ttlEvalTarget, "physical_graph_edges");
  assert.deepEqual(st.selectedEdge, [1, 4]);
  assert.deepEqual(st.graphSelectedEdge, [2, 5]);

  // Switching Evaluator -> Observer clears evaluator-only selected edges, node, target, and degree elevation
  st.setPerspective("observer");
  st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "observer");
  assert.equal(st.selectedEdge, null);
  assert.equal(st.selectedNodeId, 0);
  assert.equal(st.graphSelectedEdge, null);
  assert.equal(st.graphSelectedNodeKey, null);
  assert.equal(st.ttlEvalTarget, "first_arrival_forwarding_edges");
  assert.equal(st.elevationMode, "synthetic_tx");
  assert.equal(st.ttlInferenceId, "ttl_obs_1");
  assert.equal(st.graphAttackMode, "ttl_causality");

  // Also test Observer -> evaluator_truth direction directly clears Observer selections
  st.setGraphSelectedNodeKey(7);
  st.selectEdge([0, 3]);
  st.setPerspective("evaluator_truth");
  st = useWorkbenchStore.getState();
  assert.equal(st.perspective, "evaluator_truth");
  assert.equal(st.selectedEdge, null);
  assert.equal(st.selectedNodeId, null);
  assert.equal(st.graphSelectedNodeKey, null);
  assert.equal(st.graphSelectedEdge, null);

  // Revert to Observer cleanly
  st.setPerspective("observer");
  st = useWorkbenchStore.getState();

  // Switching TTL eval target while in Observer must not store physical_graph_edges
  st.setTtlEvalTarget("physical_graph_edges");
  assert.equal(useWorkbenchStore.getState().ttlEvalTarget, "first_arrival_forwarding_edges");

  // Updating ttlConfig invalidates stale ttlInferenceId; announcement_only remains usable
  st.setTtlConfig({ ...st.ttlConfig, num_messages: 4 });
  assert.equal(useWorkbenchStore.getState().ttlInferenceId, null);
  st.setGraphAttackMode("announcement_only");
  assert.equal(useWorkbenchStore.getState().graphAttackMode, "announcement_only");
});
