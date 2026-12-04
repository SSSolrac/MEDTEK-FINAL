import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createRequire } from "node:module";
import { MemoryRouter } from "react-router-dom";

// Exercise the production adapter without a server, browser, or build outputs.
const bundle = await build({
  stdin: {
    contents: `export * from "./src/services/api.ts";
      export * from "./src/utils/storedRun.ts";
      export * from "./src/components/StoredSimulationDetails.tsx";`,
    resolveDir: process.cwd(),
    loader: "ts",
  },
  bundle: true,
  write: false,
  platform: "node",
  format: "esm",
  define: {
    "import.meta.env": JSON.stringify({
      VITE_SIMULATION_API_URL: "https://dss.example.test/api",
    }),
  },
});
const {
  simulationService,
  storedPeriod,
  storedSelectionWarning,
  StoredSimulationDetails,
  CostReadinessDetails,
} = await import(
  `data:text/javascript;base64,${Buffer.from(bundle.outputFiles[0].text).toString("base64")}`
);

const rawRun = {
  simulation_run_id: 12,
  forecast_run_id: 7,
  status: "READY",
  random_seed: 0,
  simulation_horizon_days: 364,
  workload_hash: "recorded-workload-hash",
  created_at: "2026-10-02T11:19:04",
  started_at: null,
  completed_at: null,
  linked_forecast: {
    forecast_run_id: 7,
    status: "READY",
    forecast_start_date: "2026-01-04",
    forecast_end_date: "2026-12-27",
    input_dataset_hash: null,
  },
  scenarios: [
    { scenario_result_id: 21, scenario: "CENTRALIZED", status: "READY" },
    { scenario_result_id: 22, scenario: "DECENTRALIZED", status: "READY" },
  ],
};

