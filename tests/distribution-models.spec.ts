import { simulationEvidenceText } from "../src/utils/logistics";
import { test, expect } from "@playwright/test";
import { distributionResponse } from "./fixtures/distribution-models.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("distribution configurations use scoped assumptions evidence and refresh without hardcoded fallbacks", async ({
  page,
}) => {
  let evidence = distributionResponse();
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
  await page.goto("/models");
  const card = (title: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const central = card("Centralized"),
    decentralized = card("Decentralized");
  await expect(
    central.getByText("Supplier → Manila → Customer", { exact: true }),
  ).toBeVisible();
  await expect(
    decentralized.getByText("Supplier → Manila → Regional Hub → Customer", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    decentralized.getByText("Supplier → Regional Hub → Customer", {
      exact: true,
    }),
  ).toHaveCount(0);
  await expect(decentralized).toContainText(
    "DSS configuration sequence: Manila → Regional Hub",
  );
  await expect(
    decentralized.getByText(
      simulationEvidenceText(evidence.networks[1].fallbackRules[0]),
      {
        exact: true,
      },
    ),
  ).toBeVisible();
  await expect(decentralized).toContainText("MANILA_STOCK_TRANSFER");
  const mapping = decentralized
    .getByRole("row")
    .filter({ hasText: "API_CUSTOMER_REGION" });
  await expect(mapping).toContainText("API_REGIONAL_ALPHA");
  await expect(mapping).toContainText("0.61");
  await expect(mapping).toContainText("Exact supplied customer-serving note.");
  await expect(mapping).toContainText("CURRENT_CONFIGURATION");
  await expect(mapping).toContainText("No — not proven historical run input");
  await expect(central).toContainText("Current configuration reference");
  await expect(central).toContainText(
    "not proven input to the stored simulation run",
  );
  const supporting = card("Supporting references");
  const direct = supporting
    .getByRole("row")
    .filter({ hasText: "Supplier → Satellite lead time" });
  await expect(direct).toContainText("SUPPORTING_REFERENCE");
  await expect(direct).toContainText("No — unapplied");
  await expect(direct).toContainText("NOT_READY");
  await expect(direct).toContainText(
    "direct supplier replenishment is not implemented",
  );
  await card("Lead-time and configuration references")
    .getByText("Supplied parameters and notes", { exact: true })
    .click();
  await expect(
    card("Lead-time and configuration references")
      .getByRole("row")
      .filter({ hasText: "Supplier → Manila lead time" }),
  ).toContainText("37–37");
  const main = page.locator("main");
  await expect(main).not.toContainText(
    /final winner|recommended scenario|winning scenario/i,
  );

  evidence = distributionResponse({ hub: "REFRESHED_API_HUB", share: 0.8 });
  await page.reload();
  await expect(mapping).toContainText("REFRESHED_API_HUB");
  await expect(mapping).toContainText("0.8");
  await expect(decentralized).not.toContainText("API_REGIONAL_ALPHA");
  evidence.networks = [];
  await page.reload();
  await expect(
    page.getByText("Network configuration evidence is unavailable.", {
      exact: true,
    }),
  ).toHaveCount(2);
  await expect(main.locator(".network")).toHaveCount(0);
  await expect(
    main.getByText("Supplier → Manila → Customer", { exact: true }),
  ).toHaveCount(1);
  unavailable = true;
  await page.reload();
  await expect(page.getByRole("alert")).toContainText(
    "Network evidence unavailable for this stored run.",
  );
  await expect(
    page.getByText("Network configuration evidence is unavailable.", {
      exact: true,
    }),
  ).toHaveCount(2);
  const supportCalls = calls.filter(
    (call) => new URL(call.url).pathname === "/api/assumptions",
  );
  expect(supportCalls.length).toBeGreaterThan(0);
  for (const call of supportCalls) {
    expect(new URL(call.url).searchParams.get("simulation_run_id")).toBe("19");
    expect(new URL(call.url).origin).toBe(
      new URL(
        calls.find((item) => item.url.includes("/api/simulation/runs/latest"))!
          .url,
      ).origin,
    );
  }
  expect(calls.every((call) => call.method === "GET")).toBeTruthy();
  expect(
    calls.some((call) => /\/api\/(analytics|distribution)/.test(call.url)),
  ).toBeFalsy();
});
