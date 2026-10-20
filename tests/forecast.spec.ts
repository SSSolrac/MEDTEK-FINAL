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
  response: (region: string, product: string) => Promise<unknown> | unknown,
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
          products: ["Product A", "Product B", "All Products"],
          regions: ["All Regions", "NCR"],
        },
      });
    if (url.pathname === "/api/forecasts") {
      const body = await response(
        url.searchParams.get("region")!,
        url.searchParams.get("product")!,
      );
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
  title === "Model Performance"
    ? page.locator("details.forecast-performance-panel")
    : page.locator("section.card").filter({
        has: page.getByRole("heading", { name: title, exact: true }),
      });
async function openPerformance(page: Page) {
  const performance = card(page, "Model Performance");
  if (!(await performance.getAttribute("open")))
    await performance.locator(":scope > summary").click();
  return performance;
}

test("forecast scope, selected accuracy and workload use API values and fit desktop, tablet and mobile", async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  const calls = await routeApi(page, forecast);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/forecast");
    await expect(page.locator(".forecast-scope-label")).toContainText(
      "Product A",
    );
    const metrics = (await openPerformance(page)).locator(
      ".forecast-metrics dd",
    );
    await expect(metrics).toHaveText([
      "1.2",
      "Not available",
      "Not available",
      "0.0",
    ]);
    const outlook = card(page, "Forecasted Sales Trend (2027)");
    await expect(outlook).toContainText(
      "Historical weekly values are not included with this forecast; only forecast values are shown.",
    );
    await expect(outlook.locator(".recharts-legend-item-text")).toHaveText([
      "Future Forecast",
    ]);
    await expect(outlook).not.toContainText("Validation/Test Prediction");
    await expect(outlook.locator(".recharts-line")).toHaveCount(1);
    const workload = card(page, "Forecast to Simulation");
    await expect(workload).toContainText("73 units");
    await workload.getByText("Technical Details", { exact: true }).click();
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
    await workload.getByText("Technical Details", { exact: true }).click();
    await expect(workload.locator("details")).not.toHaveAttribute("open", "");
    if (width === 390) {
      const cards = page.locator(".forecast-summary .stat");
      const first = await cards.nth(0).boundingBox();
      const second = await cards.nth(1).boundingBox();
      expect(second!.y).toBeGreaterThanOrEqual(first!.y + first!.height);
    }
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: testInfo.outputPath(`forecast-${width}.png`),
      fullPage: true,
    });
  }
  await page
    .getByLabel("Region / Location", { exact: true })
    .selectOption("NCR");
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(
    card(page, "Forecasted Sales Trend (2027)").locator(
      ".recharts-legend-item-text",
    ),
  ).toHaveText(["Future Forecast · Regional Allocation"]);
  await (
    await openPerformance(page)
  )
    .getByText("Compare evaluated models", { exact: true })
    .click();
  await expect(
    card(page, "Model Performance")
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
    (await openPerformance(page)).locator(".forecast-metrics dd"),
  ).toHaveText(Array(4).fill("Not available"));
  await expect(card(page, "Forecast to Simulation")).toContainText(
    "Not eligible for simulation",
  );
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
  const outlook = card(page, "Forecasted Sales Trend (2027)");
  await expect(outlook).not.toContainText(
    "Historical weekly values are not included",
  );
  await expect(outlook.locator(".recharts-legend-item-text")).toHaveCount(2);
  expect(
    (
      await outlook.locator(".recharts-legend-item-text").allTextContents()
    ).sort(),
  ).toEqual(["Future Forecast", "Historical Actual"]);
  await expect(outlook).not.toContainText("Validation/Test Prediction");
  await card(page, "Forecast to Simulation")
    .getByText("Technical Details", { exact: true })
    .click();
  await expect(card(page, "Forecast to Simulation")).toContainText(
    "2026-12-20 → 2026-12-20",
  );
  await expect(outlook.locator(".recharts-line")).toHaveCount(2);
  const curves = outlook.locator(".recharts-line-curve");
  await expect(curves.nth(0)).not.toHaveAttribute("stroke-dasharray");
  await expect(curves.nth(1)).toHaveAttribute("stroke-dasharray", "5 4");
  await page
    .getByLabel("Forecast month", { exact: true })
    .selectOption("2026-12");
  await expect(
    card(page, "Weekly Forecast Breakdown")
      .getByRole("listitem")
      .filter({ hasText: "2026-12-27" }),
  ).toContainText("Not available");
});