async function load({
  run = rawRun,
  statuses = ["READY", "READY"],
  costStatus = "READY",
  provisional = false,
} = {}) {
  const scenarios = ["CENTRALIZED", "DECENTRALIZED"];
  const responses = {
    "/api/simulation/runs/latest": run,
    [`/api/simulation/runs/${run.simulation_run_id}/kpis`]: {
      scenarios: scenarios.map((scenario, i) => ({
        scenario,
        kpis: [
          {
            code: "LEAD_TIME",
            name: "Lead Time",
            unit: "DAYS",
            value: i ? 4.5 : 9.5,
            status: statuses[i],
            calculation_basis: "Recorded KPI basis",
            notes: "Recorded KPI notes",
          },
        ],
      })),
    },
    [`/api/simulation/runs/${run.simulation_run_id}/costs`]: {
      scenarios: scenarios.map((scenario) => ({
        scenario,
        status: "READY",
        costs: [
          {
            code: "FACILITY_WAREHOUSE",
            name: "Facility cost",
            amount: 123.45,
            currency: "PHP",
            status: costStatus,
            provisional,
            cost_basis: "Recorded cost basis",
            blocker_message: "Recorded blocker",
            notes: "Recorded notes",
          },
          {
            code: "KNOWN_PROVISIONAL_SUBTOTAL",
            name: "Diagnostic subtotal",
            amount: 234.56,
            currency: "PHP",
            status: "PROVISIONAL",
            provisional: true,
            cost_basis: null,
            blocker_message: null,
            notes: "Diagnostic only; not final TLC",
          },
        ],
      })),
    },
    [`/api/simulation/runs/${run.simulation_run_id}/recommendation`]: {
      status: "NOT_READY",
      recommended_scenario: null,
      summary: "Stored recommendation unavailable",
      rationale: "Recorded rationale",
    },
  };
  const previousFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const path = new URL(url).pathname;
    assert.ok(path in responses, `Unexpected request: ${path}`);
    return new Response(JSON.stringify(responses[path]), {
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await simulationService.latest();
  } finally {
    globalThis.fetch = previousFetch;
  }
}

test("stored metadata, zero seed, and raw KPI values survive the adapter", async () => {
  const comparison = await load();
  assert.equal(comparison.forecast, null);
  assert.equal(comparison.storedRun.simulationRunId, 12);
  assert.equal(comparison.storedRun.forecastRunId, 7);
  assert.equal(comparison.storedRun.seed, 0);
  assert.equal(comparison.settings.seed, 0);
  assert.equal(comparison.storedRun.horizonDays, 364);
  assert.equal(comparison.storedRun.workloadHash, "recorded-workload-hash");
  assert.equal(comparison.createdAt, rawRun.created_at);
  assert.equal(comparison.storedRun.createdAt, rawRun.created_at);
  assert.equal(comparison.storedRun.completedAt, null);
  assert.equal(comparison.storedRun.linkedForecast.inputHash, null);
  assert.equal(comparison.storedRun.scenarios.length, 2);
  assert.equal(comparison.kpis[0].centralized, 9.5);
  assert.equal(comparison.kpis[0].decentralized, 4.5);
  assert.equal(
    comparison.kpis[0].evidence.Centralized.calculationBasis,
    "Recorded KPI basis",
  );
  assert.equal(comparison.recommendation.status, "NOT_READY");
  assert.equal(comparison.recommendation.scenario, null);
});

test("missing run metadata remains null rather than borrowing a forecast or inventing a timestamp", async () => {
  const comparison = await load({
    run: {
      ...rawRun,
      forecast_run_id: null,
      random_seed: null,
      simulation_horizon_days: null,
      workload_hash: null,
      created_at: null,
      linked_forecast: null,
    },
  });
  for (const key of [
    "forecastRunId",
    "seed",
    "horizonDays",
    "workloadHash",
    "createdAt",
    "startedAt",
    "completedAt",
    "linkedForecast",
  ]) {
    assert.equal(comparison.storedRun[key], null, key);
  }
  assert.equal(comparison.forecast, null);
  assert.equal(comparison.createdAt, null);
  assert.equal(comparison.settings.seed, undefined);
  assert.equal(storedPeriod(comparison.storedRun), "Not supplied");
});

test("READY_PROVISIONAL and provisional flags never become finalized cost values", async () => {
  for (const [costStatus, provisional] of [
    ["READY_PROVISIONAL_MONTHLY_BASELINE", false],
    ["PROVISIONAL_INCOMPLETE", true],
    ["READY", true],
  ]) {
    const comparison = await load({ costStatus, provisional });
    assert.equal(comparison.costs[0].Centralized, "NOT_READY");
    assert.equal(comparison.costEvidence[0].costs[0].status, "PROVISIONAL");
    assert.equal(comparison.costEvidence[0].costs[0].rawStatus, costStatus);
    assert.equal(comparison.costEvidence[0].costs[0].amount, 123.45);
  }
});

test("NOT_READY takes precedence over PROVISIONAL while individual KPI evidence survives", async () => {
  const provisional = await load({
    statuses: ["READY_PROVISIONAL_VALIDATION", "READY"],
  });
  assert.equal(provisional.kpis[0].status, "PROVISIONAL");
  assert.equal(provisional.kpis[0].centralized, 9.5);
  const blocked = await load({
    statuses: ["NOT_READY_SUPPORTING_ONLY", "PROVISIONAL_MODEL"],
  });
  assert.equal(blocked.kpis[0].status, "NOT_READY");
  assert.equal(blocked.kpis[0].evidence.Centralized.value, 9.5);
  assert.equal(blocked.kpis[0].evidence.Centralized.status, "NOT_READY");
  assert.equal(blocked.kpis[0].evidence.Decentralized.status, "PROVISIONAL");
});

test("all cost evidence including excluded diagnostic rows and blockers is preserved", async () => {
  const comparison = await load();
  assert.equal(comparison.costs.length, 1);
  assert.equal(comparison.costEvidence[0].costs.length, 2);
  const cost = comparison.costEvidence[0].costs[0];
  assert.equal(cost.blockerMessage, "Recorded blocker");
  assert.equal(cost.costBasis, "Recorded cost basis");
  assert.equal(cost.notes, "Recorded notes");
  const html = renderToStaticMarkup(
    createElement(CostReadinessDetails, { comparison }),
  );
  assert.match(html, /Recorded blocker/);
  assert.match(html, /Diagnostic only; not final TLC/);
});

test("filtered views, changed periods, and changed forecast runs only produce warnings", async () => {
  const { storedRun } = await load();
  const forecast = {
    id: "forecast-run-7:2026:All Products:All Regions",
    filters: {
      period: "2026",
      product: "All Products",
      region: "All Regions",
    },
  };
  const before = JSON.stringify(storedRun);
  assert.equal(storedSelectionWarning(forecast, storedRun), null);
  for (const selection of [
    { ...forecast, id: "forecast-run-8:2026:All Products:All Regions" },
    { ...forecast, filters: { ...forecast.filters, period: "2027" } },
    { ...forecast, filters: { ...forecast.filters, product: "P1" } },
    { ...forecast, filters: { ...forecast.filters, region: "NCR" } },
  ]) {
    assert.match(
      storedSelectionWarning(selection, storedRun),
      /has not been re-simulated/,
    );
    assert.equal(storedPeriod(storedRun), "2026-01-04 → 2026-12-27");
  }
  assert.equal(JSON.stringify(storedRun), before);
  assert.match(storedSelectionWarning(forecast, null), /not supplied/);
});

test("stored details label creation and missing completion separately", async () => {
  const { storedRun } = await load();
  const html = renderToStaticMarkup(
    createElement(StoredSimulationDetails, { run: storedRun }),
  );
  assert.match(html, /2026-01-04/);
  assert.match(html, /Random seed<\/dt><dd>0<\/dd>/);
  assert.match(html, /Created timestamp<\/dt><dd>2026-10-02T11:19:04/);
  assert.match(html, /Completed timestamp<\/dt><dd>Not supplied/);
  assert.match(html, /recorded-workload-hash/);
});

const require = createRequire(import.meta.url);
const pagesBundle = await build({
  stdin: {
    contents: `export { default as Simulation } from "./src/pages/Simulation.tsx";
      export { default as ScenarioComparison } from "./src/pages/ScenarioComparison.tsx";`,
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
      name: "page-test-context",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "analysis",
          namespace: "test-context",
        }));
        builder.onLoad({ filter: /.*/, namespace: "test-context" }, () => ({
          contents:
            "export function useAnalysisContext() { return globalThis.__medtekTestState; } export function useResource() { return { data: null, loading: false, error: '', retry() {} }; }",
          loader: "js",
        }));
      },
    },
  ],
});
const pagesModule = { exports: {} };
new Function("require", "exports", "module", pagesBundle.outputFiles[0].text)(
  require,
  pagesModule.exports,
  pagesModule,
);
const { Simulation, ScenarioComparison } = pagesModule.exports;

