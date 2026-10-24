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
      'export { default as DistributionModels, regionalAllocationComparison, preferredAssignmentRegion } from "./src/pages/DistributionModels.tsx"; export { assumptionsService } from "./src/services/api.ts";',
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
const {
  DistributionModels,
  assumptionsService,
  regionalAllocationComparison,
  preferredAssignmentRegion,
} = module.exports;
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
      `<section class="card distribution-model ${scenario.toLowerCase()}">`,
    )[1]
    .split("</section>")[0];

test("visual configurations preserve direct supplier replenishment to distribution hubs without tables", async () => {
  const data = await load();
  const snapshot = JSON.stringify(data);
  const html = render(data);
  assert.match(card(html, "Centralized"), /Supplier → Manila → Customer/);
  assert.match(
    card(html, "Decentralized"),
    /Supplier → Distribution Hubs \(Manila and Regional\) → Customer/,
  );
  assert.doesNotMatch(card(html, "Decentralized"), /distribution-direct-route/);
  assert.match(card(html, "Decentralized"), /Distribution Hubs/);
  assert.doesNotMatch(html, /<table|table-scroll|Evidence context:/);
  assert.doesNotMatch(
    card(html, "Centralized"),
    /Run binding|CSV|REFERENCE_MAPPING/,
  );
  assert.equal(JSON.stringify(data), snapshot);
});

test("grouped region allocations preserve multiple actual hubs and format fractional shares", async () => {
  const data = await load(
    distributionResponse({ hub: "FIRST_API_HUB", share: 0.5143567783603802 }),
  );
  data.networks[1].mappings.push({
    ...data.networks[1].mappings[0],
    hub: "SECOND_API_HUB",
    share: 0.4856432216396198,
  });
  let html = render(data);
  assert.match(html, /FIRST_API_HUB/);
  assert.match(html, /SECOND_API_HUB/);
  assert.match(html, /51.44%/);
  assert.match(html, /48.56%/);
  assert.doesNotMatch(html, /0.5143567783603802/);
  data.networks[1].mappings[0].share = 0;
  assert.match(render(data), />0%</);
  assert.match(render(data), /Fallback: Manila/);
});

test("provenance is collapsed and assumptions remain accessible without promoting references", async () => {
  const data = await load();
  const html = render(data);
  assert.doesNotMatch(
    card(html, "Centralized"),
    /Current configuration reference/,
  );
  assert.match(html, /Current configuration reference/);
  assert.match(html, /<details class="card distribution-provenance">/);
  assert.match(html, /Not verified as stored-run input/);
  assert.doesNotMatch(
    html,
    /Exact supplied customer-serving note|REFERENCE_MAPPING/,
  );
  assert.match(html, /Configuration Details/);
  assert.match(html, /href="\/assumptions"/);
  assert.doesNotMatch(html, /MANILA_STOCK_TRANSFER|API_MONTHLY_REVIEW/);
  data.networks[0].evidenceScope = "STORED_RUN";
  data.networks[0].runBinding = true;
  assert.match(render(data), /Stored-run evidence/);
  assert.match(render(data), /Verified stored-run input/);
  data.networks[1].evidenceScope = "SUPPORTING_REFERENCE";
  assert.match(render(data), /Supporting reference/);
});

test("missing evidence and route mismatches do not invent mappings or readiness", async () => {
  for (const data of [null, { ...distributionResponse(), networks: [] }]) {
    const html = render(data);
    assert.equal(
      (html.match(/Network configuration evidence is unavailable\./g) ?? [])
        .length,
      2,
    );
    assert.doesNotMatch(html, /API_REGIONAL_ALPHA|100.00%/);
    assert.match(html, /Hub assignment comparison unavailable./);
  }
  const data = await load();
  data.networks[1].flow = "Supplier → Regional Hub → Customer";
  assert.match(
    card(render(data), "Decentralized"),
    /Route evidence needs review/,
  );
  assert.doesNotMatch(
    card(render(data), "Decentralized"),
    /Supplier → Regional Hub → Customer/,
  );
  const html = render(data, {}, { error: "Evidence service unavailable" });
  assert.match(html, /Evidence service unavailable/);
  assert.doesNotMatch(html, /API_REGIONAL_ALPHA/);
});

