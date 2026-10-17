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
      await expect(header.locator(".account-menu")).toHaveCount(1);
      await expect(
        header.getByText("Preview access", { exact: true }),
      ).toBeVisible();
      expect((await header.boundingBox())!.y).toBeLessThan(25);
      expect(
        await header.evaluate((el) => {
          const title = el.querySelector("h1")!.getBoundingClientRect(),
            controls = el
              .querySelector(".page-heading-actions")!
              .getBoundingClientRect();
          return (
            title.right <= controls.left ||
            controls.right <= title.left ||
            title.bottom <= controls.top ||
            controls.bottom <= title.top
          );
        }),
      ).toBeTruthy();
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
        page.locator("aside .workspace, aside .workspace-avatar"),
      ).toHaveCount(0);
      await expect(page.getByRole("timer")).toHaveAttribute(
        "aria-label",
        /^Philippine Time \(PHT\):/,
      );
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

test("Philippine clock crosses the UTC date boundary, updates live and survives sidebar collapse", async ({
  page,
}) => {
  await mockApi(page);
  await page.clock.setFixedTime(new Date("2026-10-16T16:00:00Z"));
  await page.goto("/");
  const clock = page.getByRole("timer");
  await expect(clock).toHaveAttribute(
    "aria-label",
    /October 17, 2026, 12:00:00 AM/,
  );
  await expect(page.locator(".sidebar-clock-copy")).toBeVisible();
  await expect(page.locator("aside")).not.toContainText("Last Data Update");
  await page.clock.setFixedTime(new Date("2026-10-16T16:00:03Z"));
  await expect(clock).toHaveAttribute("aria-label", /12:00:03 AM/);
  await page
    .getByRole("button", { name: "Collapse sidebar", exact: true })
    .click();
  await expect(page.locator(".sidebar")).toHaveCSS("width", "74px");
  await expect(page.locator(".sidebar-clock-copy")).not.toBeVisible();
  await expect(clock).toBeVisible();
  await expect(clock).toHaveAttribute(
    "title",
    /Philippine Time \(PHT\): October 17, 2026/,
  );
  await page
    .getByRole("button", { name: "Expand sidebar", exact: true })
    .click();
  await expect(page.locator(".sidebar-clock-copy")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 700 });
  await expect(clock).toBeVisible();
  await expect(page.locator(".sidebar-clock-copy")).not.toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
});
