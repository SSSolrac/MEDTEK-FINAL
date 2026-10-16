import test from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { createRequire } from "node:module";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
const bundle = await build({
  stdin: {
    contents:
      'export * from "./src/utils/logistics.ts"; export { analyticalNumber } from "./src/utils/format.ts"; export * from "./src/components/LogisticsResults.tsx"; export { SimpleBars } from "./src/components/charts.tsx";',
    resolveDir: process.cwd(),
    loader: "ts",
  },
  bundle: true,
  write: false,
  platform: "node",
  format: "cjs",
  packages: "external",
});
const module = { exports: {} };
new Function("require", "exports", "module", bundle.outputFiles[0].text)(
  createRequire(import.meta.url),
  module.exports,
  module,
);
const {
  analyticalNumber,
  SimpleBars,
  fulfillmentWorkload,
  runState,
  simulationEvidenceText,
  scenarioMetric,
  totalLogisticsCost,
  costComponents,
  TotalCostComparison,
  LogisticsKpiComparison,
} = module.exports;
const component = (code, amount, extra = {}) => ({
  code,
  name: `Stored ${code}`,
  amount,
  currency: "PHP",
  status: "READY",
  rawStatus: "READY",
  provisional: false,
  blockerMessage: null,
  notes: null,
  ...extra,
});
function comparison(central = 1000, decentralized = 1200) {
  return {
    kpis: [
      {
        key: "cost",
        label: "Total Logistics Cost",
        unit: "peso",
        status: "READY",
        centralized: central,
        decentralized,
        direction: "lower",
      },
    ],
    costs: [],
    costEvidence: [
      {
        scenario: "Centralized",
        costs: [component("TOTAL_LOGISTICS_COST", central)],
      },
      {
        scenario: "Decentralized",
        costs: [component("TOTAL_LOGISTICS_COST", decentralized)],
      },
    ],
  };
}

test("small positive/negative analytical values stay nonzero; missing workload is separate from supplied zero", () => {
  for (const n of [0.00000000005, 0.0005, 0.04, -0.00000000005, -0.04])
    assert.notEqual(Number(analyticalNumber(n).replaceAll(",", "")), 0);
  assert.equal(analyticalNumber(0, 1), "0.0");
  const f = { simulationDemand: 0, simulationEligibleProducts: 0 };
  assert.match(fulfillmentWorkload(f), /Not ready/);
  assert.equal(
    fulfillmentWorkload({ ...f, simulationEligibleProducts: 1 }),
    "0 units",
  );
  for (const missing of [null, undefined, NaN, Infinity])
    assert.equal(
      fulfillmentWorkload({
        simulationDemand: missing,
        simulationEligibleProducts: 1,
      }),
      "Not available",
    );
  assert.deepEqual(f, { simulationDemand: 0, simulationEligibleProducts: 0 });
});

test("run states depend on recorded status/timestamps without manufacturing completion or progress", () => {
  assert.equal(runState("READY", null), "Ready");
  assert.equal(runState("READY", "2026-10-07T10:00:00"), "Completed");
  assert.equal(runState("COMPLETED"), "Completed");
  assert.equal(runState("RUNNING"), "Running");
  assert.equal(runState("FAILED_VALIDATION"), "Failed");
  assert.equal(runState("NOT_READY_COSTS"), "Not Ready");
  assert.equal(runState(null), "Not Ready");
});

test("TLC differences use final totals, reject conflicting provisional costs, and handle a zero base", () => {
  const c = comparison();
  let html = renderToStaticMarkup(
    createElement(TotalCostComparison, { comparison: c }),
  );
  assert.match(html, /₱200/);
  assert.match(html, /\+20\.0%/);
  c.costEvidence[1].costs[0].provisional = true;
  c.costEvidence[1].costs[0].blockerMessage = "Stored approval blocker";
  html = renderToStaticMarkup(
    createElement(TotalCostComparison, { comparison: c }),
  );
  assert.match(html, /Stored approval blocker/);
  assert.match(html, /Not ready/);
  assert.doesNotMatch(html, /₱200|20\.0%/);
  assert.equal(totalLogisticsCost(c, "Decentralized").amount, null);
  html = renderToStaticMarkup(
    createElement(TotalCostComparison, { comparison: comparison(0, 12) }),
  );
  assert.match(html, /centralized total is zero/);
  assert.doesNotMatch(html, /NaN|Infinity/);
  const missing = comparison(null, 1200);
  assert.doesNotMatch(
    renderToStaticMarkup(
      createElement(TotalCostComparison, { comparison: missing }),
    ),
    /₱0/,
  );
});

