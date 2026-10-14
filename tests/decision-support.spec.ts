import { test, expect } from "@playwright/test";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("stored NOT_READY recommendation leaves service findings and exact blockers visible", async ({
  page,
}) => {
  let responses = decisionResponses();
  const calls: string[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    calls.push(`${request.method()} ${new URL(request.url()).pathname}`);
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "reviewer",
            name: "Review User",
            email: "review@example.test",
          },
        },
      });
    if (path === "/api/assumptions")
      return route.fulfill({ json: assumptionsResponse() });
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(responses[path] ?? null),
    });
  });
  await page.goto("/decision");
  const card = (title: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const service = card("Service findings");
  await expect(service).toBeVisible();
  await expect(service.getByText("17.3 days", { exact: true })).toBeVisible();
  await expect(service.getByText("7.7 days", { exact: true })).toBeVisible();
  await expect(
    service.getByRole("row").filter({ hasText: "Lead Time" }),
  ).toContainText("Decentralized");
  await expect(service.getByText("91.3%", { exact: true })).toBeVisible();
  const cost = card("Cost readiness");
  await expect(cost).toContainText("Total Logistics Cost");
  await expect(cost).toContainText("NOT_READY");
  // The exact TLC blocker is visible without opening audit details.
  const blockers =
    responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0]
      .blocker_message;
  await expect(
    cost
      .locator("p")
      .filter({ hasText: `Stored TLC blockers: ${blockers}` })
      .first(),
  ).toBeVisible();
  await cost.getByText("Stored cost component readiness", { exact: true }).click();
  await expect(
    cost
      .getByRole("row")
      .filter({ hasText: "Customer delivery transport" })
      .first(),
  ).toContainText("PROVISIONAL");
  await expect(card("Resource Utilization")).toContainText("NOT_READY");
  await expect(card("Resource Utilization")).toContainText(
    "No defensible resource-capacity denominator",
  );
  await expect(card("Recommendation readiness")).toContainText("NOT_READY");
  await expect(card("Recommendation readiness")).toContainText(
    "No final scenario winner is justified",
  );
  await expect(
    page.getByText("RECOMMENDED CONFIGURATION", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText(/Stored cost-service recommendation:/),
  ).toHaveCount(0);

  responses = decisionResponses({ leadTime: [2.6, 32.8] });
  await page.reload();
  await expect(service.getByText("2.6 days", { exact: true })).toBeVisible();
  await expect(service.getByText("32.8 days", { exact: true })).toBeVisible();
  const lead = service.getByRole("row").filter({ hasText: "Lead Time" });
  await expect(lead.locator("td").last()).toHaveText("Centralized");
  await expect(service.getByText("17.3 days", { exact: true })).toHaveCount(0);
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
  expect(calls.some((call) => /\/api\/analytics/.test(call))).toBeFalsy();
});

test("weighted recommendation stays unavailable despite a READY cost-service selection, and values agree with comparison", async ({
  page,
}) => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "READY",
    recommendedScenario: "DECENTRALIZED",
  });
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  responses["/api/simulation/runs/19/recommendation"].summary =
    "Decentralized is recommended under modeled conditions.";
  responses["/api/simulation/runs/19/kpis"].scenarios.forEach((scenario, i) => {
    scenario.kpis.forEach((kpi) => {
      kpi.status = "READY";
      if (kpi.code === "TOTAL_LOGISTICS_COST") kpi.value = i ? 1200 : 1000;
      if (kpi.code === "RESOURCE_UTILIZATION") kpi.value = i ? 75 : 65;
    });
  });
  responses["/api/simulation/runs/19/costs"].scenarios.forEach(
    (scenario, i) => {
      Object.assign(scenario.costs[0], {
        amount: i ? 1200 : 1000,
        status: "READY",
        provisional: false,
      });
    },
  );
  const provenance = assumptionsResponse();
  provenance.assumptions.push({
    id: "config:Centralized:Inventory_Policy",
    parameter: "Inventory/replenishment policy",
    value: "RECORDED_REFERENCE_POLICY",
    unit: null,
    scenario: "Centralized",
    sourceId: "current",
    readiness: "READY",
    rawStatus: null,
    applied: null,
    notes: "Current reference only",
    group: "NETWORK_CONFIGURATION",
  });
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
    if (path === "/api/assumptions") {
      expect(
        new URL(route.request().url()).searchParams.get("simulation_run_id"),
      ).toBe("19");
      return route.fulfill({ json: provenance });
    }
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(responses[path] ?? null),
    });
  });
  const card = (name: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name, exact: true }) });
  let displayedTotals: string[] = [];
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    const readiness = card("Recommendation readiness");
    await expect(readiness).toContainText("Recommendation not ready");
    await expect(readiness).toContainText("Withheld — insufficient evidence");
    await expect(readiness).not.toContainText("Decentralized is recommended");
    await expect(
      page.getByRole("heading", {
        name: "Best-Performing Evaluated Configuration",
        exact: true,
      }),
    ).toHaveCount(0);
    await expect(
      card("KPI weights · manuscript reference").locator("tbody td"),
    ).toHaveText(["30%", "20%", "15%", "15%", "10%", "5%", "5%"]);
    await expect(card("Weighted KPI contributions")).toContainText(
      "Not available",
    );
    await expect(card("Weighted KPI contributions").locator("svg")).toHaveCount(
      0,
    );
    await expect(card("Cost–Service Summary")).toContainText("29.6 pp");
    await expect(
      card("Cost–Service Summary").locator(".stat strong"),
    ).toHaveText(["Not available", "Not available"]);
    await expect(card("Evidence and assumptions")).toContainText(
      "RECORDED REFERENCE POLICY",
    );
    await expect(card("Evidence and assumptions")).toContainText(
      "only when run binding is explicitly confirmed",
    );
    displayedTotals = await card("Total Logistics Cost")
      .locator(".stat strong")
      .allTextContents();
    expect(displayedTotals).toEqual(["₱1,000", "₱1,200", "₱200", "+20.0%"]);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  await page.goto("/comparison");
  await expect(card("Total Logistics Cost").locator(".stat strong")).toHaveText(
    displayedTotals,
  );
});
