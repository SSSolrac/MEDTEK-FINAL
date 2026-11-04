import { test, expect } from "@playwright/test";
import { writeFileSync } from "node:fs";
const A = "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982";
const B = "e3e08f9ff4af1b65505cf99d41e681f7a07f4a8a33dc8acdcdea4077f0ae8e35";
const requests: { path: string; status: number }[] = [];
test.beforeEach(async ({ page }) => {
  page.on("response", (r) => {
    if (r.url().includes("/api/staging/"))
      requests.push({ path: r.url(), status: r.status() });
  });
  await page.addInitScript(() =>
    sessionStorage.setItem("medtek-preview-session", "active"),
  );
});
test.afterAll(() =>
  writeFileSync(
    "../evidence/BROWSER_HTTP_REQUESTS.json",
    JSON.stringify(requests, null, 2),
  ),
);
test("real API overview, route navigation and explicit primary display", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("425,717.503", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Forecast scenario")).toHaveValue(A);
  for (const [name, title] of [
    ["Historical Analytics", "Historical Analytics"],
    ["Sales Forecast", "Sales Forecast"],
    ["Distribution Models", "Distribution Models"],
    ["Simulation", "Logistics Simulation"],
    ["Scenario Comparison", "Scenario Comparison"],
    ["Decision Support", "Decision Support"],
    ["Data & Assumptions", "Data Marts & Automation"],
  ]) {
    await page.getByRole("link", { name, exact: true }).first().click();
    await expect(
      page.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
  await page.screenshot({
    path: "../evidence/browser-artifacts/automation.png",
    fullPage: true,
  });
  expect(errors).toEqual([]);
});
test("2025 historical default, earlier years and real filters", async ({
  page,
  request,
}) => {
  await page.goto("/historical");
  await expect(page.getByLabel("Historical year")).toHaveValue("2025");
  await expect(page.getByTestId("history-evidence")).toHaveText(
    "SELECTED_2025_SOURCE_BACKED",
  );
  await expect(page.getByText("428,439.923", { exact: true })).toBeVisible();
  await page.getByLabel("Historical region").selectOption("INTERCO");
  const response = await request.get(
    "/api/staging/v1/ui/historical?year=2025&region=INTERCO",
  );
  const data = await response.json();
  await expect(
    page
      .getByText(
        data.quantity.toLocaleString("en-US", {
          minimumFractionDigits: 3,
          maximumFractionDigits: 3,
        }),
        { exact: true },
      )
      .first(),
  ).toBeVisible();
  await page.getByLabel("Historical year").selectOption("2021");
  await expect(page.getByTestId("history-evidence")).toHaveText(
    "CORRECTED_AUDIT_DERIVED_SCENARIO",
  );
  await expect(page.getByText("529,576.655", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Historical region")).toBeDisabled();
  await page.screenshot({
    path: "../evidence/browser-artifacts/historical-2021.png",
    fullPage: true,
  });
  await page.getByLabel("Historical year").selectOption("2024");
  await expect(page.getByTestId("history-evidence")).toHaveText("SELECTED_2024_SOURCE_BACKED_CONSTRUCTED_SCENARIO");
  await expect(page.getByText("424,715.902", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Historical region")).toBeEnabled();
  await page.getByLabel("Historical year").selectOption("2025");
  await expect(page.getByTestId("history-evidence")).toHaveText(
    "SELECTED_2025_SOURCE_BACKED",
  );
  await expect(page.getByLabel("Historical region")).toBeEnabled();
});
test("actual saved forecasts, product filters, monthly conservation and sensitivity", async ({
  page,
  request,
}) => {
  await page.goto("/forecast");
  await expect(
    page.getByRole("img", { name: "Weekly saved forecast", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("425,717.503", { exact: true })).toBeVisible();
  await expect(page.getByText("NOT_VERIFIED", { exact: true })).toBeVisible();
  const f = await (
    await request.get(`/api/staging/v1/ui/forecasts/${A}`)
  ).json();
  expect(f.record_count).toBe(39416);
  expect(f.product_count).toBe(758);
  expect(f.monthly).toHaveLength(12);
  expect(
    f.monthly.reduce((s: number, r: { quantity: number }) => s + r.quantity, 0),
  ).toBeCloseTo(f.quantity, 6);
  expect(
    f.weekly.reduce((s: number, r: { quantity: number }) => s + r.quantity, 0),
  ).toBeCloseTo(f.quantity, 6);
  await page.getByLabel("Forecast product").selectOption(f.products[0]);
  await expect(page.getByText("52", { exact: true })).toBeVisible();
  await page
    .getByText("Product model and available internal backtest metrics", {
      exact: true,
    })
    .click();
  await expect(page.getByText(/Final_Model_Used/)).toBeVisible();
  await page.getByLabel("Forecast scenario").selectOption(B);
  await expect(page.getByText("429,412.571", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Forecast product")).toHaveValue("");
  await page.screenshot({
    path: "../evidence/browser-artifacts/forecast-B.png",
    fullPage: true,
  });
});
test("seven unavailable KPIs, scope conservation, blocked action and no legacy winner", async ({
  page,
  request,
}) => {
  await page.goto("/decision");
  await expect(page.getByTestId("recommendation-status")).toContainText(
    "Final network recommendation: Unavailable",
  );
  for (const label of [
    "Total Logistics Cost",
    "Delivery Service Level",
    "Delivery Lead Time",
    "Product Availability",
    "Stockout Occurrence",
    "Order Fulfillment Rate",
    "Resource Utilization",
  ])
    await expect(
      page.getByRole("cell", { name: label, exact: true }),
    ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Run numerical simulation — disabled" }),
  ).toBeDisabled();
  const d = await (
    await request.get(`/api/staging/v1/ui/simulation/${A}`)
  ).json();
  expect(d.results).toEqual([]);
  expect(d.admitted_quantity).toBeNull();
  expect(
    d.kpis.every((k: { value: unknown }) => k.value === null),
  ).toBeTruthy();
  expect(
    d.regional_accounting.some(
      (r: { region_scope: string }) => r.region_scope === "UNKNOWN",
    ),
  ).toBeTruthy();
  expect(
    d.regional_accounting.some(
      (r: { region_scope: string }) => r.region_scope === "NON_GEOGRAPHIC",
    ),
  ).toBeTruthy();
  expect(
    Object.values(d.conditional_quantities).reduce(
      (s: number, n) => s + Number(n),
      0,
    ),
  ).toBeCloseTo(d.source_quantity, 6);
  const denied = await request.post("/api/staging/v1/simulation-jobs", {
    data: {
      workload_id: "0".repeat(64),
      approval_id: "0".repeat(64),
      seed: 42,
      idempotency_key: "browser-denial",
    },
  });
  expect(denied.status()).toBe(503);
  await page.screenshot({
    path: "../evidence/browser-artifacts/decision.png",
    fullPage: true,
  });
});
test("safe real pipeline validation and five isolated mart states", async ({
  page,
}) => {
  await page.goto("/automation");
  await expect(
    page.getByRole("cell", { name: "historical", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "kpi", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Validate pipeline (no execution)" })
    .click();
  await page
    .getByText("Real validation result — no numerical run", { exact: true })
    .click();
  await expect(page.getByText(/VALIDATION_ONLY_NO_EXECUTION/)).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
test("unknown routes and real API invalid inputs fail explicitly", async ({
  page,
  request,
}) => {
  expect(
    (
      await request.get(`/api/staging/v1/ui/forecasts/${A}?product=INVALID`)
    ).status(),
  ).toBe(404);
  expect(
    (await request.get("/api/staging/v1/ui/historical?year=2020")).status(),
  ).toBe(422);
  expect(
    (await request.get("/api/staging/v1/simulation-runs/latest")).status(),
  ).toBe(404);
  await page.goto("/not-a-page");
  await expect(
    page.getByRole("heading", { name: "Page not found" }),
  ).toBeVisible();
});

test("scenario controls are unobscured and comparison chart uses real responses", async ({
  page,
}) => {
  await page.goto("/comparison");
  await expect(
    page.getByRole("img", {
      name: "Primary versus sensitivity weekly forecasts",
    }),
  ).toBeVisible();
  const selector = page.getByLabel("Forecast scenario");
  await selector.click();
  await page.keyboard.press("Escape");
  const box = await selector.boundingBox();
  expect(box!.x).toBeGreaterThan(230);
  await page.screenshot({
    path: "../evidence/browser-artifacts/comparison-layout.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 900, height: 1100 });
  await expect(selector).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Scenario Comparison", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: "../evidence/browser-artifacts/tablet.png",
    fullPage: true,
  });
});
test("controlled network failure shows retry and recovers using real backend", async ({
  page,
}) => {
  const pattern = "**/api/staging/v1/ui/historical*";
  await page.route(pattern, (r) => r.abort("failed"));
  await page.goto("/historical");
  await expect(page.getByRole("alert")).toContainText(
    "Backend connection failed",
  );
  await page.unroute(pattern);
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByTestId("history-evidence")).toHaveText(
    "SELECTED_2025_SOURCE_BACKED",
  );
});
