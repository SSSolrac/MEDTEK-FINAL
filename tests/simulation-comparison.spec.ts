import { readFile } from "node:fs/promises";
import { test, expect, type Page } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";

const card = (page: Page, name: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name, exact: true }) });
function component(code: string, amount: number) {
  return {
    code,
    name:
      code === "TOTAL_LOGISTICS_COST"
        ? "Total Logistics Cost"
        : "Stored approved transfer",
    amount,
    currency: "PHP",
    status: "READY",
    provisional: false,
    cost_basis: "Recorded cost basis",
    blocker_message: null,
    notes: null,
  };
}
async function api(
  page: Page,
  responses: Record<string, any>,
  inputs?: () => unknown,
) {
  const calls: string[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request(),
      url = new URL(request.url());
    calls.push(`${request.method()} ${url.pathname}${url.search}`);
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Reviewer",
            email: "review@example.test",
          },
        },
      });
    if (url.pathname === "/api/assumptions") {
      expect(url.searchParams.get("simulation_run_id")).toBe("19");
      const data = inputs?.();
      if (data instanceof Error)
        return route.fulfill({ status: 503, json: { detail: data.message } });
      return route.fulfill({
        contentType: "application/json",
        body: JSON.stringify(data ?? null),
      });
    }
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(responses[url.pathname] ?? null),
    });
  });
  return calls;
}
function costs(responses: Record<string, any>, complete = false) {
  responses["/api/simulation/runs/19/costs"].scenarios.forEach(
    (scenario: any, i: number) => {
      scenario.costs.push(component("STOCK_TRANSFER_TRANSPORT", i ? 21 : 0));
      if (complete)
        scenario.costs[0] = component("TOTAL_LOGISTICS_COST", i ? 1200 : 1000);
    },
  );
  if (complete)
    responses["/api/simulation/runs/19/kpis"].scenarios.forEach(
      (scenario: any, i: number) => {
        const total = scenario.kpis.find(
          (k: any) => k.code === "TOTAL_LOGISTICS_COST",
        );
        total.status = "READY";
        total.value = i ? 1200 : 1000;
      },
    );
}

