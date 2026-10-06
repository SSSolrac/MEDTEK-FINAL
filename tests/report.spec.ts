import { readFile } from "node:fs/promises";
import { test, expect } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("Scenario Comparison downloads stored evidence despite different selected forecast filters", async ({
  page,
}) => {
  const responses = decisionResponses();
  responses["/api/forecast-options"] = {
    periods: ["2031"],
    products: ["SELECTED_PRODUCT_ONLY"],
    regions: ["SELECTED_REGION_ONLY"],
  };
  responses["/api/forecasts"] = {
    id: "forecast-run-888:2031:SELECTED_PRODUCT_ONLY:SELECTED_REGION_ONLY",
    filters: {
      period: "2031",
      product: "SELECTED_PRODUCT_ONLY",
      region: "SELECTED_REGION_ONLY",
    },
    demand: 99887766,
    simulationDemand: 88776655,
    products: 1,
    simulationEligibleProducts: 1,
    regions: 1,
    selectedModel: "SARIMA",
    productModels: [],
    horizon: 777,
    methodology: {
      frequency: "weekly",
      forecastYear: 2031,
      initialTrainingWeeks: 666,
      validationHorizonWeeks: 4,
      completedFolds: null,
      biasUnit: "%",
      biasDefinition: "CURRENT_FORECAST_ONLY",
    },
    series: [],
    performance: [],
  };
  const requests: string[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    requests.push(`${request.method()} ${path}`);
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
    return route.fulfill({ json: responses[path] ?? null });
  });
  await page.goto("/comparison");
  await expect(
    page.getByText(/this selection has not been re-simulated/),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "KPI comparison", exact: true }),
  ).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Report" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(
    "medtek_scenario_comparison_run_19.csv",
  );
  const path = await download.path();
  expect(path).not.toBeNull();
  const bytes = await readFile(path!);
  expect(bytes.subarray(0, 3).toString("hex")).toBe("efbbbf");
  const csv = bytes.toString("utf8");
  for (const section of [
    "RUN METADATA",
    "KPI COMPARISON",
    "COST EVIDENCE",
    "TLC / RESOURCE READINESS",
    "RECOMMENDATION",
  ]) {
    expect(csv).toContain(`"${section}"`);
  }
  expect(csv).toContain('"Linked forecast period","2026-01-04 → 2026-12-27"');
  expect(csv).toContain('"Seed","8"');
  expect(csv).toContain('"LEAD_TIME","Lead Time","days","17.3","7.7","READY"');
  expect(csv).toContain("READY_PROVISIONAL_CUSTOMER_MODEL");
  expect(csv).toContain(
    responses[
      "/api/simulation/runs/19/costs"
    ].scenarios[0].costs[0].blocker_message.replaceAll('"', '""'),
  );
  expect(csv).toContain(
    '"RESOURCE_UTILIZATION","Resource Utilization","Centralized","NOT_READY"',
  );
  expect(csv).toContain("No defensible resource-capacity denominator");
  expect(csv).toContain('"Recommendation status","NOT_READY"');
  expect(csv).toContain('"Scenario (stored; not a final decision)",""');
  expect(csv).toContain('"Final recommendation",""');
  expect(csv).toContain("No final recommendation is available");
  expect(csv).not.toMatch(
    /SELECTED_PRODUCT_ONLY|SELECTED_REGION_ONLY|2031|99887766|CURRENT_FORECAST_ONLY|Rolling-origin/,
  );
  expect(requests.every((request) => request.startsWith("GET "))).toBeTruthy();
  expect(
    requests.some((request) => /\/api\/(assumptions|analytics)/.test(request)),
  ).toBeFalsy();
});
