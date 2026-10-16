import { test, expect } from "@playwright/test";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("assumptions uses the stored run ID and displays scoped evidence without promoting supporting references", async ({
  page,
}) => {
  let evidence = assumptionsResponse();
  const stored = decisionResponses();
  const calls: { url: string; method: string }[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    calls.push({ url: request.url(), method: request.method() });
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Review User",
            email: "review@example.test",
          },
        },
      });
    if (url.pathname === "/api/assumptions")
      return route.fulfill({ json: evidence });
    return route.fulfill({ json: stored[url.pathname] ?? null });
  });
  await page.goto("/assumptions");

  const main = page.locator("main");
  await expect(main.locator("h2")).toHaveText([
    "Overview",
    "Forecasting & Simulation Configuration",
    "Distribution Networks",
  ]);
  await expect(main).toContainText("Simulation 19 · Forecast 7");
  await expect(main).not.toContainText(
    /Stored-run status|Readiness & Assumptions|Technical Details|Inventory Replenishment:|Forecasted Sales Allocation/,
  );
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: `test-results/assumptions-final-${width}.png`,
      fullPage: true,
    });
  }
  evidence.assumptions.push({
    id: "regional-allocation",
    parameter: "Regional demand methodology",
    value: "Historical regional-share allocation",
    unit: null,
    scenario: null,
    sourceId: "stored",
    group: "METHODOLOGY",
    readiness: "READY",
    rawStatus: "READY",
    applied: null,
    notes: null,
  });
  await page.reload();
  await expect(main).toContainText("Forecasted Sales Allocation");
  evidence.assumptions.push({
    id: "config:Decentralized:Inventory_Policy",
    parameter: "Inventory/replenishment policy",
    value: "MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE",
    unit: null,
    scenario: "Decentralized",
    sourceId: "current",
    group: "NETWORK_CONFIGURATION",
    readiness: "READY",
    rawStatus: "READY",
    applied: true,
    notes: null,
  });
  await page.reload();
  await expect(main).not.toContainText("Inventory Replenishment:");
  evidence.assumptions.at(-1)!.sourceId = "stored";
  await page.reload();
  await expect(main).toContainText(
    "Inventory Replenishment: Monthly review, two-month target coverage",
  );
  evidence.assumptions.at(-1)!.applied = null;
  await page.reload();
  await expect(main).not.toContainText("Inventory Replenishment:");
  expect(calls.every((call) => call.method === "GET")).toBeTruthy();
  const call = calls.find(
    (call) => new URL(call.url).pathname === "/api/assumptions",
  )!;
  expect(new URL(call.url).searchParams.get("simulation_run_id")).toBe("19");
});