test("cost breakdown keeps approved components even with unresolved TLC without inventing missing components or subtotals", () => {
  const c = comparison();
  c.costEvidence[0].costs = [
    component("TOTAL_LOGISTICS_COST", null, { status: "NOT_READY" }),
    component("STOCK_TRANSFER_TRANSPORT", 0),
    component("FACILITY_WAREHOUSE", 999, { provisional: true }),
    component("KNOWN_PROVISIONAL_SUBTOTAL", 1000),
    component("SUPPLIER_INBOUND_TRANSPORT", null, { status: "NOT_READY" }),
  ];
  c.costEvidence[1].costs = [
    component("TOTAL_LOGISTICS_COST", null, { status: "NOT_READY" }),
    component("STOCK_TRANSFER_TRANSPORT", 21),
    component("REPLENISHMENT_TRANSPORT", 55),
    component("OTHER_APPROVED_LOGISTICS", 99, { currency: "USD" }),
  ];
  assert.deepEqual(costComponents(c), [
    {
      code: "STOCK_TRANSFER_TRANSPORT",
      name: "Stored STOCK_TRANSFER_TRANSPORT",
      Centralized: 0,
      Decentralized: 21,
    },
  ]);
  c.costEvidence[0].costs = [];
  assert.equal(costComponents(c)[0].Centralized, null);
  assert.equal(totalLogisticsCost(c, "Decentralized").status, "NOT_READY");
});

test("seven KPI groups retain both stockout measures and per-scenario readiness without invented resource capacity", () => {
  const c = comparison();
  c.kpis.push({
    key: "leadTime",
    label: "Stored lead time",
    unit: "days",
    direction: "lower",
    status: "NOT_READY",
    centralized: 4,
    decentralized: "NOT_READY",
    evidence: {
      Centralized: { value: 4, status: "READY", notes: null },
      Decentralized: null,
    },
  });
  c.kpis.push({
    key: "stockoutOccurrence",
    label: "Occurrence",
    unit: "count",
    direction: "lower",
    status: "READY",
    centralized: 2,
    decentralized: 1,
  });
  c.kpis.push({
    key: "stockoutEventRate",
    label: "Event rate",
    unit: "percent",
    direction: "lower",
    status: "READY",
    centralized: 3,
    decentralized: 2,
  });
  c.kpis.push({
    key: "resourceUtilization",
    label: "Resource Utilization",
    unit: "percent",
    direction: "range",
    status: "NOT_READY",
    centralized: null,
    decentralized: null,
  });
  assert.equal(scenarioMetric(c.kpis[1], "Centralized").amount, 4);
  const html = renderToStaticMarkup(
    createElement(LogisticsKpiComparison, { comparison: c }),
  );
  assert.equal((html.match(/<tr>/g) ?? []).length, 8);
  assert.match(html, /4\.0 days/);
  assert.match(html, /Occurrence/);
  assert.match(html, /Event rate/);
  const resource = html.split("<th>Resource Utilization")[1].split("</tr>")[0];
  assert.match(resource, /Not ready/);
  assert.doesNotMatch(resource, /0\.0%/);
  assert.match(html, /No approved target/);
});

test("regional tooltip does not coerce null, strings or nonfinite values into business results", () => {
  const { Tooltip } = createRequire(import.meta.url)("recharts");
  const chart = SimpleBars({ data: [{ name: "Recorded region", units: 1 }] });
  const tooltip = chart.props.children.props.children.props.children.find(
    (child) => child?.type === Tooltip,
  );
  for (const missing of [null, undefined, NaN, Infinity, ""])
    assert.deepEqual(tooltip.props.formatter(missing), [
      "Not available",
      "Units",
    ]);
  assert.deepEqual(tooltip.props.formatter(0.00005), ["0.00005", "Units"]);
  assert.deepEqual(tooltip.props.formatter(0), ["0", "Units"]);
});

test("simulation terminology changes presentation without changing recorded values or definitions", () => {
  const text =
    "Regional demand is allocated; logical customer demand events with a stockout / total logical customer demand events x 100.";
  const display = simulationEvidenceText(text);
  assert.match(display, /regional forecasted sales/);
  assert.match(display, /simulated customer order events/);
  assert.match(display, /x 100/);
  assert.doesNotMatch(display, /demand/i);
  assert.match(text, /Regional demand/);
});

test("compact comparison uses final totals, preserves zero and hides invalid deltas", () => {
  const render = (c) =>
    renderToStaticMarkup(
      createElement(TotalCostComparison, { comparison: c, compact: true }),
    );
  const zero = render(comparison(0, 12));
  assert.match(zero, /₱0/);
  assert.match(zero, /Absolute difference/);
  assert.doesNotMatch(zero, /Percentage difference|NaN|Infinity/);
  const c = comparison();
  c.costEvidence[1].costs[0].provisional = true;
  const missing = render(c);
  assert.match(missing, /₱1,000/);
  assert.match(missing, /Not Ready/);
  assert.doesNotMatch(
    missing,
    /Absolute difference|Percentage difference|₱1,200/,
  );
});