test("Simulation displays stored results even when the current forecast is unavailable", async () => {
  globalThis.__medtekTestState = {
    comparison: await load(),
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
    forecast: {
      data: null,
      loading: false,
      error: "Current forecast unavailable",
      retry() {},
    },
  };
  try {
    const html = renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(Simulation)),
    );
    assert.doesNotMatch(html, /Current forecast unavailable/);
    assert.match(html, /Simulation Overview/);
    assert.match(html, /2026-01-04/);
    assert.doesNotMatch(
      html,
      /Technical Details|Stored cost readiness and blockers/,
    );
  } finally {
    delete globalThis.__medtekTestState;
  }
});

test("Simulation keeps the stored period while comparison omits redundant metadata and selected forecast values", async () => {
  globalThis.__medtekTestState = {
    comparison: await load(),
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
    forecast: {
      loading: false,
      error: "",
      retry() {},
      data: {
        id: "forecast-run-8:2027:P1:NCR",
        filters: { period: "2027", product: "P1", region: "NCR" },
        demand: 9999999,
        simulationDemand: 8888888,
        simulationEligibleProducts: 1,
        products: 1,
        selectedModel: "SARIMA",
        methodology: {},
      },
    },
  };
  try {
    const simulation = renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(Simulation)),
    );
    const storedSection = simulation
      .split('<dl class="simulation-overview-grid">')[1]
      .split("</dl>")[0];
    assert.match(storedSection, /2026-01-04/);
    assert.doesNotMatch(storedSection, /2027/);
    assert.doesNotMatch(simulation, /Current forecast selection:/);
    const comparison = renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(ScenarioComparison)),
    );
    assert.match(comparison, /Scenario legend/);
    assert.doesNotMatch(
      comparison,
      /2027|Random seed|Stored simulation metadata/,
    );
    assert.doesNotMatch(comparison, /9,999,999/);
  } finally {
    delete globalThis.__medtekTestState;
  }
});

test("failed recommendation or cost/KPI requests preserve independently available stored evidence", async () => {
  const { decisionResponses } = await import("./fixtures/decision-support.mjs");
  for (const failed of ["recommendation", "costs", "kpis"]) {
    const responses = decisionResponses();
    const original = globalThis.fetch;
    globalThis.fetch = async (url) => {
      const path = new URL(url).pathname;
      return new Response(
        JSON.stringify(
          path.endsWith(`/${failed}`)
            ? { detail: `${failed} unavailable` }
            : responses[path],
        ),
        {
          status: path.endsWith(`/${failed}`) ? 404 : 200,
          headers: { "Content-Type": "application/json" },
        },
      );
    };
    try {
      const c = await simulationService.latest();
      assert.equal(c.storedRun.simulationRunId, 19);
      assert.equal(c.loadErrors[failed], `${failed} unavailable`);
      assert.equal(c.kpis.length > 0, failed !== "kpis");
      assert.equal(c.costEvidence.length > 0, failed !== "costs");
      assert.equal(c.recommendation !== null, failed !== "recommendation");
    } finally {
      globalThis.fetch = original;
    }
  }
});

test("an absent scenario preserves the available KPI and cost records without manufacturing the missing scenario", async () => {
  const { decisionResponses } = await import("./fixtures/decision-support.mjs");
  const responses = decisionResponses();
  responses["/api/simulation/runs/19/kpis"].scenarios = responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios.slice(0, 1);
  responses["/api/simulation/runs/19/costs"].scenarios = responses[
    "/api/simulation/runs/19/costs"
  ].scenarios.slice(0, 1);
  const before = JSON.stringify(responses);
  const original = globalThis.fetch;
  globalThis.fetch = async (url) =>
    new Response(JSON.stringify(responses[new URL(url).pathname]), {
      headers: { "Content-Type": "application/json" },
    });
  try {
    const c = await simulationService.latest();
    assert.equal(c.kpis.find((k) => k.key === "leadTime").centralized, 17.3);
    assert.equal(
      c.kpis.find((k) => k.key === "leadTime").decentralized,
      "NOT_READY",
    );
    assert.equal(
      c.kpis.find((k) => k.key === "leadTime").evidence.Decentralized,
      null,
    );
    assert.equal(c.costEvidence.length, 1);
    assert.equal(c.costEvidence[0].scenario, "Centralized");
    assert.equal(c.costs[0].Decentralized, "NOT_READY");
    assert.equal(JSON.stringify(responses), before);
  } finally {
    globalThis.fetch = original;
  }
});
