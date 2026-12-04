import assert from "node:assert/strict";
import test from "node:test";
import { createRequire } from "node:module";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { weightedResponses } from "./fixtures/weighted-evaluation.mjs";

const bundle = await build({
  stdin: {
    contents: `export * from "./src/services/api.ts"; export * from "./src/utils/recommendation.ts"; export * from "./src/utils/report.ts"; export {default as DecisionSupport} from "./src/pages/DecisionSupport.tsx"; export {default as Overview} from "./src/pages/Overview.tsx";`,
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
      name: "weighted-analysis",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "analysis",
          namespace: "weighted-test",
        }));
        builder.onLoad({ filter: /.*/, namespace: "weighted-test" }, () => ({
          contents: `export function useAnalysisContext(){return globalThis.__weightedState;} export function useResource(fetcher){return {data:fetcher.toString().includes("exploratory") ? null : globalThis.__weightedState.comparison.recommendation,loading:false,error:"",retry(){}};}`,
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
  buildEvaluation,
  finalRecommendationReadiness,
  buildReport,
  DecisionSupport,
  Overview,
} = module.exports;
async function load(responses, failed = false) {
  const old = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const path = new URL(url).pathname;
    if (failed && path.endsWith("/evaluation"))
      return new Response(
        JSON.stringify({ detail: "Evaluation unavailable" }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    return new Response(JSON.stringify(responses[path] ?? null), {
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await simulationService.latest();
  } finally {
    globalThis.fetch = old;
  }
}
function render(component, comparison) {
  globalThis.__weightedState = {
    comparison,
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
    forecast: { loading: false, error: "", data: null },
  };
  try {
    return renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(component)),
    );
  } finally {
    delete globalThis.__weightedState;
  }
}
const section = (html, title) =>
  html.split(`<h2>${title}</h2>`)[1].split(/<h2>/)[0];

test("production-style NOT_READY preserves metadata, nulls and diagnostic winners", async () => {
  const responses = weightedResponses(),
    before = JSON.stringify(responses),
    c = await load(responses);
  assert.equal(c.evaluation.evaluationStatus, "NOT_READY");
  assert.equal(c.evaluation.scoringRuleVersion, "MANUSCRIPT_WEIGHTED_V1");
  assert.equal(c.evaluation.scoringRuleHash, "test-rule-hash");
  assert.equal(c.evaluation.centralizedScore, null);
  assert.equal(c.evaluation.scoreDifference, null);
  assert.equal(c.recommendation.costWinner, "Decentralized");
  assert.equal(c.recommendation.serviceWinner, "Decentralized");
  assert.equal(finalRecommendationReadiness(c).ready, false);
  assert.equal(JSON.stringify(responses), before);
});
test("READY backend scores are displayed exactly rather than recomputed", async () => {
  const c = await load(weightedResponses({ ready: true }));
  assert.equal(c.evaluation.centralizedScore, 72.45);
  assert.equal(c.evaluation.decentralizedScore, 88.91);
  assert.equal(c.evaluation.scoreDifference, 16.46);
  assert.equal(c.evaluation.scenarios[0].items[0].normalizedScore, 84.27);
  assert.equal(c.evaluation.scenarios[0].items[0].weightedContribution, 3.21);
  const html = render(DecisionSupport, c);
  assert.match(html, /72\.45/);
  assert.match(html, /88\.91/);
  assert.doesNotMatch(html, /84\.27/);
  assert.match(html, /Final cost–service evaluation unavailable/);
  assert.match(html, /Decentralized Recommended/);
});
test("evaluation 404 preserves KPI cost metadata and recommendation evidence", async () => {
  const c = await load(weightedResponses(), true);
  assert.equal(c.evaluation, null);
  assert.match(c.loadErrors.evaluation, /unavailable/);
  assert.ok(c.kpis.length);
  assert.ok(c.costEvidence.length);
  assert.equal(c.storedRun.simulationRunId, 19);
  assert.ok(c.recommendation);
  const html = render(DecisionSupport, c);
  assert.match(html, /Service Performance Summary/);
  assert.match(html, /Cost–Service Evaluation/);
  assert.match(html, /Final cost–service evaluation unavailable/);
  assert.equal(finalRecommendationReadiness(c).ready, false);
});
test("missing RU retains backend 5% weight and remains unavailable", async () => {
  const c = await load(weightedResponses());
  const ru = c.evaluation.scenarios[0].items.find(
    (x) => x.code === "RESOURCE_UTILIZATION",
  );
  assert.equal(ru.weight, 5);
  assert.equal(ru.rawValue, null);
  assert.equal(ru.weightedContribution, null);
  const html = render(DecisionSupport, c);
  const dashboard = html.split(
    '<details class="card decision-evaluation-details">',
  )[0];
  assert.match(dashboard, /Resource Utilization: 5%/);
  assert.match(
    section(html, "Cost–Service Evaluation"),
    /Final cost–service evaluation unavailable/,
  );
  assert.doesNotMatch(html, /<tr|<table|<details/);
  assert.match(section(html, "Evidence scope"), /Strict operating recommendation: NOT_READY/);
});
test("comparable cost cannot substitute for strict TLC weighted evidence", async () => {
  const responses = weightedResponses();
  responses["/api/simulation/runs/19/costs"].scenarios[0].costs.push({
    code: "SCENARIO_COMPARABLE_LOGISTICS_COST",
    name: "Comparable Cost",
    amount: 9999,
    status: "PROVISIONAL",
    currency: "PHP",
    provisional: true,
  });
  const c = await load(responses);
  const tlc = c.evaluation.scenarios[0].items.find(
    (x) => x.code === "TOTAL_LOGISTICS_COST",
  );
  assert.equal(tlc.rawValue, null);
  assert.equal(tlc.normalizedScore, null);
  assert.equal(tlc.weight, 30);
  assert.doesNotMatch(
    section(render(DecisionSupport, c), "Cost–Service Evaluation"),
    /9,999/,
  );
});
test("NOT_READY evaluation with a diagnostic selected scenario never becomes final", async () => {
  const responses = weightedResponses({ selected: "DECENTRALIZED" });
  responses["/api/simulation/runs/19/recommendation"].status = "READY";
  const c = await load(responses);
  assert.equal(finalRecommendationReadiness(c).scenario, null);
  const header = section(render(DecisionSupport, c), "Decision Summary");
  assert.doesNotMatch(
    header,
    /Decentralized Recommended|Best-Performing Evaluated/,
  );
  assert.match(buildReport(c).csv, /"Final recommendation",""/);
});
test("READY evaluation requires explicitly READY backend recommendation", async () => {
  for (const selected of [null, "DECENTRALIZED"]) {
    const responses = weightedResponses({ ready: true, selected });
    const c = await load(responses);
    assert.equal(finalRecommendationReadiness(c).ready, selected !== null);
  }
  const responses = weightedResponses({ ready: true });
  responses["/api/simulation/runs/19/recommendation"].status = "PROVISIONAL";
  assert.equal(
    finalRecommendationReadiness(await load(responses)).ready,
    false,
  );
});
test("Overview Decision Support and CSV share authoritative READY gate", async () => {
  for (const ready of [false, true]) {
    const c = await load(weightedResponses({ ready }));
    const overview = render(Overview, c),
      decision = section(render(DecisionSupport, c), "Decision Summary"),
      csv = buildReport(c).csv;
    if (ready) {
      assert.match(overview, /Final recommendation: Decentralized/);
      assert.match(decision, /Decentralized Recommended/);
      assert.match(csv, /"Final recommendation","Decentralized"/);
    } else {
      assert.doesNotMatch(overview, /Final recommendation: Decentralized/);
      assert.match(decision, /Final recommendation unavailable/);
      assert.match(csv, /"Final recommendation",""/);
    }
    assert.match(csv, /"WEIGHTED EVALUATION"/);
    assert.match(csv, /"WEIGHTED KPI ITEMS"/);
  }
});
test("null and invalid numerical fields never coerce to zero", () => {
  const response = weightedResponses()["/api/simulation/runs/19/evaluation"];
  response.centralized_score = "72.45";
  response.decentralized_score = Infinity;
  const result = buildEvaluation(response);
  assert.equal(result.centralizedScore, null);
  assert.equal(result.decentralizedScore, null);
  assert.equal(result.scenarios[0].items[0].weightedContribution, null);
  response.centralized_score = 0;
  assert.equal(buildEvaluation(response).centralizedScore, 0);
});
test("partial scenario evaluation preserves raw evidence without inferring the missing peer", async () => {
  const responses = weightedResponses();
  responses["/api/simulation/runs/19/evaluation"].scenarios = responses[
    "/api/simulation/runs/19/evaluation"
  ].scenarios.slice(0, 1);
  const c = await load(responses);
  assert.equal(c.evaluation.scenarios.length, 1);
  assert.match(
    render(DecisionSupport, c),
    /Final cost–service evaluation unavailable/,
  );
  assert.equal(c.evaluation.scenarios[0].items[0].code, "TOTAL_LOGISTICS_COST");
  assert.equal(c.evaluation.decentralizedScore, null);
});
test("conflicting rule versions or recommendation evaluation status withhold final decision", async () => {
  const responses = weightedResponses({ ready: true });
  responses["/api/simulation/runs/19/recommendation"].scoring_rule_version =
    "OTHER_RULE";
  assert.equal(
    finalRecommendationReadiness(await load(responses)).ready,
    false,
  );
});