test("comparison stays concise and preserves missing values and approved components across viewport sizes", async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  const responses = decisionResponses();
  costs(responses);
  await api(page, responses);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/comparison");
    await expect(page.locator(".scenario-readiness")).toContainText(
      "Seven-KPI input evidence: NOT_READY",
    );
    const tlc = card(page, "Total Logistics Cost");
    await expect(tlc.locator(".stat strong")).toHaveText([
      "Not Ready",
      "Not Ready",
    ]);
    await expect(tlc.locator(".comparison-cost-differences")).toHaveCount(0);
    await expect(tlc).not.toContainText("₱0");
    await expect(tlc).not.toContainText(
      "Supplier → Manila transport unresolved",
    );
    await expect(page.locator("main table")).toHaveCount(0);
    await expect(card(page, "Comparison Overview")).toHaveCount(0);
    await expect(page.locator(".comparison-scenario-legend")).toHaveText(
      "CentralizedDecentralized",
    );
    await expect(card(page, "KPI comparison")).toHaveCount(0);
    await expect(card(page, "Regional comparison")).toHaveCount(0);
    await expect(
      page.getByText("Stored cost readiness and blockers", { exact: true }),
    ).toHaveCount(0);
    const breakdown = card(page, "Logistics cost breakdown");
    await expect(breakdown).toContainText(
      "Available cost components only · PHP",
    );
    await expect(
      breakdown.getByRole("img", {
        name: "Ready cost components in PHP by scenario",
        exact: true,
      }),
    ).toBeVisible();
    await expect(breakdown).toContainText(
      "Stored approved transfer · Centralized: ₱0",
    );
    await expect(breakdown).toContainText(
      "Stored approved transfer · Decentralized: ₱21",
    );
    await expect(breakdown).not.toContainText("₱2,468");
    await expect(card(page, "Cost–Service Trade-off")).toHaveText(
      /Cost–service comparison unavailable\./,
    );
    await expect(card(page, "Service KPIs · %")).toContainText(
      "Stockout Event Rate ↓",
    );
    await expect(card(page, "Lead time · days")).toContainText("17.30 days");
    const serviceChart = card(page, "Service KPIs · %");
    await expect(serviceChart.getByText("10%", { exact: true })).toBeVisible();
    const stockouts = page.getByRole("region", {
      name: "Stockout Occurrence",
      exact: true,
    });
    const utilization = page.getByRole("region", {
      name: "Resource Utilization",
      exact: true,
    });
    await expect(stockouts.locator("dd")).toHaveText(["47", "12"]);
    await expect(utilization.locator("dd")).toHaveText([
      "Not Available",
      "Not Available",
    ]);
    await expect(serviceChart.getByText("0%", { exact: true })).toBeVisible();
    await expect(serviceChart.getByText("100%", { exact: true })).toBeVisible();
    await expect(serviceChart.getByText("0.00%", { exact: true })).toHaveCount(
      0,
    );
    await expect(
      card(page, "Lead time · days").getByText("0", { exact: true }),
    ).toBeVisible();
    await expect(
      card(page, "Lead time · days").getByText("0.00", { exact: true }),
    ).toHaveCount(0);

    await serviceChart.locator(".recharts-bar-rectangle").first().hover();
    await expect(
      serviceChart.locator(".recharts-tooltip-wrapper"),
    ).toBeVisible();
    await expect(
      serviceChart.locator(".recharts-tooltip-wrapper"),
    ).toContainText("61.70 %");
    await page.mouse.move(0, 0);
    const layout = await page
      .locator(".comparison-service-card")
      .evaluate((service) => {
        const lead = document
          .querySelector(".comparison-lead-card")!
          .getBoundingClientRect();
        const cost = document
          .querySelector(".comparison-cost-charts > .card:last-child")!
          .getBoundingClientRect();
        const tradeoff = Array.from(document.querySelectorAll("section.card"))
          .find(
            (card) =>
              card.querySelector("h2")?.textContent ===
              "Cost–Service Trade-off",
          )!
          .getBoundingClientRect();
        const rect = service.getBoundingClientRect();
        return {
          serviceWidth: rect.width,
          rowWidth: document
            .querySelector(".comparison-cost-charts")!
            .getBoundingClientRect().width,
          serviceBottom: rect.bottom,
          leadTop: lead.top,
          leadBottom: lead.bottom,
          leadWidth: lead.width,
          costTop: cost.top,
          costBottom: cost.bottom,
          costWidth: cost.width,
          tradeoffTop: tradeoff.top,
        };
      });
    expect(layout.serviceWidth).toBe(layout.rowWidth);
    expect(layout.leadTop).toBeGreaterThanOrEqual(layout.serviceBottom);
    expect(layout.tradeoffTop).toBeGreaterThanOrEqual(layout.costBottom);
    if (width === 1440) {
      expect(layout.leadTop).toBe(layout.costTop);
      expect(layout.leadBottom).toBe(layout.costBottom);
      expect(Math.abs(layout.leadWidth - layout.costWidth)).toBeLessThan(1);
    } else expect(layout.costTop).toBeGreaterThanOrEqual(layout.leadBottom);

    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`comparison-${width}.png`),
      fullPage: true,
    });
  }
  await page
    .locator("main")
    .getByRole("link", { name: "Data & Assumptions", exact: true })
    .click();
  await expect(
    page.getByRole("link", { name: "View Technical Details" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Data & Assumptions", exact: true }),
  ).toBeVisible();
  await expect(page.locator("main")).toContainText(
    "Forecasting & Simulation Configuration",
  );
  await expect(page.locator("main")).toContainText("Distribution Networks");
});