test("unknown mapping values and provenance remain unavailable rather than zero", async () => {
  const data = await load();
  data.networks[0].mappings = [];
  data.networks[1].mappings = [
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
  const html = render(data);
  assert.match(html, /Region unavailable/);
  assert.match(html, /Hub unavailable/);
  assert.match(html, /Share unavailable/);
  assert.match(html, /Allocation bar unavailable/);
  assert.doesNotMatch(html, />0\.00%</);
});

test("explicit stored-run requests never borrow the selected forecast or a different response context", async () => {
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
  data.context.simulationRunId = 20;
  assert.doesNotMatch(render(data), /API_REGIONAL_ALPHA/);
  render(null, { comparison: null });
  assert.equal(await globalThis.__distributionFetcher(), null);
  assert.deepEqual(globalThis.__distributionDependencies, [undefined]);
});

test("page retains the existing evidence contract without hardcoded regional results", async () => {
  const source = await readFile("src/pages/DistributionModels.tsx", "utf8");
  assert.doesNotMatch(source, /CEBU|CDO|DAVAO|0\.61|41–53|<table/);
  assert.doesNotMatch(source, /\/api\/|fetch\(|comparison\.recommendation/);
  assert.match(source, /assumptionsService\.get\(runId\)/);
});

test("comparison uses complete actual hub allocations, independent of row order", () => {
  const data = distributionResponse();
  const central = data.networks[0],
    decentralized = data.networks[1];
  const region = central.mappings[0].region;
  const row = central.mappings[0];
  decentralized.mappings = [{ ...row }];
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Both models assign this region to Manila.",
  );
  decentralized.mappings[0].hub = "OTHER_HUB";
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Hub assignments differ between models.",
  );
  central.mappings = [
    { ...row, hub: "A", share: 0.6 },
    { ...row, hub: "B", share: 0.4 },
  ];
  decentralized.mappings = [
    { ...row, hub: "B", share: 0.4 },
    { ...row, hub: "A", share: 0.6 },
  ];
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Both models use the same hub allocation.",
  );
  decentralized.mappings = [
    { ...row, hub: "A", share: 0.5 },
    { ...row, hub: "B", share: 0.5 },
  ];
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Hub assignments differ between models.",
  );
  for (const invalid of [null, NaN, Infinity, -0.2, 1.2, 0.1]) {
    decentralized.mappings = [{ ...row, share: invalid }];
    assert.equal(
      regionalAllocationComparison(data.networks, region),
      "Hub assignment comparison unavailable.",
    );
  }
  decentralized.mappings = [];
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Hub assignment comparison unavailable.",
  );
  assert.equal(
    regionalAllocationComparison(data.networks, null),
    "Hub assignment comparison unavailable.",
  );
  decentralized.mappings = [{ ...row, hub: null, share: 1 }];
  assert.equal(
    regionalAllocationComparison(data.networks, region),
    "Hub assignment comparison unavailable.",
  );
});

test("default region prefers a supported Mindanao difference, otherwise another difference or first valid region", () => {
  const data = distributionResponse();
  const [central, decentralized] = data.networks;
  const original = central.mappings[0];
  central.mappings = [
    { ...original, region: "FIRST" },
    { ...original, region: "Mindanao" },
  ];
  decentralized.mappings = [
    { ...original, region: "FIRST", hub: "OTHER" },
    { ...original, region: "Mindanao" },
  ];
  assert.equal(preferredAssignmentRegion(data.networks), "FIRST");
  decentralized.mappings[1].hub = "REGIONAL_HUB";
  assert.equal(preferredAssignmentRegion(data.networks), "Mindanao");
  decentralized.mappings[1].share = null;
  assert.equal(preferredAssignmentRegion(data.networks), "FIRST");
  decentralized.mappings[0].hub = "Manila";
  assert.equal(preferredAssignmentRegion(data.networks), "FIRST");
  central.mappings = [];
  decentralized.mappings = [];
  assert.equal(preferredAssignmentRegion(data.networks), undefined);
});
