import assert from "node:assert/strict";
import test from "node:test";
import { createRequire } from "node:module";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { decisionResponses } from "./fixtures/decision-support.mjs";

const bundle = await build({
  stdin: {
    contents:
      'export { default as DecisionSupport } from "./src/pages/DecisionSupport.tsx"; export { simulationService } from "./src/services/api.ts"; export * from "./src/utils/recommendation.ts";',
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
      name: "stored-analysis-context",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "analysis",
          namespace: "test-context",
        }));
        builder.onLoad({ filter: /.*/, namespace: "test-context" }, () => ({
          contents: `export function useAnalysisContext() { return globalThis.__decisionTestState; }
        export function useResource(fetcher) { if (fetcher.toString().includes("exploratory")) return {data:null,loading:false,error:"",retry(){}}; return globalThis.__decisionResource ?? { data: globalThis.__decisionTestState.comparison.recommendation, loading: false, error: "", retry() {} }; }`,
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
const {
  simulationService,
  DecisionSupport,
  backendRecommendationState,
  manuscriptWeights,
  recommendationBlockers,
} = module.exports;

async function load(responses = decisionResponses()) {
  const previous = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    assert.equal(init.method, "GET");
    const path = new URL(url).pathname;
    assert.ok(Object.hasOwn(responses, path), `Unexpected endpoint: ${path}`);
    return new Response(JSON.stringify(responses[path]), {
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await simulationService.latest();
  } finally {
    globalThis.fetch = previous;
  }
}
function render(comparison, resource) {
  globalThis.__decisionTestState = {
    comparison,
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
  };
  globalThis.__decisionResource = resource;
  try {
    return renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(DecisionSupport)),
    );
  } finally {
    delete globalThis.__decisionTestState;
    delete globalThis.__decisionResource;
  }
}
const section = (html, heading) =>
  html.split(`<h2>${heading}</h2>`)[1].split(/<h2>/)[0];

test("adapter preserves recommendation fields, nulls, raw statuses, cost blockers and KPI notes", async () => {
  const responses = decisionResponses();
  const original = JSON.stringify(responses);
  const comparison = await load(responses);
  const recommendation = comparison.recommendation;
  assert.equal(comparison.forecast, null);
  assert.equal(recommendation.status, "NOT_READY");
  assert.equal(recommendation.rawStatus, "NOT_READY");
  assert.equal(recommendation.scenario, null);
  assert.equal(recommendation.serviceWinner, null);
  assert.equal(recommendation.costWinner, null);
  assert.equal(recommendation.serviceComparisonStatus, "PROVISIONAL");
  assert.equal(recommendation.costComparisonStatus, "NOT_READY");
  assert.equal(
    recommendation.summary,
    responses["/api/simulation/runs/19/recommendation"].summary,
  );
  assert.equal(
    recommendation.rationale,
    responses["/api/simulation/runs/19/recommendation"].rationale,
  );
  assert.equal(recommendation.tradeoff, null);
  assert.deepEqual(recommendation.basis, []);
  for (const [i, evidence] of comparison.costEvidence.entries()) {
    const raw = responses["/api/simulation/runs/19/costs"].scenarios[i].costs;
    for (const [j, cost] of evidence.costs.entries()) {
      assert.equal(cost.amount, raw[j].amount);
      assert.equal(cost.blockerMessage, raw[j].blocker_message);
      assert.equal(cost.notes, raw[j].notes);
      assert.equal(cost.rawStatus, raw[j].status);
    }
    assert.equal(evidence.costs[1].status, "PROVISIONAL");
    assert.equal(evidence.costs[2].status, "PROVISIONAL");
  }
  assert.equal(
    comparison.kpis[0].evidence.Centralized.calculationBasis,
    "LEAD_TIME stored definition",
  );
  assert.equal(
    comparison.kpis[0].evidence.Centralized.notes,
    "LEAD_TIME stored notes",
  );
  assert.equal(JSON.stringify(responses), original);
});

test("stored Decision Support retains evidence scope and concise sections", async () => {
  const responses = decisionResponses();
  const comparison = await load(responses);
  const before = JSON.stringify(comparison);
  const html = render(comparison);
  assert.deepEqual(
    Array.from(html.matchAll(/<h2>(.*?)<\/h2>/g), (match) => match[1]),
    [
      "Decision Summary",
      "Evidence scope",
      "Overall Weighted Scores",
      "Service Performance Summary",
      "KPI Weight Distribution",
      "Cost–Service Evaluation",
    ],
  );
  assert.match(html, /Final recommendation unavailable/);
  assert.match(html, /Final cost–service evaluation unavailable/);
  assert.match(html, /Not Available/);
  assert.doesNotMatch(
    html,
    /<table|<details|<dialog|NOT_CONFIGURED|Evaluation Details|readiness-blockers|LEAD_TIME stored definition|READY_PROVISIONAL_CUSTOMER_MODEL|resource-capacity denominator/,
  );
  assert.match(section(html, "Evidence scope"), /Strict operating recommendation: NOT_READY/);
  assert.ok(
    !html.includes(
      responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0]
        .blocker_message,
    ),
  );
  assert.match(section(html, "Service Performance Summary"), /17\.30 days/);
  assert.match(section(html, "Service Performance Summary"), /91\.30%/);
  assert.equal(JSON.stringify(comparison), before);
});

test("service values and per-metric comparisons respond to changed runtime API values", async () => {
  const first = render(
    await load(decisionResponses({ leadTime: [2.6, 32.8] })),
  );
  const second = render(
    await load(decisionResponses({ leadTime: [43.9, 1.2] })),
  );
  assert.match(first, /2\.60 days/);
  assert.match(first, /32\.80 days/);
  assert.match(first, /Decentralized:/);
  assert.match(second, /43\.90 days/);
  assert.match(second, /1\.20 days/);
  assert.doesNotMatch(second, /32\.80 days|2\.60 days/);
  assert.doesNotMatch(
    first + second,
    /9\.821904|4\.411429|79\.163278|87\.398705/,
  );
});

test("READY_PROVISIONAL statuses stay provisional and never yield final recommendations", async () => {
  const responses = decisionResponses({
    serviceStatus: "READY_PROVISIONAL_SERVICE_REVIEW",
    recommendationStatus: "READY_PROVISIONAL_REVIEW",
    recommendedScenario: "DECENTRALIZED",
  });
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis[0].status =
    "READY_PROVISIONAL_KPI_REVIEW";
  const comparison = await load(responses);
  assert.equal(comparison.recommendation.status, "PROVISIONAL");
  assert.equal(
    comparison.recommendation.serviceComparisonStatus,
    "PROVISIONAL",
  );
  assert.equal(
    comparison.recommendation.rawServiceComparisonStatus,
    "READY_PROVISIONAL_SERVICE_REVIEW",
  );
  assert.equal(comparison.kpis[0].status, "PROVISIONAL");
  const html = render(comparison);
  assert.match(html, /Final recommendation unavailable/);
  assert.doesNotMatch(html, /PROVISIONAL|READY_PROVISIONAL_KPI_REVIEW/);
  assert.doesNotMatch(html, /Stored cost-service recommendation:/);
  assert.doesNotMatch(
    section(html, "Service Performance Summary"),
    /17\.3 days/,
  );
});

test("even a READY recommendation cannot show a final winner while TLC is unresolved", async () => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "READY",
    recommendedScenario: "DECENTRALIZED",
  });
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  const html = render(await load(responses));
  assert.match(
    section(html, "Decision Summary"),
    /Final recommendation unavailable/,
  );
  assert.doesNotMatch(html, /Stored cost-service recommendation:/);
});

