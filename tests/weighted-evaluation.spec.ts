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
test("NOT_READY weighted evidence retains seven criteria, unavailable values and responsive layout", async ({
  page,
}) => {
  await api(page, weightedResponses());
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/decision");
    const weighted = card(page, "Weighted KPI contributions");
    await expect(weighted.locator("tbody tr")).toHaveCount(14);
    await expect(weighted).toContainText("MANUSCRIPT_WEIGHTED_V1");
    await expect(weighted).toContainText("NOT_CONFIGURED");
    await expect(weighted).toContainText("Not available");
    await expect(card(page, "Recommendation readiness")).toContainText(
      "Not Ready / Insufficient Evidence",
    );
    await expect(card(page, "Recommendation readiness")).toContainText(
      "Diagnostic cost winner: Decentralized",
    );
    await expect(
      card(page, "Cost–Service Summary").locator(".stat strong"),
    ).toHaveText(["Not available", "Not available"]);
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
  await api(page, weightedResponses({ ready: true }));
  await page.goto("/");
  await expect(card(page, "Analysis status")).toContainText(
    "Ready · Decentralized",
  );
  await page.goto("/decision");
  await expect(card(page, "Recommendation readiness")).toContainText(
    "Decentralized Recommended",
  );
  await expect(card(page, "Cost–Service Summary")).toContainText("72.45");
  await expect(card(page, "Cost–Service Summary")).toContainText("88.91");
  await expect(card(page, "Weighted KPI contributions")).toContainText("84.27");
  await expect(card(page, "Weighted KPI contributions")).toContainText("3.21");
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
  await expect(card(page, "Service findings")).toContainText("17.3 days");
  await expect(card(page, "Cost readiness")).toContainText("NOT_READY");
  await expect(
    page.getByRole("status").filter({ hasText: "Some stored evidence" }),
  ).toContainText("Weighted evaluation");
  await expect(card(page, "Recommendation readiness")).not.toContainText(
    "Decentralized Recommended",
  );
});
