import { test, expect } from "@playwright/test";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("stored NOT_READY recommendation leaves service findings and exact blockers visible", async ({
  page,
}) => {
  let responses = decisionResponses();
  const calls: string[] = [];
  await page.route("**/api/**", (route) => {
    const request = route.request();
    calls.push(`${request.method()} ${new URL(request.url()).pathname}`);
    const path = new URL(request.url()).pathname;
    if (path === "/api/auth/me")
      return route.fulfill({
        json: {
          user: {
            id: "reviewer",
            name: "Review User",
            email: "review@example.test",
          },
        },
      });
    return route.fulfill({ json: responses[path] ?? null });
  });
  await page.goto("/decision");
  const card = (title: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const service = card("Service findings");
  await expect(service).toBeVisible();
  await expect(service.getByText("17.3 days", { exact: true })).toBeVisible();
  await expect(service.getByText("7.7 days", { exact: true })).toBeVisible();
  await expect(
    service.getByRole("row").filter({ hasText: "Lead Time" }),
  ).toContainText("Decentralized");
  await expect(service.getByText("91.3%", { exact: true })).toBeVisible();
  const cost = card("Cost readiness");
  await expect(cost).toContainText("Total Logistics Cost");
  await expect(cost).toContainText("NOT_READY");
  // The exact TLC blocker is visible without opening audit details.
  const blockers =
    responses["/api/simulation/runs/19/costs"].scenarios[0].costs[0]
      .blocker_message;
  await expect(
    cost
      .locator("p")
      .filter({ hasText: `Stored TLC blockers: ${blockers}` })
      .first(),
  ).toBeVisible();
  await expect(
    cost
      .getByRole("row")
      .filter({ hasText: "Customer delivery transport" })
      .first(),
  ).toContainText("PROVISIONAL");
  await expect(card("Resource Utilization")).toContainText("NOT_READY");
  await expect(card("Resource Utilization")).toContainText(
    "No defensible resource-capacity denominator",
  );
  await expect(card("Recommendation readiness")).toContainText("NOT_READY");
  await expect(card("Recommendation readiness")).toContainText(
    "No final scenario winner is justified",
  );
  await expect(
    page.getByText("RECOMMENDED CONFIGURATION", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText(/Stored cost-service recommendation:/),
  ).toHaveCount(0);

  responses = decisionResponses({ leadTime: [2.6, 32.8] });
  await page.reload();
  await expect(service.getByText("2.6 days", { exact: true })).toBeVisible();
  await expect(service.getByText("32.8 days", { exact: true })).toBeVisible();
  const lead = service.getByRole("row").filter({ hasText: "Lead Time" });
  await expect(lead.locator("td").last()).toHaveText("Centralized");
  await expect(service.getByText("17.3 days", { exact: true })).toHaveCount(0);
  expect(calls.every((call) => call.startsWith("GET "))).toBeTruthy();
  expect(
    calls.some((call) => /\/api\/(assumptions|analytics)/.test(call)),
  ).toBeFalsy();
});
