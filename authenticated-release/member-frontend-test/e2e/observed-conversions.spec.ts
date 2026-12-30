import { expect, test } from "@playwright/test";

test("forecast labels observed conversion previews and excluded SKUs", async ({ page }) => {
  const filters = { period: "2026", product: "All Products", region: "All Regions" };
  const forecast = { id: "synthetic", filters, demand: 100, products: 2, regions: 1, horizon: 1,
    selectedModel: "Per-product selection", productModels: [], performance: [],
    series: [{ period: "2026-01-04", forecast: 100 }] };
  await page.route("**/api/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/me")) return route.fulfill({ json: { user: { id: "test", name: "Test", email: "test@example.invalid" } } });
    if (url.pathname.endsWith("/forecast-options")) return route.fulfill({ json: { periods: ["2026"], products: ["All Products"], regions: ["All Regions"], localForecastContext: true } });
    if (url.pathname.endsWith("/forecasts")) return route.fulfill({ json: forecast });
    if (url.pathname.endsWith("/forecast-context")) {
      const selected = url.searchParams.get("observed_target");
      return route.fulfill({ json: { categorySource: "Synthetic", categoryGroups: [], categoryStatuses: [],
        unit: "EA", units: { EA: 2 }, eligible: 2, unresolved: 0, products: 2, members: ["A", "B"],
        total: 100, series: forecast.series, history: [], historyAvailable: false, historyReason: "Context only",
        missing: [], coverage: null, unallocated: 0,
        observedConversionTargets: ["BOX"], observedConversionPreview: selected ? {
          target: "BOX", subtotal: "5", covered: 1, excluded: 1, products: 2, sha256: "test-hash",
        } : null } });
    }
    return route.fulfill({ status: 503, json: {} });
  });
  await page.goto("/forecast");
  const preview = page.getByLabel("Exploratory transaction unit");
  await expect(preview).toBeVisible();
  await preview.selectOption("BOX");
  await expect(page.getByText(/Covered subtotal 5(?:\.0+)? BOX across 1 of 2 SKUs/)).toBeVisible();
  await expect(page.getByText(/Invoice-derived ratios are unapproved/)).toBeVisible();
});
