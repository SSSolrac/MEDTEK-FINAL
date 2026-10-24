import assert from "node:assert/strict";
import test from "node:test";
import { createRequire } from "node:module";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";

const bundle = await build({
  stdin: {
    contents:
      'export { default as DataAssumptions } from "./src/pages/DataAssumptions.tsx"; export { assumptionsService } from "./src/services/api.ts";',
    resolveDir: process.cwd(),
    loader: "ts",
  },
  bundle: true,
  write: false,
  platform: "node",
  format: "cjs",
  packages: "external",
  define: {
    "import.meta.env": JSON.stringify({
      VITE_SIMULATION_API_URL: "https://dss.example.test/api",
    }),
  },
  plugins: [
    {
      name: "analysis-evidence",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "analysis",
          namespace: "test-context",
        }));
        builder.onLoad({ filter: /.*/, namespace: "test-context" }, () => ({
          contents: `export function useAnalysisContext() { return globalThis.__assumptionsContext; }
      export function useResource() { return globalThis.__assumptionsResource; }`,
          loader: "js",
        }));
      },
    },
  ],
});
const module = { exports: {} };
new Function("require", "exports", "module", bundle.outputFiles[0].text)(
  createRequire(import.meta.url),
  module.exports,
  module,
);
const { DataAssumptions, assumptionsService } = module.exports;
async function load(response = assumptionsResponse(), status = 200) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    assert.equal(
      url,
      "https://dss.example.test/api/assumptions?simulation_run_id=19",
    );
    assert.equal(init.method, "GET");
    return new Response(JSON.stringify(response), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await assumptionsService.get(19);
  } finally {
    globalThis.fetch = originalFetch;
  }
}
function render(data, context = {}, resource = {}, path = "/assumptions") {
  globalThis.__assumptionsContext = {
    comparison: { storedRun: { simulationRunId: 19 } },
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
    ...context,
  };
  globalThis.__assumptionsResource = {
    data,
    loading: false,
    error: "",
    retry() {},
    ...resource,
  };
  try {
    return renderToStaticMarkup(
      createElement(
        MemoryRouter,
        { initialEntries: [path] },
        createElement(DataAssumptions),
      ),
    );
  } finally {
    delete globalThis.__assumptionsContext;
    delete globalThis.__assumptionsResource;
  }
}

test("support call uses the DSS base and explicit run while preserving evidence and provisional distinctions", async () => {
  const original = assumptionsResponse();
  const snapshot = JSON.stringify(original);
  const adapted = await load(original);
  assert.equal(JSON.stringify(original), snapshot);
  assert.deepEqual(adapted.sources, original.sources);
  assert.deepEqual(adapted.networks, original.networks);
  assert.deepEqual(
    adapted.costEvidence.blockers,
    original.costEvidence.blockers,
  );
  assert.equal(
    adapted.assumptions.find((a) => a.id === "component").readiness,
    "PROVISIONAL",
  );
  assert.equal(
    adapted.assumptions.find((a) => a.id === "component").rawStatus,
    "READY_PROVISIONAL_MODEL",
  );
  assert.equal(
    adapted.assumptions.find((a) => a.id === "completion").value,
    null,
  );
});