test("missing recommendation fields remain absent; supplied tradeoff/basis and winners survive", async () => {
  const responses = decisionResponses();
  responses["/api/simulation/runs/19/recommendation"] = {};
  const missing = (await load(responses)).recommendation;
  for (const field of [
    "rawStatus",
    "rawServiceComparisonStatus",
    "rawCostComparisonStatus",
    "scenario",
    "summary",
    "rationale",
    "tradeoff",
    "serviceWinner",
    "costWinner",
  ])
    assert.equal(missing[field], null);
  assert.equal(missing.serviceComparisonStatus, "NOT_READY");
  const raw = {
    ...decisionResponses()["/api/simulation/runs/19/recommendation"],
    service_winner: "CENTRALIZED",
    cost_winner: "DECENTRALIZED",
    tradeoff: "Exact supplied tradeoff",
    basis: ["Exact supplied basis"],
  };
  responses["/api/simulation/runs/19/recommendation"] = raw;
  const supplied = (await load(responses)).recommendation;
  assert.equal(supplied.serviceWinner, "Centralized");
  assert.equal(supplied.costWinner, "Decentralized");
  assert.equal(supplied.tradeoff, raw.tradeoff);
  assert.deepEqual(supplied.basis, raw.basis);
});

test("recommendation request errors do not hide stored service, cost or resource evidence", async () => {
  const comparison = await load();
  comparison.recommendation = null;
  const html = render(comparison, {
    loading: false,
    error: "Recommendation unavailable",
    retry() {},
  });
  assert.match(html, /Final recommendation unavailable/);
  assert.match(html, /17\.30 days/);
  assert.doesNotMatch(html, /Supplier → Manila transport unresolved/);
  assert.doesNotMatch(html, /No defensible resource-capacity denominator/);
});

