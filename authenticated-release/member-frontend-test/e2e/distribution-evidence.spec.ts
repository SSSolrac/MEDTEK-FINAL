import { expect, test } from "@playwright/test";

test("distribution identifies configuration references and fallback rules", async ({ page }) => {
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/me"))
      return route.fulfill({ json: { user: { id: "test", name: "Test", email: "test@example.invalid" } } });
    if (path.endsWith("/simulation/runs/latest"))
      return route.fulfill({ json: { simulation_run_id: 1 } });
    if (path.endsWith("/assumptions"))
      return route.fulfill({ json: {
        context: { simulationRunId: 1, forecastRunId: null }, assumptions: [], sources: [],
        costEvidence: { status: "NOT_READY", blockers: [], notes: [] },
        networks: [{ scenario: "Decentralized", flow: "Supplier → Manila → Regional Hub → Customer",
          rawFlow: null, sourceId: "scenario-config", evidenceScope: "CURRENT_CONFIGURATION",
          runBinding: false, hubs: [], mappings: [], fallbackRules: ["Non-stocked products fall back to Manila."] }],
      } });
    return route.fulfill({ status: 503, json: {} });
  });
  await page.goto("/models");
  await expect(page.getByText("Current configuration reference. Historical run binding is unverified.", { exact: false })).toBeVisible();
  await expect(page.getByText("Non-stocked products fall back to Manila.")).toBeVisible();
  await expect(page.getByText("Saved network flow unavailable.")).toBeVisible();
});
