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
      'export { default as HistoricalAnalytics } from "./src/pages/HistoricalAnalytics.tsx"; export { analyticsService } from "./src/services/api.ts"; export * from "./src/utils/historicalPresentation.ts";',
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
const {
  HistoricalAnalytics,
  analyticsService,
  historicalMonthlySeries,
  historicalAnnualCoverage,
  historicalEvidenceFile,
  historicalQuantity,
  historicalRecordShares,
} = module.exports;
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
    "Historical Sales Trend",
    "Sales by Region",
    "Product-Category Mix",
    "Data Coverage / Quality",
  ])
    assert.ok(html.includes(title));
  assert.match(
    html,
    /aria-label="Monthly historical sales volume in base-UOM units"/,
  );
  assert.match(html, /2021–2025/);
  assert.match(html, /2021-01/);
  assert.match(html, /2025-12/);
  assert.match(html, /INTERCO/);
  assert.match(html, /Unspecified/);
  assert.match(html, /Unclassified/);
  assert.doesNotMatch(
    html,
    /region_\(sales\)|subcategory|<table|<details|result-badge|<strong>READY/,
  );
  assert.match(html, /Calendar Coverage<\/dt><dd>60 \/ 60 months/);
  assert.match(html, /Eligible Historical Records<\/dt><dd>120/);
  assert.match(html, /Annual Source Coverage/);
  assert.match(html, /2025: 36 source records · 24 eligible records/);
  assert.match(html, /Download source evidence/);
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
  assert.match(html, /Data Coverage \/ Quality/);
  assert.doesNotMatch(html, /aria-label="Monthly historical sales/);
});

test("unavailable values stay Not supplied while empty sections remain honest", async () => {
  const html = render(await load(unavailableAnalytics()));
  assert.match(html, /Historical workbook coverage is not supplied/);
  assert.match(html, /Total Historical Sales Quantity<\/dt><dd>Not Available/);
  assert.match(html, /Eligible Historical Records<\/dt><dd>Not Available/);
  assert.doesNotMatch(html, /Total Historical Sales Quantity<\/dt><dd>0/);
  assert.doesNotMatch(html, /aria-label="Monthly historical sales/);
  assert.match(html, /Data Coverage \/ Quality/);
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
  assert.match(html, /Partial coverage/);
  assert.doesNotMatch(html, /<th>2022-02<\/th>/);
  assert.match(html, /Missing months: February 2022/);
  assert.equal(
    historicalMonthlySeries(adapted).find((row) => row.period === "2022-02")
      .sales,
    null,
  );
  assert.equal(adapted.monthly.length, 59);
});

test("historical quantities are runtime API values and validation errors use backend detail", async () => {
  const first = render(await load(analyticsResponse({ multiplier: 1 })));
  const second = render(await load(analyticsResponse({ multiplier: 2 })));
  assert.match(first, /2021-01: 1\.25 units/);
  assert.match(second, /2021-01: 2\.5 units/);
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

test("annual coverage groups only dated source counts without filling unknown records with zero", () => {
  const data = analyticsResponse();
  const before = JSON.stringify(data);
  const coverage = historicalAnnualCoverage(data.sources);
  assert.deepEqual(
    coverage.rows.map((row) => [row.year, row.source, row.eligible]),
    Array.from({ length: 5 }, (_, index) => [String(2021 + index), 36, 24]),
  );
  assert.equal(JSON.stringify(data), before);
  data.sources.push({
    ...data.sources[0],
    name: "Additional source",
    sourceRecordCount: 0,
    eligibleRecordCount: 0,
  });
  let rows = historicalAnnualCoverage(data.sources).rows;
  assert.equal(rows[0].source, 36);
  data.sources[0].sourceRecordCount = null;
  rows = historicalAnnualCoverage(data.sources).rows;
  assert.equal(rows[0].source, null);
  assert.equal(rows[0].eligible, 24);
  data.sources.push({
    ...data.sources[1],
    name: "UNDATED_2021.xlsx",
    periodFrom: null,
    periodTo: null,
  });
  data.sources.push({
    ...data.sources[1],
    name: "MULTI_YEAR.xlsx",
    periodFrom: "2021-01-01",
    periodTo: "2022-12-31",
  });
  assert.equal(historicalAnnualCoverage(data.sources).unassigned, 2);
});

test("source evidence download preserves all API data and small or zero quantities remain accurate", async () => {
  const data = await load();
  const file = historicalEvidenceFile(data);
  assert.equal(file.filename, "medtek_historical_source_evidence.json");
  assert.deepEqual(JSON.parse(file.content), data);
  assert.ok(file.content.includes("region_(sales)"));
  assert.ok(file.content.includes("Sales_MODEL_READY_2025.xlsx"));
  assert.equal(historicalQuantity(null), "Not Available");
  assert.equal(historicalQuantity(0), "0");
  assert.notEqual(historicalQuantity(0.000000001), "0");
  const before = JSON.stringify(data);
  historicalMonthlySeries(data);
  assert.equal(JSON.stringify(data), before);
});

test("record proportions require consistent actual counts and preserve valid zeros", () => {
  const quality = analyticsResponse().quality;
  assert.deepEqual(historicalRecordShares(quality), {
    eligible: (120 / 180) * 100,
    excluded: (60 / 180) * 100,
  });
  for (const patch of [
    { sourceRecordCount: null },
    { recordCount: null },
    { excludedRecordCount: null },
    { excludedRecordCount: 61 },
    { recordCount: -1 },
    { sourceRecordCount: 0, recordCount: 0, excludedRecordCount: 0 },
  ])
    assert.equal(historicalRecordShares({ ...quality, ...patch }), null);
  assert.deepEqual(
    historicalRecordShares({
      ...quality,
      recordCount: 0,
      excludedRecordCount: 180,
    }),
    { eligible: 0, excluded: 100 },
  );
  assert.deepEqual(
    historicalRecordShares({
      ...quality,
      recordCount: 180,
      excludedRecordCount: 0,
    }),
    { eligible: 100, excluded: 0 },
  );
});
test("display rounding preserves original precision in source evidence", async () => {
  const source = analyticsResponse();
  source.quality.totalUnits = 2037676.270946;
  const data = await load(source);
  assert.match(render(data), /2,037,676.27/);
  assert.equal(historicalQuantity(2287.5, 2), "2,287.50");
  assert.equal(historicalQuantity(0.001), "0.001");
  assert.equal(
    JSON.parse(historicalEvidenceFile(data).content).quality.totalUnits,
    source.quality.totalUnits,
  );
});
