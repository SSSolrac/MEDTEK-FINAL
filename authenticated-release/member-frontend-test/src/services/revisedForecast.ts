import type { Forecast, Model } from "../types";

export type RevisedScenarioKey = "baseline" | "minus19";

export interface RevisedForecastRow {
  productId: string;
  week: string;
  quantity: number;
  selectedModel: string;
  selectedConfiguration: string | null;
  finalModel: string;
  finalConfiguration: string | null;
  finalFitStatus: string;
  fallbackReason: string | null;
  negativeClipApplied: boolean;
}

export interface RevisedForecastScenario {
  key: RevisedScenarioKey;
  id: string;
  label: string;
  declinePct: number;
  products: number;
  rows: RevisedForecastRow[];
  total: number;
  weeks: string[];
  selectedModels: Record<string, number>;
  finalModels: Record<string, number>;
  fallbackProducts: number;
  clippedPoints: number;
  fitFailures: number;
  meanMae: number | null;
  meanRmse: number | null;
  meanBias: number | null;
  forecastYear: number;
}

export interface RevisedForecastCatalog {
  runToken: string | null;
  scenarios: Record<RevisedScenarioKey, RevisedForecastScenario>;
}

const modelLabel = (value: string): Model | null => {
  const normalized = value.toUpperCase().replace(/[ -]+/g, "_");
  if (normalized.includes("SARIMA")) return "SARIMA";
  if (normalized.includes("EXPONENTIAL") || normalized === "ES")
    return "Exponential Smoothing";
  return null;
};

export function toRevisedForecast(
  scenario: RevisedForecastScenario,
  product = "All Products",
): Forecast {
  const rows = scenario.rows.filter(
    (row) => product === "All Products" || row.productId === product,
  );
  const weeklyTotals = new Map<string, number>();
  const productModels = new Map<string, Model>();
  for (const row of rows) {
    weeklyTotals.set(row.week, (weeklyTotals.get(row.week) ?? 0) + row.quantity);
    const model = modelLabel(row.selectedModel);
    if (model) productModels.set(row.productId, model);
  }
  const series = scenario.weeks.map((period) => ({
    period,
    forecast: weeklyTotals.get(period) ?? 0,
  }));
  const models = [...productModels.values()];
  const productCount = new Set(rows.map((row) => row.productId)).size;
  return {
    id: `staging-package-${scenario.id}`,
    filters: { period: String(scenario.forecastYear), product, region: "All Regions" },
    demand: rows.reduce((sum, row) => sum + row.quantity, 0),
    simulationDemand: 0,
    products: productCount,
    simulationEligibleProducts: 0,
    regions: 0,
    selectedModel:
      product !== "All Products" && models.length === 1
        ? models[0]
        : "Per-product selection",
    productModels: [...productModels].map(([name, model]) => ({
      product: name,
      model,
    })),
    methodology: {
      frequency: "weekly",
      forecastYear: scenario.forecastYear,
      demandBasis: "Saved forecast quantity in base UOM",
      initialTrainingWeeks: 0,
      validationHorizonWeeks: 0,
      completedFolds: null,
      biasUnit: "Units",
      biasDefinition:
        "Matched historical rolling-validation scores are not included in the saved-package API response.",
    },
    horizon: series.length,
    series,
    performance: [],
  };
}

type UnknownRecord = Record<string, unknown>;

import { stagingFeaturesEnabled, stagingUnavailableMessage } from "./stagingAvailability";
const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
const scenariosUrl =
  env.VITE_REVISED_FORECAST_API_URL ||
  "/staging-api/api/staging/v1/forecast-scenarios";
const PAGE_SIZE = 1_000;

const asRecord = (value: unknown): UnknownRecord | null =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as UnknownRecord)
    : null;

const numeric = (value: unknown): number | null => {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
};

const text = (value: unknown) =>
  typeof value === "string" || typeof value === "number" ? String(value).trim() : "";

const optionalText = (value: unknown) => {
  const valueText = text(value);
  return !valueText || ["nan", "none", "null", "undefined"].includes(valueText.toLowerCase())
    ? null
    : valueText;
};

const truthy = (value: unknown) =>
  value === true || value === 1 || value === "1" || text(value).toLowerCase() === "true";

