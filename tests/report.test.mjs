import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";
import { createRequire } from "node:module";
import { decisionResponses } from "./fixtures/decision-support.mjs";

const bundle = await build({
  stdin: {
    contents:
      'export * from "./src/utils/report.ts"; export { simulationService } from "./src/services/api.ts";',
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
});
const module = { exports: {} };
new Function("require", "exports", "module", bundle.outputFiles[0].text)(
  createRequire(import.meta.url),
  module.exports,
  module,
);
const { buildReport, exportReport, simulationService } = module.exports;

async function load(responses = decisionResponses()) {
  const previous = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    assert.equal(init.method, "GET");
    const path = new URL(url).pathname;
    assert.ok(Object.hasOwn(responses, path), path);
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

// Parse actual quoted CSV, including escaped quotes and embedded CR/LF.
function parseCsv(csv) {
  const rows = [];
  let row = [],
    cell = "",
    quoted = false;
  for (let i = csv.charCodeAt(0) === 0xfeff ? 1 : 0; i < csv.length; i++) {
    const char = csv[i];
    if (char === '"') {
      if (quoted && csv[i + 1] === '"') {
        cell += '"';
        i++;
      } else quoted = !quoted;
    } else if (!quoted && char === ",") {
      row.push(cell);
      cell = "";
    } else if (!quoted && (char === "\r" || char === "\n")) {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
      if (char === "\r" && csv[i + 1] === "\n") i++;
    } else cell += char;
  }
  assert.equal(quoted, false, "Unclosed CSV quote");
  row.push(cell);
  rows.push(row);
  return rows;
}
function section(csv, name) {
  const rows = parseCsv(csv);
  const start = rows.findIndex((row) => row.length === 1 && row[0] === name);
  assert.notEqual(start, -1, name);
  let end = start + 1;
  while (end < rows.length && !(rows[end].length === 1 && rows[end][0] === ""))
    end++;
  return rows.slice(start + 1, end);
}
const fields = (csv, name) => Object.fromEntries(section(csv, name).slice(1));
const records = (csv, name) => {
  const [headers, ...rows] = section(csv, name);
  return rows.map((row) =>
    Object.fromEntries(headers.map((key, i) => [key, row[i]])),
  );
};

test("forecast:null exports authoritative metadata and deterministic stored-run filename", async () => {
  const comparison = await load();
  assert.equal(comparison.forecast, null);
  const original = JSON.stringify(comparison);
  comparison.settings.seed = 999;
  comparison.createdAt = "UNRELATED_TIMESTAMP";
  const report = buildReport(comparison);
  assert.equal(report.filename, "medtek_scenario_comparison_run_19.csv");
  const metadata = fields(report.csv, "RUN METADATA");
  assert.equal(metadata["Simulation run ID"], "19");
  assert.equal(metadata["Linked forecast run ID"], "7");
  assert.equal(metadata["Linked forecast period"], "2026-01-04 → 2026-12-27");
  assert.equal(metadata.Seed, "8");
  assert.equal(metadata["Simulation horizon (days)"], "364");
  assert.equal(metadata["Workload hash"], "stored-test-workload");
  assert.equal(metadata["Stored created timestamp"], "2026-10-02T11:19:04");
  assert.equal(metadata["Stored completed timestamp"], "Not supplied");
  assert.equal(metadata["Run readiness"], "READY");
  assert.equal(metadata["Forecast model"], "Not supplied");
  assert.equal(metadata["Forecast frequency"], "Not supplied");
  assert.equal(metadata["Forecast validation methodology"], "Not supplied");
  assert.doesNotMatch(report.csv, /Rolling-origin|UNRELATED_TIMESTAMP|999/);
  comparison.settings.seed = 8;
  comparison.createdAt = "2026-10-02T11:19:04";
  assert.equal(
    JSON.stringify(comparison),
    original,
    "Report must not mutate evidence",
  );
});

test("a different selected forecast object cannot leak into the stored export", async () => {
  const comparison = await load();
  const stored = buildReport(comparison);
  comparison.forecast = {
    id: "forecast-run-888:2031:LEAK_PRODUCT:LEAK_REGION",
    filters: { period: "2031", product: "LEAK_PRODUCT", region: "LEAK_REGION" },
    selectedModel: "LEAK_MODEL",
    demand: 99887766,
    horizon: 777,
    methodology: { frequency: "LEAK_FREQUENCY", initialTrainingWeeks: 666 },
  };
  assert.deepEqual(buildReport(comparison), stored);
  assert.doesNotMatch(stored.csv, /LEAK_|2031|99887766|Rolling-origin/);
});

test("KPI codes, runtime numeric precision, units, definitions and READY comparisons survive", async () => {
  const responses = decisionResponses({
    leadTime: [12.345678901, 7.654321098],
  });
  const comparison = await load(responses);
  const report = buildReport(comparison);
  const kpis = records(report.csv, "KPI COMPARISON");
  const lead = kpis.find((kpi) => kpi["KPI code"] === "LEAD_TIME");
  assert.equal(lead["Centralized value"], "12.345678901");
  assert.equal(lead["Decentralized value"], "7.654321098");
  assert.equal(lead.Unit, "days");
  assert.equal(lead.Readiness, "READY");
  assert.equal(lead.Direction, "lower");
  assert.equal(lead["Better performer (per KPI only)"], "Decentralized");
  assert.equal(lead.Benchmark, "Not supplied");
  assert.equal(lead["Centralized definition"], "LEAD_TIME stored definition");
  assert.equal(lead["Decentralized notes"], "LEAD_TIME stored notes");
  const otif = kpis.find(
    (kpi) => kpi["KPI code"] === "DELIVERY_SERVICE_LEVEL_OTIF",
  );
  assert.equal(otif.Unit, "%");
  assert.equal(otif["Centralized value"], "61.7");
  assert.equal(otif["Decentralized value"], "91.3");
  assert.equal(otif.Direction, "higher");
});

test("PROVISIONAL and NOT_READY KPIs preserve per-scenario evidence without performers", async () => {
  const responses = decisionResponses();
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis[0].status =
    "READY_PROVISIONAL_KPI_REVIEW";
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis[1].status =
    "NOT_READY_SUPPORTING_ONLY";
  const report = buildReport(await load(responses));
  const kpis = records(report.csv, "KPI COMPARISON");
  const lead = kpis.find((kpi) => kpi["KPI code"] === "LEAD_TIME");
  assert.equal(lead.Readiness, "PROVISIONAL");
  assert.equal(
    lead["Centralized stored status"],
    "READY_PROVISIONAL_KPI_REVIEW",
  );
  assert.equal(lead["Centralized value"], "17.3");
  assert.equal(lead["Better performer (per KPI only)"], "Not supplied");
  const otif = kpis.find(
    (kpi) => kpi["KPI code"] === "DELIVERY_SERVICE_LEVEL_OTIF",
  );
  assert.equal(otif.Readiness, "NOT_READY");
  assert.equal(otif["Centralized status"], "NOT_READY");
  assert.equal(otif["Decentralized status"], "READY");
  assert.equal(otif["Better performer (per KPI only)"], "Not supplied");
  for (const kpi of kpis.filter((kpi) =>
    ["TOTAL_LOGISTICS_COST", "RESOURCE_UTILIZATION"].includes(kpi["KPI code"]),
  )) {
    assert.equal(kpi.Readiness, "NOT_READY");
    assert.equal(kpi["Centralized value"], "Not supplied");
    assert.equal(kpi["Better performer (per KPI only)"], "Not supplied");
  }
});

test("cost amounts, provisional flags, exact blockers and diagnostic-only rows are preserved", async () => {
  const responses = decisionResponses();
  for (const scenario of responses["/api/simulation/runs/19/costs"].scenarios) {
    scenario.costs.push({
      code: "KNOWN_PROVISIONAL_SUBTOTAL",
      name: "Diagnostic subtotal",
      amount: 18.123456789,
      currency: "PHP",
      status: "PROVISIONAL",
      provisional: true,
      cost_basis: null,
      blocker_message: null,
      notes: "Not final TLC",
    });
  }
  const comparison = await load(responses);
  const report = buildReport(comparison);
  const costs = records(report.csv, "COST EVIDENCE");
  for (const code of [
    "CUSTOMER_DELIVERY_TRANSPORT",
    "FACILITY_WAREHOUSE",
    "KNOWN_PROVISIONAL_SUBTOTAL",
  ]) {
    const cost = costs.find((entry) => entry["Cost code"] === code);
    assert.equal(cost.Readiness, "PROVISIONAL");
    assert.equal(cost["Centralized provisional"], "true");
    assert.equal(cost["Decentralized status"], "PROVISIONAL");
  }
  const delivery = costs.find(
    (entry) => entry["Cost code"] === "CUSTOMER_DELIVERY_TRANSPORT",
  );
  assert.equal(delivery["Centralized value"], "2468.13");
  assert.equal(
    delivery["Centralized stored status"],
    "READY_PROVISIONAL_CUSTOMER_MODEL",
  );
  assert.equal(
    delivery["Centralized blockers"],
    "Customer model requires approval.",
  );
  const subtotal = costs.find(
    (entry) => entry["Cost code"] === "KNOWN_PROVISIONAL_SUBTOTAL",
  );
  assert.equal(subtotal["Centralized value"], "18.123456789");
  const tlc = costs.find(
    (entry) => entry["Cost code"] === "TOTAL_LOGISTICS_COST",
  );
  assert.equal(tlc.Readiness, "NOT_READY");
  assert.equal(tlc["Centralized value"], "Not supplied");
  assert.equal(
    tlc["Centralized blockers"],
    responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0]
      .blocker_message,
  );
  assert.equal(comparison.costs[0].Centralized, "NOT_READY");
});

test("TLC/RU readiness and nullable recommendation explicitly exclude a final winner", async () => {
  const comparison = await load();
  const { csv } = buildReport(comparison);
  const readiness = records(csv, "TLC / RESOURCE READINESS");
  assert.equal(readiness.length, 4);
  for (const row of readiness) assert.equal(row.Readiness, "NOT_READY");
  for (const row of readiness.filter(
    (row) => row["Metric code"] === "RESOURCE_UTILIZATION",
  )) {
    assert.match(
      row["Readiness explanation"],
      /No defensible resource-capacity denominator/,
    );
  }
  const rec = fields(csv, "RECOMMENDATION");
  assert.equal(rec["Recommendation status"], "NOT_READY");
  assert.equal(rec["Scenario (stored; not a final decision)"], "");
  assert.equal(rec["Service winner (stored)"], "");
  assert.equal(rec["Cost winner (stored)"], "");
  assert.equal(rec["Final recommendation"], "");
  assert.equal(rec["Service comparison status"], "PROVISIONAL");
  assert.equal(rec["Cost comparison status"], "NOT_READY");
  assert.match(
    rec["Recommendation availability"],
    /No final recommendation is available/,
  );
  assert.equal(rec.Summary, comparison.recommendation.summary);
  assert.equal(rec.Rationale, comparison.recommendation.rationale);
});

test("recommendation statuses stay provisional and READY cannot override unresolved TLC", async () => {
  for (const rawStatus of ["READY_PROVISIONAL_REVIEW", "READY"]) {
    const responses = decisionResponses({
      serviceStatus: "READY",
      recommendationStatus: rawStatus,
      recommendedScenario: "DECENTRALIZED",
    });
    const raw = responses["/api/simulation/runs/19/recommendation"];
    raw.cost_comparison_status = "READY";
    raw.service_winner = "DECENTRALIZED";
    raw.cost_winner = "CENTRALIZED";
    raw.tradeoff = "Exact supplied tradeoff";
    raw.basis = ["Exact supplied basis"];
    const rec = fields(
      buildReport(await load(responses)).csv,
      "RECOMMENDATION",
    );
    assert.equal(
      rec["Recommendation status"],
      rawStatus === "READY" ? "READY" : "PROVISIONAL",
    );
    assert.equal(rec["Recommendation stored status"], rawStatus);
    assert.equal(rec["Final recommendation"], "");
    assert.equal(rec["Service winner (stored)"], "Decentralized");
    assert.equal(rec["Cost winner (stored)"], "Centralized");
    assert.equal(rec.Basis, "Exact supplied basis");
    assert.equal(rec.Tradeoff, raw.tradeoff);
    assert.match(rec["Recommendation availability"], /No final recommendation/);
  }
});

test("missing metadata is Not supplied; zero seed and missing run-ID filenames are safe", async () => {
  const comparison = await load();
  comparison.storedRun.seed = 0;
  assert.equal(fields(buildReport(comparison).csv, "RUN METADATA").Seed, "0");
  comparison.storedRun = null;
  const report = buildReport(comparison);
  assert.equal(report.filename, "medtek_scenario_comparison.csv");
  const metadata = fields(report.csv, "RUN METADATA");
  for (const key of [
    "Simulation run ID",
    "Linked forecast run ID",
    "Seed",
    "Workload hash",
    "Stored created timestamp",
    "Simulation horizon (days)",
  ]) {
    assert.equal(metadata[key], "Not supplied", key);
  }
  comparison.recommendation = null;
  comparison.costEvidence = undefined;
  const absent = buildReport(comparison);
  assert.equal(
    fields(absent.csv, "RECOMMENDATION")[
      "Scenario (stored; not a final decision)"
    ],
    "",
  );
  assert.match(absent.csv, /"Cost evidence","Not supplied"/);
});

test("CSV preserves UTF-8, commas, quotes, multiline evidence and supplied methodology text", async () => {
  const responses = decisionResponses();
  const text =
    'Stored note: Supplier → Manila, "review required"\r\nSecond line — café';
  responses[
    "/api/simulation/runs/19/costs"
  ].scenarios[0].costs[0].blocker_message = text;
  responses["/api/simulation/runs/19/recommendation"].summary = text;
  responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios[0].kpis[0].calculation_basis =
    "Rolling-origin methodology explicitly supplied in this stored definition";
  const { csv } = buildReport(await load(responses));
  assert.equal(csv.charCodeAt(0), 0xfeff);
  assert.equal(fields(csv, "RECOMMENDATION").Summary, text);
  assert.equal(records(csv, "COST EVIDENCE")[0]["Centralized blockers"], text);
  assert.equal(records(csv, "TLC / RESOURCE READINESS")[0].Blockers, text);
  assert.match(csv, /""review required""/);
  assert.equal(
    fields(csv, "RUN METADATA")["Forecast validation methodology"],
    "Not supplied",
  );
  assert.match(
    records(csv, "KPI COMPARISON")[0]["Centralized definition"],
    /^Rolling-origin methodology explicitly supplied/,
  );
});

test("supplied zero benchmarks survive; missing scenarios and unknown directions cannot imply a performer", async () => {
  const responses = decisionResponses();
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis.shift();
  for (const scenario of responses["/api/simulation/runs/19/kpis"].scenarios) {
    scenario.kpis.push({
      code: "UNREVIEWED_MEASURE",
      name: "Unreviewed measure",
      unit: "%",
      value: 0,
      status: "READY",
      calculation_basis: null,
      notes: null,
    });
  }
  const comparison = await load(responses);
  const service = comparison.kpis.find((kpi) => kpi.key === "service");
  service.benchmark = 0;
  service.upper = 99.123456789;
  const kpis = records(buildReport(comparison).csv, "KPI COMPARISON");
  const lead = kpis.find((kpi) => kpi["KPI code"] === "LEAD_TIME");
  assert.equal(lead["Centralized value"], "Not supplied");
  assert.equal(lead["Decentralized value"], "7.7");
  assert.equal(lead["Better performer (per KPI only)"], "Not supplied");
  const benchmark = kpis.find(
    (kpi) => kpi["KPI code"] === "DELIVERY_SERVICE_LEVEL_OTIF",
  );
  assert.equal(benchmark.Benchmark, "0");
  assert.equal(benchmark["Upper benchmark"], "99.123456789");
  const unknown = kpis.find((kpi) => kpi["KPI code"] === "UNREVIEWED_MEASURE");
  assert.equal(unknown["Centralized value"], "0");
  assert.equal(unknown.Direction, "Not supplied");
  assert.equal(unknown["Better performer (per KPI only)"], "Not supplied");
});

test("download wrapper uses the generated CSV, UTF-8 content type and stored filename", async () => {
  const comparison = await load();
  let blob,
    clicked = false,
    revoked = "";
  const link = {};
  const oldDocument = globalThis.document;
  const oldCreate = URL.createObjectURL,
    oldRevoke = URL.revokeObjectURL;
  globalThis.document = {
    createElement(tag) {
      assert.equal(tag, "a");
      return Object.assign(link, {
        click() {
          clicked = true;
        },
      });
    },
  };
  URL.createObjectURL = (data) => {
    blob = data;
    return "blob:test";
  };
  URL.revokeObjectURL = (url) => {
    revoked = url;
  };
  try {
    exportReport(comparison);
  } finally {
    globalThis.document = oldDocument;
    URL.createObjectURL = oldCreate;
    URL.revokeObjectURL = oldRevoke;
  }
  assert.equal(clicked, true);
  assert.equal(link.download, "medtek_scenario_comparison_run_19.csv");
  assert.equal(link.href, "blob:test");
  assert.equal(revoked, "blob:test");
  assert.equal(blob.type, "text/csv;charset=utf-8");
  assert.equal(
    Buffer.from(await blob.arrayBuffer())
      .subarray(0, 3)
      .toString("hex"),
    "efbbbf",
  );
  assert.equal(await blob.text(), buildReport(comparison).csv.slice(1)); // Blob.text strips the UTF-8 BOM.
});

test("a READY directional backend result never becomes a final CSV recommendation without authoritative scoring", async () => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "READY",
    recommendedScenario: "DECENTRALIZED",
  });
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  for (const [i, scenario] of responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios.entries()) {
    for (const kpi of scenario.kpis) {
      kpi.status = "READY";
      if (kpi.code === "TOTAL_LOGISTICS_COST") kpi.value = i ? 1200 : 1000;
      if (kpi.code === "RESOURCE_UTILIZATION") kpi.value = i ? 75 : 65;
    }
  }
  for (const [i, scenario] of responses[
    "/api/simulation/runs/19/costs"
  ].scenarios.entries())
    Object.assign(scenario.costs[0], {
      status: "READY",
      provisional: false,
      amount: i ? 1200 : 1000,
    });
  const rec = fields(buildReport(await load(responses)).csv, "RECOMMENDATION");
  assert.equal(rec["Recommendation status"], "READY");
  assert.equal(rec["Scenario (stored; not a final decision)"], "Decentralized");
  assert.equal(rec["Final DSS recommendation readiness"], "Not Ready");
  assert.equal(rec["Final recommendation"], "");
  assert.match(
    rec["Final DSS recommendation blockers"],
    /weighted contributions/,
  );
});

