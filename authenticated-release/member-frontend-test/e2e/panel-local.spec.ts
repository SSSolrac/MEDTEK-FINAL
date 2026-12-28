import { expect, test } from "@playwright/test";

// Opt in only against the isolated local backend. Never commit the password.
test("local evidence supports the panel review workflow", async ({ page }) => {
  const password = process.env.MEDTEK_PANEL_PASSWORD;
  test.skip(!password, "Requires an isolated local review account");
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.name));
  await page.goto("/login");
  await page.getByLabel(/Email address|Email or username/).fill("owner@medtek.local");
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Demand Forecast" }).click();
  const unit = page.getByLabel("Base unit");
  await expect(unit).toBeVisible();
  const alternateUnit = await unit.locator("option").nth(1).getAttribute("value");
  expect(alternateUnit).toBeTruthy();
  await unit.selectOption(alternateUnit!);
  await expect(unit).toHaveValue(alternateUnit!);
  const category = page.getByLabel("Category", { exact: true });
  await expect(category).toBeVisible();
  const value = await category.locator("option").nth(1).getAttribute("value");
  expect(value).toBeTruthy();
  await category.selectOption(value!);
  await page.getByRole("button", { name: "Apply Filters" }).click();
  await expect(page.getByText(/Applied category:/)).toBeVisible();
  await expect(page.getByLabel("Base unit")).toBeVisible();
  await page.getByLabel("Forecast time view").selectOption("annual");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download current view CSV" }).click(),
  ]);
  expect(download.suggestedFilename()).toContain("annual");
  for (const name of ["Historical Analytics", "Distribution Models", "Logistics Simulation",
    "Scenario Comparison", "Decision Support", "Data Management"]) {
    await page.getByRole("link", { name, exact: true }).click();
    await expect(page.getByRole("heading", { name, exact: true }).first()).toBeVisible();
    await page.waitForLoadState("networkidle");
  }
  expect(errors).toEqual([]);
});
