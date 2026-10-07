import { test, expect } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("overview keeps the six DSS steps and stored statuses visible without a selected forecast", async ({
  page,
}) => {
  const stored = decisionResponses();
  let missing = false;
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
    if (path === "/api/forecast-options")
      return route.fulfill({
        json: { periods: [], products: [], regions: [] },
      });
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(missing ? null : (stored[path] ?? null)),
    });
  });
  const steps = [
    "Historical Sales",
    "Sales Forecast",
    "Estimated Fulfillment Workload",
    "Logistics Simulation",
    "KPI Comparison",
    "Decision Support",
  ];
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/");
    await expect(page.locator(".workflow-step h3")).toHaveText(steps);
    const status = page
      .locator("section.card")
      .filter({
        has: page.getByRole("heading", {
          name: "Analysis status",
          exact: true,
        }),
      });
    await expect(
      status
        .locator("div")
        .filter({
          has: page.locator("dt").filter({ hasText: "Latest forecast status" }),
        })
        .locator("dd"),
    ).toHaveText("Not available");
    await expect(status).toContainText("2026-01-04 → 2026-12-27");
    await expect(status.locator(".result-badge")).toHaveText("Not Ready");
    await expect(page.locator(".stat")).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  missing = true;
  await page.reload();
  await expect(page.locator(".result-badge")).toHaveText("Not Ready");
  await expect(page.locator("main")).not.toContainText("2026-01-04");
  await expect(page.locator("main")).not.toContainText("₱0");
});
