import { test, expect, type Page } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";

// Test-only server responses. This suite explicitly exercises API authentication.
const user = {
  id: "test-user",
  name: "Test Analyst",
  email: "analyst@example.test",
};
async function api(page: Page, signedIn = false) {
  let authenticated = signedIn;
  const calls: { path: string; body: unknown }[] = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api", "");
    const body =
      request.method() === "POST" ? request.postDataJSON() : undefined;
    calls.push({ path, body });
    const respond = (json: unknown, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(json),
      });
    if (path === "/auth/me")
      return respond({ user: authenticated ? user : null });
    if (path === "/auth/login") {
      if (body.password !== "valid-test-password")
        return respond({ message: "Invalid email or password." }, 401);
      authenticated = true;
      return respond({ user });
    }
    if (path === "/auth/signup") return respond({ created: true }, 201);
    if (path === "/auth/logout") {
      authenticated = false;
      return route.fulfill({ status: 204 });
    }
    if (!authenticated)
      return respond({ message: "Please sign in again." }, 401);
    if (path === "/forecast-options")
      return respond({ periods: [], products: [], regions: [] });
    if (
      ["/simulation/runs/latest", "/simulation/exploratory-decision", "/analytics", "/assumptions"].includes(path)
    )
      return respond(null);
    return respond({ message: "Endpoint not configured." }, 404);
  });
  return calls;
}
async function signIn(page: Page) {
  await page.getByLabel("Email address").fill(user.email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("valid-test-password");
  await page.getByRole("button", { name: "Login", exact: true }).click();
}

test("protected pages require a real API session; login, refresh and sign-out", async ({
  page,
}) => {
  const calls = await api(page);
  await page.goto("/comparison");
  await expect(page).toHaveURL(/\/login$/);
  expect(calls.every((call) => call.path.startsWith("/auth/"))).toBeTruthy();
  await page.getByLabel("Email address").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Login", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "Invalid email or password.",
  );
  await signIn(page);
  await expect(page).toHaveURL(/\/comparison$/);
  await expect(
    page.getByText("No comparison results available yet"),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  expect(await page.evaluate(() => Object.keys(localStorage).filter(key => key !== "medtek-theme"))).toEqual([]);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/decision");
  await expect(page).toHaveURL(/\/login$/);
});

test("signup validates confirmation and sends only registration fields", async ({
  page,
}) => {
  const calls = await api(page);
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Test Analyst");
  await page.getByLabel("Email address").fill(user.email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("valid-test-password");
  await page.getByLabel("Confirm password").fill("different-password");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByRole("alert")).toHaveText("Passwords do not match.");
  expect(calls.filter((call) => call.path === "/auth/signup")).toHaveLength(0);
  await page.getByLabel("Confirm password").fill("valid-test-password");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute(
    "type",
    "text",
  );
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Sign-up successful" }),
  ).toBeVisible();
  expect(calls.find((call) => call.path === "/auth/signup")?.body).toEqual({
    name: "Test Analyst",
    email: user.email,
    password: "valid-test-password",
  });
  await page.getByRole("link", { name: "Go to login" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByLabel("Password", { exact: true })).toHaveValue("");
});

test("unavailable backend never grants access or fakes registration", async ({
  page,
}) => {
  await page.route("**/api/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/html",
      body: "<html>Not an API response</html>",
    }),
  );
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("alert")).toHaveText(
    "Service unavailable. Please try again.",
  );
  await signIn(page);
  await expect(
    page.getByRole("button", { name: "Login", exact: true }),
  ).toBeEnabled();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("link", { name: "Sign up", exact: true }).click();
  await page.getByLabel("Full name").fill("Test Analyst");
  await page.getByLabel("Email address").fill(user.email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("valid-test-password");
  await page.getByLabel("Confirm password").fill("valid-test-password");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Create account", exact: true }),
  ).toBeEnabled();
  await expect(
    page.getByRole("heading", { name: "Sign-up successful" }),
  ).toHaveCount(0);
});

