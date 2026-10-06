import assert from "node:assert/strict";
import test from "node:test";
import { createRequire } from "node:module";
import { build } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import {
  analyticsResponse,
  unavailableAnalytics,
} from "./fixtures/analytics.mjs";

const bundle = await build({
  stdin: {
    contents:
      'export { default as HistoricalAnalytics } from "./src/pages/HistoricalAnalytics.tsx"; export { analyticsService } from "./src/services/api.ts";',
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
      name: "historical-resource",
      setup(builder) {
        builder.onResolve({ filter: /services\/state$/ }, () => ({
          path: "resource",
          namespace: "test-context",
        }));
        builder.onLoad({ filter: /.*/, namespace: "test-context" }, () => ({
          contents:
            "export function useResource() { return globalThis.__historicalResource; }",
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
const { HistoricalAnalytics, analyticsService } = module.exports;
async function load(body = analyticsResponse(), period, status = 200) {
  const previous = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    const endpoint = new URL(url);
    assert.equal(endpoint.origin, "https://dss.example.test");
    assert.equal(endpoint.pathname, "/api/analytics");
    assert.equal(endpoint.searchParams.get("from"), period?.from ?? null);
    assert.equal(endpoint.searchParams.get("to"), period?.to ?? null);
    assert.equal(options.method, "GET");
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    return await analyticsService.get(period);
  } finally {
    globalThis.fetch = previous;
  }
}
function render(data, state = {}) {
  globalThis.__historicalResource = {
    data,
    loading: false,
    error: "",
    retry() {},
    ...state,
  };
  try {
    return renderToStaticMarkup(createElement(HistoricalAnalytics));
  } finally {
    delete globalThis.__historicalResource;
  }
}

test("historical adapter preserves the complete response and uses the common DSS base and date query", async () => {
  const source = analyticsResponse();
  const before = JSON.stringify(source);
  const period = { from: "2022-04-01", to: "2022-05-31" };
  const adapted = await load(source, period);
  assert.equal(JSON.stringify(source), before);
  for (const field of [
    "period",
    "scope",
    "quantityBasis",
    "regionField",
    "categoryField",
    "monthly",
    "regions",
    "products",
    "quality",
    "sources",
  ])
    assert.deepEqual(adapted[field], source[field]);
  assert.equal(adapted.availability.monthly.status, "READY");
});

test("monthly chart, geographic/category exceptions, and source coverage all render with units", async () => {
  const html = render(await load());
  for (const title of [
    "Historical sales trend",
    "Historical demand by region",
    "Historical product-category mix",
    "Data coverage / quality",
  ])
    assert.ok(html.includes(title));
  assert.match(
    html,
    /aria-label="Monthly historical sales volume in base-UOM units"/,
  );
  assert.match(html, /2021-01-01 → 2025-12-31/);
  assert.match(html, /2021-01/);
  assert.match(html, /2025-12/);
  assert.match(html, /INTERCO/);
  assert.match(html, /Unspecified/);
  assert.match(html, /Unclassified/);
  assert.match(html, /region_\(sales\)/);
  assert.match(html, /subcategory/);
  assert.match(html, /Covered \/ expected calendar months<\/dt><dd>60 \/ 60/);
  assert.match(html, /Eligible historical records<\/dt><dd>120/);
  assert.match(html, /Sales_MODEL_READY_2021\.xlsx/);
  assert.match(html, /Sales_MODEL_READY_2025\.xlsx/);
  assert.doesNotMatch(html, /revenue|forecast|synthetic|\bactual\b|₱/i);
});

test("empty monthly evidence does not hide available region/category evidence or quality", async () => {
  const source = analyticsResponse();
  source.monthly = [];
  source.availability.monthly = {
    status: "NOT_READY",
    reason: "Monthly evidence unavailable",
  };
  const html = render(await load(source));
  assert.match(html, /Monthly evidence unavailable/);
  assert.match(html, /Unspecified/);
  assert.match(html, /Unclassified/);
  assert.match(html, /Data coverage \/ quality/);
  assert.doesNotMatch(html, /aria-label="Monthly historical sales/);
});

test("unavailable values stay Not supplied while empty sections remain honest", async () => {
  const html = render(await load(unavailableAnalytics()));
  assert.match(html, /Historical workbook coverage is not supplied/);
  assert.match(html, /Total historical units<\/dt><dd>Not supplied units/);
  assert.match(html, /Eligible historical records<\/dt><dd>Not supplied/);
  assert.doesNotMatch(html, /Total historical units<\/dt><dd>0/);
  assert.doesNotMatch(html, /aria-label="Monthly historical sales/);
  assert.match(html, /Data coverage \/ quality/);
});

test("provisional coverage stays provisional and no artificial missing-month row is generated", async () => {
  const source = analyticsResponse();
  source.monthly = source.monthly.filter((row) => row.period !== "2022-02");
  source.quality.coveredMonths = 59;
  source.quality.missingMonths = ["2022-02"];
  source.availability.monthly = {
    status: "READY_PROVISIONAL_COVERAGE",
    reason: "Missing source month",
  };
  const adapted = await load(source);
  assert.equal(adapted.availability.monthly.status, "PROVISIONAL");
  assert.equal(
    adapted.availability.monthly.rawStatus,
    "READY_PROVISIONAL_COVERAGE",
  );
  assert.equal(adapted.monthly.length, 59);
  const html = render(adapted);
  assert.match(html, /<strong>PROVISIONAL<\/strong>/);
  assert.doesNotMatch(html, /<th>2022-02<\/th>/);
  assert.match(html, /Months without source coverage<\/dt><dd>2022-02/);
});

test("historical quantities are runtime API values and validation errors use backend detail", async () => {
  const first = render(await load(analyticsResponse({ multiplier: 1 })));
  const second = render(await load(analyticsResponse({ multiplier: 2 })));
  assert.match(first, /<th>2021-01<\/th><td class="numeric">1\.25/);
  assert.match(second, /<th>2021-01<\/th><td class="numeric">2\.5/);
  await assert.rejects(
    () =>
      load(
        {
          detail:
            "Supported historical dates are 2021-01-01 through 2025-12-31.",
        },
        undefined,
        400,
      ),
    /Supported historical dates/,
  );
  assert.match(render(null), /Historical records are unavailable/);
  assert.match(
    render(null, { error: "Historical sources unavailable" }),
    /Historical sources unavailable/,
  );
});