test("month filtering and top product selection use loaded evidence", async ({
  page,
}) => {
  const calls = await routeApi(page, (region, product) => ({
    ...forecast(region),
    id: `forecast-run-42:2027:${product}:${region}`,
    filters: { period: "2027", product, region },
    products: product === "All Products" ? 23 : 1,
    demand: 0.125,
    horizon: product === "Product B" ? 1 : 7,
    selectedModel:
      product === "All Products"
        ? "Per-product selection"
        : product === "Product B"
          ? "Exponential Smoothing"
          : "SARIMA",
    series:
      product === "Product B"
        ? [{ period: "2027-03-07", forecast: 0.125 }]
        : [
            { period: "2027-02-14", forecast: null },
            { period: "2027-01-03", forecast: 0.025 },
            { period: "2027-01-10", forecast: 0.025 },
            { period: "2027-01-17", forecast: 0.025 },
            { period: "2027-01-24", forecast: 0.025 },
            { period: "2027-01-31", forecast: 0.025 },
            { period: "2027-02-07", forecast: 0 },
          ],
    productModels: Array.from({ length: 23 }, (_, index) => ({
      product: `Product ${String(index + 1).padStart(2, "0")}`,
      model: index % 2 ? "Exponential Smoothing" : "SARIMA",
    })),
  }));
  await page.goto("/forecast");
  const breakdown = card(page, "Weekly Forecast Breakdown");
  await expect(page.locator(".forecast-summary .stat").first()).toContainText(
    "0.125",
  );
  await expect(page.locator(".forecast-summary .stat").nth(1)).toContainText(
    "7 weeks",
  );
  await expect(page.getByLabel("Forecast month")).toHaveValue("2027-01");
  await expect(page.getByLabel("Forecast month").locator("option")).toHaveText([
    "January 2027",
    "February 2027",
  ]);
  await expect(breakdown.getByRole("listitem")).toHaveCount(5);
  await expect(breakdown.locator("time")).toHaveText([
    "2027-01-03",
    "2027-01-10",
    "2027-01-17",
    "2027-01-24",
    "2027-01-31",
  ]);
  await page.getByLabel("Forecast month").selectOption("2027-02");
  await expect(breakdown.locator(".forecast-week-labels strong")).toHaveText([
    "0",
    "Not available",
  ]);
  await expect(
    page.getByText("Product Model Directory", { exact: true }),
  ).toHaveCount(0);
  await expect(page.locator(".methodology-disclosure")).toHaveCount(0);
  await page.getByLabel("Product", { exact: true }).selectOption("Product B");
  // Draft changes must not replace results before Apply Filters.
  await expect(page.locator(".forecast-scope-label")).toContainText(
    "Product A",
  );
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(page.getByLabel("Forecast month")).toHaveValue("2027-03");
  await expect(page.locator(".forecast-summary .stat").nth(1)).toContainText(
    "1 week",
  );
  await expect(
    (await openPerformance(page)).locator(".forecast-metrics dd"),
  ).toHaveText(["2.3", "3.4", "4.5%", "-1.6"]);
  await expect(page.locator(".forecast-summary .stat").last()).toContainText(
    "Exponential Smoothing",
  );
  await page
    .getByLabel("Product", { exact: true })
    .selectOption("All Products");
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(await openPerformance(page)).toContainText(
    "Select a product to view its model performance.",
  );
  await expect(
    (await openPerformance(page)).locator(".forecast-metrics"),
  ).toHaveCount(0);
  await expect(page.locator(".forecast-summary .stat").last()).toContainText(
    "Per-product selection",
  );
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    const performance = card(page, "Model Performance");
    if (await performance.getAttribute("open"))
      await performance.locator(":scope > summary").click();
    await expect(card(page, "Model Performance")).toBeVisible();
    expect(
      await card(page, "Model Performance").evaluate(
        (el) => el.getBoundingClientRect().height,
      ),
    ).toBeLessThan(180);
    await expect(breakdown.getByRole("listitem")).toHaveCount(5);
    for (const row of await breakdown.getByRole("listitem").all()) {
      const date = await row.locator("time").boundingBox();
      const quantity = await row.locator("strong").boundingBox();
      expect(date!.x + date!.width).toBeLessThanOrEqual(quantity!.x);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
  await page
    .getByRole("link", { name: "View Stored Simulation", exact: true })
    .click();
  await expect(page).toHaveURL(/\/simulation$/);
});

test("no forecast rows and missing numeric evidence remain unavailable", async ({
  page,
}) => {
  await routeApi(page, () => ({
    ...forecast(),
    series: [],
    demand: null,
    simulationDemand: null,
    horizon: null,
    performance: [],
    productModels: [],
    methodology: {
      ...forecast().methodology,
      initialTrainingWeeks: null,
      validationHorizonWeeks: null,
    },
  }));
  await page.goto("/forecast");
  await expect(card(page, "Weekly Forecast Breakdown")).toContainText(
    "No forecast rows available.",
  );
  await expect(page.getByLabel("Forecast month")).toHaveCount(0);
  await expect(card(page, "Forecasted Sales Trend (2027)")).toContainText(
    "Forecast series not available",
  );
  await expect(
    page.locator(".forecast-summary .stat").first().locator("strong"),
  ).toHaveText("Not available");
  await expect(
    page.locator(".forecast-summary .stat").nth(1).locator("strong"),
  ).toHaveText("Not available");
  await expect(
    card(page, "Forecast to Simulation")
      .locator(".forecast-workload-summary dd")
      .nth(2),
  ).toHaveText("Not available");
  await page.goto("/assumptions");
  await expect(page.locator(".assumptions-scenario").first()).toContainText(
    "Rolling-origin",
  );
  await expect(page.locator("main details")).toHaveCount(0);
});

test("monthly quantity bars reflect only finite backend quantities and preserve zero and missing distinctions", async ({
  page,
}) => {
  await routeApi(page, forecast);
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({
      contentType: "application/json",
      // JSON exponent overflow exercises nonfinite runtime values without invalid JSON.
      body: JSON.stringify({
        ...forecast(),
        horizon: 5,
        series: [
          { period: "2027-01-03", forecast: 0.125 },
          { period: "2027-01-10", forecast: 0.25 },
          { period: "2027-01-17", forecast: 0 },
          { period: "2027-01-24", forecast: null },
          { period: "2027-01-31", forecast: "nonfinite" },
          { period: "2027-02-07", forecast: 1000 },
          { period: "2027-03-07", forecast: 0 },
        ],
      }).replace('"nonfinite"', "1e999"),
    }),
  );
  await page.goto("/forecast");
  const rows = card(page, "Weekly Forecast Breakdown").getByRole("listitem");
  await expect(rows).toHaveCount(5);
  await expect(rows.locator("strong")).toHaveText([
    "0.125",
    "0.25",
    "0",
    "Not available",
    "Not available",
  ]);
  await expect(
    rows.nth(0).locator(".forecast-week-track span"),
  ).toHaveAttribute("style", "width: 50%;");
  await expect(
    rows.nth(1).locator(".forecast-week-track span"),
  ).toHaveAttribute("style", "width: 100%;");
  await expect(
    rows.nth(2).locator(".forecast-week-track span"),
  ).toHaveAttribute("style", "width: 0%;");
  await expect(rows.nth(3).locator(".forecast-week-track span")).toHaveCount(0);
  await expect(rows.nth(4).locator(".forecast-week-track span")).toHaveCount(0);
  await page
    .getByLabel("Forecast month", { exact: true })
    .selectOption("2027-02");
  await expect(rows).toHaveCount(1);
  await expect(rows.locator("strong")).toHaveText("1,000");
  await expect(rows.locator(".forecast-week-track span")).toHaveAttribute(
    "style",
    "width: 100%;",
  );
  await page
    .getByLabel("Forecast month", { exact: true })
    .selectOption("2027-03");
  await expect(rows.locator("strong")).toHaveText("0");
  await expect(rows.locator(".forecast-week-track span")).toHaveAttribute(
    "style",
    "width: 0%;",
  );
});

