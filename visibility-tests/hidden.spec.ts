import { test, expect } from "@playwright/test";
test("disabled sensitivity hides selector and comparison while API artifact remains available", async ({
  page,
  request,
}) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("medtek-preview-session", "active"),
  );
  await page.goto("/forecast");
  await expect(page.getByText("425,717.503", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Forecast scenario")).toHaveCount(0);
  await expect(
    page.getByText("Primary −23.018% · Sensitivity display disabled", {
      exact: true,
    }),
  ).toBeVisible();
  const B = "e3e08f9ff4af1b65505cf99d41e681f7a07f4a8a33dc8acdcdea4077f0ae8e35";
  const b = await request.get("/api/staging/v1/ui/forecasts/" + B);
  expect(b.status()).toBe(200);
  expect((await b.json()).record_count).toBe(39416);
  await page.goto("/comparison");
  await expect(
    page.getByText(
      "Sensitivity display disabled. The backend artifact remains registered; visibility does not grant or revoke API authorization.",
    ),
  ).toBeVisible();
  await expect(page.getByText("429,412.571", { exact: true })).toHaveCount(0);
  await page.screenshot({
    path: "../evidence/hidden-browser-artifacts/sensitivity-hidden.png",
    fullPage: true,
  });
});
