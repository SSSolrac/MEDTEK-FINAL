import { readFile } from "node:fs/promises";
import { test, expect } from "@playwright/test";
import { weightedResponses } from "./fixtures/weighted-evaluation.mjs";
const card = (page: any, name: string) =>
  page
    .locator("section.card")
    .filter({ has: page.getByRole("heading", { name, exact: true }) });
async function api(page: any, responses: any, unavailable = false) {
  await page.route("**/api/**", (route: any) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "review",
            name: "Reviewer",
            email: "review@example.test",
          },
        },
      });
    if (unavailable && path.endsWith("/evaluation"))
      return route.fulfill({
        status: 404,
        json: { detail: "Evaluation unavailable" },
      });
    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(responses[path] ?? null),
    });
  });
}
function completeCosts(responses: any) {
  responses["/api/simulation/runs/19/recommendation"].cost_comparison_status =
    "READY";
  for (const [index, row] of responses[
    "/api/simulation/runs/19/kpis"
  ].scenarios.entries()) {
    Object.assign(
      row.kpis.find((k: any) => k.code === "TOTAL_LOGISTICS_COST"),
      { status: "READY", value: index ? 1200 : 1000 },
    );
  }
  for (const [index, row] of responses[
    "/api/simulation/runs/19/costs"
  ].scenarios.entries()) {
    Object.assign(row.costs[0], {
      status: "READY",
      provisional: false,
      amount: index ? 1200 : 1000,
    });
  }
  return responses;
}
test("NOT_READY weighted evidence retains seven criteria, unavailable values and responsive layout", async ({
  page,
}) => {
  await api(page, weightedResponses());
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    const weighted = card(page, "Cost–Service Evaluation");
    await expect(weighted).toContainText(
      "Final cost–service evaluation unavailable.",
    );
    await expect(weighted.locator("svg")).toHaveCount(0);
    await expect(card(page, "Decision Summary")).toContainText(
      "Final recommendation unavailable",
    );
    await expect(
      card(page, "Overall Weighted Scores").locator("strong"),
    ).toHaveText(["Not Available", "Not Available"]);
    await expect(
      page.locator("main details, main table, main dialog"),
    ).toHaveCount(0);
    await expect(page.locator("main section.card")).toHaveCount(6);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  }
});
test("READY synthetic backend scores and explicit recommendation agree across Overview Decision and CSV", async ({
  page,
}) => {
  await api(page, completeCosts(weightedResponses({ ready: true })));
  await page.goto("/");
  await expect(page.locator(".overview-stats .stat").last()).toContainText(
    "Ready",
  );
  await expect(page.locator(".overview-stats .stat").last()).toContainText(
    "Final recommendation: Decentralized",
  );
  await page.goto("/decision");
  await expect(card(page, "Decision Summary")).toContainText(
    "Decentralized Recommended",
  );
  await expect(card(page, "Overall Weighted Scores")).toContainText("72.45");
  await expect(card(page, "Overall Weighted Scores")).toContainText("88.91");
  await expect(
    card(page, "Cost–Service Evaluation").getByRole("img", {
      name: "Backend weighted KPI contributions by scenario",
      exact: true,
    }),
  ).toBeVisible();
  await expect(card(page, "Cost–Service Evaluation")).toContainText("3.21");
  await page.goto("/comparison");
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Report" }).click();
  const download = await downloadEvent;
  const csv = await readFile((await download.path())!, "utf8");
  expect(csv).toContain('"Final recommendation","Decentralized"');
  expect(csv).toContain('"Centralized overall score","72.45"');
  expect(csv).toContain('"WEIGHTED KPI ITEMS"');
});
test("unavailable evaluation leaves KPI and cost evidence visible without a final winner", async ({
  page,
}) => {
  await api(page, weightedResponses(), true);
  await page.goto("/decision");
  await expect(card(page, "Service Performance Summary")).toContainText(
    "17.30 days",
  );
  await expect(card(page, "Cost–Service Evaluation")).toContainText(
    "Final cost–service evaluation unavailable.",
  );
  await expect(page.locator("main")).not.toContainText(
    "Evaluation unavailable",
  );
  await expect(card(page, "Decision Summary")).not.toContainText(
    "Decentralized Recommended",
  );
});

test("backend zero scores survive while incomplete contributions and unapproved evaluation stay unavailable", async ({
  page,
}, testInfo) => {
  const responses = completeCosts(weightedResponses({ ready: true }));
  const evaluation = responses["/api/simulation/runs/19/evaluation"];
  evaluation.centralized_score = 0;
  evaluation.scenarios[0].overall_score = 0;
  for (const item of evaluation.scenarios[0].items) {
    item.normalized_score = 0;
    item.weighted_contribution = 0;
  }
  await api(page, responses);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    await expect(
      card(page, "Overall Weighted Scores").locator("strong"),
    ).toHaveText(["0", "88.91"]);
    const chart = card(page, "Cost–Service Evaluation").getByRole("img", {
      name: "Backend weighted KPI contributions by scenario",
      exact: true,
    });
    await expect(chart).toBeVisible();
    await expect(card(page, "Decision Summary")).toContainText(
      "Decentralized Recommended",
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: testInfo.outputPath(`decision-ready-${width}.png`),
      fullPage: true,
    });
  }
  responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0].provisional =
    true;
  await page.reload();
  await expect(card(page, "Cost–Service Evaluation")).toContainText(
    "Final cost–service evaluation unavailable.",
  );
  responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0].provisional =
    false;
  evaluation.scenarios[0].items[0].normalized_score = null;
  await page.reload();
  await expect(card(page, "Cost–Service Evaluation")).toContainText(
    "Final cost–service evaluation unavailable.",
  );
  await expect(
    card(page, "Cost–Service Evaluation").locator("svg"),
  ).toHaveCount(0);
  evaluation.evaluation_status = "NOT_READY";
  await page.reload();
  await expect(
    card(page, "Overall Weighted Scores").locator("strong"),
  ).toHaveText(["Not Available", "Not Available"]);
  await expect(card(page, "Decision Summary")).toContainText(
    "Final recommendation unavailable",
  );
});
