import { test, expect } from "@playwright/test";
import {
  analyticsResponse,
  unavailableAnalytics,
} from "./fixtures/analytics.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("historical charts, exception categories and coverage come from the analytics API", async ({
  page,
}) => {
  let evidence = analyticsResponse();
  const context = decisionResponses();
  const calls: { method: string; url: string }[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    calls.push({ method: request.method(), url: request.url() });
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "historical-review",
            name: "Review User",
            email: "history@example.test",
          },
        },
      });
    if (path === "/api/analytics") return route.fulfill({ json: evidence });
    return route.fulfill({ json: context[path] ?? null });
  });
  await page.goto("/historical");
  const card = (title: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const trend = card("Historical sales trend");
  await expect(
    trend.getByRole("img", {
      name: "Monthly historical sales volume in base-UOM units",
    }),
  ).toBeVisible();
  await expect(trend.locator(".recharts-bar-rectangle")).toHaveCount(60);
  await trend.getByText("Monthly historical records", { exact: true }).click();
  await expect(
    trend.getByRole("row").filter({ hasText: "2021-01" }),
  ).toContainText("1.25");
  await expect(
    card("Sales by Region")
      .getByRole("row")
      .filter({ hasText: "INTERCO" }),
  ).toContainText("12");
  await expect(
    card("Sales by Region")
      .getByRole("row")
      .filter({ hasText: "Unspecified" }),
  ).toContainText("7");
  await expect(
    card("Historical product-category mix").getByRole("img", {
      name: "Historical product-category volume in base-UOM units",
    }),
  ).toBeVisible();
  await card("Historical product-category mix")
    .getByText("Category quantities and records", { exact: true })
    .click();
  await expect(
    card("Historical product-category mix")
      .getByRole("row")
      .filter({ hasText: "Unclassified" }),
  ).toContainText("9");
  await expect(card("Data coverage / quality")).toContainText("60 / 60");
  await expect(card("Data coverage / quality")).toContainText("120");
  await expect(card("Data coverage / quality")).toContainText("region_(sales)");
  await expect(card("Data coverage / quality")).toContainText(
    "Sales_MODEL_READY_2025.xlsx",
  );
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/revenue|forecast|synthetic|\bactual\b|₱/i);
  const analyticsCall = calls.find(
    (call) => new URL(call.url).pathname === "/api/analytics",
  )!;
  const simulationCall = calls.find(
    (call) => new URL(call.url).pathname === "/api/simulation/runs/latest",
  )!;
  expect(new URL(analyticsCall.url).origin).toBe(
    new URL(simulationCall.url).origin,
  );
  expect(calls.every((call) => call.method === "GET")).toBeTruthy();

  evidence = analyticsResponse({ multiplier: 2 });
  await page.reload();
  await trend.getByText("Monthly historical records", { exact: true }).click();
  await expect(
    trend.getByRole("row").filter({ hasText: "2021-01" }),
  ).toContainText("2.5");
  evidence = unavailableAnalytics();
  await page.reload();
  await expect(trend).toContainText(
    "Historical workbook coverage is not supplied.",
  );
  await expect(trend.getByRole("img")).toHaveCount(0);
  await expect(card("Data coverage / quality")).toContainText("Not supplied");
  await expect(card("Sales by Region")).toBeVisible();
  await expect(card("Historical product-category mix")).toBeVisible();
});
