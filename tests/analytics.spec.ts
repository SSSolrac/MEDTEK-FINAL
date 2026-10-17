import { readFile } from "node:fs/promises";
import { test, expect, type Page } from "@playwright/test";
import {
  analyticsResponse,
  unavailableAnalytics,
} from "./fixtures/analytics.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";
const card = (page: Page, title: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
async function api(page: Page, evidence: () => any) {
  const context = decisionResponses();
  const calls: { method: string; url: string }[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request(),
      path = new URL(request.url()).pathname;
    calls.push({ method: request.method(), url: request.url() });
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "history",
            name: "Reviewer",
            email: "history@example.test",
          },
        },
      });
    return route.fulfill({
      json: path === "/api/analytics" ? evidence() : (context[path] ?? null),
    });
  });
  return calls;
}
for (const width of [1440, 768, 390]) {
  test(`historical dashboard preserves all monthly, regional, category and source values at ${width}px`, async ({
    page,
  }, testInfo) => {
    let evidence = analyticsResponse();
    const calls = await api(page, () => evidence);
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/historical");
    await expect(page.locator("main h2")).toHaveText([
      "Historical Sales Trend",
      "Sales by Region",
      "Product-Category Mix",
      "Data Coverage / Quality",
      "Annual Source Coverage",
    ]);
    await expect(
      page.locator("main table, main details, main .result-badge"),
    ).toHaveCount(0);
    await expect(page.locator("main")).not.toContainText(
      /region_\(sales\)|subcategory|\bREADY\b|Historical workbook coverage/,
    );
    const trend = card(page, "Historical Sales Trend");
    await expect(trend.locator(".recharts-line-curve")).toHaveCount(1);
    await expect(trend.locator(".historical-accessible-values li")).toHaveCount(
      60,
    );
    await expect(
      trend.locator(".historical-accessible-values li").first(),
    ).toHaveText("2021-01: 1.25 units · 2 eligible records");
    await expect(
      trend.locator(".historical-accessible-values li").last(),
    ).toHaveText("2025-12: 75 units · 2 eligible records");
    const point = await trend
      .locator(".recharts-line-curve")
      .evaluate((element) => {
        const path = element as SVGPathElement;
        const first = path.getPointAtLength(0);
        const position = path.ownerSVGElement!.getBoundingClientRect();
        return { x: position.x + first.x, y: position.y + first.y };
      });
    await page.mouse.move(point.x, point.y);
    await expect(trend.locator(".historical-tooltip")).toBeVisible();
    await expect(trend.locator(".historical-tooltip")).toContainText(
      "January 2021",
    );
    await expect(trend.locator(".historical-tooltip")).toContainText(
      "1.25 units",
    );
    await page.mouse.move(0, 0);
    const regions = card(page, "Sales by Region");
    await expect(regions).toContainText("non-geographic");
    await expect(
      regions.locator(".historical-accessible-values li"),
    ).toHaveText([
      "NCR: 2,268.5 units · 118 records",
      "INTERCO: 12 units · 1 records",
      "Unspecified: 7 units · 1 records",
    ]);
    await regions.locator(".recharts-bar-rectangle").first().hover();
    await expect(regions.locator(".historical-tooltip")).toContainText("NCR");
    await expect(regions.locator(".historical-tooltip")).toContainText(
      "2,268.5 units",
    );
    await expect(regions.locator(".historical-tooltip")).toContainText(
      "Records118",
    );
    const categories = card(page, "Product-Category Mix");
    await expect(
      categories.locator(".historical-accessible-values li"),
    ).toHaveText([
      "Consumable: 2,278.5 units · 119 records",
      "Unclassified: 9 units · 1 records",
    ]);
    await categories.locator(".recharts-bar-rectangle").last().hover();
    await expect(categories.locator(".recharts-tooltip-wrapper")).toBeVisible();
    await expect(categories.locator(".recharts-tooltip-wrapper")).toContainText(
      "9",
    );
    await expect(categories.locator(".historical-tooltip")).toContainText(
      "Unclassified",
    );
    await expect(categories.locator(".historical-tooltip")).toContainText(
      "9 units",
    );
    await expect(categories.locator(".historical-tooltip")).toContainText(
      "Records1",
    );
    await page.mouse.move(0, 0);
    const quality = card(page, "Data Coverage / Quality");
    await expect(quality.locator(".historical-summary-grid dd")).toHaveText([
      "2021–2025",
      "60 / 60 months",
      "120",
      "2,287.50 units",
    ]);
    await expect(quality.locator(".historical-quality-counts dd")).toHaveText([
      "180",
      "120",
      "60",
    ]);
    await expect(quality.locator(".historical-quality-stacked")).toHaveCount(1);
    await expect(quality.locator(".historical-share")).toHaveText([
      "66.67%",
      "33.33%",
    ]);
    await expect(
      quality.locator(".historical-quality-stacked .eligible"),
    ).toHaveCSS("background-color", "rgb(38, 55, 93)");
    await expect(
      quality.locator(".historical-quality-stacked .excluded"),
    ).toHaveCSS("background-color", "rgb(227, 191, 42)");
    await expect(
      quality.locator(".historical-quality-exceptions dd"),
    ).toHaveText(["1", "1", "1"]);
    const annual = card(page, "Annual Source Coverage");
    await expect(
      annual.getByRole("img", {
        name: "Annual source and eligible historical records",
        exact: true,
      }),
    ).toBeVisible();
    await expect(annual.locator(".recharts-bar-rectangle")).toHaveCount(10);
    await expect(annual.locator(".historical-accessible-values li")).toHaveText(
      Array.from(
        { length: 5 },
        (_, index) =>
          `${2021 + index}: 36 source records · 24 eligible records`,
      ),
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`historical-${width}.png`),
      fullPage: true,
    });
    const downloaded = page.waitForEvent("download");
    await page
      .getByRole("button", { name: "Download source evidence" })
      .click();
    const file = await downloaded;
    expect(file.suggestedFilename()).toBe(
      "medtek_historical_source_evidence.json",
    );
    const data = JSON.parse(await readFile((await file.path())!, "utf8"));
    expect(data).toMatchObject(evidence);
    expect(data.sources).toEqual(evidence.sources);
    expect(data.quality.notes).toEqual(evidence.quality.notes);
    const analyticsCall = calls.find(
      (call) => new URL(call.url).pathname === "/api/analytics",
    )!;
    const simulationCall = calls.find(
      (call) => new URL(call.url).pathname === "/api/simulation/runs/latest",
    )!;
    expect(new URL(analyticsCall.url).origin).toBe(
      new URL(simulationCall.url).origin,
    );
    expect(calls.every((call) => call.method === "GET")).toBeTruthy();
    evidence = analyticsResponse({ multiplier: 2 });
    await page.reload();
    await expect(
      card(page, "Historical Sales Trend")
        .locator(".historical-accessible-values li")
        .first(),
    ).toContainText("2.5 units");
  });
}
test("historical missing sections, zero quantities, small categories and partial months remain honest", async ({
  page,
}) => {
  let evidence: any = analyticsResponse();
  evidence.products = [
    { name: "Consumable", units: 2253.25, recordCount: 117 },
    { name: "Equipment", units: 25, recordCount: 1 },
    { name: "Instruments", units: 0.25, recordCount: 1 },
    { name: "Unclassified", units: 9, recordCount: 1 },
    { name: "Spare parts", units: 0, recordCount: 0 },
  ];
  evidence.monthly = evidence.monthly.filter(
    (row: any) => row.period !== "2022-02",
  );
  evidence.quality.coveredMonths = 59;
  evidence.quality.missingMonths = ["2022-02"];
  evidence.availability.monthly = {
    status: "READY_PROVISIONAL_COVERAGE",
    reason: "Missing source month",
  };
  await api(page, () => evidence);
  await page.goto("/historical");
  await expect(
    card(page, "Product-Category Mix").locator(
      ".historical-accessible-values li",
    ),
  ).toHaveCount(5);
  await expect(card(page, "Product-Category Mix")).toContainText(
    "Instruments: 0.25 units",
  );
  await expect(card(page, "Product-Category Mix")).toContainText(
    "Spare parts: 0 units",
  );
  await expect(
    card(page, "Product-Category Mix").getByText("Instruments", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(card(page, "Historical Sales Trend")).toContainText(
    "Partial coverage",
  );
  await expect(
    card(page, "Historical Sales Trend").locator(
      ".historical-accessible-values li",
    ),
  ).toHaveCount(59);
  await expect(card(page, "Data Coverage / Quality")).toContainText(
    "59 / 60 months",
  );
  await expect(card(page, "Data Coverage / Quality")).toContainText(
    "Missing months: February 2022",
  );
  evidence = unavailableAnalytics();
  await page.reload();
  await expect(card(page, "Historical Sales Trend")).toContainText(
    "Historical workbook coverage is not supplied.",
  );
  await expect(
    card(page, "Historical Sales Trend").getByRole("img"),
  ).toHaveCount(0);
  await expect(
    card(page, "Data Coverage / Quality").locator(
      ".historical-quality-counts dd",
    ),
  ).toHaveText(["Not Available", "Not Available", "Not Available"]);
  await expect(card(page, "Annual Source Coverage")).toContainText(
    "Annual source coverage unavailable.",
  );
  await expect(card(page, "Product-Category Mix").getByRole("img")).toHaveCount(
    0,
  );
});

test("coverage and tooltip missing evidence never create values", async ({
  page,
}) => {
  let evidence: any = analyticsResponse();
  evidence.quality.totalUnits = 2037676.270946;
  evidence.quality.recordCount = 0;
  evidence.quality.excludedRecordCount = 180;
  evidence.regions[0].recordCount = null;
  evidence.products[1].recordCount = 0;
  await api(page, () => evidence);
  await page.goto("/historical");
  const quality = card(page, "Data Coverage / Quality");
  await expect(quality).toContainText("2,037,676.27 units");
  await expect(quality.locator(".historical-share")).toHaveText([
    "0.00%",
    "100.00%",
  ]);
  const regions = card(page, "Sales by Region");
  await regions.locator(".recharts-bar-rectangle").first().hover();
  await expect(regions.locator(".historical-tooltip")).toBeVisible();
  await expect(regions.locator(".historical-tooltip")).not.toContainText(
    "Records",
  );
  const categories = card(page, "Product-Category Mix");
  await categories.locator(".recharts-bar-rectangle").last().hover();
  await expect(categories.locator(".historical-tooltip")).toContainText(
    "Records0",
  );
  for (const patch of [
    { excludedRecordCount: 179 },
    { sourceRecordCount: 0, recordCount: 0, excludedRecordCount: 0 },
    { sourceRecordCount: null },
  ]) {
    evidence.quality = { ...evidence.quality, ...patch };
    await page.reload();
    await expect(quality.locator(".historical-quality-stacked")).toHaveCount(0);
    await expect(quality).toContainText("Record proportions unavailable.");
  }
});
