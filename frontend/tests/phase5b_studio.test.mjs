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

test("paginateRows supports full dataset navigation beyond 300 rows and clamps safely", async () => {
  const { paginateRows } = await loadTsModule("src/utils/workspaceHelpers.ts");

  const dataset = Array.from({ length: 6720 }, (_, i) => ({ id: i + 1 }));
  const page1 = paginateRows(dataset, 1, 50);
  assert.equal(page1.totalRows, 6720);
  assert.equal(page1.totalPages, 135);
  assert.equal(page1.safePage, 1);
  assert.equal(page1.startRowDisplay, 1);
  assert.equal(page1.endRowDisplay, 50);
  assert.equal(page1.pageRows[0].id, 1);

  // Access rows well past legacy 300-row cap
  const page10 = paginateRows(dataset, 10, 50);
  assert.equal(page10.startRowDisplay, 451);
  assert.equal(page10.endRowDisplay, 500);
  assert.equal(page10.pageRows[0].id, 451);

  // Clamp out-of-range page numbers cleanly
  const clampedHigh = paginateRows(dataset, 999, 50);
  assert.equal(clampedHigh.safePage, 135);
  assert.equal(clampedHigh.endRowDisplay, 6720);

  const clampedLow = paginateRows(dataset, -3, 50);
  assert.equal(clampedLow.safePage, 1);

  // Empty array handling
  const empty = paginateRows([], 1, 50);
  assert.equal(empty.totalRows, 0);
  assert.equal(empty.totalPages, 1);
  assert.equal(empty.startRowDisplay, 0);
  assert.equal(empty.endRowDisplay, 0);
  assert.deepEqual(empty.pageRows, []);
});

test("shouldShowChartXLabel, buildNumericHistogram, and formatMetric4 handle edge cases", async () => {
  const {
    shouldShowChartXLabel,
    buildNumericHistogram,
    formatMetric4,
    STUDIO_CHART_COLORS,
  } = await loadTsModule("src/utils/workspaceHelpers.ts");

  assert.equal(STUDIO_CHART_COLORS.blue, "#356AE6");
  assert.equal(STUDIO_CHART_COLORS.teal, "#168B83");
  assert.equal(formatMetric4(0.123456), "0.1235");
  assert.equal(formatMetric4(null), "N/A");
  assert.equal(formatMetric4(Number.NaN), "N/A");

  // Always preserve first and last ticks on dense series
  assert.equal(shouldShowChartXLabel(0, 20, 7), true);
  assert.equal(shouldShowChartXLabel(19, 20, 7), true);
  const shown = Array.from({ length: 20 }, (_, i) => shouldShowChartXLabel(i, 20, 7)).filter(Boolean);
  assert.ok(shown.length <= 8);

  // Single-burst Δt = 0.0 zero-span case
  const singleBin = buildNumericHistogram([0, 0, 0, 0], 6);
  assert.deepEqual(singleBin, [{ label: "0.00", count: 4 }]);

  assert.deepEqual(buildNumericHistogram([], 6), []);
  const multi = buildNumericHistogram([1, 2, 3, 4, 5, 6], 3);
  assert.equal(multi.length, 3);
  assert.equal(multi.reduce((a, b) => a + b.count, 0), 6);
});

