import { expect, test } from "@playwright/test";

test("login loads when browser theme storage is unavailable", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      get() { throw new Error("Storage unavailable"); },
    });
  });
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("a stale bundle retries once and offers a manual refresh on repeat", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await Promise.all([
    page.waitForNavigation(),
    page.evaluate(() => window.dispatchEvent(new Event("vite:preloadError", { cancelable: true }))),
  ]);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("vite:preloadError", { cancelable: true })));
  await expect(page.getByRole("heading", { name: "MedTek could not finish loading" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh MedTek" })).toBeVisible();
});

test("unavailable session storage offers recovery without a reload loop", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "sessionStorage", {
      get() { throw new Error("Storage unavailable"); },
    });
  });
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("vite:preloadError", { cancelable: true })));
  await expect(page.getByRole("heading", { name: "MedTek could not finish loading" })).toBeVisible();
});

test("a missing production page chunk recovers and then shows a retry", async ({ page }) => {
  test.skip(process.env.MEDTEK_TEST_PRODUCTION_CHUNKS !== "1", "Requires a production build preview.");
  let failedChunks = 0;
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, json: {} }));
  await page.route("**/api/auth/me", (route) => route.fulfill({
    json: { user: { id: "test-user", name: "Test User", email: "test@example.invalid" } },
  }));
  await page.route("**/assets/SalesForecast-*.js", async (route) => {
    failedChunks++;
    await route.abort();
  });
  await page.goto("/forecast");
  await expect(page.getByRole("button", { name: "Refresh MedTek" }).first()).toBeVisible();
  await expect.poll(() => failedChunks).toBeGreaterThanOrEqual(2);
});
