import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

const stats = { count: 30, mean: 95, sample_sd: 2, standard_error: 0.365, minimum: 90, maximum: 99 };
const metric = { unavailable_pairs: 0, centralized: stats, decentralized: stats,
  paired_central_minus_decentral: { ...stats, mean: 0, minimum: -2, maximum: 2 } };
const evidence = { available: true, pairs: 30, sha256: "a".repeat(64), metrics: {
  DELIVERY_SERVICE_LEVEL_OTIF: metric,
  TOTAL_LOGISTICS_COST: { unavailable_pairs: 30, centralized: null, decentralized: null,
    paired_central_minus_decentral: null },
} };

async function mount(page: import("@playwright/test").Page, responses: Array<{ status?: number; json: unknown }>) {
  let index = 0;
  await page.route("**/__test-exploratory", route => route.fulfill({ contentType: "text/html", body: `
    <html><head><script type="module">
    import RefreshRuntime from '/@react-refresh';
    RefreshRuntime.injectIntoGlobalHook(window);
    window.$RefreshReg$ = () => {}; window.$RefreshSig$ = () => type => type;
    window.__vite_plugin_react_preamble_installed__ = true;
    </script></head><body><div id="root"></div><script type="module" src="/e2e/exploratory-harness.tsx"></script></body></html>` }));
  await page.route("**/api/simulation/exploratory-replications", route => {
    const response = responses[Math.min(index++, responses.length - 1)];
    return route.fulfill(response);
  });
  const evidenceResponse = page.waitForResponse("**/api/simulation/exploratory-replications");
  await page.goto("/__test-exploratory");
  await evidenceResponse;
}

test("exploratory evidence shows paired statistics, unavailable metrics and CSV", async ({ page }) => {
  await mount(page, [{ json: evidence }]);
  await page.getByText("Exploratory simulation evidence").click();
  await expect(page.getByText(/30 paired modeled runs/)).toBeVisible();
  await expect(page.getByRole("row", { name: /Centralized minus decentralized/ })).toBeVisible();
  await expect(page.getByText(/Capacity is report-only/)).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download exploratory CSV" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("medtek-exploratory-replications.csv");
  const csv = await readFile((await download.path())!, "utf8");
  expect(csv).toContain('"COSTED476","DELIVERY_SERVICE_LEVEL_OTIF","Centralized","30","95"');
  expect(csv).toContain('"Exploratory modeled"');
  await page.getByLabel("Metric").selectOption("TOTAL_LOGISTICS_COST");
  await expect(page.getByText("No paired values are available for this metric.")).toBeVisible();
});

test("unconfigured evidence stays hidden and failures can be retried", async ({ page }) => {
  await mount(page, [{ json: { available: false } }]);
  await expect(page.getByText("Exploratory simulation evidence")).toHaveCount(0);
  await page.unroute("**/api/simulation/exploratory-replications");
  let attempt = 0;
  await page.route("**/api/simulation/exploratory-replications", route =>
    route.fulfill(attempt++ === 0 ? { status: 503, json: {} } : { json: evidence }));
  await page.reload();
  await page.getByText("Exploratory simulation evidence").click();
  await expect(page.getByRole("alert")).toContainText("Evidence unavailable");
  await page.getByRole("button", { name: "Retry" }).click();
  await page.getByText("Exploratory simulation evidence").click();
  await expect(page.getByText(/30 paired modeled runs/)).toBeVisible();
});
