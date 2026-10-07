import { test, expect, type Page } from "@playwright/test";

// Test-only API evidence. No forecast fixtures are used by the application.
function forecast(region = "All Regions") {
  return {
    id: `forecast-run-42:2027:Product A:${region}`,
    filters: { period: "2027", product: "Product A", region },
    demand: 125,
    simulationDemand: 73,
    simulationEligibleProducts: 1,
    products: 1,
    regions: region === "All Regions" ? 2 : 1,
    selectedModel: "SARIMA",
    productModels: [{ product: "Product A", model: "SARIMA" }],
    methodology: {
      frequency: "weekly",
      forecastYear: 2027,
      initialTrainingWeeks: 104,
      validationHorizonWeeks: 13,
      completedFolds: null,
      biasUnit: "units",
      biasDefinition: "Stored validation bias definition",
    },
    horizon: 2,
    series: [
      { period: "2027-01-03", forecast: 50 },
      { period: "2027-01-10", forecast: 75 },
    ],
    performance: [
      { model: "SARIMA", mae: 1.2, rmse: null, mape: undefined, bias: 0 },
      {
        model: "Exponential Smoothing",
        mae: 2.3,
        rmse: 3.4,
        mape: 4.5,
        bias: -1.6,
      },
    ],
  };
}
async function routeApi(
  page: Page,
  response: (region: string) => Promise<unknown> | unknown,
) {
  const calls: string[] = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request(),
      url = new URL(request.url());
    calls.push(`${request.method()} ${url.pathname}`);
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
          periods: ["2027"],
          products: ["Product A"],
          regions: ["All Regions", "NCR"],
        },
      });
    if (url.pathname === "/api/forecasts") {
      const body = await response(url.searchParams.get("region")!);
      if (body instanceof Error)
        return route.fulfill({ status: 422, json: { detail: body.message } });
      return route.fulfill({
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    }
    return route.fulfill({ contentType: "application/json", body: "null" });
  });
  return calls;
}
const card = (page: Page, title: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) });

test("forecast scope, selected accuracy and workload use API values and fit desktop, tablet and mobile", async ({
  page,
}) => {
  const calls = await routeApi(page, forecast);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/forecast");
    await expect(card(page, "Forecast scope")).toContainText("Product A");
    const metrics = card(page, "Model performance").locator(".stat strong");
    await expect(metrics).toHaveText([
      "1.2",
      "Not available",
      "Not available",
      "0.0",
    ]);
    const outlook = card(page, "Sales Forecast Outlook");
    await expect(outlook.locator(".recharts-legend-item-text")).toHaveText([
      "Future Forecast",
    ]);
    await expect(outlook).toContainText(
      "Validation/Test Prediction: Not available",
    );
    await expect(outlook).toContainText("Historical Actual: Not available");
    const workload = card(page, "Forecast → Estimated Fulfillment Workload");
    await expect(workload).toContainText("73 units");
    await expect(
      workload
        .locator("div")
        .filter({ has: page.getByText("Forecast run ID", { exact: true }) })
        .locator("dd"),
    ).toHaveText("42");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await expect(page.locator("main")).not.toContainText("NaN");
  }
  await page
    .getByLabel("Region / Location", { exact: true })
    .selectOption("NCR");
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(
    card(page, "Regional Sales Allocation").locator(
      ".recharts-legend-item-text",
    ),
  ).toHaveText(["Future Forecast · Regional Allocation"]);
  await card(page, "Model performance")
    .getByText("Compare evaluated models", { exact: true })
    .click();
  await expect(
    card(page, "Model performance")
      .getByRole("row")
      .filter({ hasText: "Exponential Smoothing" }),
  ).toContainText("4.5%");
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
  expect(calls.some((call) => call.includes("/analytics"))).toBeFalsy();
});

test("loading, no forecast, insufficient-history errors and retry do not manufacture results", async ({
  page,
}) => {
  let mode = "loading";
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await routeApi(page, async () => {
    if (mode === "loading") await pending;
    if (mode === "insufficient")
      return new Error("Insufficient historical sales for this product.");
    if (mode === "ready")
      return {
        ...forecast(),
        performance: [],
        simulationEligibleProducts: 0,
        simulationDemand: 0,
      };
    return null;
  });
  await page.goto("/forecast");
  await expect(
    page.getByRole("heading", { name: "Loading analysis" }),
  ).toBeVisible();
  mode = "empty";
  release();
  await expect(
    page.getByRole("heading", { name: "No forecast available" }),
  ).toBeVisible();
  await expect(page.locator(".stat")).toHaveCount(0);
  mode = "insufficient";
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Insufficient historical sales for this product.",
  );
  mode = "ready";
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    card(page, "Model performance").locator(".stat strong"),
  ).toHaveText(Array(4).fill("Not available"));
  await expect(
    card(page, "Forecast → Estimated Fulfillment Workload"),
  ).toContainText("Not ready — no simulation-eligible products");
});

test("supplied historical observations are separate from future forecasts without validation predictions", async ({
  page,
}) => {
  await routeApi(page, () => ({
    ...forecast(),
    series: [
      { period: "2026-12-20", historical: 18, forecast: null },
      { period: "2026-12-27", historical: null, forecast: null },
      ...forecast().series,
    ],
  }));
  await page.goto("/forecast");
  const outlook = card(page, "Sales Forecast Outlook");
  await expect(outlook.locator(".recharts-legend-item-text")).toHaveCount(2);
  expect(
    (
      await outlook.locator(".recharts-legend-item-text").allTextContents()
    ).sort(),
  ).toEqual(["Future Forecast", "Historical Actual"]);
  await expect(outlook).toContainText("recorded observations shown");
  await expect(outlook).toContainText(
    "Validation/Test Prediction: Not available",
  );
  await expect(card(page, "Forecast scope")).toContainText(
    "2026-12-20 → 2026-12-20",
  );
  await expect(outlook.locator(".recharts-line")).toHaveCount(2);
  await card(page, "Forecast breakdown").getByText("Weekly forecast quantities", { exact: true }).click();
  await expect(
    card(page, "Forecast breakdown")
      .getByRole("row")
      .filter({ hasText: "2026-12-27" }),
  ).toContainText("Not available");
});
