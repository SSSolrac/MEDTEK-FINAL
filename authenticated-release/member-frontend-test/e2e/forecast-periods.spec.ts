import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("forecast period views reconcile saved weekly quantities", async ({ page }) => {
  const filters = { period: "2026", product: "All Products", region: "All Regions" };
  const forecast = {
    id: "synthetic-period-test", filters, demand: 60, products: 2, regions: 1,
    simulationDemand: null, simulationEligibleProducts: null, horizon: 3,
    selectedModel: "Per-product selection", productModels: [],
    modelAssignmentCounts: {
      products: 2,
      selected: { SARIMA: 2, EXPONENTIAL_SMOOTHING: 0 },
      final: { SARIMA: 1, EXPONENTIAL_SMOOTHING: 1 },
      fallbacks: 1,
    },
    provenance: {
      artifact: "synthetic.csv", sha256: "synthetic-hash", packageId: "test",
      selectionSha256: "selection-hash", researchSelection: "APPROVED",
      companyImplementationApproval: "NOT_GRANTED", scope: "RESEARCH_ONLY",
      modelDetails: [{ Product_ID: "SKU-1", Selected_Model: "SARIMA",
        Selected_Configuration: "test", Final_Model_Used: "EXPONENTIAL_SMOOTHING",
        Final_Configuration_Used: "test", Final_Fit_Status: "FALLBACK_ES",
        Fallback_Reason: "Synthetic reason", Training_Start_Week: "2025-01-05",
        Training_End_Week: "2025-12-28", Training_Weeks: "52" }],
    },
    methodology: { frequency: "weekly", forecastYear: 2026, biasUnit: "Units", biasDefinition: "" },
    historicalContext: { status: "AVAILABLE", source: "Synthetic sales context",
      reason: "Historical coverage is not product-matched.", start: "2025-01-01",
      end: "2025-12-31", productsWithRecords: null, forecastProducts: 2, cohortMatched: false },
    performance: [],
    series: [
      { period: "2025-12-28", historical: 8 },
      { period: "2026-01-05", forecast: 10 },
      { period: "2026-01-12", forecast: 20 },
      { period: "2026-02-02", forecast: 30 },
    ],
  };
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/me"))
      return route.fulfill({ json: { user: { id: "test", name: "Test", email: "test@example.invalid" } } });
    if (url.pathname.endsWith("/forecast-options"))
      return route.fulfill({ json: { periods: ["2026"], products: ["All Products"], regions: ["All Regions"], defaultForecast: forecast } });
    if (url.pathname.endsWith("/forecasts")) return route.fulfill({ json: forecast });
    if (url.pathname.endsWith("/forecast-history-context")) return route.fulfill({ json: {
      region: "All Regions", scope: "All eligible historical products, not matched to the forecast SKU selection.",
      unitBasis: "Mixed base-UOM quantities; not a comparable single-unit total.",
      context: { status: "AVAILABLE", source: "Synthetic Data Mart", reason: "Not product-matched." },
      series: [{ period: "2025-01-05", historical: 10 }, { period: "2025-01-12", historical: null }],
    } });
    if (url.pathname.endsWith("/forecast-trace")) {
      expect(url.searchParams.get("quantity")).toBe("329");
      expect(url.searchParams.get("view")).toBe("weekly");
      return route.fulfill({ json: {
        matches: [{ product: "SKU-1", period: "2026-01-04", quantity: "329",
          exact: true, sourceWeeks: 1, firstWeek: "2026-01-04", lastWeek: "2026-01-04",
          finalModel: "SARIMA" }],
        matchCount: 1, truncated: false, forecastSha256: "forecast-test",
        selectionSha256: "selection-test", regionalSharesSha256: null,
      } });
    }
    return route.fulfill({ status: 503, json: {} });
  });
  await page.goto("/forecast");
  const view = page.getByLabel("Forecast time view");
  await expect(view).toBeVisible();
  await expect(page.getByRole("note").filter({ hasText: "Illustrative sales context" }))
    .toContainText("Historical coverage is not product-matched.");
  await expect(page.getByLabel("Model assignment counts")).toContainText("National model assignments for 2 products · all units");
  await expect(page.getByText("Fallback products · 1")).toBeVisible();
  await view.selectOption("monthly");
  await expect(page.getByRole("heading", { name: "Monthly Forecast Breakdown" })).toBeVisible();
  const months = page.getByLabel("monthly forecast totals").getByRole("listitem");
  await expect(months).toHaveCount(2);
  await expect(months.nth(0)).toContainText("30");
  await expect(months.nth(1)).toContainText("30");
  await view.selectOption("annual");
  await expect(page.getByLabel("annual forecast totals").getByRole("listitem")).toContainText("60");
  const [annualDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download current view CSV" }).click(),
  ]);
  const annualCsv = await readFile((await annualDownload.path())!, "utf8");
  expect(annualCsv).toContain('"2026","annual","All Products","All Regions","60","3","Available"');
  expect(annualCsv).toContain('"Sunday start","synthetic-hash"');
  const [traceDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download model trace CSV" }).click(),
  ]);
  const traceCsv = await readFile((await traceDownload.path())!, "utf8");
  expect(traceCsv).toContain('"SKU-1","SARIMA","test","EXPONENTIAL_SMOOTHING"');
  await view.selectOption("weekly");
  await expect(page.getByRole("heading", { name: "Weekly Forecast Breakdown" })).toBeVisible();
  await page.getByText("Trace a displayed quantity").click();
  await page.getByRole("button", { name: "Search source" }).click();
  await expect(page.getByText("1 matching SKU periods.")).toBeVisible();
  await expect(page.getByRole("cell", { name: "Exact" })).toBeVisible();
  await page.getByText("Observed sales context from the Data Mart").click();
  await expect(page.getByRole("region", { name: "Observed historical sales" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "No records" })).toBeVisible();
  const [historyDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download historical context CSV" }).click(),
  ]);
  expect(await readFile((await historyDownload.path())!, "utf8")).toContain("not matched to the forecast SKU selection");
});
