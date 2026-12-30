import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/**", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Unconfigured API request in test." }),
    }),
  );
  await page.route("**/api/acceptance", (route) =>
    route.fulfill({
      json: {
        company_implementation_approval: "GRANTED",
        public_deployment_approval: "NOT_GRANTED",
        scope: "Synthetic acceptance fixture",
        authority: "Test fixture",
      },
    }),
  );
});

test("navigation preloads a lazy page when focused before it is opened", async ({ page }) => {
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "approved-test-user", name: "Test User", email: "test@example.invalid" },
      }),
    }),
  );

  await page.goto("/");
  const salesLink = page.getByRole("link", { name: "Demand Forecast" });
  await expect(salesLink).toBeVisible();
  const pageModuleRequest = page.waitForRequest((request) =>
    request.url().includes("/src/pages/SalesForecast.tsx"),
  );
  await salesLink.focus();
  await pageModuleRequest;
});

test("Overview idle prefetches the saved simulation summary for navigation reuse", async ({ page }) => {
  let latestRunRequests = 0;
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "approved-test-user", name: "Test User", email: "test@example.invalid" },
      }),
    }),
  );
  await page.route("**/api/forecast-options*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ periods: ["2026"], products: ["All Products"], regions: ["All Regions"] }),
    }),
  );
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" }),
  );
  await page.route("**/api/simulation/capstone/advisory-summary", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );
  await page.route("**/api/simulation/runs/latest", async (route) => {
    latestRunRequests += 1;
    await route.fulfill({ status: 200, contentType: "application/json", body: "null" });
  });
  await page.route("**/api/simulation/capstone/advisory", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect.poll(() => latestRunRequests).toBe(1);
  await page.getByRole("link", { name: "Logistics Simulation" }).click();
  await expect(page).toHaveURL(/\/simulation$/);
  await expect.poll(() => latestRunRequests).toBe(1);
});

test("existing login interface renders without exposing secrets", async ({
  page,
}) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByLabel("Email address")).toHaveAttribute(
    "type",
    "email",
  );
  await expect(page.locator("#password")).toHaveAttribute("type", "password");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expect(page.locator("input[type=password]")).toHaveCount(1);
  await expect(
    page.getByRole("link", { name: "Forgot password?" }),
  ).toBeVisible();
});

test("concurrent requests for the same saved endpoint share one HTTP call", async ({
  page,
}) => {
  let requestCount = 0;
  await page.route("**/api/simulation/runs/latest", async (route) => {
    requestCount += 1;
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Sign in required." }),
    });
  });
  await page.goto("/login");
  const outcomes = await page.evaluate(async () => {
    const { simulationService } = await import("/src/services/api.ts");
    const results = await Promise.allSettled([
      simulationService.latest(),
      simulationService.latest(),
    ]);
    return results.map((result) => result.status);
  });
  expect(outcomes).toEqual(["rejected", "rejected"]);
  expect(requestCount).toBe(1);
});

test("password recovery request shows a non-enumerating confirmation", async ({
  page,
}) => {
  let submittedEmail = "";
  await page.route("**/api/auth/password-recovery", async (route) => {
    submittedEmail = route.request().postDataJSON().email;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        message:
          "If this address belongs to an invited MedTek user, a recovery email will be sent.",
      }),
    });
  });
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(
    page.getByRole("heading", { name: "Reset your password" }),
  ).toBeVisible();
  await page.getByLabel("Email address").fill("member@example.test");
  await page.getByRole("button", { name: "Send recovery link" }).click();
  await expect(
    page.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();
  expect(submittedEmail).toBe("member@example.test");
});

test("recovery callback consumes the token in memory and removes it from the URL", async ({
  page,
}) => {
  await page.goto(
    "/login#access_token=mock-recovery-token&refresh_token=mock-refresh-token&type=recovery",
  );
  await expect(page).toHaveURL(/\/reset-password$/);
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  await expect(page.locator("input[type=password]")).toHaveCount(2);
  await expect(page).not.toHaveURL(
    /access_token|refresh_token|mock-recovery-token/i,
  );
  expect(await page.evaluate(() => JSON.stringify(sessionStorage))).not.toMatch(
    /mock-(recovery|refresh)-token/,
  );
});