test("complete TLC values enable deltas and tradeoff; provisional totals and missing service cannot", async ({
  page,
}) => {
  const responses = decisionResponses();
  costs(responses, true);
  await api(page, responses);
  await page.goto("/comparison");
  const tlc = card(page, "Total Logistics Cost");
  await expect(tlc.locator(".stat strong")).toHaveText(["₱1,000", "₱1,200"]);
  await expect(tlc.locator("dd")).toHaveText(["₱200", "+20.00%"]);
  const tradeoff = card(page, "Cost–Service Trade-off");
  await expect(tradeoff.locator(".recharts-scatter-symbol")).toHaveCount(2);
  await expect(tradeoff).toContainText("Delivery Service Level (%)");
  responses["/api/simulation/runs/19/costs"].scenarios[1].costs[0].provisional =
    true;
  await page.reload();
  await expect(tlc.locator(".stat strong")).toHaveText(["₱1,000", "Not Ready"]);
  await expect(tlc.locator("dd")).toHaveCount(0);
  await expect(tradeoff.locator(".recharts-scatter-symbol")).toHaveCount(0);
  responses["/api/simulation/runs/19/costs"].scenarios[1].costs[0].provisional =
    false;
  responses["/api/simulation/runs/19/kpis"].scenarios[1].kpis.find(
    (k: any) => k.code === "DELIVERY_SERVICE_LEVEL_OTIF",
  ).value = null;
  await page.reload();
  await expect(tradeoff).toContainText("Cost–service comparison unavailable.");
  await expect(tradeoff.locator(".recharts-scatter-symbol")).toHaveCount(0);
});

test("comparison rounds only displayed KPIs and keeps exact costs and report values", async ({
  page,
}) => {
  const responses = decisionResponses({ leadTime: [17.345678, 7.765432] });
  costs(responses, true);
  responses["/api/simulation/runs/19/costs"].scenarios.forEach(
    (scenario: any, index: number) => {
      scenario.costs.find(
        (cost: any) => cost.code === "STOCK_TRANSFER_TRANSPORT",
      ).amount = index ? 30000000.375 : 15000000.125;
    },
  );
  await api(page, responses);
  await page.goto("/comparison");
  await expect(page.locator(".comparison-scenario-legend")).toHaveCount(1);
  await expect(page.locator("main .recharts-default-legend")).toHaveCount(0);
  const lead = card(page, "Lead time · days");
  await expect(lead).toContainText("17.35 days");
  await expect(lead).toContainText("7.77 days");
  const breakdown = card(page, "Logistics cost breakdown");
  await expect(breakdown.getByText(/^₱[0-9,.]+M$/).first()).toBeVisible();
  await breakdown.locator(".recharts-bar-rectangle").last().hover();
  const tooltip = breakdown.locator(".recharts-tooltip-wrapper");
  await expect(tooltip).toBeVisible();
  await expect(tooltip).toContainText("₱15,000,000.125");
  await expect(tooltip).toContainText("₱30,000,000.375");
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Report" }).click();
  const download = await downloadPromise;
  const csv = await readFile((await download.path())!, "utf8");
  expect(csv).toContain('"17.345678","7.765432"');
  expect(csv).toContain("30000000.375");
});

