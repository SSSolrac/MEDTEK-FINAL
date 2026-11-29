export type Package = {
  package_id: string;
  forecast_scenario_id: string;
  label?: string;
  experiment_decline_pct?: number;
  forecast_artifact: string;
  statistics: { products: number; weekly_records: number; quantity: number };
  official_selection_status: string;
};
export type Config = {
  primary_package_id: string;
  packages: Package[];
  sensitivity_visible: boolean;
  execution_enabled: boolean;
  official_selection_status: string;
  historical_years?: number[];
};
export type Point = { period: string; quantity: number };
export type Forecast = {
  package_id: string;
  forecast_scenario_id: string;
  forecast_artifact: string;
  products: string[];
  product_count: number;
  record_count: number;
  quantity: number;
  weekly: Point[];
  monthly: Point[];
  month_rule: string;
  model_counts: Record<string, number>;
  product_model: {
    model: Record<string, unknown>;
    backtest_metrics: Record<string, number> | null;
    metrics_status: string;
  } | null;
  october_holdout: string;
};
export type History = {
  year: number;
  quantity: number;
  monthly: { label: string; quantity: number }[];
  regions: { label: string; quantity: number }[] | null;
  categories: { label: string; quantity: number }[] | null;
  options: { products: string[]; regions: string[]; categories: string[] };
  evidence: string;
  source_authentication: string;
  mart_version: string;
  breakdown_status: string;
};
export type KPI = {
  code: string;
  value: number | null;
  status: string;
  unit: string;
  required: string;
  reason: string;
};
export type Simulation = {
  package_id: string;
  source_products: number;
  source_records: number;
  source_quantity: number;
  admitted_quantity: number | null;
  status: string;
  authorization: string;
  conditional_quantities: Record<string, number>;
  regional_accounting: {
    region_scope: string;
    disposition: string;
    quantity: number;
  }[];
  product_eligibility_counts: Record<string, number>;
  kpis: KPI[];
  blockers: string[];
  max_weekly_residual: number;
  job_status: string;
  legacy_results: string;
  recommendation: {
    recommended_network: string | null;
    status: string;
    reason: string;
  };
  results: { result_id: string }[];
};
export type Automation = {
  marts: { name: string; versions: string[]; status: string }[];
  forecast_refresh: string;
  simulation_refresh: string;
  recover: string;
  execution_enabled: boolean;
  routing: unknown;
  decision_policy: unknown;
};
export class ServiceError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/staging/v1${path}`, {
      method: body === undefined ? "GET" : "POST",
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(120000),
    });
  } catch (e) {
    throw new Error(
      "Backend connection failed or timed out. Retry when the local service is available.",
    );
  }
  if (!response.headers.get("content-type")?.includes("application/json"))
    throw new Error(
      "Backend returned a non-JSON response. Check the API proxy.",
    );
  const data = await response.json();
  if (!response.ok) {
    const d = data.detail;
    throw new ServiceError(
      response.status,
      d?.code || "REQUEST_FAILED",
      typeof d === "string"
        ? d
        : d?.message || `Request failed (${response.status})`,
    );
  }
  return data as T;
}
export const amount = (n: number | null | undefined) =>
  n == null
    ? "Unavailable"
    : new Intl.NumberFormat("en-US", {
        maximumFractionDigits: 3,
        minimumFractionDigits: 3,
      }).format(n);
export type ResultMetric = {
  code: string;
  name: string;
  unit: string;
  status: string;
  value: number | null;
};
export type ResultContract = {
  package_id: string;
  result_id: string;
  evidence_origin?: string;
  networks: { network: string; kpis: ResultMetric[] }[];
};
export function metricDisplay(metric: ResultMetric | undefined) {
  const status = metric?.status || "UNAVAILABLE";
  const known = metric?.value;
  const value =
    typeof known === "number" &&
    Number.isFinite(known) &&
    known >= 0 &&
    ["READY", "VERIFIED", "PROVISIONAL"].includes(status)
      ? known
      : null;
  return { status, value };
}
export function assertResultContext(
  result: ResultContract,
  key: string,
  id: string,
) {
  if (
    result.package_id !== key ||
    result.result_id !== id ||
    result.evidence_origin?.startsWith("MOCK")
  )
    throw Error(
      "Result identity mismatch or test-only evidence; cannot display as an executed scenario.",
    );
  if (
    result.networks.length !== 2 ||
    new Set(result.networks.map((n) => n.network)).size !== 2 ||
    !result.networks.every((n) =>
      ["CENTRALIZED", "DECENTRALIZED"].includes(n.network),
    )
  )
    throw Error("Comparable network pair unavailable.");
  return result;
}