test("recovery form submits the new password and returns to sign in", async ({
  page,
}) => {
  let body: { access_token: string; password: string } | null = null;
  await page.route("**/api/auth/password-reset", async (route) => {
    body = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ message: "Password updated." }),
    });
  });
  await page.goto("/login#access_token=one-time-recovery-token&type=recovery");
  await page
    .getByLabel("New password", { exact: true })
    .fill("test-only-new-password");
  await page.getByLabel("Confirm new password").fill("test-only-new-password");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(
    page.getByRole("heading", { name: "Password updated" }),
  ).toBeVisible();
  expect(body).toEqual({
    access_token: "one-time-recovery-token",
    password: "test-only-new-password",
  });
  await page.getByRole("link", { name: "Go to sign in" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

test("leaving the reset screen discards the in-memory recovery token", async ({
  page,
}) => {
  let resetRequests = 0;
  await page.route("**/api/auth/password-reset", async (route) => {
    resetRequests++;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: "{}",
    });
  });
  await page.goto("/login#access_token=discard-on-leave&type=recovery");
  await expect(page).toHaveURL(/\/reset-password$/);
  await page.getByRole("link", { name: "Cancel password reset" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/reset-password");
  await page
    .getByLabel("New password", { exact: true })
    .fill("test-only-new-password");
  await page.getByLabel("Confirm new password").fill("test-only-new-password");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByRole("alert")).toContainText(
    /recovery link is missing or expired/i,
  );
  expect(resetRequests).toBe(0);
});

test("signup is invitation-only and does not offer open account creation", async ({
  page,
}) => {
  await page.goto("/signup");
  await expect(
    page.getByRole("heading", { name: "Access by invitation" }),
  ).toBeVisible();
  await expect(page.getByText(/Your administrator will send an invitation manually/)).toBeVisible();
  await expect(page.locator("form")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Go to sign in" })).toHaveAttribute("href", "/login");
});

test("anonymous navigation to a confidential route returns to login", async ({
  page,
}) => {
  await page.goto("/models");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("expired research API session clears access and returns to sign in", async ({
  page,
}) => {
  await page.route("**/api/auth/me", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: {
          id: "0c0a7a1c-5515-404c-9114-29e7a9be60be",
          name: "Authorized Test User",
          email: "authorized@example.invalid",
        },
      }),
    });
  });
  await page.route("**/api/simulation/runs/latest", async (route) => {
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({
        detail: { code: "SESSION_EXPIRED", message: "Session expired." },
      }),
    });
  });

  await page.goto("/simulation");

  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("alert")).toContainText(/session has expired/i);
});

test("expired email callback is sanitized from the address bar", async ({
  page,
}) => {
  await page.goto(
    "/login?error=access_denied&error_code=otp_expired&error_description=expired#access_token=mock-token",
  );
  await expect(page.getByRole("status")).toContainText(
    /email link has expired/i,
  );
  await expect(page).toHaveURL(/\/login$/);
  await expect(page).not.toHaveURL(/access_token|error_code|mock-token/i);
});

test("data management reports unavailable research sources and offers a retry", async ({ page }) => {
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    return route.fulfill({
      status: path === "/api/auth/me" ? 200 : 503,
      contentType: "application/json",
      body: JSON.stringify(path === "/api/auth/me"
        ? { user: { id: "test", name: "Test User", email: "test@example.invalid" } }
        : { detail: "Unavailable" }),
    });
  });
  await page.goto("/data-management");
  await expect(page.getByText("Research source references are unavailable.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry research sources" })).toBeVisible();
  await expect(page.getByText("Source references are pending review.")).toHaveCount(0);
});

test("unavailable staging sources fail closed with an accurate status", async ({
  page,
}) => {
  await page.goto("/login");
  const errors = await page.evaluate(async () => {
    const [{ getRevisedForecastScenarios }, { loadSourceReferences }] =
      await Promise.all([
        import("/src/services/revisedForecast.ts"),
        import("/src/components/data-management/sourceReferences.ts"),
      ]);
    const message = async (request: () => Promise<unknown>) => {
      try {
        await request();
        return "unexpected success";
      } catch (error) {
        return error instanceof Error ? error.message : String(error);
      }
    };
    return await Promise.all([
      message(() => getRevisedForecastScenarios()),
      message(() => loadSourceReferences()),
    ]);
  });
  const expected =
    "Forecast package access is pending review.";
  expect(errors).toEqual([expected, expected]);
});