test("compact KPI comparisons preserve valid zero and supplied utilization, and reject missing or unready results", async ({
  page,
}) => {
  const responses = decisionResponses();
  const records = responses["/api/simulation/runs/19/kpis"].scenarios;
  records[0].kpis.find((k: any) => k.code === "STOCKOUT_OCCURRENCE").value = 0;
  records[1].kpis.find((k: any) => k.code === "STOCKOUT_OCCURRENCE").value =
    5875;
  for (const [index, value] of [0, 67.123456].entries()) {
    Object.assign(
      records[index].kpis.find((k: any) => k.code === "RESOURCE_UTILIZATION"),
      { value, status: "READY" },
    );
  }
  await api(page, responses);
  await page.goto("/comparison");
  const stockouts = page.getByRole("region", {
    name: "Stockout Occurrence",
    exact: true,
  });
  const utilization = page.getByRole("region", {
    name: "Resource Utilization",
    exact: true,
  });
  await expect(stockouts.locator("dd")).toHaveText(["0", "5,875"]);
  await expect(utilization.locator("dd")).toHaveText(["0.00%", "67.12%"]);
  for (const [index, basis] of [null, "  "].entries()) {
    records[index].kpis.find(
      (k: any) => k.code === "RESOURCE_UTILIZATION",
    ).calculation_basis = basis;
  }
  await page.reload();
  await expect(utilization.locator("dd")).toHaveText([
    "Not Available",
    "Not Available",
  ]);
  for (const scenario of records) {
    Object.assign(
      scenario.kpis.find((k: any) => k.code === "RESOURCE_UTILIZATION"),
      {
        calculation_basis:
          "Busy resource capacity-time / available resource capacity-time x 100.",
        notes: null,
      },
    );
  }
  await page.reload();
  await expect(utilization.locator("dd")).toHaveText(["0.00%", "67.12%"]);

  records[0].kpis = records[0].kpis.filter(
    (k: any) =>
      !["STOCKOUT_OCCURRENCE", "RESOURCE_UTILIZATION"].includes(k.code),
  );
  Object.assign(
    records[1].kpis.find((k: any) => k.code === "RESOURCE_UTILIZATION"),
    { status: "NOT_READY", value: 67.123456 },
  );
  records[1].kpis.find((k: any) => k.code === "STOCKOUT_OCCURRENCE").value =
    null;
  await page.reload();
  await expect(stockouts.locator("dd")).toHaveText([
    "Not Available",
    "Not Available",
  ]);
  await expect(utilization.locator("dd")).toHaveText([
    "Not Available",
    "Not Available",
  ]);
});