async function getJson<T>(url: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Accept: "application/json" },
      credentials: "include",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    throw new Error("Forecast unavailable. Check the service connection and retry.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = asRecord(asRecord(body)?.detail);
    const message = text(detail?.message ?? asRecord(body)?.detail);
    throw new Error(message || `The forecast service returned HTTP ${response.status}.`);
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new Error("The forecast-scenarios API returned invalid JSON.");
  }
}

function packageKey(pkg: UnknownRecord): RevisedScenarioKey | null {
  const id = text(pkg.forecast_scenario_id).toLowerCase();
  if (id === "a_minus23_018") return "baseline";
  if (id === "b_minus19") return "minus19";
  return null;
}

function packageDecline(pkg: UnknownRecord, key: RevisedScenarioKey): number {
  const decline = numeric(pkg.experiment_decline_pct);
  if (decline === null)
    throw new Error("Historical metadata is missing from the governed forecast package.");
  return decline;
}

function assertPackage(pkg: UnknownRecord, key: RevisedScenarioKey) {
  const label = key === "baseline" ? "Research forecast" : "Archived forecast evidence";
  const stats = asRecord(pkg.statistics);
  const id = text(pkg.package_id);
  const expectedProducts = numeric(stats?.products);
  const expectedRows = numeric(stats?.weekly_records);
  const expectedTotal = numeric(stats?.quantity);
  const firstWeek = text(stats?.first_week).slice(0, 10);
  const lastWeek = text(stats?.last_week).slice(0, 10);
  if (!id) throw new Error(`${label}: package identifier is missing.`);
  if (pkg.official !== false || pkg.official_selection_status !== "PENDING")
    throw new Error(`${label}: package must remain nonofficial with selection pending.`);
  if (pkg.package_status !== "VALIDATED")
    throw new Error(`${label}: the staging package is not marked VALIDATED.`);
  if (!stats || !expectedProducts || !expectedRows || expectedTotal === null ||
      !/^\d{4}-\d{2}-\d{2}$/.test(firstWeek) || !/^\d{4}-\d{2}-\d{2}$/.test(lastWeek))
    throw new Error(`${label}: package metadata is missing valid product, row, quantity, or date totals.`);
  return { id, label, expectedProducts, expectedRows, expectedTotal, firstWeek, lastWeek };
}

async function mapLimit<T, R>(items: T[], concurrency: number, work: (item: T) => Promise<R>): Promise<R[]> {
  const result = new Array<R>(items.length);
  let next = 0;
  const workers = Array.from({ length: Math.min(concurrency, items.length) }, async () => {
    while (true) {
      const index = next++;
      if (index >= items.length) return;
      result[index] = await work(items[index]);
    }
  });
  await Promise.all(workers);
  return result;
}

function parseRow(item: unknown, index: number, label: string): RevisedForecastRow {
  const row = asRecord(item);
  if (!row) throw new Error(`${label}: forecast row ${index + 1} is not an object.`);
  const productId = text(row.Product_ID ?? row.product_id ?? row.productId);
  const week = text(row.Forecast_Week ?? row.forecast_week ?? row.week).slice(0, 10);
  const quantity = numeric(row.Forecast_Qty ?? row.forecast_qty ?? row.quantity);
  const selectedModel = text(row.Selected_Model ?? row.selected_model);
  const finalModel = text(row.Final_Model_Used ?? row.final_model_used);
  const finalFitStatus = text(row.Final_Fit_Status ?? row.final_fit_status);
  if (!productId || !/^\d{4}-\d{2}-\d{2}$/.test(week) || quantity === null || quantity < 0)
    throw new Error(`${label}: forecast row ${index + 1} has an invalid product, week, or quantity.`);
  if (!selectedModel || !finalModel || !finalFitStatus)
    throw new Error(`${label}: forecast row ${index + 1} is missing saved model/fitting information.`);
  return {
    productId,
    week,
    quantity,
    selectedModel,
    selectedConfiguration: optionalText(row.Selected_Configuration ?? row.selected_configuration),
    finalModel,
    finalConfiguration: optionalText(row.Final_Configuration_Used ?? row.final_configuration_used),
    finalFitStatus,
    fallbackReason: optionalText(row.Fallback_Reason ?? row.fallback_reason),
    negativeClipApplied: truthy(row.Negative_Clip_Applied ?? row.negative_clip_applied),
  };
}

