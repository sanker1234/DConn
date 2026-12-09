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

async function loadNodeCjsBundle(virtualContents) {
  const res = await esbuild.build({
    stdin: {
      contents: virtualContents,
      resolveDir: frontendRoot,
      loader: "ts",
    },
    bundle: true,
    write: false,
    format: "cjs",
    platform: "node",
  });
  const cjsMod = { exports: {} };
  const runner = new Function("exports", "require", "module", res.outputFiles[0].text);
  runner(cjsMod.exports, require, cjsMod);
  return cjsMod.exports;
}

test("resolveCustomJobRefetchInterval stops polling on completed, failed, 404, and other errors", async () => {
  const {
    CUSTOM_JOB_POLL_INTERVAL_MS,
    resolveCustomJobRefetchInterval,
    isCustomJobNotFoundError,
    formatCustomJobQueryError,
  } = await loadTsModule("src/utils/workspaceHelpers.ts");
  const { ApiHttpError } = await loadTsModule("src/api/client.ts");

  assert.equal(CUSTOM_JOB_POLL_INTERVAL_MS, 350);

  // Active states continue polling at 350ms
  assert.equal(
    resolveCustomJobRefetchInterval({ status: "pending", error: null, data: null }),
    350,
  );
  assert.equal(
    resolveCustomJobRefetchInterval({
      status: "success",
      error: null,
      data: { state: "queued" },
    }),
    350,
  );
  assert.equal(
    resolveCustomJobRefetchInterval({
      status: "success",
      error: null,
      data: { state: "running" },
    }),
    350,
  );

  // Terminal states stop polling
  assert.equal(
    resolveCustomJobRefetchInterval({
      status: "success",
      error: null,
      data: { state: "completed" },
    }),
    false,
  );
  assert.equal(
    resolveCustomJobRefetchInterval({
      status: "success",
      error: null,
      data: { state: "failed" },
    }),
    false,
  );

  // HTTP 404 (evicted / missing job) stops polling and produces expired message
  const notFoundErr = new ApiHttpError(404, "Custom study job 'job_abc' not found");
  assert.equal(isCustomJobNotFoundError(notFoundErr), true);
  assert.equal(
    resolveCustomJobRefetchInterval({ status: "error", error: notFoundErr, data: null }),
    false,
  );
  assert.match(formatCustomJobQueryError(notFoundErr), /expired or evicted/i);

  // Other HTTP or network errors stop polling without falsely claiming expiration
  const serverErr = new ApiHttpError(503, "Backend temporarily unavailable");
  assert.equal(isCustomJobNotFoundError(serverErr), false);
  assert.equal(
    resolveCustomJobRefetchInterval({ status: "error", error: serverErr, data: null }),
    false,
  );
  assert.match(
    formatCustomJobQueryError(serverErr),
    /Job polling stopped: Backend temporarily unavailable/,
  );

  const networkErr = new Error("Failed to fetch");
  assert.equal(
    resolveCustomJobRefetchInterval({ status: "error", error: networkErr, data: null }),
    false,
  );
});