test("ResearchCharts renders accessible empty states and Light Studio colors", async () => {
  // Load ReactDOMServer + ResearchCharts together cleanly via esbuild virtual entry
  const bundleCode = await esbuild.build({
    stdin: {
      contents: `
        import React from "react";
        import { renderToStaticMarkup } from "react-dom/server";
        import { GroupedBarChart, MultiLineChart } from "./src/components/charts/ResearchCharts.tsx";
        export function renderEmptyBar() {
          return renderToStaticMarkup(
            React.createElement(GroupedBarChart, { title: "Empty Bar", items: [] })
          );
        }
        export function renderEmptyLine() {
          return renderToStaticMarkup(
            React.createElement(MultiLineChart, { title: "Empty Line", series: [] })
          );
        }
        export function renderFilledCharts() {
          const barHtml = renderToStaticMarkup(
            React.createElement(GroupedBarChart, {
              title: "Attack F1",
              items: [{ label: "B3", values: [{ key: "d", label: "Direct", value: 0.0, color: "#D34C55" }] }]
            })
          );
          const lineHtml = renderToStaticMarkup(
            React.createElement(MultiLineChart, {
              title: "Tolerance Sweep",
              series: [{ key: "s1", label: "B3 Approx", color: "#168B83", dashed: true, points: [{ x: 0, y: 0.9 }, { x: 0.4, y: 1.0 }] }],
              xAxisLabel: "Tolerance δ"
            })
          );
          return { barHtml, lineHtml };
        }
      `,
      resolveDir: frontendRoot,
      loader: "ts",
    },
    bundle: true,
    write: false,
    format: "cjs",
    platform: "node",
  });
  const cjsMod = { exports: {} };
  const runner = new Function("exports", "require", "module", bundleCode.outputFiles[0].text);
  runner(cjsMod.exports, require, cjsMod);
  const mod = cjsMod.exports;

  const emptyBar = mod.renderEmptyBar();
  assert.match(emptyBar, /wb-chart-empty/);
  assert.match(emptyBar, /role="status"/);

  const emptyLine = mod.renderEmptyLine();
  assert.match(emptyLine, /wb-chart-empty/);
  assert.match(emptyLine, /role="status"/);

  const { barHtml, lineHtml } = mod.renderFilledCharts();
  assert.match(barHtml, /#E2E8F0/);
  assert.doesNotMatch(barHtml, /#252b36|#9aa3b2|#0e1014/i);
  assert.match(barHtml, /tabindex="0"/i);
  assert.match(lineHtml, /wb-legend-line is-dashed/);
  assert.doesNotMatch(lineHtml, /#252b36|#9aa3b2|#0e1014/i);
});

test("Experiments & Timing workspaces have Light Research Studio markup and no MATLAB badge or silent truncation", () => {
  const filesToCheck = [
    "src/components/workspaces/experiments/ExperimentManagerWorkspace.tsx",
    "src/components/workspaces/experiments/ScenarioComparisonPane.tsx",
    "src/components/workspaces/experiments/ParameterSweepPane.tsx",
    "src/components/workspaces/experiments/Stage4GalleryPane.tsx",
    "src/components/workspaces/experiments/CustomStudiesPane.tsx",
    "src/components/workspaces/timing/TimingDataWorkspace.tsx",
    "src/components/workspaces/timing/DataExplorerPane.tsx",
    "src/components/workspaces/timing/TimingSweepPane.tsx",
    "src/components/workspaces/timing/TimingTelemetryPane.tsx",
    "src/components/charts/ResearchCharts.tsx",
  ];

  const legacyPattern = /#9aa3b2|#e08787|#282e3a|#5b82a6|#4a9a7e|#b85c5c|#c7934b|#707989|MATLAB/i;
  for (const rel of filesToCheck) {
    const text = fs.readFileSync(path.join(frontendRoot, rel), "utf-8");
    assert.equal(
      legacyPattern.test(text),
      false,
      `Legacy color or MATLAB branding still present in ${rel}`,
    );
  }

  const explorerSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/timing/DataExplorerPane.tsx"),
    "utf-8",
  );
  assert.equal(explorerSrc.includes(".slice(0, 300)"), false, "DataExplorerPane must paginate instead of slicing 300 rows");
  assert.match(explorerSrc, /paginateRows/);
  assert.match(explorerSrc, /aria-label="First page"/);
  assert.match(explorerSrc, /aria-label="Last page"/);

  const customSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/experiments/CustomStudiesPane.tsx"),
    "utf-8",
  );
  assert.equal(customSrc.includes(".slice(0, 300)"), false, "CustomStudiesPane must paginate transitions");
  assert.match(customSrc, /MAX_GRID_STEPS\s*=\s*60/);
  assert.match(customSrc, /aria-live="polite"/);

  const telemetrySrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/timing/TimingTelemetryPane.tsx"),
    "utf-8",
  );
  assert.equal(telemetrySrc.includes(".slice(0, 200)"), false, "TimingTelemetryPane must paginate signatures");
  assert.match(telemetrySrc, /paginateRows/);

  const expMgrSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/workspaces/experiments/ExperimentManagerWorkspace.tsx"),
    "utf-8",
  );
  assert.match(expMgrSrc, /role="tablist"/);
  assert.match(expMgrSrc, /role="tab"/);
  assert.match(expMgrSrc, /Research Suite/);
});