for (const width of [1440, 768, 390]) {
  test(`all eight pages show clean empty states at ${width}px`, async ({
    page,
  }) => {
    await api(page, true);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.setViewportSize({ width, height: 900 });
    for (const route of [
      "/",
      "/forecast",
      "/models",
      "/simulation",
      "/comparison",
      "/decision",
      "/historical",
      "/assumptions",
    ]) {
      await page.goto(route);
      await expect(page.locator("main h1")).toBeVisible();
      await expect(
        page.getByText("Loading analysis", { exact: true }),
      ).toHaveCount(0);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      await expect(page.locator(".stat")).toHaveCount(route === "/" ? 3 : 0);
      if (route === "/")
        await expect(page.locator(".overview-stats strong")).toHaveText([
          "Not Available",
          "Not Available",
          "Not Available",
        ]);
      await expect(page.getByRole("alert")).toHaveCount(0);
      await expect(
        page.getByText(/illustrative|demo workspace|periodic review/i),
      ).toHaveCount(0);
    }
    await page.goto("/forecast");
    await expect(
      page.getByRole("button", { name: "Apply Filters" }),
    ).toBeDisabled();
    await expect(page.getByLabel("Product", { exact: true })).toBeDisabled();
    expect(errors).toEqual([]);
  });
}

test("data errors retain FastAPI detail and can be retried", async ({
  page,
}) => {
  await api(page, true);
  await page.route("**/api/analytics", (route) =>
    route.fulfill({ status: 503, json: { detail: "Analytics unavailable." } }),
  );
  await page.goto("/historical");
  await expect(page.getByRole("alert")).toContainText("Analytics unavailable.");
  await page.route("**/api/analytics", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: "null",
    }),
  );
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    page.getByText("Historical records are unavailable"),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Data & Assumptions", exact: true })
    .click();
  await expect(
    page.getByText("No comparison results available yet"),
  ).toBeVisible();
});

test("account screens fit desktop and mobile without overflow", async ({
  page,
}, testInfo) => {
  await api(page);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const route of ["/login", "/signup"]) {
      await page.goto(route);
      await expect(
        page.getByRole("button", {
          name: route === "/login" ? "Login" : "Create account",
          exact: true,
        }),
      ).toBeEnabled();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/login");
  await expect(
    page.getByRole("button", { name: "Login", exact: true }),
  ).toBeEnabled();
  await page.screenshot({
    path: testInfo.outputPath("login.png"),
    fullPage: true,
  });
});

