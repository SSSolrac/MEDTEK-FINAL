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
            name: "Final recommendation unavailable",
            exact: true,
          }),
        ).toBeVisible();
        await expect(
          page.locator("main table, main details, main dialog"),
        ).toHaveCount(0);
        await expect(page.locator("main section.card")).toHaveCount(5);
      }
      if (path === "/assumptions") {
        await expect(
          page.getByRole("link", { name: "View Technical Details" }),
        ).toHaveCount(0);
        await expect(
          page.locator("main details, main .source-reference"),
        ).toHaveCount(0);
      }
      if (path === "/comparison") {
        await expect(
          card("Service KPIs · %").getByRole("img", {
            name: "Stored Centralized and Decentralized service percentages",
            exact: true,
          }),
        ).toBeVisible();
        await expect(card("Service KPIs · %")).toContainText(
          "Centralized · OTIF ↑: Not Available",
        );
        await expect(
          card("Lead time · days").getByRole("img", {
            name: "Stored Centralized and Decentralized lead time in days",
            exact: true,
          }),
        ).toBeVisible();
        await expect(
          card("Total Logistics Cost").locator(".stat strong"),
        ).toHaveText(["Not Ready", "Not Ready"]);
        await expect(page.locator("main table")).toHaveCount(0);
      }
      if (path === "/historical") {
        const categories = card("Product-Category Mix");
        await expect(
          categories.getByRole("img", {
            name: "Historical product-category volume in base-UOM units",
            exact: true,
          }),
        ).toBeVisible();
        await expect(
          categories.locator(".historical-accessible-values li"),
        ).toHaveCount(history.products.length);
        await expect(categories).toContainText("INTERCO: 12 units");
        await expect(categories).toContainText("Unclassified: 9 units");
        await expect(page.locator("main table, main details")).toHaveCount(0);
      }
      if (path === "/simulation") {
        await expect(page.getByText(/Current forecast selection:/)).toHaveCount(
          0,
        );
        await expect(card("Simulation Overview")).toContainText("2026-01-04");
        await expect(
          page.getByRole("button", { name: "Refresh stored run" }),
        ).toBeVisible();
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
