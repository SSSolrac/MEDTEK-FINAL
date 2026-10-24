import { test, expect, type Page } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";
const card = (page: Page, title: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
async function api(page: Page, responses: any) {
  const calls: string[] = [];
  await page.route("**/api/**", (route) => {
    const url = new URL(route.request().url());
    calls.push(`${route.request().method()} ${url.pathname}`);
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Reviewer",
            email: "review@example.test",
          },
        },
      });
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(responses[url.pathname] ?? null) });
  });
  return calls;
}
test("stored Decision Support preserves explicit evidence scope without a technical report", async ({
  page,
}, testInfo) => {
  const responses = decisionResponses();
  const calls = await api(page, responses);
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    await expect(page.locator("main h2")).toHaveText([
      "Decision Summary",
      "Evidence scope",
      "Overall Weighted Scores",
      "Service Performance Summary",
      "KPI Weight Distribution",
      "Cost–Service Evaluation",
    ]);
    await expect(
      page.locator("main table, main details, main dialog"),
    ).toHaveCount(0);
    await expect(page.locator("main")).not.toContainText(
      /Evaluation Details|NOT_CONFIGURED|MANUSCRIPT_WEIGHTED_V1|READY_PROVISIONAL|Stored recommended scenario|Diagnostic notes/,
    );
    await expect(card(page, "Evidence scope")).toContainText("Strict operating recommendation: NOT_READY");
    await expect(card(page, "Decision Summary")).toContainText(
      "Final recommendation unavailable",
    );
    await expect(
      card(page, "Overall Weighted Scores").locator("strong"),
    ).toHaveText(["Not Available", "Not Available"]);
    await expect(card(page, "Cost–Service Evaluation")).toHaveText(
      "Cost–Service EvaluationFinal cost–service evaluation unavailable.",
    );
    await expect(
      card(page, "Cost–Service Evaluation").locator("svg"),
    ).toHaveCount(0);
    const service = card(page, "Service Performance Summary");
    for (const text of [
      "Complete logistics cost and weighted evaluation results are required.",
      "Service results · Separate from the final recommendation",
      "Reference weights · Not applied to final scoring.",
    ])
      await expect(page.locator("main")).not.toContainText(text);
    const otif = service.getByRole("article", {
      name: "Delivery Service Level / OTIF",
      exact: true,
    });
    const lead = service.getByRole("article", {
      name: "Delivery Lead Time",
      exact: true,
    });
    for (const panel of [otif, lead]) {
      await expect(panel.getByRole("img")).toBeVisible();
      await expect(
        panel.locator('.recharts-bar-rectangle path[fill="var(--scenario-centralized)"]'),
      ).toHaveCount(1);
      await expect(
        panel.locator('.recharts-bar-rectangle path[fill="var(--scenario-decentralized)"]'),
      ).toHaveCount(1);
    }
    await expect(otif.getByText("100%", { exact: true })).toBeVisible();
    await expect(otif.getByText("91.30%", { exact: true })).toBeVisible();
    await expect(lead.getByText("17.30 days", { exact: true })).toBeVisible();
    await expect(otif).toContainText("Decentralized: +29.60 percentage points");
    await expect(lead).toContainText("Decentralized: 9.60 days shorter");
    await lead.locator(".recharts-bar-rectangle").first().hover();
    await expect(lead.locator(".recharts-tooltip-wrapper")).toBeVisible();
    await expect(lead.locator(".recharts-tooltip-wrapper")).toContainText(
      "17.30 days",
    );
    await page.mouse.move(0, 0);
    const widths = await lead
      .locator(".recharts-bar-rectangle path")
      .evaluateAll((paths) =>
        paths.map((path) => path.getBoundingClientRect().width),
      );
    expect(widths[0] / widths[1]).toBeCloseTo(17.3 / 7.7, 2);

    await expect(service).toContainText("17.30 days");
    await expect(service).toContainText("7.70 days");
    await expect(service).toContainText("91.30%");
    await expect(
      card(page, "KPI Weight Distribution").locator(
        ".decision-accessible-values li",
      ),
    ).toHaveText([
      "Total Logistics Cost: 30%",
      "Delivery Service Level / OTIF: 20%",
      "Delivery Lead Time: 15%",
      "Order Fulfillment Rate: 15%",
      "Product Availability: 10%",
      "Stockout Event Rate: 5%",
      "Resource Utilization: 5%",
    ]);
    await expect(
      page.getByText("Reference weights · Not applied to final scoring.", {
        exact: true,
      }),
    ).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`decision-strict-${width}.png`),
      fullPage: true,
    });
  }
  responses["/api/simulation/runs/19/kpis"].scenarios[0].kpis.find(
    (k: any) => k.code === "LEAD_TIME",
  ).value = 2.6;
  responses["/api/simulation/runs/19/kpis"].scenarios[1].kpis.find(
    (k: any) => k.code === "LEAD_TIME",
  ).value = 32.8;
  await page.reload();
  await expect(card(page, "Service Performance Summary")).toContainText(
    "2.60 days",
  );
  await expect(card(page, "Service Performance Summary")).toContainText(
    "32.80 days",
  );
  await expect(card(page, "Service Performance Summary")).toContainText(
    "Decentralized: 30.20 days longer",
  );
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
  await page
    .getByRole("link", { name: "Review Scenario Comparison", exact: true })
    .click();
  await expect(page.locator("main h1")).toHaveText("Scenario Comparison");
  await page.goto("/decision");
  await page
    .locator("main")
    .getByRole("link", { name: "Data & Assumptions", exact: true })
    .click();
  await expect(page.locator("main h1")).toHaveText("Data & Assumptions");
});
test("complete costs and a diagnostic selection never fabricate a weighted recommendation or contribution chart", async ({
  page,
}) => {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: "READY",
    recommendedScenario: "DECENTRALIZED",
  });
  const rec = responses["/api/simulation/runs/19/recommendation"];
  rec.cost_comparison_status = "READY";
  rec.summary = "Decentralized is recommended under modeled conditions.";
  responses["/api/simulation/runs/19/kpis"].scenarios.forEach(
    (row: any, index: number) =>
      Object.assign(
        row.kpis.find((k: any) => k.code === "TOTAL_LOGISTICS_COST"),
        { status: "READY", value: index ? 1200 : 1000 },
      ),
  );
  responses["/api/simulation/runs/19/costs"].scenarios.forEach(
    (row: any, index: number) =>
      Object.assign(row.costs[0], {
        status: "READY",
        provisional: false,
        amount: index ? 1200 : 1000,
      }),
  );
  await api(page, responses);
  await page.goto("/decision");
  await expect(card(page, "Decision Summary")).toContainText(
    "Final recommendation unavailable",
  );
  await expect(page.locator("main")).not.toContainText(
    "Decentralized is recommended",
  );
  await expect(
    card(page, "Overall Weighted Scores").locator("strong"),
  ).toHaveText(["Not Available", "Not Available"]);
  await expect(card(page, "Cost–Service Evaluation")).toContainText(
    "Final cost–service evaluation unavailable.",
  );
  await expect(
    card(page, "Cost–Service Evaluation").locator("svg"),
  ).toHaveCount(0);
  await page
    .getByRole("link", { name: "Review Scenario Comparison", exact: true })
    .click();
  await expect(
    card(page, "Total Logistics Cost").locator(".stat strong"),
  ).toHaveText(["₱1,000", "₱1,200"]);
});

