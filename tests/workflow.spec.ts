import { test, expect, type Page } from "@playwright/test";

// Test-only server responses. The application has no data or authentication fallback.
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
    if (["/comparisons/latest", "/analytics", "/assumptions"].includes(path))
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
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([]);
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

test("all eight pages show clean empty states at desktop and tablet sizes", async ({
  page,
}) => {
  await api(page, true);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const width of [1366, 768]) {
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
      await expect(page.locator(".stat")).toHaveCount(0);
      await expect(page.getByRole("alert")).toHaveCount(0);
      await expect(
        page.getByText(/illustrative|demo workspace|periodic review/i),
      ).toHaveCount(0);
    }
  }
  await page.goto("/forecast");
  await expect(
    page.getByRole("button", { name: "Apply Filters" }),
  ).toBeDisabled();
  await expect(page.getByLabel("Product", { exact: true })).toBeDisabled();
  expect(errors).toEqual([]);
});

test("data errors can be retried and expired sessions return to login", async ({
  page,
}) => {
  await api(page, true);
  await page.route("**/api/analytics", (route) =>
    route.fulfill({ status: 503, json: { message: "Analytics unavailable." } }),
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
  await page.route("**/api/assumptions", (route) =>
    route.fulfill({ status: 401, json: { message: "Session expired." } }),
  );
  await page
    .getByRole("link", { name: "Data & Assumptions", exact: true })
    .click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("alert")).toContainText(
    "Your session has expired",
  );
});

test("account screens fit desktop and mobile without overflow", async ({
  page,
}) => {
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
  await page.screenshot({ path: "tests/login.png", fullPage: true });
});

test("forecast and comparison use only backend-provided values", async ({
  page,
}) => {
  await api(page, true);
  const filters = {
    period: "Backend period",
    product: "Backend product",
    region: "Backend location",
  };
  // Synthetic responses exist only in this test, never in application code.
  const forecast = {
    id: "server-forecast",
    filters,
    demand: 520,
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
      biasUnit: "%",
      biasDefinition: "Backend bias definition",
    },
    horizon: 52,
    series: Array.from({ length: 52 }, (_, i) => ({
      period: `W${i + 1}`,
      forecast: 10,
    })),
    performance: [
      { model: "SARIMA", mae: 1, rmse: 2, mape: 3, bias: 0 },
      { model: "Exponential Smoothing", mae: 2, rmse: 3, mape: 4, bias: 1 },
    ],
  };
  const result = {
    id: "server-comparison",
    createdAt: "2026-01-01T00:00:00Z",
    forecast,
    settings: { replications: 5, seed: 7 },
    kpis: [
      {
        key: "cost",
        label: "Total Logistics Cost",
        unit: "peso",
        centralized: 1000,
        decentralized: 1200,
        direction: "lower",
        benchmark: 1500,
      },
      {
        key: "service",
        label: "Delivery Service Level",
        unit: "percent",
        centralized: 90,
        decentralized: 98,
        direction: "higher",
        benchmark: 95,
      },
    ],
    costs: [
      {
        name: "Backend cost component",
        Centralized: 1000,
        Decentralized: 1200,
      },
    ],
    recommendation: null,
  };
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
  let submission: unknown;
  await page.route("**/api/comparisons", (route) => {
    submission = route.request().postDataJSON();
    return route.fulfill({ json: result });
  });
  await page.route(
    "**/api/comparisons/server-comparison/recommendation",
    (route) => route.fulfill({ contentType: "application/json", body: "null" }),
  );
  await page.goto("/forecast");
  await expect(page.getByLabel("Product", { exact: true })).toHaveValue(
    filters.product,
  );
  await expect(
    page
      .locator(".stat")
      .filter({ hasText: "Forecasted demand" })
      .locator("strong"),
  ).toHaveText("520");
  await expect(page.locator(".forecast-breakdown tbody tr")).toHaveCount(52);
  await expect(page.getByText("104 weeks", { exact: true })).not.toBeVisible();
  await page.getByText("Forecast methodology", { exact: true }).click();
  await expect(page.getByText("104 weeks", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Use in comparison" }).click();
  await page
    .getByRole("button", { name: "Run Comparison", exact: true })
    .click();
  await expect(page.getByText("Both scenarios completed")).toBeVisible();
  expect(submission).toEqual({
    forecastId: forecast.id,
    settings: {},
    scenarios: ["Centralized", "Decentralized"],
  });
  await page.getByRole("link", { name: "View Scenario Comparison" }).click();
  await expect(
    page.getByRole("cell", { name: "₱1,000", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Completed Jan 1, 2026")).toBeVisible();
  await page.getByRole("link", { name: "Review recommendation" }).click();
  await expect(
    page.getByText("Recommendation unavailable for this comparison"),
  ).toBeVisible();
  await page.route("**/api/comparisons/latest", (route) =>
    route.fulfill({
      json: {
        ...result,
        costs: [],
        kpis: [
          { ...result.kpis[0], centralized: null, decentralized: null },
          {
            ...result.kpis[1],
            key: "utilization",
            label: "Resource Utilization",
            centralized: null,
            decentralized: null,
            status: "NOT_READY",
          },
        ],
      },
    }),
  );
  await page.goto("/comparison");
  const costRow = page
    .getByRole("row")
    .filter({ hasText: "Total Logistics Cost" });
  await expect(costRow).toContainText("No data available");
  await expect(costRow).not.toContainText("₱0");
  await expect(costRow).not.toContainText("meets");
  const utilization = page
    .getByRole("row")
    .filter({ hasText: "Resource Utilization" });
  await expect(utilization).toContainText("Not ready");
  await expect(utilization).not.toContainText("NaN");
  await page.route(
    "**/api/comparisons/server-comparison/recommendation",
    (route) => route.fulfill({ json: { status: "NOT_READY", scenario: null } }),
  );
  await page.getByRole("link", { name: "Review recommendation" }).click();
  await expect(
    page.getByRole("heading", { name: "Not ready", exact: true }),
  ).toBeVisible();
  for (const scenario of ["Centralized", "Decentralized"]) {
    await page.route(
      "**/api/comparisons/server-comparison/recommendation",
      (route) =>
        route.fulfill({
          json: {
            scenario,
            summary: "Backend recommendation",
            tradeoff: "Backend tradeoff",
            basis: ["Backend basis"],
          },
        }),
    );
    await page.reload();
    await expect(page.locator(".recommendation h2")).toHaveText(
      `${scenario} distribution`,
    );
  }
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