test("one missing scenario does not hide the other stored READY value or invent a comparison", async () => {
  const responses = decisionResponses();
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis.shift();
  const comparison = await load(responses);
  const kpi = comparison.kpis.find((entry) => entry.key === "leadTime");
  assert.equal(kpi.status, "NOT_READY");
  assert.equal(kpi.evidence.Centralized, null);
  assert.equal(kpi.evidence.Decentralized.value, 7.7);
  const html = render(comparison);
  const row = section(html, "Service Performance Summary")
    .split('aria-label="Delivery Lead Time"')[1]
    .split("</article>")[0];
  assert.match(row, /7\.70 days/);
  assert.match(row, /Not Available/);
  assert.doesNotMatch(row, /class="decision-caption"/);
});

test("manuscript weights are reference criteria and backend states are mapped without inventing a winner", () => {
  assert.deepEqual(
    manuscriptWeights.map((item) => item.weight),
    [30, 20, 15, 15, 10, 5, 5],
  );
  const rec = {
    status: "READY",
    costComparisonStatus: "READY",
    serviceComparisonStatus: "READY",
    scenario: "Centralized",
  };
  assert.equal(
    backendRecommendationState(rec),
    "Diagnostic selection: Centralized",
  );
  assert.equal(
    backendRecommendationState({ ...rec, scenario: "Decentralized" }),
    "Diagnostic selection: Decentralized",
  );
  assert.equal(
    backendRecommendationState({
      ...rec,
      status: "PROVISIONAL",
      scenario: null,
    }),
    "Comparable / Inconclusive",
  );
  assert.equal(
    backendRecommendationState({ ...rec, costComparisonStatus: "NOT_READY" }),
    "Not Ready / Insufficient Evidence",
  );
});

test("a READY backend cost-service selection is withheld when manuscript scoring is not exposed, even with complete KPIs", async () => {
  for (const chosen of ["CENTRALIZED", "DECENTRALIZED"]) {
    const responses = decisionResponses({
      serviceStatus: "READY",
      recommendationStatus: "READY",
      recommendedScenario: chosen,
    });
    const rec = responses["/api/simulation/runs/19/recommendation"];
    rec.cost_comparison_status = "READY";
    rec.summary = `${chosen} is recommended under modeled conditions.`;
    responses["/api/simulation/runs/19/kpis"].scenarios.forEach(
      (scenario, i) => {
        for (const kpi of scenario.kpis) {
          kpi.status = "READY";
          if (kpi.code === "TOTAL_LOGISTICS_COST") kpi.value = i ? 1200 : 1000;
          if (kpi.code === "RESOURCE_UTILIZATION") kpi.value = i ? 75 : 65;
        }
      },
    );
    responses["/api/simulation/runs/19/costs"].scenarios.forEach(
      (scenario, i) => {
        Object.assign(scenario.costs[0], {
          status: "READY",
          amount: i ? 1200 : 1000,
          provisional: false,
        });
      },
    );
    const c = await load(responses);
    const snapshot = JSON.stringify(c);
    assert.equal(recommendationBlockers(c, c.recommendation).length, 1);
    const html = render(c);
    const header = section(html, "Decision Summary");
    assert.match(header, /Final recommendation unavailable/);
    assert.doesNotMatch(html, /Withheld — insufficient evidence/);
    assert.doesNotMatch(
      header,
      /Best-Performing Evaluated Configuration|is recommended under/,
    );
    assert.doesNotMatch(html, /₱1,000/);
    assert.doesNotMatch(html, /₱1,200/);
    assert.match(html, /29\.60 percentage points/);
    assert.doesNotMatch(
      html,
      /Reference weights · Not applied to final scoring/,
    );
    assert.equal(JSON.stringify(c), snapshot);
  }
});

test("backend inconclusive comparisons remain distinct from missing weighted scoring", async () => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "PROVISIONAL",
  });
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  const html = render(await load(responses));
  assert.doesNotMatch(html, /Backend cost–service result/);
  assert.doesNotMatch(html, /Comparable \/ Inconclusive/);
  assert.match(html, /Final recommendation unavailable/);
  assert.match(html, /Final cost–service evaluation unavailable/);
});
