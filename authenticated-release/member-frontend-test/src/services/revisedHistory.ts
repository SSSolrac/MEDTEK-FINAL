export interface RevisedHistoryYear {
  year: number;
  quantity: number;
  record_count: number;
  product_count: number;
  week_count: number;
  months: {
    month: number;
    quantity: number;
    evidence_status: "MODELED_ISO_WEEK_CALENDAR_DAY_ALLOCATION";
  }[];
  evidence_status: "MODELED_SCENARIO_NOT_OBSERVED_HISTORY";
}

export interface RevisedHistoricalScenario {
  scenario: "REVISED_2025_BASED_SCENARIO";
  source_file: string;
  quantity_basis: string;
  years: RevisedHistoryYear[];
  limitations: string[];
}

const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
const sourceUrl =
  env.VITE_REVISED_HISTORY_API_URL ||
  "/api/analytics/revised-scenario";

const cacheTtlMs = 60_000;
let cachedScenario: { value: RevisedHistoricalScenario; expiresAt: number } | null = null;
let pendingScenario: Promise<RevisedHistoricalScenario> | null = null;

export function clearRevisedHistoricalScenarioCache() {
  cachedScenario = null;
  pendingScenario = null;
}

export async function getRevisedHistoricalScenario(): Promise<RevisedHistoricalScenario> {
  if (cachedScenario && cachedScenario.expiresAt > Date.now())
    return cachedScenario.value;
  if (pendingScenario) return pendingScenario;
  const request = loadRevisedHistoricalScenario();
  pendingScenario = request;
  try {
    const result = await request;
    cachedScenario = { value: result, expiresAt: Date.now() + cacheTtlMs };
    return result;
  } finally {
    if (pendingScenario === request) pendingScenario = null;
  }
}

async function loadRevisedHistoricalScenario(): Promise<RevisedHistoricalScenario> {
  let response: Response;
  try {
    response = await fetch(sourceUrl, {
      headers: { Accept: "application/json" },
      credentials: "include",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    throw new Error(
      "Historical data is unavailable. Try again.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `The historical data service returned HTTP ${response.status}.`;
    throw new Error(message);
  }

  const contentType = response.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    throw new Error(
      `The historical data service returned an unexpected response (HTTP ${response.status}).`,
    );
  }

  let payload: RevisedHistoricalScenario;
  try {
    payload = (await response.json()) as RevisedHistoricalScenario;
  } catch {
    throw new Error("The historical data service returned invalid JSON.");
  }
  if (
    payload.scenario !== "REVISED_2025_BASED_SCENARIO" ||
    !Array.isArray(payload.years) ||
    payload.years.length !== 4 ||
    payload.years.some(
      (row, index) =>
        row.year !== 2021 + index ||
        row.evidence_status !== "MODELED_SCENARIO_NOT_OBSERVED_HISTORY" ||
        !Array.isArray(row.months) ||
        row.months.length !== 12 ||
        row.months.some(
          (month, monthIndex) =>
            month.month !== monthIndex + 1 ||
            month.evidence_status !==
              "MODELED_ISO_WEEK_CALENDAR_DAY_ALLOCATION" ||
            !Number.isFinite(month.quantity) ||
            month.quantity < 0,
        ) ||
        Math.abs(
          row.months.reduce((sum, month) => sum + month.quantity, 0) -
            row.quantity,
        ) > Math.max(0.01, row.quantity * 1e-9) ||
        !Number.isFinite(row.quantity) ||
        row.quantity < 0,
    )
  ) {
    throw new Error(
      "The historical data service returned incomplete or unverified scenario coverage.",
    );
  }
  return payload;
}
