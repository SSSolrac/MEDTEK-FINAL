import { test, expect, type Page } from "@playwright/test";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { decisionResponses } from "./fixtures/decision-support.mjs";

const apiURL = process.env.MEDTEK_EXPLORATORY_TEST_API;
const inputDirectory = process.env.MEDTEK_EXPLORATORY_TEST_INPUT_DIR;
test.skip(!apiURL || !inputDirectory, "Requires an isolated local API and a disposable proposal copy; see integration guide");
test.describe.configure({ mode: "serial" });

async function connect(page: Page, fail = false) {
  const calls: string[] = [];
  const legacy = decisionResponses();
  await page.route("**/api/**", async route => {
    const path = new URL(route.request().url()).pathname;
    calls.push(`${route.request().method()} ${path}`);
    if (path === "/api/simulation/exploratory-decision") {
      if (fail) return route.fulfill({ status: 503, json: { detail: "Exploratory input package is incomplete or not configured." } });
      const response = await route.fetch({ url: `${apiURL}${path}` });
      return route.fulfill({ response });
    }
    if (path === "/api/auth/me") return route.fulfill({ json: { user: { id: "test", name: "Reviewer", email: "review@example.test" } } });
    return route.fulfill({ json: legacy[path] ?? null });
  });
  return calls;
}

test("real API supplies both proposed costs, all seven KPIs and separate acceptance statuses", async ({ page, request }, info) => {
  const response = await request.get(`${apiURL}/api/simulation/exploratory-decision`);
  expect(response.ok()).toBeTruthy();
  const result = await response.json();
  const calls = await connect(page);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    const view = page.getByTestId("exploratory-decision");
    await expect(view).toBeVisible();
    await expect(view).toContainText("Exploratory / Pending Adviser Review");
    await expect(view).toContainText("₱111,225,796.67");
    await expect(view).toContainText("₱175,078,562.66");
    await expect(view).toContainText("75.6910");
    await expect(view).toContainText("75.2989");
    await expect(view).toContainText("Provisional preference: Centralized");
    await expect(view).toContainText("Accepted recommendation: NOT_READY");
    await expect(view).toContainText("Accepted conditional TLC: NOT_READY");
    await expect(view).toContainText("Strict operational TLC: NOT_READY");
    await expect(view.locator("tbody tr")).toHaveCount(7);
    await expect(view.locator("dl > div")).toHaveCount(14);
    await expect(view).toContainText(result.input_revision_sha256.slice(0, 12));
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
    await page.screenshot({ path: info.outputPath(`exploratory-${width}.png`), fullPage: true });
  }
  expect(calls.every(c => c.startsWith("GET "))).toBeTruthy();
});

test("editing a disposable holding input recalculates via reload without a source change", async ({ page, request }) => {
  const path = join(inputDirectory!, "proposed_inputs", "holding_assumption.json");
  const original = await readFile(path, "utf8");
  await connect(page); await page.goto("/decision");
  await expect(page.getByTestId("exploratory-decision")).toBeVisible();
  const first = await (await request.get(`${apiURL}/api/simulation/exploratory-decision`)).json();
  try {
    await writeFile(path, JSON.stringify({ ...JSON.parse(original), annual_rate: 0.1 }));
    await page.getByRole("button", { name: "Reload assumptions" }).click();
    const revised = await (await request.get(`${apiURL}/api/simulation/exploratory-decision`)).json();
    const value = revised.costs.CENTRALIZED.total_php.toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    expect(revised.input_revision_sha256).not.toBe(first.input_revision_sha256);
    await expect(page.getByLabel("Centralized proposed results", { exact: true })).toContainText(`₱${value}`);
    await expect(page.getByTestId("exploratory-decision")).toContainText("Accepted recommendation: NOT_READY");
  } finally { await writeFile(path, original); }
});

test("missing holding input stays missing and no provisional winner is displayed", async ({ page }) => {
  const path = join(inputDirectory!, "proposed_inputs", "holding_assumption.json");
  const original = await readFile(path, "utf8");
  try {
    await writeFile(path, JSON.stringify({ ...JSON.parse(original), annual_rate: null }));
    await connect(page); await page.goto("/decision");
    await expect(page.getByTestId("exploratory-decision")).toContainText("Provisional preference unavailable");
    await expect(page.getByRole("alert")).toContainText("holding rate is missing");
    await expect(page.getByLabel("Centralized proposed results", { exact: true })).toContainText("Not available");
    await expect(page.getByTestId("exploratory-decision")).not.toContainText("Provisional preference: Centralized");
  } finally { await writeFile(path, original); }
});

test("unavailable API offers retry and does not manufacture exploratory values", async ({ page }) => {
  await connect(page, true); await page.goto("/decision");
  await expect(page.getByRole("heading", { name: "Exploratory comparison unavailable" })).toBeVisible();
  await expect(page.getByTestId("exploratory-decision")).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText("111,225,796.67");
});
