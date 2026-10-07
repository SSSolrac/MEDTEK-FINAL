import { readFile } from "node:fs/promises";
import { test, expect, type Page } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";
import { distributionResponse } from "./fixtures/distribution-models.mjs";
const card = (page: Page, name: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name, exact: true }) });
async function api(
  page: Page,
  responses: Record<string, any>,
  options: { recommendationFailed?: boolean; evidence?: unknown } = {},
) {
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Reviewer",
            email: "review@example.test",
          },
        },
      });
    if (path === "/api/assumptions")
      return route.fulfill({
        contentType: "application/json",
        body: JSON.stringify(options.evidence ?? null),
      });
    if (path.endsWith("/recommendation") && options.recommendationFailed)
      return route.fulfill({
        status: 404,
        json: { detail: "Recommendation not found." },
      });
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(responses[path] ?? null),
    });
  });
}

test("Overview, Decision Support and CSV agree that a backend READY direction is not a final weighted recommendation", async ({
  page,
}) => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "READY",
    recommendedScenario: "DECENTRALIZED",
  });
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  responses["/api/simulation/runs/19/kpis"].scenarios.forEach((scenario, i) =>
    scenario.kpis.forEach((kpi) => {
      kpi.status = "READY";
      if (kpi.code === "TOTAL_LOGISTICS_COST") kpi.value = i ? 1200 : 1000;
      if (kpi.code === "RESOURCE_UTILIZATION") kpi.value = i ? 75 : 65;
    }),
  );
  responses["/api/simulation/runs/19/costs"].scenarios.forEach((scenario, i) =>
    Object.assign(scenario.costs[0], {
      amount: i ? 1200 : 1000,
      status: "READY",
      provisional: false,
    }),
  );
  await api(page, responses);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/");
    await expect(
      card(page, "Analysis status").locator(".result-badge"),
    ).toHaveText("Not Ready");
    await page.goto("/decision");
    await expect(card(page, "Recommendation readiness")).toContainText(
      "Recommendation not ready",
    );
    await expect(
      page.getByRole("heading", {
        name: "Best-Performing Evaluated Configuration",
        exact: true,
      }),
    ).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  await page.goto("/comparison");
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Report" }).click();
  const download = await downloadPromise;
  const csv = await readFile((await download.path())!, "utf8");
  expect(csv).toContain('"Final DSS recommendation readiness","Not Ready"');
  expect(csv).toContain('"Final recommendation",""');
  expect(csv).toContain(
    '"Scenario (stored; not a final decision)","Decentralized"',
  );
});

test("recommendation HTTP failure and an absent scenario preserve successful KPI and cost evidence", async ({
  page,
}) => {
  const responses = decisionResponses();
  Object.assign(
    responses["/api/simulation/runs/19/costs"].scenarios[0].costs[2],
    { amount: 123, status: "READY", provisional: false },
  );
  const options = { recommendationFailed: true };
  await api(page, responses, options);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/comparison");
    await expect(
      page.getByText("Some stored evidence is unavailable"),
    ).toBeVisible();
    await expect(
      page
        .locator(".logistics-kpis")
        .getByRole("row")
        .filter({ hasText: "Delivery Lead Time" }),
    ).toContainText("17.3 days");
    await expect(card(page, "Logistics cost breakdown")).toContainText("₱123");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  responses["/api/simulation/runs/19/kpis"].scenarios = responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios.slice(0, 1);
  responses["/api/simulation/runs/19/costs"].scenarios = responses[
    "/api/simulation/runs/19/costs"
  ].scenarios.slice(0, 1);
  await page.reload();
  const lead = page
    .locator(".logistics-kpis")
    .getByRole("row")
    .filter({ hasText: "Delivery Lead Time" });
  await expect(lead.locator("td").nth(0)).toContainText("17.3 days");
  await expect(lead.locator("td").nth(1)).toContainText("Not ready");
  await expect(lead.locator("td").nth(1)).not.toContainText("0.0");
  const costs = card(page, "Logistics cost breakdown").locator("tbody tr");
  await expect(costs).toContainText("₱123");
  await expect(costs.locator("td").nth(1)).toContainText("No data available");
  await expect(costs.locator("td").nth(1)).not.toContainText("₱0");
  await expect(page.locator("main")).not.toContainText("NaN");
});

test("distribution paths fit mobile and configuration wording is presentation-only", async ({
  page,
}) => {
  const responses = decisionResponses(),
    evidence = distributionResponse();
  evidence.networks[1].mappings[0].notes =
    "Luzon demand served from Manila HQ.";
  evidence.assumptions.push({
    id: "legacy-label",
    parameter: "Regional demand methodology",
    value: "Reference only",
    unit: "MONTHS_OF_EXPECTED_DEMAND",
    scenario: null,
    sourceId: "current",
    rawStatus: "READY",
    readiness: "READY",
    applied: null,
    notes: "Two months of expected demand coverage",
    group: "NETWORK_CONFIGURATION",
  });
  const original = JSON.stringify(evidence);
  await api(page, responses, { evidence });
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/models");
    await expect(page.locator(".network.decentralized strong")).toHaveText([
      "Supplier",
      "Manila",
      "Regional Hub",
      "Customer",
    ]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await expect(page.locator("main")).toContainText(
      "applicable fulfillment workload",
    );
    await expect(page.locator("main")).not.toContainText("Luzon demand");
    await page.goto("/assumptions");
    await expect(page.locator("main")).toContainText(
      "regional forecasted-sales allocation methodology",
    );
    await expect(page.locator("main")).not.toContainText(
      "MONTHS_OF_EXPECTED_DEMAND",
    );
    await expect(page.locator("main")).not.toContainText(
      "expected demand coverage",
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  expect(JSON.stringify(evidence)).toBe(original);
});