test("conflicting provisional TLC cannot be exported as a final KPI while stored evidence survives", async () => {
  const responses = decisionResponses();
  for (const scenario of responses["/api/simulation/runs/19/kpis"].scenarios) {
    Object.assign(
      scenario.kpis.find((k) => k.code === "TOTAL_LOGISTICS_COST"),
      { value: 9999, status: "READY" },
    );
  }
  for (const scenario of responses["/api/simulation/runs/19/costs"].scenarios) {
    Object.assign(scenario.costs[0], {
      amount: 500,
      status: "READY",
      provisional: true,
    });
    scenario.costs.push({
      code: "KNOWN_PROVISIONAL_SUBTOTAL",
      name: "Diagnostic subtotal",
      amount: 500,
      currency: "PHP",
      status: "PROVISIONAL",
      provisional: true,
    });
  }
  const comparison = await load(responses);
  const original = JSON.stringify(comparison);
  const { csv } = buildReport(comparison);
  const total = records(csv, "KPI COMPARISON").find(
    (k) => k["KPI code"] === "TOTAL_LOGISTICS_COST",
  );
  assert.equal(total["Centralized value"], "Not supplied");
  assert.equal(total["Decentralized value"], "Not supplied");
  assert.equal(total.Readiness, "PROVISIONAL");
  assert.equal(total["Better performer (per KPI only)"], "Not supplied");
  const stored = records(csv, "TLC / RESOURCE READINESS").filter(
    (row) => row["Metric code"] === "TOTAL_LOGISTICS_COST",
  );
  for (const row of stored) {
    assert.equal(row.Readiness, "PROVISIONAL");
    assert.equal(row["Stored value"], "9999");
    assert.match(row["Readiness explanation"], /not final/);
  }
  const subtotal = records(csv, "COST EVIDENCE").find(
    (row) => row["Cost code"] === "KNOWN_PROVISIONAL_SUBTOTAL",
  );
  assert.equal(subtotal["Centralized value"], "500");
  assert.equal(subtotal.Readiness, "PROVISIONAL");
  assert.equal(JSON.stringify(comparison), original);
});