test("Overview renders saved forecast values while revised staging is pending", async ({
  page,
}) => {
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "approved-test-user", name: "Test User", email: "test@example.invalid" },
      }),
    }),
  );
  await page.route("**/api/forecast-options*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        periods: ["2026"],
        products: ["All Products"],
        regions: ["All Regions"],
      }),
    }),
  );
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "saved-forecast-1",
        filters: { period: "2026", product: "All Products", region: "All Regions" },
        demand: 1234,
        simulationDemand: 0,
        products: 17,
        simulationEligibleProducts: 0,
        regions: 1,
        selectedModel: "Per-product selection",
        productModels: [],
        methodology: { frequency: "weekly", forecastYear: 2026, initialTrainingWeeks: 1, validationHorizonWeeks: 1, completedFolds: 1, biasUnit: "Units", biasDefinition: "fixture" },
        horizon: 2,
        series: [
          { period: "2026-01-04", historical: 100, forecast: 600 },
          { period: "2026-01-11", historical: 110, forecast: 634 },
        ],
        performance: [],
      }),
    }),
  );
  await page.route("**/api/simulation/runs/latest", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" }),
  );
  await page.route("**/api/simulation/capstone/advisory", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );
  await page.route("**/staging-api/**", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );

  await page.goto("/");

  await expect(page.getByText("Forecast Quantity")).toBeVisible();
  await expect(page.getByText("1,234.000", { exact: true })).toBeVisible();
  await expect(page.getByText("17 products", { exact: true })).toBeVisible();
  await expect(page.getByText("Forecast period: 2026")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Analysis Summary" })).toBeVisible();
  await expect(page.locator(".stat").filter({ hasText: "Recommended Distribution" })).toContainText("Unavailable");
  await expect(page.getByText(/staging unavailable/i)).toHaveCount(0);

  await page.getByRole("link", { name: /View forecast/i }).click();
  await expect(page).toHaveURL(/\/forecast$/);
  await expect(page.getByText("Forecast Quantity").first()).toBeVisible();
  await expect(page.getByText("1,234.000", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Forecast Period")).toHaveCount(0);
  await expect(page.locator(".page-header .saved-forecast-period")).toHaveText("2026 Forecast");
});

test("Decision Support skips the exploratory fallback when verified research is ready", async ({
  page,
}) => {
  let exploratoryRequests = 0;
  const metrics = [
    ["TOTAL_LOGISTICS_COST", 30, "PHP", 6],
    ["DELIVERY_SERVICE_LEVEL_OTIF", 20, "%", 99],
    ["LEAD_TIME", 15, "days", 5],
    ["ORDER_FULFILLMENT_RATE", 15, "%", 100],
    ["PRODUCT_AVAILABILITY", 10, "%", 98],
    ["STOCKOUT_EVENT_RATE", 5, "%", 0],
    ["RESOURCE_UTILIZATION", 5, "%", 8],
  ] as const;
  const evidence = (score: number, cost: number) => ({
    overall_score: score,
    items: metrics.map(([kpi_code, weight, unit, raw_value]) => ({
      kpi_code,
      weight,
      unit,
      raw_value: kpi_code === "TOTAL_LOGISTICS_COST" ? cost : raw_value,
      normalized_score: score,
      weighted_contribution: score * weight / 100,
    })),
  });
  const costs = (cost: number) => ({
    Conditional_Total_Logistics_Cost: cost,
    Conditional_Cost_Components: {
      STOCK_TRANSFER: 0,
      SUPPLIER_INBOUND: cost / 6,
      CUSTOMER_DELIVERY: cost / 6,
      INVENTORY_HOLDING: cost / 6,
      FACILITY_WAREHOUSE: cost / 6,
      LOGISTICS_LABOUR: cost / 6,
      OTHER_LOGISTICS: cost / 6,
    },
  });
  const advisory = {
    advisory_id: "a".repeat(64),
    official: false,
    forecast_package_id:
      "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982",
    scope: "COSTED476",
    products: 476,
    forecast_sha256:
      "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9",
    evaluation_status: "READY",
    evaluation_scope: "RESEARCH_SCENARIO_ONLY",
    official_approval_status: "NOT_GRANTED",
    final_recommendation: { status: "READY", distribution_model: "CENTRALIZED", basis: "fixture" },
    weighted_scores: { centralized: 73.6, decentralized: 64.4 },
    scenario_evidence: {
      CENTRALIZED: evidence(73.6, 6),
      DECENTRALIZED: evidence(64.4, 12),
    },
    result: {
      Conditional_Cost_Comparison: {
        Incremental_Decentralized_Minus_Centralized_PHP: 6,
      },
      Scenario_Costs: {
        CENTRALIZED: [costs(6)],
        PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB: [costs(12)],
      },
    },
  };
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: { id: "approved-test-user", name: "Test User", email: "test@example.invalid" },
      }),
    }),
  );
  await page.route("**/api/forecast-options", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ periods: ["2026"], products: ["All Products"], regions: ["All Regions"] }),
    }),
  );
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" }),
  );
  await page.route("**/api/simulation/runs/latest", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" }),
  );
  await page.route("**/api/simulation/capstone/advisory", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(advisory) }),
  );
  await page.route("**/api/simulation/capstone/advisory-summary", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        official: false,
        evaluation_status: "READY",
        evaluation_scope: "RESEARCH_SCENARIO_ONLY",
        official_approval_status: "NOT_GRANTED",
        products: 476,
        scenario_count: 2,
        final_recommendation: {
          status: "READY",
          distribution_model: "CENTRALIZED",
          basis: "fixture",
        },
      }),
    }),
  );
  await page.route("**/api/simulation/exploratory-decision", async (route) => {
    exploratoryRequests += 1;
    await route.fulfill({ status: 503, contentType: "application/json", body: "{}" });
  });
  await page.goto("/");
  const recommendation = page.locator(".stat").filter({ hasText: "Recommended Distribution" });
  await expect(recommendation).toContainText("Centralized");
  await expect(recommendation).toContainText("Based on the saved scenario evaluation");
  await expect(page.locator("main")).not.toContainText("GRANTED");
  await expect(page.locator("main")).not.toContainText("RESEARCH_ONLY");
  await expect(page.getByText("476 evaluated products · 2 distribution scenarios")).toBeVisible();

  await page.goto("/decision");
  await expect(page.getByRole("heading", { name: "Recommended Distribution Model" })).toBeVisible();
  await expect(page.locator(".decision-model")).toHaveText("Centralized");

  // The bandwidth fix must retain full detail for both results screens and
  // downloads; replacing the detailed response with a summary would fail here.
  await page.goto("/simulation");
  await expect(page.getByRole("heading", { name: "Logistics Simulation" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Simulation KPI Results" })).toBeVisible();
  await page.locator(".simulation-export summary").click();
  const evidenceDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Detailed Evidence (.json)" }).click();
  const evidenceFile = await evidenceDownload;
  expect(evidenceFile.suggestedFilename()).toBe(`medtek-weighted-kpi-evaluation-${advisory.advisory_id}.json`);
  expect(JSON.parse(await readFile((await evidenceFile.path())!, "utf8"))).toEqual(advisory);

  await page.goto("/comparison");
  await expect(page.getByRole("heading", { name: "Scenario Comparison", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Weighted Criteria" })).toBeVisible();
  const evaluationDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Evaluation (CSV)" }).click();
  const evaluationFile = await evaluationDownload;
  const csv = await readFile((await evaluationFile.path())!, "utf8");
  expect(csv).toContain("Centralized");
  expect(csv).toContain("Decentralized");
  expect(csv).toContain("Total Logistics Cost");
  expect(exploratoryRequests).toBe(0);
});

test("Decision Support clearly disables exploratory results when saved advisory is unavailable", async ({
  page,
}) => {
  let exploratoryRequests = 0;
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        user: {
          id: "approved-test-user",
          name: "Test User",
          email: "test@example.invalid",
        },
      }),
    }),
  );
  await page.route("**/api/forecast-options", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ periods: [], products: [], regions: [] }),
    }),
  );
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "{}" }),
  );
  await page.route("**/api/simulation/runs/latest", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" }),
  );
  await page.route("**/api/simulation/capstone/advisory", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Research advisory unavailable." }),
    }),
  );
  await page.route("**/api/simulation/exploratory-decision", async (route) => {
    exploratoryRequests += 1;
    await route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
  });

  await page.goto("/decision");
  await expect(
    page.getByText("Weighted KPI evaluation unavailable."),
  ).toBeVisible();
  expect(exploratoryRequests).toBe(0);
});

