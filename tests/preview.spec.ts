import { test, expect } from "@playwright/test";
test("any credentials open preview, survive refresh, and sign out without backend auth", async ({
  page,
}) => {
  const authCalls: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/auth/")) authCalls.push(r.url());
  });
  // An unauthenticated data backend must not force preview users back to login.
  await page.route("**/api/**", (route) =>
    route.fulfill({ status: 401, json: { message: "Backend not connected." } }),
  );
  await page.goto("/forecast");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email or username").fill("anything");
  await page.getByLabel("Password", { exact: true }).fill("x");
  await page.getByRole("button", { name: "Login", exact: true }).click();
  await expect(page).toHaveURL(/\/forecast$/);
  await expect(
    page.getByRole("heading", { name: "Sales Forecast", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("medtek-preview-session")),
  ).toBe("active");
  expect(
    await page.evaluate(() =>
      JSON.stringify({ ...sessionStorage, ...localStorage }),
    ),
  ).not.toContain("anything");
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(
    await page.evaluate(() => sessionStorage.getItem("medtek-preview-session")),
  ).toBeNull();
  expect(authCalls).toEqual([]);
});