test("service charts preserve genuine zeros and never plot unavailable peer values", async ({
  page,
}) => {
  const responses = decisionResponses();
  const rows = responses["/api/simulation/runs/19/kpis"].scenarios;
  for (const [index, row] of rows.entries()) {
    Object.assign(
      row.kpis.find((k: any) => k.code === "LEAD_TIME"),
      { status: "READY", value: index ? 43.123456 : 0 },
    );
    Object.assign(
      row.kpis.find((k: any) => k.code === "DELIVERY_SERVICE_LEVEL_OTIF"),
      { status: "READY", value: index ? 100 : 0 },
    );
  }
  await api(page, responses);
  await page.goto("/decision");
  const service = card(page, "Service Performance Summary");
  const otif = service.getByRole("article", {
    name: "Delivery Service Level / OTIF",
    exact: true,
  });
  const lead = service.getByRole("article", {
    name: "Delivery Lead Time",
    exact: true,
  });
  await expect(otif.getByText("0.00%", { exact: true })).toBeVisible();
  await expect(otif.getByText("100.00%", { exact: true })).toBeVisible();
  await expect(lead.getByText("0.00 days", { exact: true })).toBeVisible();
  await expect(lead.getByText("43.12 days", { exact: true })).toBeVisible();
  Object.assign(
    rows[0].kpis.find((k: any) => k.code === "LEAD_TIME"),
    { status: "NOT_READY", value: 17.3 },
  );
  for (const row of rows)
    row.kpis.find((k: any) => k.code === "DELIVERY_SERVICE_LEVEL_OTIF").value =
      null;
  await page.reload();
  await expect(otif.getByRole("img")).toHaveCount(0);
  await expect(otif.locator(".decision-service-missing li")).toHaveText([
    "Centralized: Not Available",
    "Decentralized: Not Available",
  ]);
  await expect(lead.locator(".decision-service-missing")).toHaveText(
    "Centralized: Not Available",
  );
  await expect(lead.getByText("43.12 days", { exact: true })).toBeVisible();
  await expect(lead.getByText("17.30 days", { exact: true })).toHaveCount(0);
  await expect(lead.getByText("0.00 days", { exact: true })).toHaveCount(0);
  await expect(lead.locator(".decision-caption")).toHaveCount(0);
});