function countModels(byProduct: Map<string, string>) {
  const counts: Record<string, number> = {};
  for (const model of byProduct.values()) counts[model] = (counts[model] ?? 0) + 1;
  return counts;
}

async function loadPackage(pkg: UnknownRecord, key: RevisedScenarioKey, packageApiRoot: string): Promise<RevisedForecastScenario> {
  const { id, label, expectedProducts, expectedRows, expectedTotal, firstWeek, lastWeek } = assertPackage(pkg, key);
  const declinePct = packageDecline(pkg, key);
  const options = asRecord(await getJson<unknown>(`${packageApiRoot}/forecast-scenarios/${encodeURIComponent(id)}/forecast-options`));
  const products = Array.isArray(options?.products) ? options.products.map(text).filter(Boolean) : [];
  const periods = Array.isArray(options?.periods) ? options.periods.map(text) : [];
  const forecastYear = Number(firstWeek.slice(0, 4));
  if (new Set(products).size !== expectedProducts || products.length !== expectedProducts || !periods.includes(String(forecastYear)))
    throw new Error(`${label}: saved forecast options do not match the product count and year in package metadata.`);

  const query = `period=${encodeURIComponent(String(forecastYear))}&limit=${PAGE_SIZE}`;
  const first = asRecord(await getJson<unknown>(`${packageApiRoot}/forecast-scenarios/${encodeURIComponent(id)}/forecasts?${query}&offset=0`));
  const totalRows = numeric(first?.count);
  if (first?.package_id !== id || totalRows !== expectedRows || !Array.isArray(first?.records))
    throw new Error(`${label}: first forecast page does not match package metadata.`);
  const offsets = Array.from({ length: Math.ceil(totalRows / PAGE_SIZE) - 1 }, (_, i) => (i + 1) * PAGE_SIZE);
  const pages = await mapLimit(offsets, 2, async (offset) => {
    const page = asRecord(await getJson<unknown>(`${packageApiRoot}/forecast-scenarios/${encodeURIComponent(id)}/forecasts?${query}&offset=${offset}`));
    if (page?.package_id !== id || page.count !== totalRows || !Array.isArray(page.records))
      throw new Error(`${label}: a paginated forecast response has inconsistent package/count metadata.`);
    return page.records;
  });
  const records = [first.records, ...pages].flat();
  if (records.length !== totalRows)
    throw new Error(`${label}: forecast pagination returned ${records.length} of ${totalRows} records.`);
  const rows = records.map((row, index) => parseRow(row, index, label));
  const productIds = [...new Set(rows.map((row) => row.productId))];
  const weeks = [...new Set(rows.map((row) => row.week))].sort();
  const rowKeys = new Set(rows.map((row) => `${row.productId}\u0000${row.week}`));
  if (productIds.length !== expectedProducts || rowKeys.size !== rows.length)
    throw new Error(`${label}: the forecast has missing or duplicate product-week records.`);
  if (weeks[0] !== firstWeek || weeks[weeks.length - 1] !== lastWeek)
    throw new Error(`${label}: returned forecast dates do not match package metadata.`);
  const expectedWeeks = Array.from({ length: weeks.length }, (_, index) =>
    new Date(Date.parse(`${firstWeek}T00:00:00Z`) + index * 7 * 24 * 60 * 60 * 1000)
      .toISOString()
      .slice(0, 10),
  );
  if (!weeks.length || weeks.some((week, index) => week !== expectedWeeks[index]) || weeks[weeks.length - 1] !== lastWeek)
    throw new Error(`${label}: saved forecast weeks are not a complete weekly calendar.`);
  const optionProductIds = new Set(products);
  if (productIds.some((productId) => !optionProductIds.has(productId)))
    throw new Error(`${label}: forecast records include products missing from the package options.`);
  const weeklyCounts = new Map<string, number>();
  const selectedByProduct = new Map<string, string>();
  const finalByProduct = new Map<string, string>();
  const fallbackByProduct = new Set<string>();
  const failures = new Set<string>();
  for (const row of rows) {
    weeklyCounts.set(row.productId, (weeklyCounts.get(row.productId) ?? 0) + 1);
    if (selectedByProduct.has(row.productId) && selectedByProduct.get(row.productId) !== row.selectedModel)
      throw new Error(`${label}: selected model changes within a product forecast.`);
    if (finalByProduct.has(row.productId) && finalByProduct.get(row.productId) !== row.finalModel)
      throw new Error(`${label}: final model changes within a product forecast.`);
    selectedByProduct.set(row.productId, row.selectedModel);
    finalByProduct.set(row.productId, row.finalModel);
    if (row.fallbackReason || row.finalFitStatus.toUpperCase() === "FALLBACK_ES") fallbackByProduct.add(row.productId);
    if (row.finalFitStatus.toUpperCase().includes("FAIL")) failures.add(row.productId);
  }
  if ([...weeklyCounts.values()].some((count) => count !== weeks.length))
    throw new Error(`${label}: each product must have the same complete weekly horizon.`);
  const selectedModels = countModels(selectedByProduct);
  const finalModels = countModels(finalByProduct);
  const clippedPoints = rows.filter((row) => row.negativeClipApplied).length;
  const actualTotal = rows.reduce((sum, row) => sum + row.quantity, 0);
  if (Math.abs(actualTotal - expectedTotal) > Math.max(0.01, expectedTotal * 1e-8))
    throw new Error(`${label}: paginated forecast quantity does not match the package total.`);
  return {
    key, id, label, declinePct, products: productIds.length, rows, total: actualTotal, weeks, forecastYear,
    selectedModels, finalModels, fallbackProducts: fallbackByProduct.size, clippedPoints,
    fitFailures: failures.size, meanMae: null, meanRmse: null, meanBias: null,
  };
}

