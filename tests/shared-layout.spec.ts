import { test, expect, type Page } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";
import { analyticsResponse } from "./fixtures/analytics.mjs";

test.use({ timezoneId: "America/New_York" });
async function mockApi(page: Page) {
  const responses = decisionResponses();
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/logout") return route.fulfill({ status: 204 });
    const json =
      path === "/api/auth/me"
        ? {
            user: {
              id: "layout",
              name: "Preview access",
              email: "layout@example.test",
            },
          }
        : path === "/api/forecast-options"
          ? { periods: [], products: [], regions: [] }
          : path === "/api/analytics"
            ? analyticsResponse()
            : path === "/api/assumptions"
              ? assumptionsResponse()
              : (responses[path] ?? null);
    return route.fulfill({ json });
  });
}

test("all dashboard titles share compact spacing and navigation remains usable", async ({
  page,
}, testInfo) => {
  test.setTimeout(180_000);
  await mockApi(page);
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: width === 1280 ? 800 : 1000 });
    for (const path of [
      "/",
      "/historical",
      "/forecast",
      "/models",
      "/simulation",
      "/comparison",
      "/decision",
      "/assumptions",
      "/data-management",
    ]) {
      await page.goto(path);
      const header = page.locator("main .page-header");
      await expect(header.locator("h1")).toBeVisible();
      await expect(header).toHaveCSS("margin-top", "0px");
      await expect(header).toHaveCSS("margin-bottom", "16px");
      await expect(page.locator(".topbar")).toHaveCount(0);
      await expect(header.locator(".account-menu")).toHaveCount(0);
      await expect(page.locator("main")).not.toContainText("Preview access");
      expect((await header.boundingBox())!.y).toBeLessThan(25);
      if (width === 1280)
        expect(
          await page
            .locator(".sidebar nav")
            .evaluate((el) => el.scrollHeight <= el.clientHeight),
        ).toBeTruthy();
      await expect(
        page.getByRole("button", { name: "Sign out", exact: true }),
      ).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Collapse sidebar", exact: true }),
      ).toBeVisible();
      await expect(
        page.locator("aside .workspace, aside .workspace-avatar"),
      ).toHaveCount(0);
      await expect(page.getByRole("timer")).toHaveCount(0);
      await expect(page.locator("aside")).not.toContainText("PHT");
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      if (path === "/")
        await page.screenshot({
          path: testInfo.outputPath(`shell-${width}.png`),
          fullPage: true,
        });
    }
    await page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Overview", exact: true })
      .click();
    await expect(page).toHaveURL(/\/$/);
  }
});

test("sidebar sign out and collapse controls remain accessible when collapsed", async ({
  page,
}) => {
  await mockApi(page);
  await page.goto("/");
  await page
    .getByRole("button", { name: "Collapse sidebar", exact: true })
    .click();
  await expect(page.locator(".sidebar")).toHaveCSS("width", "74px");
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".sidebar-signout span")).not.toBeVisible();
  await page
    .getByRole("button", { name: "Expand sidebar", exact: true })
    .click();
  await expect(page.locator(".sidebar-signout span")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 700 });
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
});