test("utilization export requires READY finite percentages and backend calculation evidence", async () => {
  for (const [value, basis, status, unit] of [
    [70, null, "READY", "%"],
    [0, "  ", "READY", "%"],
    [
      70,
      "Busy capacity-time / available capacity-time x 100.",
      "NOT_READY",
      "%",
    ],
    [null, "Busy capacity-time / available capacity-time x 100.", "READY", "%"],
    [
      Infinity,
      "Busy capacity-time / available capacity-time x 100.",
      "READY",
      "%",
    ],
    [101, "Busy capacity-time / available capacity-time x 100.", "READY", "%"],
    [-1, "Busy capacity-time / available capacity-time x 100.", "READY", "%"],
    [
      70,
      "Busy capacity-time / available capacity-time x 100.",
      "READY",
      "count",
    ],
  ]) {
    const responses = decisionResponses();
    for (const scenario of responses["/api/simulation/runs/19/kpis"]
      .scenarios) {
      Object.assign(
        scenario.kpis.find((k) => k.code === "RESOURCE_UTILIZATION"),
        { value, status, unit, calculation_basis: basis, notes: null },
      );
    }
    const { csv } = buildReport(await load(responses));
    const row = records(csv, "KPI COMPARISON").find(
      (k) => k["KPI code"] === "RESOURCE_UTILIZATION",
    );
    assert.equal(row["Centralized value"], "Not supplied");
    assert.equal(row["Decentralized value"], "Not supplied");
    assert.equal(row.Readiness, "NOT_READY");
  }
});

