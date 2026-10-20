import { test, expect } from "@playwright/test";
import { distributionResponse } from "./fixtures/distribution-models.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("visual networks and grouped coverage use actual scoped evidence across responsive layouts", async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  let evidence = distributionResponse({ share: 0.5143567783603802 });
  evidence.assumptions.push({
    id: "config:Decentralized:Inventory_Policy",
    parameter: "Inventory/replenishment policy",
    value: "MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE",
    unit: null,
    scenario: "Decentralized",
    sourceId: "stored",
    group: "NETWORK_CONFIGURATION",
    rawStatus: "READY",
    readiness: "READY",
    applied: true,
    notes: null,
  });
  evidence.networks[1].mappings.push({
    ...evidence.networks[1].mappings[0],
    hub: "API_SECOND_HUB",
    share: 0.4856432216396198,
  });
  evidence.networks[0].mappings.push({
    ...evidence.networks[0].mappings[0],
    region: "CENTRAL_ONLY",
  });
  evidence.networks[1].mappings.push({
    ...evidence.networks[1].mappings[0],
    region: "REGIONAL_ONLY",
    share: null,
  });
  evidence.networks[0].mappings.push({
    ...evidence.networks[0].mappings[0],
    region: "Mindanao",
  });
  evidence.networks[1].mappings.push(
    ...evidence.networks[1].mappings
      .filter((m) => m.region === "API_CUSTOMER_REGION")
      .map((m) => ({ ...m, region: "Mindanao" })),
  );
  evidence.networks[0].mappings.push({
    ...evidence.networks[0].mappings[0],
    region: "SAME_ALLOCATION",
  });
  evidence.networks[1].mappings.push({
    ...evidence.networks[0].mappings[0],
    region: "SAME_ALLOCATION",
  });
  let unavailable = false;
  const stored = decisionResponses();
  const calls: { url: string; method: string }[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    calls.push({ url: request.url(), method: request.method() });
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Review User",
            email: "review@example.test",
          },
        },
      });
    if (url.pathname === "/api/assumptions")
      return unavailable
        ? route.fulfill({
            status: 404,
            json: {
              detail: "Network evidence unavailable for this stored run.",
            },
          })
        : route.fulfill({ json: evidence });
    return route.fulfill({ json: stored[url.pathname] ?? null });
  });
  const main = page.locator("main");
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/models");
    await expect(page.locator(".distribution-model")).toHaveCount(2);
    await expect(page.locator(".distribution-model").first()).toHaveCSS(
      "border-top-width",
      "1px",
    );
    await expect(
      page.getByRole("heading", {
        name: "Regional Hub Assignment",
        exact: true,
      }),
    ).toBeVisible();
    await expect(page.getByLabel("Region", { exact: true })).toHaveValue(
      JSON.stringify("Mindanao"),
    );
    await expect(
      page.locator(".distribution-diagram.centralized"),
    ).toHaveAccessibleName("DSS configuration: Supplier → Manila → Customer");
    await expect(
      page.locator(
        ".distribution-diagram.decentralized .distribution-node strong",
      ),
    ).toHaveText(["Supplier", "Manila", "Regional Hubs", "Customer"]);
    await expect(page.locator(".distribution-direct-route")).toHaveCount(0);
    const coverage = page.getByRole("region", {
      name: "Decentralized customer-serving allocation",
      exact: true,
    });
    await expect(coverage.locator(".distribution-hub-list > li")).toHaveCount(
      2,
    );
    await expect(coverage).toContainText("API_REGIONAL_ALPHA");
    await expect(coverage).toContainText("API_SECOND_HUB");
    await expect(coverage).toContainText("51.44%");
    await expect(coverage).toContainText("48.56%");
    await expect(main.locator("table")).toHaveCount(0);
    await expect(main).not.toContainText("Evidence context:");
    await expect(page.locator(".distribution-model")).not.toContainText([
      "Current configuration reference",
      "Current configuration reference",
    ]);
    await expect(page.locator(".distribution-provenance")).not.toHaveAttribute(
      "open",
      "",
    );
    const notes = main.getByText("Exact supplied customer-serving note.", {
      exact: false,
    });
    await expect(notes).toHaveCount(0);
    const cards = page.locator(".distribution-model");
    const first = await cards.nth(0).boundingBox(),
      second = await cards.nth(1).boundingBox();
    if (width === 1440) {
      expect(Math.abs(first!.y - second!.y)).toBeLessThanOrEqual(4);
      expect(Math.abs(first!.height - second!.height)).toBeLessThanOrEqual(4);
      const diagrams = await page.locator(".distribution-diagram").all();
      const diagramA = await diagrams[0].boundingBox(),
        diagramB = await diagrams[1].boundingBox();
      expect(Math.abs(diagramA!.y - diagramB!.y)).toBeLessThanOrEqual(4);
      expect(Math.abs(diagramA!.height - diagramB!.height)).toBeLessThanOrEqual(
        4,
      );
      for (const selector of [
        ".distribution-model-heading",
        ".distribution-node-chain",
      ]) {
        const a = await cards.nth(0).locator(selector).boundingBox(),
          b = await cards.nth(1).locator(selector).boundingBox();
        expect(Math.abs(a!.y - b!.y)).toBeLessThanOrEqual(4);
      }
    } else expect(second!.y).toBeGreaterThan(first!.y);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    const centralCoverage = page.getByRole("region", {
      name: "Centralized customer-serving allocation",
      exact: true,
    });
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "Mindanao" });
    await expect(centralCoverage).toContainText("100%");
    await expect(page.locator(".distribution-comparison-label")).toHaveText(
      "Hub assignments differ between models.",
    );
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "SAME_ALLOCATION" });
    await expect(page.locator(".distribution-comparison-label")).toHaveText(
      "Both models assign this region to Manila.",
    );
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "Mindanao" });
    await expect(coverage.locator(".distribution-hub-list > li")).toHaveCount(
      2,
    );
    await expect(coverage).toContainText("51.44%");
    await expect(coverage).toContainText("48.56%");
    await expect(
      coverage.locator(".distribution-allocation-bar > span"),
    ).toHaveCount(2);
    await expect(
      coverage.locator(".distribution-allocation-bar > span").first(),
    ).toHaveAttribute("style", /width: 51.435/);
    await expect(coverage).toContainText("Fallback: Manila");
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "CENTRAL_ONLY" });
    await expect(centralCoverage).toContainText("Manila");
    await expect(coverage).toContainText(
      "No allocation supplied for CENTRAL_ONLY.",
    );
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "REGIONAL_ONLY" });
    await expect(centralCoverage).toContainText(
      "No allocation supplied for REGIONAL_ONLY.",
    );
    await expect(coverage).toContainText("Share unavailable");
    await expect(page.locator(".distribution-comparison-label")).toHaveText(
      "Hub assignment comparison unavailable.",
    );
    await expect(coverage.locator(".distribution-allocation-bar")).toHaveCount(
      0,
    );
    await page
      .getByLabel("Region", { exact: true })
      .selectOption({ label: "Mindanao" });
    const heading = await page
      .locator(".distribution-allocation-heading h2")
      .boundingBox();
    const selector = await page
      .getByLabel("Region", { exact: true })
      .boundingBox();
    if (width === 1440)
      expect(selector!.x).toBeGreaterThan(heading!.x + heading!.width);
    else expect(selector!.y).toBeGreaterThan(heading!.y);
    await page.screenshot({
      path: testInfo.outputPath(`distribution-${width}.png`),
      fullPage: true,
    });
    await page.locator(".distribution-provenance summary").click();
    await expect(page.locator(".distribution-provenance")).toContainText(
      "Not verified as stored-run input",
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
  await main
    .getByRole("link", { name: "Data & Assumptions", exact: true })
    .click();
  await expect(page).toHaveURL(/\/assumptions$/);
  await expect(main).toContainText(
    "Inventory Replenishment: Monthly review, two-month target coverage",
  );
  await expect(main).toContainText("Replenishment reference:");
  evidence = distributionResponse({ hub: "REFRESHED_API_HUB", share: 0.8 });
  await page.goto("/models");
  await expect(page.locator(".distribution-coverage")).toContainText(
    "REFRESHED_API_HUB",
  );
  await expect(page.locator(".distribution-coverage")).toContainText("80%");
  await expect(page.locator(".distribution-coverage")).not.toContainText(
    "API_REGIONAL_ALPHA",
  );
  evidence.networks = [];
  await page.reload();
  await expect(
    main.getByText("Network configuration evidence is unavailable.", {
      exact: true,
    }),
  ).toHaveCount(2);
  await expect(page.locator(".distribution-hub-list > li")).toHaveCount(0);
  unavailable = true;
  await page.reload();
  await expect(page.getByRole("alert")).toContainText(
    "Network evidence unavailable for this stored run.",
  );
  await expect(page.locator(".distribution-hub-list > li")).toHaveCount(0);
  await page
    .getByRole("link", { name: "View Stored Simulation", exact: true })
    .click();
  await expect(page).toHaveURL(/\/simulation$/);
  for (const call of calls.filter(
    (call) => new URL(call.url).pathname === "/api/assumptions",
  ))
    expect(new URL(call.url).searchParams.get("simulation_run_id")).toBe("19");
  expect(calls.every((call) => call.method === "GET")).toBeTruthy();
  expect(
    calls.some((call) => /\/api\/(analytics|distribution)/.test(call.url)),
  ).toBeFalsy();
});
