import { test, expect } from "@playwright/test";
import { weightedResponses } from "./fixtures/weighted-evaluation.mjs";

for (const mode of [
  "ready",
  "directional",
  "missing",
  "partial",
  "error",
] as const) {
  test(`overview preserves backend evidence and responsive layout: ${mode}`, async ({
    page,
  }) => {
    const stored = weightedResponses({ ready: mode === "ready" });
    // A directional backend preference alone must never become a final recommendation.
    if (mode === "directional") {
      stored["/api/simulation/runs/19/recommendation"].status = "READY";
      stored["/api/simulation/runs/19/recommendation"].recommended_scenario =
        "DECENTRALIZED";
    }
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
          json: {
            periods: ["2027"],
            products: ["All Products"],
            regions: ["All Regions"],
          },
        });
      if (path === "/api/forecasts")
        return route.fulfill({
          contentType: "application/json",
          body: JSON.stringify(
            mode === "missing"
              ? null
              : {
                  id: "forecast-run-42:2027:All Products:All Regions",
                  filters: {
                    period: "2027",
                    product: "All Products",
                    region: "All Regions",
                  },
                  demand: 125.375,
                  products: 3,
                  regions: 2,
                  series: [
                    { period: "2027-01-03", forecast: 50.125 },
                    { period: "2027-01-10", forecast: null },
                    { period: "2027-01-17", forecast: 75.25 },
                  ],
                },
          ),
        });
      if (mode === "error" && path === "/api/simulation/runs/latest")
        return route.fulfill({
          status: 503,
          json: { detail: "Stored results unavailable" },
        });
      if (mode === "partial" && path.endsWith("/evaluation"))
        return route.fulfill({
          status: 503,
          json: { detail: "Evaluation unavailable" },
        });
      return route.fulfill({
        contentType: "application/json",
        body: JSON.stringify(
          mode === "missing" ? null : (stored[path] ?? null),
        ),
      });
    });
    for (const width of [1440, 768, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.goto("/");
      const expected =
        mode === "ready"
          ? "Ready"
          : mode === "missing" || mode === "error"
            ? "Not Available"
            : "Not Ready";
      await expect(page.locator(".overview-stats .stat")).toHaveCount(3);
      await expect(
        page.locator(".overview-stats .stat").last().locator("strong"),
      ).toHaveText(expected);
      await expect(
        page.locator(".overview-readiness-item").last(),
      ).toContainText(expected);
      await expect(
        page.getByRole("heading", { name: "Analysis Workflow", exact: false }),
      ).toHaveCount(0);
      await expect(page.locator(".overview-stats")).not.toContainText(
        "Selected forecast model",
      );
      await expect(page.locator("main details")).toHaveCount(0);
      await expect(page.locator("main")).not.toContainText(
        /Stored analysis context|Latest forecast-run status|Changing forecast filters does not rerun/,
      );
      await expect(page.locator(".overview-readiness-item h3")).toHaveText([
        "Forecast",
        "Simulation",
        "Recommendation",
      ]);
      if (mode !== "missing" && mode !== "error") {
        await expect(
          page.locator(".overview-readiness-item").first(),
        ).toContainText("READY");
        await expect(page.locator(".overview-stored-context")).toContainText(
          "2026-01-04 → 2026-12-27",
        );
      }
      if (mode !== "missing") {
        await expect(
          page.locator(".overview-stats .stat").first(),
        ).toContainText("125.375");
        await expect(
          page.locator(".overview-stats .stat").nth(1),
        ).toContainText("3 products · 2 regions");
        await expect(
          page.getByRole("heading", { name: "Historical & Forecast Sales" }),
        ).toBeVisible();
        await expect(
          page.getByRole("img", { name: /Weekly Future Forecast/ }),
        ).toBeVisible();
      } else {
        await expect(page.locator(".overview-stats")).not.toContainText(
          "0 products",
        );
      }
      await expect(
        page.getByText("Supplier → Manila → Customer", { exact: true }),
      ).toBeVisible();
      await expect(
        page.getByText("Supplier → Distribution Hubs (Manila and Regional) → Customer", {
          exact: true,
        }),
      ).toBeVisible();
      await expect(
        page.getByRole("link", { name: "View Stored Simulation" }),
      ).toHaveAttribute("href", "/simulation");
      await expect(
        page.getByRole("link", { name: "Change Forecast" }),
      ).toHaveAttribute("href", "/forecast");
      await expect(
        page.getByRole("link", { name: "View Scenario Comparison" }),
      ).toHaveAttribute("href", "/comparison");
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
    }
  });
}