test("final backend totals and supported utilization automatically export exact values including zero", async () => {
  const responses = decisionResponses();
  for (const [index, scenario] of responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios.entries()) {
    Object.assign(
      scenario.kpis.find((k) => k.code === "RESOURCE_UTILIZATION"),
      {
        value: index ? 67.123456 : 0,
        status: "READY",
        calculation_basis:
          "Busy resource capacity-time / available resource capacity-time x 100.",
        notes: null,
      },
    );
    Object.assign(
      scenario.kpis.find((k) => k.code === "TOTAL_LOGISTICS_COST"),
      { value: index ? 1200.125 : 0, status: "READY" },
    );
  }
  for (const [index, scenario] of responses[
    "/api/simulation/runs/19/costs"
  ].scenarios.entries()) {
    Object.assign(scenario.costs[0], {
      amount: index ? 1200.125 : 0,
      status: "READY",
      provisional: false,
    });
  }
  const { csv } = buildReport(await load(responses));
  const kpis = records(csv, "KPI COMPARISON");
  const total = kpis.find((k) => k["KPI code"] === "TOTAL_LOGISTICS_COST");
  const utilization = kpis.find(
    (k) => k["KPI code"] === "RESOURCE_UTILIZATION",
  );
  assert.equal(total.Readiness, "READY");
  assert.equal(total["Centralized value"], "0");
  assert.equal(total["Decentralized value"], "1200.125");
  assert.equal(utilization.Readiness, "READY");
  assert.equal(utilization["Centralized value"], "0");
  assert.equal(utilization["Decentralized value"], "67.123456");
});