async function loadRevisedForecastScenarios(catalogUrl: string): Promise<RevisedForecastCatalog> {
  const packageApiRoot = catalogUrl.replace(/\/$/, "").replace(/\/forecast-scenarios$/, "");
  const payload = await getJson<unknown>(catalogUrl);
  if (!Array.isArray(payload)) throw new Error("The governed forecast-scenarios API must return its saved package list.");
  const packages = payload.map(asRecord).filter((pkg): pkg is UnknownRecord => !!pkg);
  const selected = new Map<RevisedScenarioKey, UnknownRecord>();
  for (const pkg of packages) {
    const key = packageKey(pkg);
    if (!key) continue;
    if (selected.has(key)) throw new Error(`The saved package catalog contains multiple ${key} packages; refusing to guess.`);
    selected.set(key, pkg);
  }
  const baseline = selected.get("baseline");
  const minus19 = selected.get("minus19");
  if (!baseline || !minus19)
    throw new Error("The governed catalog must contain both registered forecast evidence packages.");
  const [a, b] = await Promise.all([
    loadPackage(baseline, "baseline", packageApiRoot),
    loadPackage(minus19, "minus19", packageApiRoot),
  ]);
  const baselineKeys = new Set(a.rows.map((row) => `${row.productId}\u0000${row.week}`));
  const revisedKeys = new Set(b.rows.map((row) => `${row.productId}\u0000${row.week}`));
  if (a.forecastYear !== b.forecastYear || baselineKeys.size !== revisedKeys.size ||
      [...revisedKeys].some((rowKey) => !baselineKeys.has(rowKey)))
    throw new Error("Registered forecast packages do not cover identical product-week records.");
  return { runToken: null, scenarios: { baseline: a, minus19: b } };
}

const scenarioRequests = new Map<string, Promise<RevisedForecastCatalog>>();

export function getRevisedForecastScenarios(catalogUrl = scenariosUrl): Promise<RevisedForecastCatalog> {
  if (!stagingFeaturesEnabled) return Promise.reject(new Error(stagingUnavailableMessage));
  const existing = scenarioRequests.get(catalogUrl);
  if (existing) return existing;
  const request = loadRevisedForecastScenarios(catalogUrl);
  scenarioRequests.set(catalogUrl, request);
  request.catch(() => scenarioRequests.delete(catalogUrl));
  return request;
}