test("simulation scopes input evidence to its run, aligns eligibility, and displays lifecycle states without progress fiction", async ({
  page,
}) => {
  const responses = decisionResponses();
  const f: any = {
    id: "forecast-run-888:2027:P1:NCR",
    filters: { period: "2027", product: "P1", region: "NCR" },
    demand: 0.0005,
    simulationDemand: 0,
    simulationEligibleProducts: 0,
    products: 1,
    regions: 1,
    selectedModel: "SARIMA",
    methodology: { demandBasis: "Regional demand is allocated. LEGACY_TEXT" },
    productModels: [],
    series: [],
    performance: [],
    horizon: 52,
  };
  responses["/api/forecast-options"] = {
    periods: ["2027"],
    products: ["P1"],
    regions: ["NCR"],
  };
  responses["/api/forecasts"] = f;
  const evidence = assumptionsResponse();
  evidence.assumptions.push({
    id: "config:Centralized:Inventory_Policy",
    parameter: "Inventory/replenishment policy",
    value: "Stored reference policy",
    unit: null,
    scenario: "Centralized",
    sourceId: "current",
    rawStatus: "READY",
    readiness: "READY",
    applied: null,
    notes: "Current reference only",
    group: "NETWORK_CONFIGURATION",
  });
  let unavailable = false;
  const calls = await api(page, responses, () =>
    unavailable
      ? new Error("Configuration unavailable for this run.")
      : evidence,
  );
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/simulation");
    await expect(page.locator(".scenario-readiness")).toContainText(
      "Seven-KPI input evidence: NOT_READY",
    );
    await expect(
      page.getByRole("heading", { name: "Simulation Overview", exact: true }),
    ).toBeVisible();
    const context = card(page, "Simulation Overview");
    await expect(context).not.toContainText("2027 · P1 · NCR");
    await expect(
      context.getByRole("link", { name: "Review forecast" }),
    ).toHaveAttribute("href", "/forecast");
    await expect(context).not.toContainText("Stored results available");
    await expect(context).not.toContainText("Current forecast selection");
    await expect(context).not.toContainText("0.0005 units");
    await expect(context.locator(".simulation-overview-grid")).toContainText(
      "2026-01-04",
    );
    await expect(context).not.toContainText("0 units");
    await expect(context).not.toContainText("LEGACY_TEXT");
    await expect(context).not.toContainText("Regional demand");
    await expect(page.locator(".simulation-inputs")).not.toHaveAttribute(
      "open",
      "",
    );
    await page.locator(".simulation-inputs > summary").click();
    await expect(page.locator(".simulation-inputs")).toContainText(
      "Stored reference policy",
    );
    await expect(page.locator(".simulation-input-card dt")).toHaveText([
      "Inventory policy",
      "Replenishment lead-time reference",
      "Inventory policy",
      "Replenishment lead-time reference",
    ]);
    await expect(card(page, "Simulation Overview")).toContainText("364 days");
    await expect(
      card(page, "Scenario KPI Results").locator(".simulation-kpi-card"),
    ).toHaveCount(7);
    await expect(
      page.getByRole("button", {
        name: "New Simulation Execution — Not Connected",
      }),
    ).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  const stored = responses["/api/simulation/runs/latest"];
  for (const [raw, label] of [
    ["RUNNING", "Running"],
    ["COMPLETED", "Completed"],
    ["FAILED_VALIDATION", "Failed"],
    ["NOT_READY", "Not Ready"],
  ]) {
    stored.status = raw;
    await page.reload();
    await expect(
      card(page, "Simulation Overview").locator('.run-state[role="status"]'),
    ).toHaveText(label);
    await expect(page.locator("progress")).toHaveCount(0);
  }
  unavailable = true;
  await page.reload();
  await page.locator(".simulation-inputs > summary").click();
  await expect(
    page.locator(".simulation-inputs").getByRole("alert"),
  ).toContainText("Configuration unavailable for this run.");
  await expect(
    card(page, "Scenario KPI Results").locator(".simulation-kpi-card"),
  ).toHaveCount(7);
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
});