test("revised-history client uses the authenticated unified API route", async ({
  page,
}) => {
  let requestedPath = "";
  await page.route("**/api/analytics/revised-scenario", async (route) => {
    requestedPath = new URL(route.request().url()).pathname;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        scenario: "REVISED_2025_BASED_SCENARIO",
        source_file: "Sales_SKU_Week_Scenarios.csv",
        quantity_basis:
          "Eligible base-UOM quantity; units may differ by product.",
        years: [2021, 2022, 2023, 2024].map((year) => ({
          year,
          quantity: 1,
          record_count: 1,
          product_count: 1,
          week_count: 1,
          evidence_status: "MODELED_SCENARIO_NOT_OBSERVED_HISTORY",
          months: Array.from({ length: 12 }, (_, index) => ({
            month: index + 1,
            quantity: index === 0 ? 1 : 0,
            evidence_status: "MODELED_ISO_WEEK_CALENDAR_DAY_ALLOCATION",
          })),
        })),
        limitations: ["Test fixture; no research data was changed."],
      }),
    });
  });

  await page.goto("/login");
  const result = await page.evaluate(async () => {
    const { getRevisedHistoricalScenario } =
      await import("/src/services/revisedHistory.ts");
    return getRevisedHistoricalScenario();
  });

  expect(requestedPath).toBe("/api/analytics/revised-scenario");
  expect(result.scenario).toBe("REVISED_2025_BASED_SCENARIO");
  expect(result.years.map(({ year }) => year)).toEqual([
    2021, 2022, 2023, 2024,
  ]);
});
