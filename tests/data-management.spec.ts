import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
const token = "a".repeat(32);
const initial = {
  run_token: token,
  status: "STAGED",
  validation_status: "NOT_READY",
  forecast_status: "NOT_READY",
  simulation_status: "NOT_READY",
  recommendation_status: "NOT_READY",
  blockers: [] as string[],
  warnings: ["Prepared references are inherited"],
  simulation_artifacts: {},
};
async function session(page: Page) {
  await page.route("**/api/**", (route) =>
    route.fulfill({
      json:
        new URL(route.request().url()).pathname === "/api/auth/me"
          ? {
              user: {
                id: "local",
                name: "Reviewer",
                email: "local@example.test",
              },
            }
          : null,
    }),
  );
}
for (const width of [1440, 768, 390]) {
  test(`prepared source workflow validates, monitors and downloads at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    await session(page);
    let state: Record<string, any> = { ...initial };
    let blocked = true;
    let unavailable = true;
    let runs = 0;
    let polls = 0;
    const calls: string[] = [];
    await page.route("**/api/recalculations/**", async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      calls.push(`${request.method()} ${path}`);
      if (path.endsWith("/workspaces"))
        return route.fulfill({ status: 201, json: state });
      if (path.includes("/sources/")) {
        expect(request.headers()["content-type"]).toContain(
          "multipart/form-data",
        );
        expect(request.postData()).toContain('filename="sales.xlsx"');
        state = { ...state, status: "STAGED", validation_status: "NOT_READY" };
        return route.fulfill({
          status: 201,
          json: {
            dataset_id: "SALES_2025",
            original_filename: "sales.xlsx",
            validation: {
              dataset_id: "SALES_2025",
              rows: 12,
              eligible_rows: 10,
            },
          },
        });
      }
      if (path.endsWith("/validate")) {
        state = {
          ...state,
          status: blocked ? "FAILED" : "VALIDATED",
          validation_status: blocked ? "NOT_READY" : "READY",
          blockers: blocked ? ["Missing approved source"] : [],
          source_validation: [
            {
              dataset_id: "SALES_2025",
              rows: 12,
              eligible_rows: 10,
              catalog_unmatched_products: [],
            },
          ],
        };
        return route.fulfill({ json: state });
      }
      if (path.endsWith("/run")) {
        runs++;
        expect(request.postDataJSON()).toEqual({});
        state = { ...state, status: "RUNNING", active_stage: "forecast" };
        await new Promise((resolve) => setTimeout(resolve, 150));
        return route.fulfill({ status: 202, json: state });
      }
      if (path.includes("/artifacts/"))
        return unavailable
          ? route.fulfill({
              status: 404,
              json: { detail: "Completed artifact not found." },
            })
          : route.fulfill({
              contentType: "text/csv",
              body: "KPI,Value\nOTIF,91.3",
            });
      if (state.status === "RUNNING" && ++polls >= 2)
        state = {
          ...state,
          status: "READY",
          active_stage: null,
          forecast_status: "READY",
          simulation_status: "READY",
          recommendation_status: "NOT_READY",
          simulation_artifacts: {
            kpis: { sha256: "test-only" },
            unsupported: {},
          },
        };
      return route.fulfill({ json: state });
    });
    await page.goto("/data-management");
    await expect(
      page.getByText("Local development only.", { exact: true }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Create workspace", exact: true })
      .click();
    const start = page.getByRole("button", {
      name: "Start recalculation",
      exact: true,
    });
    await expect(start).toBeDisabled();
    await expect(
      page.getByLabel("Annual dataset").locator("option"),
    ).toHaveText([
      "SALES_2021",
      "SALES_2022",
      "SALES_2023",
      "SALES_2024",
      "SALES_2025",
    ]);
    await page
      .getByRole("button", { name: "Validate sources", exact: true })
      .click();
    await expect(page.getByRole("alert")).toContainText(
      "Missing approved source",
    );
    await expect(start).toBeDisabled();
    blocked = false;
    if (width === 390) {
      await page
        .getByLabel("Sales workbook")
        .setInputFiles({
          name: "sales.xlsx",
          mimeType:
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          buffer: Buffer.from("mocked upload"),
        });
      await expect(
        page.getByRole("button", { name: "Validate sources", exact: true }),
      ).toBeDisabled();
      await page
        .getByRole("button", { name: "Upload dataset", exact: true })
        .click();
      await expect(page.getByText(/SALES_2025: sales.xlsx/)).toBeVisible();
    }
    await page
      .getByRole("button", { name: "Validate sources", exact: true })
      .click();
    await expect(start).toBeEnabled();
    await start.evaluate((button: HTMLButtonElement) => {
      button.click();
      button.click();
    });
    await expect(start).toBeDisabled();
    await expect(page.getByText("Forecasting", { exact: true })).toBeVisible();
    await page
      .getByRole("button", { name: "Refresh status", exact: true })
      .click();
    const download = page.getByRole("button", {
      name: "Download KPI comparison",
      exact: true,
    });
    await expect(download).toBeVisible({ timeout: 15000 });
    expect(runs).toBe(1);
    await expect(page.locator(".workspace-artifacts button")).toHaveCount(1);
    await download.click();
    await expect(page.getByRole("alert")).toContainText(
      "Completed artifact not found.",
    );
    unavailable = false;
    const downloaded = page.waitForEvent("download");
    await download.click();
    const result = await downloaded;
    expect(result.suggestedFilename()).toBe("SIM_KPI_COMPARISON.csv");
    expect(await readFile((await result.path())!, "utf8")).toBe(
      "KPI,Value\nOTIF,91.3",
    );
    expect(calls.some((call) => call.includes("persist"))).toBeFalsy();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: `test-results/data-management-${width}.png`,
      fullPage: true,
    });
  });
}
test("failed and unconfirmed processing never submits a duplicate run", async ({
  page,
}) => {
  await session(page);
  let state: Record<string, any> = {
    ...initial,
    status: "VALIDATED",
    validation_status: "READY",
  };
  let runs = 0;
  await page.route("**/api/recalculations/**", (route) => {
    if (route.request().url().endsWith("/run")) {
      runs++;
      state = {
        ...state,
        status: "FAILED",
        active_stage: "simulation_validation",
        blockers: ["Simulation input validation failed"],
      };
      return route.abort();
    }
    return route.fulfill({ json: state });
  });
  await page.goto("/data-management");
  await page
    .getByRole("button", { name: "Create workspace", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Start recalculation", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("could not be confirmed");
  await expect(
    page.getByRole("button", { name: "Start recalculation", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Refresh status", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "Simulation input validation failed",
  );
  await expect(
    page.getByRole("button", { name: "Start recalculation", exact: true }),
  ).toBeDisabled();
  expect(runs).toBe(1);
});
test("unconfirmed creation remains locked", async ({ page }) => {
  await session(page);
  let requests = 0;
  await page.route("**/api/recalculations/workspaces", (route) => {
    requests++;
    return route.abort();
  });
  await page.goto("/data-management");
  const create = page.getByRole("button", {
    name: "Create workspace",
    exact: true,
  });
  await create.click();
  await expect(page.getByRole("alert")).toContainText("could not be confirmed");
  await expect(create).toBeDisabled();
  expect(requests).toBe(1);
});