test("simulation visual KPIs retain actual values, scales, missing evidence and technical traceability", async ({
  page,
}, testInfo) => {
  const responses = decisionResponses();
  const calls = await api(page, responses, assumptionsResponse);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/simulation");
    await expect(page.locator(".simulation-kpi-card")).toHaveCount(7);
    await expect(page.locator("main table")).toHaveCount(0);
    await expect(page.locator(".simulation-inputs")).not.toHaveAttribute(
      "open",
      "",
    );
    const tlc = page.getByRole("article", {
      name: "Total Logistics Cost",
      exact: true,
    });
    await expect(tlc.locator(".simulation-kpi-value strong")).toHaveText([
      "Not Ready",
      "Not Ready",
    ]);
    await expect(tlc.locator(".simulation-kpi-track")).toHaveCount(0);
    await expect(tlc).not.toContainText("₱0");
    const resource = page.getByRole("article", {
      name: "Resource Utilization",
      exact: true,
    });
    await expect(resource.locator(".simulation-kpi-value strong")).toHaveText([
      "Not Available",
      "Not Available",
    ]);
    const service = page.getByRole("article", {
      name: "Delivery Service Level / OTIF",
      exact: true,
    });
    await expect(service.locator(".simulation-kpi-value strong")).toHaveText([
      "61.70%",
      "91.30%",
    ]);
    await expect(
      service.locator(".simulation-kpi-track > span").first(),
    ).toHaveAttribute("style", "width: 61.7%;");
    await expect(service).toContainText(
      "Decentralized: +29.60 percentage points",
    );
    const lead = page.getByRole("article", {
      name: "Delivery Lead Time",
      exact: true,
    });
    await expect(lead.locator(".simulation-kpi-value strong")).toHaveText([
      "17.3 days",
      "7.7 days",
    ]);
    await expect(lead).toContainText("Decentralized: 9.60 days shorter");
    const stockout = page.getByRole("article", {
      name: "Stockout Occurrence",
      exact: true,
    });
    await expect(stockout.locator(".simulation-kpi-value strong")).toHaveText([
      "47",
      "12",
      "19.40%",
      "8.20%",
    ]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`simulation-${width}.png`),
      fullPage: true,
    });
    await page.locator(".simulation-inputs > summary").click();
    await page.getByRole("link", { name: "Review Data & Assumptions" }).click();
    await expect(
      page.getByRole("link", { name: "View Technical Details" }),
    ).toHaveCount(0);
    await expect(page.locator("main details")).toHaveCount(0);
  }
  await page.goto("/simulation");
  const priorRefreshes = calls.filter((call) =>
    call.includes("/simulation/runs/latest"),
  ).length;
  await page.getByRole("button", { name: "Refresh stored run" }).click();
  await expect
    .poll(
      () =>
        calls.filter((call) => call.includes("/simulation/runs/latest")).length,
    )
    .toBeGreaterThan(priorRefreshes);
  costs(responses, true);
  await page.reload();
  const tlc = page.getByRole("article", {
    name: "Total Logistics Cost",
    exact: true,
  });
  await expect(tlc.locator(".simulation-kpi-value strong")).toHaveText([
    "₱1,000",
    "₱1,200",
  ]);
  await expect(tlc).toContainText("Decentralized: ₱200.00 more");
  responses["/api/simulation/runs/19/costs"].scenarios[1].costs[0].provisional =
    true;
  await page.reload();
  await expect(tlc.locator(".simulation-kpi-value strong")).toHaveText([
    "₱1,000",
    "Provisional",
  ]);
  await expect(tlc).toContainText("Comparison unavailable");
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
});

test("collapsed configuration uses verified policy labels without losing original evidence", async ({
  page,
}) => {
  const responses = decisionResponses();
  const evidence = assumptionsResponse();
  const policies = [
    "FORECAST_DRIVEN_IMPORT_COVERAGE",
    "MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE",
  ];
  for (const [index, scenario] of ["Centralized", "Decentralized"].entries()) {
    evidence.assumptions.push({
      id: `config:${scenario}:Inventory_Policy`,
      parameter: "Inventory/replenishment policy",
      value: policies[index],
      unit: null,
      scenario,
      sourceId: "current",
      rawStatus: "READY",
      readiness: "READY",
      applied: null,
      notes: "Reference only",
      group: "NETWORK_CONFIGURATION",
    });
    evidence.assumptions.push({
      id: `policy:duplicate:${scenario}`,
      parameter: "Inventory reference",
      value: policies[index],
      unit: null,
      scenario,
      sourceId: "current",
      rawStatus: "READY",
      readiness: "READY",
      applied: null,
      notes: null,
      group: "NETWORK_CONFIGURATION",
    });
  }
  await api(page, responses, () => evidence);
  await page.goto("/simulation");
  const inputs = page.locator(".simulation-inputs");
  await expect(inputs).not.toHaveAttribute("open", "");
  await inputs.locator("summary").click();
  await expect(
    inputs.getByText("Forecast-driven import coverage", { exact: true }),
  ).toHaveCount(1);
  await expect(
    inputs.getByText("Monthly review, two-month target coverage", {
      exact: true,
    }),
  ).toHaveCount(1);
  await expect(inputs).not.toContainText("Other inventory settings");
  await inputs.getByRole("link", { name: "Review Data & Assumptions" }).click();
  await expect(page.locator("main details")).toHaveCount(0);
  for (const policy of policies)
    await expect(page.locator("main")).not.toContainText(policy);
  await expect(
    page.getByRole("heading", { name: "Distribution Networks", exact: true }),
  ).toBeVisible();
});
