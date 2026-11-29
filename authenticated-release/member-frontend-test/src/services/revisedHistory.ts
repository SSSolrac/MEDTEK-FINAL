export interface RevisedHistoryYear {
  year: number;
  quantity: number;
  record_count: number;
  product_count: number;
  week_count: number;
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

export async function getRevisedHistoricalScenario(): Promise<RevisedHistoricalScenario> {
  let response: Response;
  try {
    response = await fetch(sourceUrl, {
      headers: { Accept: "application/json" },
      credentials: "include",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    throw new Error(
      "The historical data service is unavailable. Check the unified read-only backend connection, then retry.",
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

  const payload = (await response.json()) as RevisedHistoricalScenario;
  if (
    payload.scenario !== "REVISED_2025_BASED_SCENARIO" ||
    !Array.isArray(payload.years) ||
    payload.years.length !== 4 ||
    payload.years.some(
      (row, index) =>
        row.year !== 2021 + index ||
        row.evidence_status !== "MODELED_SCENARIO_NOT_OBSERVED_HISTORY" ||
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
