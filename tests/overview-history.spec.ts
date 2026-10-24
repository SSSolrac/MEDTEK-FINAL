import { test, expect, type Page } from "@playwright/test";

const filters = {
  period: "2026",
  product: "All Products",
  region: "All Regions",
};
const forecast = {
  id: "forecast-run-42:2026:All Products:All Regions",
  filters,
  demand: 225,
  products: 2,
  regions: 3,
  horizon: 3,
  simulationDemand: 200,
  simulationEligibleProducts: 2,
  selectedModel: "SARIMA",
  productModels: [],
  performance: [],
  methodology: {
    frequency: "weekly",
    forecastYear: 2026,
    initialTrainingWeeks: 104,
    validationHorizonWeeks: 13,
    completedFolds: null,
    biasUnit: "units",
    biasDefinition: "Stored bias",
  },
  series: [
    { period: "2026-01-04", forecast: 100 },
    { period: "2026-01-11", forecast: 0 },
    { period: "2026-01-18", forecast: 125 },
  ],
};
const enriched = {
  ...forecast,
  series: [
    { period: "2025-12-07", historical: 18 },
    { period: "2025-12-14", historical: null },
    { period: "2025-12-21", historical: 30 },
    { period: "2025-12-28", historical: 25 },
    ...forecast.series,
  ],
  historicalContext: {
    status: "AVAILABLE",
    source: "Current sales Data Mart",
    reason: "Current curated sales, not a saved training snapshot.",
    start: "2025-12-07",
    end: "2025-12-28",
    productsWithRecords: 2,
    forecastProducts: 2,
  },
};
async function mockApi(page: Page, history: () => unknown | Promise<unknown>) {
  const calls: string[] = [];
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    calls.push(url.pathname + url.search);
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
    if (url.pathname === "/api/forecast-options")
      return route.fulfill({
        json: {
          periods: ["2026"],
          products: ["All Products"],
          regions: ["All Regions"],
        },
      });
    if (url.pathname === "/api/forecasts") {
      const result =
        url.searchParams.get("include_history") === "true"
          ? await history()
          : forecast;
      return result instanceof Error
        ? route.fulfill({ status: 503, json: { detail: result.message } })
        : route.fulfill({ json: result });
    }
    return route.fulfill({ json: null });
  });
  return calls;
}
const chart = (page: Page) =>
  page.locator("section.card").filter({
    has: page.getByRole("heading", {
      name: "Historical & Forecast Sales",
      exact: true,
    }),
  });

test("overview combines actual history and forecast with distinct line styles and real dates", async ({
  page,
}, testInfo) => {
  const calls = await mockApi(page, () => enriched);
  await page.goto("/");
  await expect(chart(page).locator(".recharts-line")).toHaveCount(2);
  await expect(
    chart(page).locator('.recharts-line-curve[name="Historical Actual"]'),
  ).not.toHaveAttribute("stroke-dasharray");
  await expect(
    chart(page).locator('.recharts-line-curve[name="Future Forecast"]'),
  ).toHaveAttribute("stroke-dasharray", "5 4");
  await expect(chart(page).locator(".recharts-legend-item-text")).toHaveText([
    "Historical Actual",
    "Future Forecast",
  ]);
  await expect(chart(page)).toContainText("Historical Actual");
  await expect(chart(page)).toContainText("Future Forecast");
  await expect(chart(page)).toContainText("2025-12-07 → 2025-12-28");
  await expect(page.locator(".overview-stats")).toContainText("225");
  expect(
    calls.filter((call) => call.includes("include_history=true")),
  ).toHaveLength(1);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect(chart(page)).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      )
      .toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`overview-history-${width}.png`),
      fullPage: true,
    });
  }
});

test("missing historical data keeps the actual forecast visible with an honest notice", async ({
  page,
}) => {
  await mockApi(page, () => ({
    ...forecast,
    historicalContext: {
      ...enriched.historicalContext,
      status: "UNAVAILABLE",
      reason: "No eligible historical sales match this scope.",
    },
  }));
  await page.goto("/");
  await expect(chart(page)).toContainText(
    "No eligible historical sales match this scope.",
  );
  await expect(chart(page).locator(".recharts-line")).toHaveCount(1);
  await expect(chart(page)).toContainText("Future Forecast");
  await expect(chart(page)).not.toContainText("Historical Actual");
  await expect(page.locator(".overview-stats")).toContainText("225");
});

test("a failed history request can be retried without replacing the forecast or its summary", async ({
  page,
}) => {
  let attempts = 0;
  await mockApi(page, () =>
    ++attempts === 1 ? new Error("Historical service unavailable") : enriched,
  );
  await page.goto("/");
  await expect(chart(page).locator(".recharts-line")).toHaveCount(1);
  await page
    .getByRole("button", { name: "Retry history", exact: true })
    .click();
  await expect(chart(page).locator(".recharts-line")).toHaveCount(2);
  await expect(page.locator(".overview-stats")).toContainText("225");
  expect(attempts).toBe(2);
});
