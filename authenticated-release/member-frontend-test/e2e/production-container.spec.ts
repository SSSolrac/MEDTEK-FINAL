import { expect, test } from "@playwright/test";

const expectedOrigin = new URL(process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5174").origin;

test("container frontend serves sign-in, safe headers, and public readiness", async ({ page, request }) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const failedResponses: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.name));
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text().slice(0, 160));
  });
  page.on("response", (item) => {
    if (new URL(item.url()).origin === expectedOrigin && item.status() >= 400) {
      failedResponses.push(`${new URL(item.url()).pathname}:${item.status()}`);
    }
  });

  const response = await page.goto("/login");
  expect(response?.status()).toBe(200);
  const responseHeaders = await response!.allHeaders();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByLabel("Email address")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Password" })).toBeVisible();
  expect(responseHeaders["x-content-type-options"]).toBe("nosniff");
  expect(responseHeaders["x-frame-options"]).toBe("DENY");
  expect(responseHeaders["content-security-policy"]).toContain("https://fonts.googleapis.com");
  expect(responseHeaders["content-security-policy"]).toContain("https://fonts.gstatic.com");

  const readiness = await request.get("/api/readyz");
  expect(readiness.status()).toBe(200);
  await expect(readiness.json()).resolves.toEqual({ status: "ready" });

  const anonymousApi = await request.get("/api/simulation/runs/latest");
  expect(anonymousApi.status()).toBe(401);
  await expect(anonymousApi.json()).resolves.toMatchObject({ detail: { code: "AUTH_REQUIRED" } });

  await page.goto("/history");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
  expect(failedResponses).toEqual([]);
});
