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

test("comparison prioritizes TLC and seven KPI groups without promoting incomplete costs or resource capacity", async ({
  page,
}) => {
  const responses = decisionResponses();
  costs(responses);
  await api(page, responses);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/comparison");
    const tlc = card(page, "Total Logistics Cost");
    await expect(tlc.locator(".stat strong")).toHaveText(
      Array(4).fill("Not ready"),
    );
    await expect(tlc).toContainText("Supplier → Manila transport unresolved");
    await expect(tlc).not.toContainText("₱0");
    const kpis = card(page, "KPI comparison");
    await expect(kpis.locator("tbody > tr")).toHaveCount(7);
    const resource = kpis
      .getByRole("row")
      .filter({ hasText: "Resource Utilization" });
    await expect(resource).toContainText("Not ready");
    await expect(resource).not.toContainText("0.0%");
    const breakdown = card(page, "Logistics cost breakdown");
    await expect(breakdown.locator("tbody > tr")).toHaveCount(1);
    await expect(breakdown).toContainText("Stored approved transfer");
    await expect(breakdown).not.toContainText("₱2,468");
    await expect(card(page, "Cost–Service Trade-off")).toContainText(
      "is not ready",
    );
    await expect(card(page, "Regional comparison")).toContainText(
      "not available",
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    const headings = await page
      .locator("main .card-heading > h2")
      .allTextContents();
    expect(headings.indexOf("Total Logistics Cost")).toBeLessThan(
      headings.indexOf("KPI comparison"),
    );
    expect(headings.indexOf("KPI comparison")).toBeLessThan(
      headings.indexOf("Logistics cost breakdown"),
    );
  }
});

test("complete backend TLC totals enable display differences and two cost-service points", async ({
  page,
}) => {
  const responses = decisionResponses();
  costs(responses, true);
  await api(page, responses);
  await page.goto("/comparison");
  const tlc = card(page, "Total Logistics Cost");
  await expect(tlc.locator(".stat strong")).toHaveText([
    "₱1,000",
    "₱1,200",
    "₱200",
    "+20.0%",
  ]);
  const tradeoff = card(page, "Cost–Service Trade-off");
  await expect(tradeoff.locator(".recharts-scatter-symbol")).toHaveCount(2);
  await expect(tradeoff).toContainText("Delivery Service Level (%)");
  await expect(page.locator("main")).not.toContainText("Frontier");
  // One authoritative total becoming provisional removes both comparison deltas and the plot.
  responses["/api/simulation/runs/19/costs"].scenarios[1].costs[0].provisional =
    true;
  await page.reload();
  await expect(tlc.locator(".stat strong")).toHaveText([
    "₱1,000",
    "Provisional",
    "Not ready",
    "Not ready",
  ]);
  await expect(tradeoff.locator(".recharts-scatter-symbol")).toHaveCount(0);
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
    await expect(
      page.getByRole("heading", { name: "Simulation Context", exact: true }),
    ).toBeVisible();
    const context = card(page, "Current forecast view");
    await expect(context).toContainText("0.0005 units");
    await expect(context).toContainText(
      "Not ready — no simulation-eligible products",
    );
    await expect(context).not.toContainText("0 units");
    await expect(context).not.toContainText("LEGACY_TEXT");
    await expect(context).not.toContainText("Regional demand");
    await expect(card(page, "Configuration / Inputs")).toContainText(
      "Stored reference policy",
    );
    await expect(card(page, "Configuration / Inputs")).toContainText(
      "Historical run binding not established",
    );
    await expect(card(page, "Stored comparison")).toContainText("364 days");
    await expect(
      card(page, "Scenario Results").locator("tbody > tr"),
    ).toHaveCount(7);
    await expect(
      page.getByRole("button", {
        name: "New Simulation Execution — Not Connected",
      }),
    ).toBeDisabled();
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
    await expect(card(page, "Run Status").getByRole("status")).toHaveText(
      label,
    );
    await expect(page.locator("progress")).toHaveCount(0);
  }
  unavailable = true;
  await page.reload();
  await expect(
    card(page, "Configuration / Inputs").getByRole("alert"),
  ).toContainText("Configuration unavailable for this run.");
  await expect(
    card(page, "Scenario Results").locator("tbody > tr"),
  ).toHaveCount(7);
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
});