const context = (patch = {}) => ({
  comparison: {
    storedRun: {
      simulationRunId: 19,
      forecastRunId: 7,
      horizonDays: 364,
      workloadHash: "recorded-workload",
      linkedForecast: { forecastRunId: 7 },
    },
    settings: {},
  },
  forecast: {
    data: {
      methodology: { initialTrainingWeeks: 104, validationHorizonWeeks: 13 },
    },
  },
  ...patch,
});
function withAllocation() {
  const data = assumptionsResponse();
  data.assumptions.push({
    id: "regional-allocation",
    parameter: "Regional demand methodology",
    value: "Historical regional-share allocation",
    group: "METHODOLOGY",
    scenario: null,
    sourceId: "stored",
    readiness: "READY",
    applied: null,
  });
  return data;
}
test("compact page combines linked runs and preserves actual forecast settings and network context", () => {
  const html = render(assumptionsResponse(), context());
  assert.equal((html.match(/<h2>/g) ?? []).length, 3);
  for (const text of [
    "Linked Runs",
    "Simulation 19 · Forecast 7",
    "104 weeks",
    "13 weeks",
    "Distribution Hubs",
    "TEST_HUB",
    "Manila and designated regional hubs.",
  ])
    assert.ok(html.includes(text), text);
  assert.doesNotMatch(
    html,
    /Readiness &amp; Assumptions|Stored-run status|Technical Details|<table|<details|Forecasted Sales Allocation|Inventory Replenishment:/,
  );
});
test("forecast-derived input requires explicit stored allocation and matching run linkage", () => {
  const data = withAllocation();
  assert.match(
    render(data, context()),
    /Simulation Input<\/dt><dd>Forecasted Sales Allocation/,
  );
  for (const change of [
    (d) => (d.sources[0].runBinding = false),
    (d) => (d.sources[0].evidenceScope = "CURRENT_CONFIGURATION"),
    (d) => (d.sources[0].availability = "UNAVAILABLE"),
    (d) => (d.context.forecastRunId = 8),
    (d) => (d.context.simulationRunId = 20),
    (d) => (d.assumptions.at(-1).readiness = "NOT_READY"),
    (d) => (d.assumptions.at(-1).value = null),
  ]) {
    const copy = structuredClone(data);
    change(copy);
    assert.doesNotMatch(render(copy, context()), /Forecasted Sales Allocation/);
  }
  const ctx = context();
  ctx.comparison.storedRun.workloadHash = null;
  assert.doesNotMatch(render(data, ctx), /Forecasted Sales Allocation/);
  ctx.comparison.storedRun.workloadHash = "stored";
  ctx.comparison.storedRun.linkedForecast.forecastRunId = 8;
  assert.doesNotMatch(render(data, ctx), /Forecasted Sales Allocation/);
});
test("only a stored, applied decentralized policy is displayed in readable language", () => {
  const data = assumptionsResponse();
  const policy = {
    id: "config:Decentralized:Inventory_Policy",
    parameter: "Inventory/replenishment policy",
    value: "MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE",
    group: "NETWORK_CONFIGURATION",
    scenario: "Decentralized",
    sourceId: "stored",
    readiness: "READY",
    applied: true,
  };
  data.assumptions.push(policy);
  assert.match(
    render(data, context()),
    /Inventory Replenishment: Monthly review, two-month target coverage/,
  );
  assert.doesNotMatch(render(data, context()), /\(s, S\)/);
  for (const patch of [
    { sourceId: "current" },
    { applied: null },
    { applied: false },
    { readiness: "PROVISIONAL" },
    { scenario: "Centralized" },
    { value: null },
    { value: "" },
  ]) {
    const copy = structuredClone(data);
    Object.assign(copy.assumptions.at(-1), patch);
    assert.doesNotMatch(render(copy, context()), /Inventory Replenishment:/);
  }
  policy.value = "Verified alternate policy";
  assert.match(
    render(data, context()),
    /Inventory Replenishment: Verified alternate policy/,
  );
});
test("missing and zero data stay distinct, and source values are not changed", () => {
  const data = withAllocation(),
    before = JSON.stringify(data),
    ctx = context();
  ctx.comparison.storedRun.horizonDays = 0;
  ctx.comparison.settings.replications = 0;
  assert.match(render(data, ctx), /0 days/);
  assert.match(render(data, ctx), /Replications<\/dt><dd>0/);
  ctx.forecast.data.methodology.initialTrainingWeeks = 91;
  assert.match(render(data, ctx), /91 weeks/);
  assert.equal(JSON.stringify(data), before);
  const html = render(null, context(), {
    error: "Network information unavailable",
  });
  assert.match(html, /Network information unavailable/);
  assert.match(html, /Not supplied/);
  assert.doesNotMatch(
    html,
    /Forecasted Sales Allocation|Inventory Replenishment:/,
  );
});
