import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { distributionResponse } from "./fixtures/distribution-models.mjs";

const bundle = await build({
  stdin: {
    contents:
      'export { default as DistributionModels } from "./src/pages/DistributionModels.tsx"; export { assumptionsService } from "./src/services/api.ts";',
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
      name: "distribution-evidence",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "analysis",
          namespace: "test-context",
        }));
        builder.onLoad({ filter: /.*/, namespace: "test-context" }, () => ({
          contents: `export function useAnalysisContext() { return globalThis.__distributionContext; }
      export function useResource(fetcher, dependencies) { globalThis.__distributionFetcher=fetcher; globalThis.__distributionDependencies=dependencies; return globalThis.__distributionResource; }`,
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
const { DistributionModels, assumptionsService } = module.exports;
async function load(response = distributionResponse(), runId = 19) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    assert.equal(
      url,
      `https://dss.example.test/api/assumptions?simulation_run_id=${runId}`,
    );
    assert.equal(init.method, "GET");
    return new Response(JSON.stringify(response), {
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await assumptionsService.get(runId);
  } finally {
    globalThis.fetch = originalFetch;
  }
}
function render(data, context = {}, resource = {}) {
  globalThis.__distributionContext = {
    comparison: { storedRun: { simulationRunId: 19 } },
    comparisonLoading: false,
    comparisonError: "",
    retryComparison() {},
    ...context,
  };
  globalThis.__distributionResource = {
    data,
    loading: false,
    error: "",
    retry() {},
    ...resource,
  };
  try {
    return renderToStaticMarkup(
      createElement(MemoryRouter, null, createElement(DistributionModels)),
    );
  } finally {
    delete globalThis.__distributionContext;
    delete globalThis.__distributionResource;
  }
}
const card = (html, scenario) =>
  html
    .split(
      `<span class="scenario"><i class="${scenario.toLowerCase()}"></i>${scenario}</span></h2>`,
    )[1]
    .split("</section>")[0];

test("both validated flows and supplied replenishment/fallback evidence render without a direct implemented route", async () => {
  const data = await load();
  const snapshot = JSON.stringify(data);
  const html = render(data);
  assert.match(card(html, "Centralized"), /Supplier → Manila → Customer/);
  const decentralized = card(html, "Decentralized");
  assert.match(decentralized, /Supplier → Manila → Regional Hub → Customer/);
  assert.match(
    decentralized,
    /Hub replenishment sequence in supplied flow: Manila → Regional Hub/,
  );
  assert.match(
    decentralized,
    /Manila also serves applicable demand; non-stocked satellite products fall back to Manila/,
  );
  assert.match(decentralized, /MANILA_STOCK_TRANSFER/);
  assert.match(
    card(html, "Centralized"),
    /Exact supplied central serving note/,
  );
  assert.doesNotMatch(html, /Supplier → Regional Hub → Customer/);
  assert.equal(JSON.stringify(data), snapshot);
  assert.doesNotMatch(
    html,
    /final winner|recommended scenario|RECOMMENDED CONFIGURATION|winning scenario/i,
  );
});

test("hubs, mappings, shares, lead-time values and flow nodes follow runtime API evidence", async () => {
  const first = render(
    await load(distributionResponse({ hub: "FIRST_API_HUB", share: 0.61 })),
  );
  const data = distributionResponse({ hub: "CHANGED_API_HUB", share: 0 });
  data.networks[0].flow = "API Origin → API Central Node → API Customer";
  data.networks[1].flow =
    "API Origin → API Central Node → API Regional Node → API Customer";
  data.assumptions.find((a) => a.id === "inbound").value = { min: 41, max: 53 };
  const second = render(await load(data));
  assert.match(first, /FIRST_API_HUB/);
  assert.match(second, /CHANGED_API_HUB/);
  assert.doesNotMatch(second, /FIRST_API_HUB/);
  assert.match(second, /<td>0<\/td>/);
  assert.match(second, /API_CUSTOMER_REGION/);
  assert.match(second, /Exact supplied customer-serving note/);
  assert.match(second, /41–53/);
  assert.match(
    second,
    /API Origin → API Central Node → API Regional Node → API Customer/,
  );
  assert.doesNotMatch(second, /Supplier → Manila → Regional Hub → Customer/);
});

test("network scopes and mapping source bindings stay explicit; supporting routes remain unapplied references", async () => {
  const data = await load();
  let html = render(data);
  assert.match(
    card(html, "Centralized"),
    /CURRENT_CONFIGURATION · Current configuration reference/,
  );
  assert.match(html, /No — not proven historical run input/);
  assert.match(html, /not proven input to the stored simulation run/);
  const supporting = html.split("<h2>Supporting references</h2>")[1];
  assert.match(supporting, /Supplier → Satellite lead time/);
  assert.match(supporting, /SUPPORTING_REFERENCE · Supporting reference/);
  assert.match(supporting, /No — unapplied/);
  assert.match(supporting, /NOT_READY/);
  assert.match(supporting, /direct supplier replenishment is not implemented/);
  data.sources.push({
    id: "bound-map",
    name: "Recorded mapping evidence",
    availability: "AVAILABLE",
    evidenceScope: "STORED_RUN",
    runBinding: true,
  });
  data.networks[0].evidenceScope = "STORED_RUN";
  data.networks[0].runBinding = true;
  data.networks[0].mappings[0].sourceId = "bound-map";
  html = render(data);
  const central = card(html, "Centralized");
  assert.match(central, /STORED_RUN · Stored-run evidence/);
  assert.match(central, /Yes — bound to stored run/);
  assert.match(central, /Recorded mapping evidence/);
  assert.doesNotMatch(central, /not proven input to the stored simulation run/);
  data.networks[1].evidenceScope = "SUPPORTING_REFERENCE";
  assert.match(
    card(render(data), "Decentralized"),
    /Supporting reference flow; this evidence does not establish an implemented replenishment route/,
  );
});

test("missing networks, null validated flow, endpoint errors and missing runs never restore hardcoded business logic", async () => {
  for (const data of [null, { ...distributionResponse(), networks: [] }]) {
    const html = render(data);
    assert.equal(
      (html.match(/Network configuration evidence is unavailable\./g) ?? [])
        .length,
      2,
    );
    for (const scenario of ["Centralized", "Decentralized"])
      assert.doesNotMatch(
        card(html, scenario),
        /Supplier → Manila|API_REGIONAL_ALPHA|Manila also serves/,
      );
  }
  const data = await load();
  data.networks[1].flow = null;
  data.networks[1].rawFlow = "SUPPLIER->SATELLITE->CUSTOMER";
  const decentralized = card(render(data), "Decentralized");
  assert.match(decentralized, /Network configuration evidence is unavailable/);
  assert.doesNotMatch(
    decentralized,
    /SUPPLIER-&gt;SATELLITE|Supplier → Regional Hub/,
  );
  const error = render(data, {}, { error: "Evidence service unavailable" });
  assert.match(error, /Evidence service unavailable/);
  assert.equal(
    (error.match(/Network configuration evidence is unavailable\./g) ?? [])
      .length,
    2,
  );
  const missingRun = render(null, { comparison: null });
  assert.match(missingRun, /Network configuration evidence is unavailable/);
  assert.equal(await globalThis.__distributionFetcher(), null);
  assert.deepEqual(globalThis.__distributionDependencies, [undefined]);
});

test("absent optional evidence stays Not supplied, including unknown mapping provenance", async () => {
  const data = await load();
  const network = data.networks[1];
  network.hubs = [];
  network.fallbackRules = [];
  network.mappings = [
    {
      region: null,
      hub: null,
      share: null,
      fallbackHub: null,
      sourceId: "unknown",
      rawStatus: null,
      notes: null,
    },
  ];
  const html = card(render(data), "Decentralized");
  assert.match(html, /Configured hubs<\/h3><p>Not supplied/);
  assert.match(html, /Fallback behavior<\/h3><p>Not supplied/);
  assert.match(html, /Evidence scope not supplied/);
  assert.match(html, /Run binding: Not supplied/);
  assert.doesNotMatch(html, /<td>0<\/td>/);
});

test("page requests the explicit stored run and does not borrow selected forecast scope or a different response context", async () => {
  const data = await load();
  const html = render(data, {
    forecast: {
      data: {
        filters: {
          period: "2031",
          region: "LEAK_REGION",
          product: "LEAK_PRODUCT",
        },
      },
    },
  });
  assert.doesNotMatch(html, /2031|LEAK_REGION|LEAK_PRODUCT/);
  assert.deepEqual(globalThis.__distributionDependencies, [19]);
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    assert.equal(
      url,
      "https://dss.example.test/api/assumptions?simulation_run_id=19",
    );
    assert.equal(init.method, "GET");
    return new Response(JSON.stringify(distributionResponse()), {
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    assert.equal(
      (await globalThis.__distributionFetcher()).context.simulationRunId,
      19,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
  data.context.simulationRunId = 20;
  assert.match(render(data), /Network configuration evidence is unavailable/);
  assert.doesNotMatch(render(data), /API_REGIONAL_ALPHA/);
});

test("Distribution Models source contains no hardcoded network business values or alternative endpoint", async () => {
  const source = await readFile("src/pages/DistributionModels.tsx", "utf8");
  assert.doesNotMatch(
    source,
    /Manila|MANILA|CEBU|CDO|DAVAO|Supplier|Regional Hub/,
  );
  assert.doesNotMatch(source, /\/api\/|fetch\(|comparison\.recommendation/);
  assert.match(source, /assumptionsService\.get\(runId\)/);
  const data = await load();
  data.assumptions.find((a) => a.id === "proxy").readiness = "PROVISIONAL";
  assert.match(render(data), /PROVISIONAL/);
});