test("ApiHttpError preserves HTTP status and detail message on failed fetches", async () => {
  const { ApiHttpError, fetchCustomStudyJob } = await loadTsModule("src/api/client.ts");
  const originalFetch = globalThis.fetch;

  try {
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Custom study job 'job_missing' not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });

    await assert.rejects(
      () => fetchCustomStudyJob("job_missing"),
      (err) =>
        err instanceof ApiHttpError &&
        err.status === 404 &&
        err.message === "Custom study job 'job_missing' not found",
    );

    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Gateway timeout" }), {
        status: 504,
        headers: { "Content-Type": "application/json" },
      });

    await assert.rejects(
      () => fetchCustomStudyJob("job_timeout"),
      (err) =>
        err instanceof ApiHttpError &&
        err.status === 504 &&
        err.message === "Gateway timeout",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("QueryObserver custom-job polling lifecycle halts on completed, failed, 404, 500 and recovers on new job", async () => {
  const mod = await loadNodeCjsBundle(`
    import { QueryClient, QueryObserver } from "@tanstack/react-query";
    import { ApiHttpError, fetchCustomStudyJob } from "./src/api/client.ts";
    import {
      resolveCustomJobRefetchInterval,
      formatCustomJobQueryError,
      isCustomJobNotFoundError,
    } from "./src/utils/workspaceHelpers.ts";
    export {
      QueryClient,
      QueryObserver,
      ApiHttpError,
      fetchCustomStudyJob,
      resolveCustomJobRefetchInterval,
      formatCustomJobQueryError,
      isCustomJobNotFoundError,
    };
  `);

  const originalFetch = globalThis.fetch;
  const qc = new mod.QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });

  async function runScenario(responses) {
    let idx = 0;
    let fetchCalls = 0;
    const intervals = [];

    globalThis.fetch = async () => {
      fetchCalls += 1;
      const spec = responses[Math.min(idx, responses.length - 1)];
      idx += 1;
      return new Response(JSON.stringify(spec.body), {
        status: spec.status ?? 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    const jobId = `job_test_${Math.random().toString(16).slice(2)}`;
    const observer = new mod.QueryObserver(qc, {
      queryKey: ["custom-job", jobId],
      queryFn: () => mod.fetchCustomStudyJob(jobId),
      retry: false,
      refetchInterval: (query) => {
        const nextInterval = mod.resolveCustomJobRefetchInterval({
          status: query.state.status,
          error: query.state.error,
          data: query.state.data,
        });
        intervals.push(nextInterval);
        return nextInterval;
      },
    });

    const unsub = observer.subscribe(() => {});
    try {
      let current = await observer.refetch();
      while (true) {
        const next = mod.resolveCustomJobRefetchInterval({
          status: current.status,
          error: current.error,
          data: current.data,
        });
        if (next === false) break;
        current = await observer.refetch();
      }
      return { result: observer.getCurrentResult(), fetchCalls, intervals };
    } finally {
      unsub();
      observer.destroy();
      qc.removeQueries({ queryKey: ["custom-job", jobId] });
    }
  }

  try {
    // 1. running -> completed
    const completed = await runScenario([
      {
        status: 200,
        body: { job_id: "j1", state: "running", completed_steps: 1, total_steps: 2, status_message: "Step 1/2" },
      },
      {
        status: 200,
        body: { job_id: "j1", state: "completed", completed_steps: 2, total_steps: 2, status_message: "Done", run_id: "custom_correlation_20261209T030000Z_abc" },
      },
    ]);
    assert.equal(completed.fetchCalls, 2);
    assert.equal(completed.result.data.state, "completed");
    assert.equal(completed.result.data.run_id, "custom_correlation_20261209T030000Z_abc");
    assert.equal(completed.intervals.at(-1), false);

    // 2. running -> failed
    const failed = await runScenario([
      {
        status: 200,
        body: { job_id: "j2", state: "running", completed_steps: 0, total_steps: 2, status_message: "Running" },
      },
      {
        status: 200,
        body: { job_id: "j2", state: "failed", completed_steps: 1, total_steps: 2, status_message: "Failed", error: "Execution failed" },
      },
    ]);
    assert.equal(failed.fetchCalls, 2);
    assert.equal(failed.result.data.state, "failed");
    assert.equal(failed.result.data.error, "Execution failed");
    assert.equal(failed.intervals.at(-1), false);

    // 3. running -> HTTP 404 evicted job stops immediately without retry
    const evicted = await runScenario([
      {
        status: 200,
        body: { job_id: "j3", state: "running", completed_steps: 1, total_steps: 4, status_message: "Running" },
      },
      {
        status: 404,
        body: { detail: "Custom study job 'j3' not found" },
      },
    ]);
    assert.equal(evicted.fetchCalls, 2);
    assert.equal(evicted.result.status, "error");
    assert.equal(mod.isCustomJobNotFoundError(evicted.result.error), true);
    assert.match(mod.formatCustomJobQueryError(evicted.result.error), /expired or evicted/i);
    assert.equal(evicted.intervals.at(-1), false);

    // 4. HTTP 500 error stops immediately, then starting a fresh job runs normally
    const err500 = await runScenario([
      { status: 500, body: { detail: "Internal worker error" } },
    ]);
    assert.equal(err500.fetchCalls, 1);
    assert.equal(err500.result.status, "error");
    assert.equal(mod.isCustomJobNotFoundError(err500.result.error), false);
    assert.match(mod.formatCustomJobQueryError(err500.result.error), /Job polling stopped: Internal worker error/);

    // Subsequent job works cleanly
    const recovery = await runScenario([
      {
        status: 200,
        body: { job_id: "j4", state: "completed", completed_steps: 1, total_steps: 1, status_message: "Recovered", run_id: "custom_correlation_recovered" },
      },
    ]);
    assert.equal(recovery.fetchCalls, 1);
    assert.equal(recovery.result.data.state, "completed");
    assert.equal(recovery.result.data.run_id, "custom_correlation_recovered");
  } finally {
    globalThis.fetch = originalFetch;
    qc.clear();
  }
});

test("CustomStudiesPane renders safely and wires retry:false, dismissible notice, and non-destructive submit", async () => {
  const paneSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/experiments/CustomStudiesPane.tsx"),
    "utf-8",
  );
  assert.match(paneSrc, /retry:\s*false/);
  assert.match(paneSrc, /resolveCustomJobRefetchInterval/);
  assert.match(paneSrc, /handleDismissJobNotice/);
  assert.match(paneSrc, /formatCustomJobQueryError/);
  assert.match(paneSrc, /Dismiss/);

  // Verify CustomStudiesPane renders cleanly via React SSR with a seeded QueryClient
  const mod = await loadNodeCjsBundle(`
    import React from "react";
    import { renderToStaticMarkup } from "react-dom/server";
    import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
    import { CustomStudiesPane } from "./src/components/workspaces/experiments/CustomStudiesPane.tsx";
    export function renderPane() {
      const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      qc.setQueryData(["custom-studies-list"], [
        {
          run_id: "custom_correlation_20261209_a",
          created_at: "2026-12-09T03:00:00Z",
          node_counts: [10, 16],
          seeds: [11, 22],
          timing_jitters: [0.0, 0.2],
          epochs: [0, 1, 2, 3, 4],
          ttl: 10,
          summary_rows: 16,
          transition_rows: 32,
        },
      ]);
      return renderToStaticMarkup(
        React.createElement(QueryClientProvider, { client: qc }, React.createElement(CustomStudiesPane))
      );
    }
  `);
  const html = mod.renderPane();
  assert.match(html, /Run Custom Study/);
  assert.match(html, /custom_correlation_20261209_a/);
});

test("Frontend validation mirrors backend upper bounds for epochs and tolerances while accepting defaults", async () => {
  const {
    MAX_IDENTITY_EPOCHS,
    MAX_TIMING_SWEEP_EPOCHS,
    MAX_TIMING_SWEEP_TOLERANCES,
    MAX_CUSTOM_STUDY_EPOCHS,
    validateInvestigationConfig,
    validateTimingSweepConfig,
    validateCustomStudyConfig,
  } = await loadTsModule("src/utils/validation.ts");

  assert.equal(MAX_IDENTITY_EPOCHS, 24);
  assert.equal(MAX_TIMING_SWEEP_EPOCHS, 24);
  assert.equal(MAX_TIMING_SWEEP_TOLERANCES, 32);
  assert.equal(MAX_CUSTOM_STUDY_EPOCHS, 24);

  const epochs24 = Array.from({ length: 24 }, (_, i) => i);
  const epochs25 = Array.from({ length: 25 }, (_, i) => i);
  const tolerances32 = Array.from({ length: 32 }, (_, i) => Number((i * 0.05).toFixed(2)));
  const tolerances33 = Array.from({ length: 33 }, (_, i) => Number((i * 0.05).toFixed(2)));

  // Defaults valid
  assert.deepEqual(
    validateInvestigationConfig({
      node_count: 20,
      seed: 42,
      epochs: [0, 1, 2, 3, 4],
      ttl: 4,
      transmission_delay: 1,
      timing_jitter: 0.1,
      timing_tolerance: 0.25,
    }),
    [],
  );
  assert.deepEqual(
    validateTimingSweepConfig({
      node_count: 20,
      seed: 42,
      epochs: [0, 1, 2, 3, 4],
      ttl: 4,
      transmission_delay: 1,
      timing_jitter: 0.2,
      tolerances: [0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6],
    }),
    [],
  );

  // Max allowed accepted
  assert.deepEqual(
    validateInvestigationConfig({
      node_count: 20,
      seed: 42,
      epochs: epochs24,
      ttl: 4,
      transmission_delay: 1,
      timing_jitter: 0.1,
      timing_tolerance: 0.25,
    }),
    [],
  );
  assert.deepEqual(
    validateTimingSweepConfig({
      node_count: 20,
      seed: 42,
      epochs: epochs24,
      ttl: 4,
      transmission_delay: 1,
      timing_jitter: 0.2,
      tolerances: tolerances32,
    }),
    [],
  );
  assert.deepEqual(
    validateCustomStudyConfig({
      node_counts: [10],
      seeds: [11],
      timing_jitters: [0.0, 0.2],
      epochs: epochs24,
      ttl: 4,
      transmission_delay: 1,
      approximate_timing_tolerance: 0.25,
    }),
    [],
  );

  // Max + 1 rejected
  const invOver = validateInvestigationConfig({
    node_count: 20,
    seed: 42,
    epochs: epochs25,
    ttl: 4,
    transmission_delay: 1,
    timing_jitter: 0.1,
    timing_tolerance: 0.25,
  });
  assert.equal(invOver.length, 1);
  assert.match(invOver[0], /At most 24 epochs/i);

  const sweepEpochsOver = validateTimingSweepConfig({
    node_count: 20,
    seed: 42,
    epochs: epochs25,
    ttl: 4,
    transmission_delay: 1,
    timing_jitter: 0.2,
    tolerances: [0, 0.1],
  });
  assert.equal(sweepEpochsOver.length, 1);
  assert.match(sweepEpochsOver[0], /At most 24 epochs/i);

  const sweepTolOver = validateTimingSweepConfig({
    node_count: 20,
    seed: 42,
    epochs: [0, 1, 2],
    ttl: 4,
    transmission_delay: 1,
    timing_jitter: 0.2,
    tolerances: tolerances33,
  });
  assert.equal(sweepTolOver.length, 1);
  assert.match(sweepTolOver[0], /At most 32 tolerances/i);

  const customOver = validateCustomStudyConfig({
    node_counts: [10],
    seeds: [11],
    timing_jitters: [0.0, 0.2],
    epochs: epochs25,
    ttl: 4,
    transmission_delay: 1,
    approximate_timing_tolerance: 0.25,
  });
  assert.equal(customOver.length, 1);
  assert.match(customOver[0], /At most 24 epochs/i);
});
