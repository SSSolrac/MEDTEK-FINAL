import { test, expect } from "@playwright/test";
import { assumptionsResponse } from "./fixtures/assumptions.mjs";
import { decisionResponses } from "./fixtures/decision-support.mjs";

test("assumptions uses the stored run ID and displays scoped evidence without promoting supporting references", async ({
  page,
}) => {
  let evidence = assumptionsResponse();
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
      return route.fulfill({ json: evidence });
    return route.fulfill({ json: stored[url.pathname] ?? null });
  });
  await page.goto("/assumptions");
  const card = (title: string) =>
    page
      .locator("section.card")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const parameters = card("Stored run parameters");
  await expect(parameters).toBeVisible();
  await expect(
    parameters
      .getByRole("row")
      .filter({ hasText: "Simulation seed" })
      .locator("td")
      .first(),
  ).toContainText("7");
  await expect(
    parameters
      .getByRole("row")
      .filter({ hasText: "Completed timestamp" })
      .locator("td")
      .first(),
  ).toContainText("Not supplied");
  const configuration = card("Network/configuration assumptions");
  await expect(
    configuration.getByText("Supplier → Manila → Regional Hub → Customer", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    configuration.getByText(/Model proxy, not a client-supplied/),
  ).toBeVisible();
  await expect(
    configuration.getByText(/not observed physical starting inventory/),
  ).toBeVisible();
  const direct = configuration
    .getByRole("row")
    .filter({ hasText: "Supplier → Satellite lead time" });
  await expect(direct).toContainText("Supporting reference");
  await expect(direct).toContainText("No — unapplied");
  await expect(direct).toContainText("NOT_READY");
  await expect(direct).toContainText("not implemented");
  const target = configuration
    .getByRole("row")
    .filter({ hasText: "Proposed service reference" });
  await expect(target).toContainText("not an approved MedTek target");
  await expect(target).toContainText("No — unapplied");
  await expect(target).toContainText("NOT_READY");
  await expect(
    card("Unresolved inputs")
      .getByRole("row")
      .filter({ hasText: "Resource Utilization capacity denominator" }),
  ).toContainText("NOT_READY");
  await expect(card("Cost assumptions/readiness")).toContainText(
    "Exact stored TLC blocker; never replace missing cost with zero.",
  );
  await expect(
    card("Cost assumptions/readiness")
      .getByRole("row")
      .filter({ hasText: "Customer delivery component" }),
  ).toContainText("PROVISIONAL");
  await expect(
    page.getByText(/Artifact availability does not equal client approval/),
  ).toBeVisible();
  const supportCall = calls.find(
    (call) => new URL(call.url).pathname === "/api/assumptions",
  );
  expect(new URL(supportCall!.url).searchParams.get("simulation_run_id")).toBe(
    "19",
  );
  expect(new URL(supportCall!.url).origin).toBe(
    new URL(
      calls.find((call) => call.url.includes("/api/simulation/runs/latest"))!
        .url,
    ).origin,
  );
  expect(calls.every((call) => call.method === "GET")).toBeTruthy();
  expect(calls.some((call) => call.url.includes("/api/analytics"))).toBeFalsy();
  evidence = assumptionsResponse({ seed: 13, horizon: 99, inbound: 28 });
  await page.reload();
  await expect(
    parameters
      .getByRole("row")
      .filter({ hasText: "Simulation seed" })
      .locator("td")
      .first(),
  ).toContainText("13");
  await expect(
    configuration
      .getByRole("row")
      .filter({ hasText: "Supplier → Manila lead time" })
      .locator("td")
      .first(),
  ).toContainText("28–28");
});