test("forecast, stored comparison and incomplete recommendation use only the supported backend contracts", async ({
  page,
}) => {
  const calls = await api(page, true);
  const filters = {
    period: "2026",
    product: "Backend product",
    region: "All Regions",
  };
  const forecast = {
    id: "forecast-run-7:2026:Backend product:All Regions",
    filters,
    demand: 520,
    simulationDemand: 400,
    simulationEligibleProducts: 1,
    products: 1,
    regions: 1,
    selectedModel: "SARIMA",
    productModels: [{ product: filters.product, model: "SARIMA" }],
    methodology: {
      frequency: "weekly",
      forecastYear: 2026,
      initialTrainingWeeks: 104,
      validationHorizonWeeks: 13,
      completedFolds: 2,
      biasUnit: "units",
      biasDefinition: "Backend bias definition",
    },
    horizon: 52,
    series: Array.from({ length: 52 }, (_, i) => ({
      period: new Date(Date.UTC(2026, 0, 4 + i * 7)).toISOString().slice(0, 10),
      forecast: 10,
    })),
    performance: [
      { model: "SARIMA", mae: 1, rmse: 2, mape: 3, bias: 0 },
      { model: "Exponential Smoothing", mae: 2, rmse: 3, mape: 4, bias: 1 },
    ],
  };
  const responses = decisionResponses();
  await page.route("**/api/forecast-options", (route) =>
    route.fulfill({
      json: {
        periods: [filters.period],
        products: [filters.product],
        regions: [filters.region],
      },
    }),
  );
  await page.route("**/api/forecasts?*", (route) =>
    route.fulfill({ json: forecast }),
  );
  await page.route("**/api/simulation/**", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(
        responses[new URL(route.request().url()).pathname] ?? null,
      ),
    }),
  );
  await page.goto("/forecast");
  await expect(page.getByLabel("Product", { exact: true })).toHaveValue(
    filters.product,
  );
  await expect(
    page
      .locator(".stat")
      .filter({ hasText: "Forecasted Sales" })
      .locator("strong"),
  ).toHaveText("520");
  await expect(page.getByLabel("Forecast month", { exact: true })).toHaveValue(
    "2026-01",
  );
  await expect(
    page
      .getByRole("list", { name: "Weekly forecast breakdown" })
      .getByRole("listitem"),
  ).toHaveCount(4);
  await expect(page.getByText("104 weeks", { exact: true })).not.toBeVisible();
  await expect(page.locator(".methodology-disclosure")).toHaveCount(0);
  await page.goto("/assumptions");
  await expect(page.locator(".assumptions-scenario").first()).toContainText(
    "104 weeks",
  );
  await expect(page.locator(".methodology-disclosure")).toHaveCount(0);
  await page.goto("/forecast");
  await page.getByRole("link", { name: "View Stored Simulation" }).click();
  await expect(
    page.getByRole("button", {
      name: "New Simulation Execution — Not Connected",
    }),
  ).toHaveCount(0);
  await expect(page.locator(".simulation-overview-grid")).toContainText(
    "2026-01-04",
  );
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link", { name: "Scenario Comparison", exact: true })
    .click();
  const tlc = page.locator(".comparison-total-cost");
  await expect(tlc.locator(".stat strong")).toHaveText([
    "Not Ready",
    "Not Ready",
  ]);
  await expect(tlc).not.toContainText("₱0");
  await expect(page.locator("main table")).toHaveCount(0);
  await page.getByRole("link", { name: "Review recommendation" }).click();
  await expect(
    page.getByRole("heading", {
      name: "Final recommendation unavailable",
      exact: true,
    }),
  ).toBeVisible();
  for (const scenario of ["CENTRALIZED", "DECENTRALIZED"]) {
    responses["/api/simulation/runs/19/recommendation"].recommended_scenario =
      scenario;
    responses["/api/simulation/runs/19/recommendation"].status = "READY";
    await page.reload();
    await expect(
      page.getByRole("heading", {
        name: "Final recommendation unavailable",
        exact: true,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", {
        name: "Best-Performing Evaluated Configuration",
        exact: true,
      }),
    ).toHaveCount(0);
  }
  expect(
    calls
      .filter((call) => !call.path.startsWith("/auth/"))
      .every((call) => call.body === undefined),
  ).toBeTruthy();
});

// Formatting rules also apply to report exports and recommendation evidence.
test("missing KPIs cannot become zero, a winner, or a benchmark result", async () => {
  const { value, delta, better, meets } = await import("../src/utils/format");
  const base = {
    key: "cost",
    label: "TLC",
    unit: "peso",
    centralized: null,
    decentralized: 1200,
    direction: "lower",
    benchmark: 1500,
  } as const;
  expect(value(null, "peso")).toBe("No data available");
  expect(value(null, "percent")).toBe("No data available");
  expect(value(0, "peso")).toBe("₱0");
  expect(value(12, "percent", "NOT_READY")).toBe("Not ready");
  expect(delta(base)).toBe("No data available");
  expect(better(base)).toBe("No data available");
  expect(meets(null, base)).toBeNull();
  for (const status of ["NOT_READY", "LOADING", "ERROR"] as const) {
    const kpi = { ...base, centralized: 100, status };
    expect(delta(kpi)).toBe(value(100, "peso", status));
    expect(better(kpi)).toBe(value(100, "peso", status));
    expect(meets(100, kpi)).toBeNull();
  }
  expect(delta({ ...base, centralized: "NOT_READY" })).toBe("Not ready");
});

test("expired API session on refresh returns to login instead of granting access", async ({
  page,
}) => {
  await api(page, true);
  await page.goto("/comparison");
  await expect(
    page.getByText("No comparison results available yet"),
  ).toBeVisible();
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({ status: 401, json: { message: "Session expired." } }),
  );
  await page.reload();
  await expect(page).toHaveURL(/\/login$/);
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toHaveCount(0);
});
