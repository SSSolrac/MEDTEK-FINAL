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
function render(data, context = {}, resource = {}) {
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
      createElement(MemoryRouter, null, createElement(DataAssumptions)),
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

test("page renders all five sections and visibly separates stored, current and supporting evidence", async () => {
  const html = render(await load());
  for (const title of [
    "Stored run parameters",
    "Network/configuration assumptions",
    "Forecast/simulation methodology assumptions",
    "Cost assumptions/readiness",
    "Unresolved inputs",
  ])
    assert.ok(html.includes(title));
  assert.match(html, /Stored-run metadata \/ evidence/);
  assert.match(html, /Current configuration reference/);
  assert.match(html, /Supporting reference/);
  assert.match(html, /Yes — stored database evidence/);
  assert.match(html, /No — not proven historical run input/);
  assert.match(html, /Artifact availability does not equal client/);
  assert.match(html, /Supplier → Manila → Regional Hub → Customer/);
  assert.doesNotMatch(html, /Supplier → Regional Hub → Customer/);
  assert.match(html, /not an approved MedTek target/);
  assert.match(html, /No — unapplied/);
  assert.match(html, /Model proxy/);
  assert.match(html, /not observed physical starting inventory/);
  assert.match(html, /not a regional SARIMA\/ES forecast/);
});

test("unresolved inputs, blockers, missing values, zero and false survive rendering", async () => {
  const data = await load();
  const html = render(data);
  assert.match(html, /UNAVAILABLE/);
  assert.match(html, /Completed timestamp/);
  assert.match(html, /Not supplied/);
  assert.match(html, /Stored zero/);
  assert.match(html, /<td>0<div>/);
  assert.match(html, /<td>No<div>/);
  const unresolved = html.split("<h2>Unresolved inputs</h2>")[1];
  for (const input of data.assumptions.filter(
    (a) => a.group === "UNRESOLVED_INPUTS",
  ))
    assert.ok(unresolved.includes(input.parameter));
  assert.equal(
    (unresolved.match(/<strong>NOT_READY<\/strong>/g) ?? []).length,
    6,
  );
  assert.ok(html.includes(data.costEvidence.blockers[0].text));
  assert.match(html, /<strong>PROVISIONAL<\/strong>/);
});

test("configuration numbers are runtime data and missing optional fields are not invented", async () => {
  const first = render(
    await load(assumptionsResponse({ seed: 2, horizon: 17, inbound: 43 })),
  );
  const secondResponse = assumptionsResponse({
    seed: 13,
    horizon: 99,
    inbound: 28,
  });
  delete secondResponse.assumptions[0].value;
  delete secondResponse.assumptions[0].applied;
  const second = await load(secondResponse);
  assert.equal(second.assumptions[0].value, null);
  assert.equal(second.assumptions[0].applied, null);
  assert.match(first, /43–43/);
  assert.match(render(second), /28–28/);
  assert.doesNotMatch(render(second), /43–43/);
});

test("unavailable endpoint or missing stored run displays an honest state", async () => {
  assert.equal(await load(null), null);
  await assert.rejects(
    () => load({ detail: "Simulation run not found." }, 404),
    /Simulation run not found/,
  );
  assert.match(render(null), /No assumption evidence supplied/);
  assert.match(
    render(null, {}, { error: "Evidence unavailable" }),
    /Evidence unavailable/,
  );
  assert.match(
    render(null, { comparison: null }),
    /No comparison results available yet/,
  );
  assert.doesNotMatch(render(null, { comparison: null }), /Simulation run 1/);
});