test("READY statuses cannot make a missing total final in the export", async () => {
  const responses = decisionResponses();
  for (const scenario of responses["/api/simulation/runs/19/kpis"].scenarios) {
    Object.assign(
      scenario.kpis.find((k) => k.code === "TOTAL_LOGISTICS_COST"),
      { value: null, status: "READY" },
    );
  }
  for (const scenario of responses["/api/simulation/runs/19/costs"].scenarios) {
    Object.assign(scenario.costs[0], {
      amount: null,
      status: "READY",
      provisional: false,
    });
  }
  const { csv } = buildReport(await load(responses));
  const total = records(csv, "KPI COMPARISON").find(
    (row) => row["KPI code"] === "TOTAL_LOGISTICS_COST",
  );
  const costTotal = records(csv, "COST EVIDENCE").find(
    (row) => row["Cost code"] === "TOTAL_LOGISTICS_COST",
  );
  assert.equal(costTotal.Readiness, "NOT_READY");
  assert.equal(costTotal["Centralized stored status"], "READY");

  assert.equal(total.Readiness, "NOT_READY");
  assert.equal(total["Centralized value"], "Not supplied");
  assert.equal(total["Decentralized value"], "Not supplied");
  for (const row of records(csv, "TLC / RESOURCE READINESS").filter(
    (row) => row["Metric code"] === "TOTAL_LOGISTICS_COST",
  )) {
    assert.equal(row.Readiness, "NOT_READY");
  }
});