test("forecast cleanup preserves metrics, linear gold chart, technical details and relocated methodology", async ({
  page,
}) => {
  await routeApi(page, (region) => ({
    ...forecast(region),
    performance: [
      { model: "SARIMA", mae: 1.2, rmse: 4.8, mape: 63.227, bias: -0.125 },
    ],
    methodology: {
      ...forecast().methodology,
      initialTrainingWeeks: 91,
      validationHorizonWeeks: 7,
      completedFolds: 3,
    },
    simulationEligibleProducts: 0,
    simulationDemand: 0,
    series: [
      { period: "2027-01-03", forecast: 10.125 },
      { period: "2027-01-10", forecast: 30.25 },
      { period: "2027-01-17", forecast: 15.75 },
    ],
  }));
  await page.goto("/forecast");
  await expect(page.locator(".methodology-disclosure")).toHaveCount(0);
  const performance = await openPerformance(page);
  await expect(performance.locator(".forecast-metrics dd")).toHaveText([
    "1.2",
    "4.8",
    "63.227%",
    "-0.125",
  ]);
  await expect(performance).not.toContainText(/accurate|reliable|acceptable/i);
  await expect(
    performance.locator(".forecast-model-comparison"),
  ).not.toHaveAttribute("open", "");
  await expect(
    performance.getByText("About these metrics", { exact: true }),
  ).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText(
    "Forecast filters view stored results; they do not retrain models.",
  );
  await performance
    .getByText("Compare evaluated models", { exact: true })
    .click();
  await expect(
    performance.getByRole("row").filter({ hasText: "SARIMA" }),
  ).toContainText("63.227%");
  const path = card(page, "Forecasted Sales Trend (2027)").locator(
    ".recharts-line-curve",
  );
  await expect(path).toHaveAttribute("d", /L/);
  await expect(path).not.toHaveAttribute("d", /C/);
  await expect(path).toHaveAttribute("stroke-dasharray", "5 4");
  await expect(path).toHaveCSS("stroke", "rgb(227, 191, 42)");
  const workload = card(page, "Forecast to Simulation");
  await expect(workload.locator(".forecast-technical")).not.toHaveAttribute(
    "open",
    "",
  );
  await workload.getByText("Technical Details", { exact: true }).click();
  await expect(workload.locator(".forecast-technical")).toContainText(
    "Forecast run ID",
  );
  await expect(workload.locator(".forecast-technical")).toContainText("42");
  await workload.getByText("Technical Details", { exact: true }).click();
  await expect(
    workload.locator(".forecast-workload-summary dd").last(),
  ).toContainText("Not eligible for simulation");
  await expect(workload).toContainText(
    "No simulation-eligible products in the selected scope.",
  );
  await expect(
    workload.locator(".forecast-workload-summary dd").last(),
  ).not.toContainText("0 units");
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect
      .poll(() =>
        page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
      )
      .toBeLessThanOrEqual(0);
    expect(
      await workload
        .locator(".forecast-ineligible")
        .evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
    ).toBeLessThanOrEqual(12);
  }
  await page.goto("/assumptions");
  const method = page.locator(".assumptions-scenario").first();
  await expect(method).toContainText("91 weeks");
  await expect(method).toContainText("7 weeks");
  await expect(method).toContainText("SARIMA / Exponential Smoothing");
  await expect(page.locator("main details")).toHaveCount(0);
});
