import { test, expect } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";
import { analyticsResponse } from "./fixtures/analytics.mjs";

test("phase 1 evidence, charts and disclosures fit desktop, tablet and mobile", async ({
  page,
}) => {
  test.setTimeout(90000);
  const responses = decisionResponses();
  const history = analyticsResponse();
  history.products.push({ name: "INTERCO", units: 12, recordCount: 1 });
  const central = responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis;
  const otif = central.find(
    (item) => item.code === "DELIVERY_SERVICE_LEVEL_OTIF",
  )!;
  otif.value = null;
  otif.status = "NOT_READY";
  const methods: string[] = [];
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/api/**", (route) => {
    methods.push(route.request().method());
    const path = new URL(route.request().url()).pathname;
    const json =
      path === "/api/auth/me"
        ? {
            user: {
              id: "phase1",
              name: "Reviewer",
              email: "review@example.test",
            },
          }
        : path === "/api/analytics"
          ? history
          : path === "/api/assumptions"
            ? assumptionsResponse()
            : (responses[path] ?? null);
    return route.fulfill({ json });
  });
  const card = (title: string) =>
    page.locator("section.card").filter({
      has: page.getByRole("heading", { name: title, exact: true }),
    });
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const path of [
      "/decision",
      "/assumptions",
      "/comparison",
      "/historical",
      "/simulation",
    ]) {
      await page.goto(path);
      await expect(page.locator("main h1")).toBeVisible();
      await expect(
        page.getByText("Loading analysis", { exact: true }),
      ).toHaveCount(0);
      if (path === "/decision") {
        await expect(
          page.getByRole("heading", {
            name: "Recommendation not ready",
            exact: true,
          }),
        ).toBeVisible();
        await expect(
          card("Recommendation readiness").locator(".readiness-blockers"),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", {
            name: "Best-Performing Evaluated Configuration",
            exact: true,
          }),
        ).toHaveCount(0);
        const disclosure = card("Recommendation readiness").getByText(
          "Stored recommendation details and provenance",
          { exact: true },
        );
        await disclosure.click();
        await expect(
          card("Recommendation readiness").getByText(
            "Stored recommended scenario",
            { exact: true },
          ),
        ).toBeVisible();
      }
      if (path === "/assumptions") {
        await expect(page.locator(".source-reference").first()).toBeVisible();
        const link = page.locator(".source-reference a").first();
        const target = await link.getAttribute("href");
        expect(await page.locator(`[id="${target!.slice(1)}"]`).count()).toBe(
          1,
        );
      }
      if (path === "/comparison") {
        await expect(
          card("Service KPIs · %").getByRole("img", {
            name: "Stored Centralized and Decentralized service percentages; numerical details in the KPI comparison table",
            exact: true,
          }),
        ).toBeVisible();
        await expect(card("Service KPIs · %")).toContainText(
          "Centralized · OTIF: NOT_READY",
        );
        await expect(
          card("Lead time · days").getByRole("img", {
            name: "Stored Centralized and Decentralized lead time in days; numerical details in the KPI comparison table",
            exact: true,
          }),
        ).toBeVisible();
        await expect(card("KPI comparison")).toContainText(
          "Centralized · TLC: NOT_READY · Resource Utilization: NOT_READY",
        );
        await expect(
          card("Total Logistics Cost").locator(".stat strong").first(),
        ).toHaveText("Not ready");
        await expect(
          card("KPI comparison")
            .getByRole("row")
            .filter({ hasText: "Resource Utilization" }),
        ).toContainText("Not ready");
      }
      if (path === "/historical") {
        const categories = card("Historical product-category mix");
        await expect(categories.getByRole("img")).toBeVisible();
        await expect(
          categories.locator(".recharts-yAxis .recharts-cartesian-axis-tick"),
        ).toHaveCount(history.products.length);
        await categories
          .getByText("Category quantities and records", { exact: true })
          .click();
        await expect(
          categories.getByRole("row").filter({ hasText: "INTERCO" }),
        ).toContainText("12");
        await expect(
          categories.getByRole("row").filter({ hasText: "Unclassified" }),
        ).toContainText("9");
      }
      if (path === "/simulation") {
        await expect(
          page.getByText("Forecast view · filters apply here", { exact: true }),
        ).toBeVisible();
        await expect(
          page.getByText("Stored results · filters do not change this run", {
            exact: true,
          }),
        ).toBeVisible();
        await expect(card("Stored comparison")).toContainText("2026-01-04");
      }
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      await page.screenshot({
        path: `test-results/phase1-${path.slice(1)}-${width}.png`,
        fullPage: true,
      });
    }
  }
  expect(errors).toEqual([]);
  expect(methods.every((method) => method === "GET")).toBeTruthy();
});
