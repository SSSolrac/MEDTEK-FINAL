import type {
  AssumptionsData,
  Comparison,
  DataStatus,
  Filters,
  Forecast,
  ForecastOptions,
  Historical,
  KPI,
  KPIEvidence,
  MetricValue,
  Recommendation,
  Scenario,
  Settings,
} from "../types";
import { request } from "./http";

const env = (
  import.meta as ImportMeta & {
    env: Record<string, string>;
  }
).env;

const simulationApiUrl = (
  env.VITE_SIMULATION_API_URL ||
  "http://127.0.0.1:8000/api"
).replace(/\/$/, "");

// ============================================================
// SIMULATION API RAW CONTRACTS
// ============================================================

interface SimulationRunResponse {
  simulation_run_id: number;
  forecast_run_id: number | null;
  status: string;
  random_seed: number | null;
  workload_hash: string | null;
  simulation_horizon_days: number | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  linked_forecast: {
    forecast_run_id: number;
    status: string | null;
    forecast_start_date: string | null;
    forecast_end_date: string | null;
    input_dataset_hash: string | null;
  } | null;
  scenarios: {
    scenario_result_id: number;
    scenario: string;
    status: string;
  }[];
}

interface BackendKPI {
  code: string;
  name: string;
  value: number | null;
  unit: string;
  status: string;
  calculation_basis: string | null;
  notes: string | null;
}

interface KPIResponse {
  simulation_run_id: number;
  simulation_status: string;
  scenarios: {
    scenario_result_id: number;
    scenario: string;
    status: string;
    kpis: BackendKPI[];
  }[];
}

interface BackendCost {
  code: string;
  name: string;
  amount: number | null;
  currency: string;
  status: string;
  provisional: boolean;
  cost_basis: string | null;
  blocker_message: string | null;
  notes: string | null;
}

interface CostResponse {
  simulation_run_id: number;
  simulation_status: string;
  scenarios: {
    scenario_result_id: number;
    scenario: string;
    status: string;
    costs: BackendCost[];
  }[];
}

interface RecommendationResponse {
  simulation_run_id: number;
  status: string;
  recommended_scenario: string | null;
  cost_winner: string | null;
  service_winner: string | null;
  cost_comparison_status: string;
  service_comparison_status: string;
  summary: string | null;
  rationale: string | null;
  tradeoff?: string | null;
  basis?: string[] | null;
}

// ============================================================
// SIMULATION HTTP
// ============================================================

async function simulationRequest<T>(
  path: string,
  timeoutMs = 30000,
): Promise<T> {
  let response: Response;

  try {
    response = await fetch(
      `${simulationApiUrl}${path}`,
      {
        method: "GET",
        headers: {
          Accept: "application/json",
        },
        signal: AbortSignal.timeout(timeoutMs),
      },
    );
  } catch {
    throw new Error(
      "Simulation service unavailable. Make sure the MedTek backend is running.",
    );
  }

  const isJson = response.headers
    .get("content-type")
    ?.includes("application/json");

  if (!isJson) {
    throw new Error(
      "Unable to read the simulation server response.",
    );
  }

  const data = await response.json();

  if (!response.ok) {
    const message =
      data &&
      typeof data === "object" &&
      typeof data.detail === "string"
        ? data.detail
        : "Simulation request failed.";

    throw new Error(message);
  }

  return data as T;
}

// ============================================================
// NORMALIZATION
// ============================================================

function normalizeStatus(
  status?: string | null,
): DataStatus {
  const normalized = (
    status || ""
  )
    .trim()
    .toUpperCase();

  if (normalized.startsWith("NOT_READY")) {
    return "NOT_READY";
  }

  if (
    normalized.startsWith("PROVISIONAL") ||
    normalized.startsWith("READY_PROVISIONAL")
  ) {
    return "PROVISIONAL";
  }

  if (
    normalized === "READY" || normalized.startsWith("READY_")
  ) {
    return "READY";
  }

  return "NOT_READY";
}

function normalizeScenario(
  value?: string | null,
): Scenario | null {
  const normalized = (
    value || ""
  )
    .trim()
    .toUpperCase();

  if (normalized === "CENTRALIZED") {
    return "Centralized";
  }

  if (normalized === "DECENTRALIZED") {
    return "Decentralized";
  }

  return null;
}

function metricValue(
  value: number | null,
  status: string,
): MetricValue {
  const normalized =
    normalizeStatus(status);

  if (normalized === "NOT_READY") {
    return "NOT_READY";
  }

  return value;
}

/*
 * Cost values are stricter than general KPI values.
 *
 * PROVISIONAL modeled costs are retained in costEvidence,
 * while finalized cost displays accept only ready, non-provisional amounts.
 */
function costMetricValue(
  value: number | null,
  status: string,
  provisional = false,
): MetricValue {
  if (
    normalizeStatus(status) !== "READY" || provisional
  ) {
    return "NOT_READY";
  }

  return value;
}

function kpiUnit(
  unit: string,
): KPI["unit"] {
  const normalized = (
    unit || ""
  )
    .trim()
    .toUpperCase();

  if (normalized === "PHP") {
    return "peso";
  }

  if (normalized === "%") {
    return "percent";
  }

  if (normalized === "DAYS") {
    return "days";
  }

  return "count";
}

function kpiDirection(
  code: string,
): KPI["direction"] {
  switch (code) {
    case "TOTAL_LOGISTICS_COST":
    case "LEAD_TIME":
    case "STOCKOUT_OCCURRENCE":
    case "STOCKOUT_EVENT_RATE":
      return "lower";

    case "DELIVERY_SERVICE_LEVEL_OTIF":
    case "ORDER_FULFILLMENT_RATE":
    case "PRODUCT_AVAILABILITY":
      return "higher";

    case "RESOURCE_UTILIZATION":
      // No approved target range currently exists.
      return "range";

    default:
      return "higher";
  }
}

function frontendKpiKey(
  code: string,
): string {
  switch (code) {
    case "TOTAL_LOGISTICS_COST":
      return "cost";

    case "DELIVERY_SERVICE_LEVEL_OTIF":
      return "service";

    case "LEAD_TIME":
      return "leadTime";

    case "STOCKOUT_OCCURRENCE":
      return "stockoutOccurrence";

    case "STOCKOUT_EVENT_RATE":
      return "stockoutEventRate";

    case "ORDER_FULFILLMENT_RATE":
      return "orderFulfillmentRate";

    case "PRODUCT_AVAILABILITY":
      return "productAvailability";

    case "RESOURCE_UTILIZATION":
      return "resourceUtilization";

    default:
      return code
        .toLowerCase()
        .replace(
          /_([a-z])/g,
          (_, letter) =>
            letter.toUpperCase(),
        );
  }
}

// ============================================================
// KPI ADAPTER
// ============================================================

function buildKpis(
  response: KPIResponse,
): KPI[] {
  const centralized =
    response.scenarios.find(
      (scenario) =>
        scenario.scenario.toUpperCase() ===
        "CENTRALIZED",
    );

  const decentralized =
    response.scenarios.find(
      (scenario) =>
        scenario.scenario.toUpperCase() ===
        "DECENTRALIZED",
    );


  const centralizedMap = new Map(
    (centralized?.kpis ?? []).map((kpi) => [
      kpi.code,
      kpi,
    ]),
  );

  const decentralizedMap = new Map(
    (decentralized?.kpis ?? []).map((kpi) => [
      kpi.code,
      kpi,
    ]),
  );

  const codes = Array.from(
    new Set([
      ...centralizedMap.keys(),
      ...decentralizedMap.keys(),
    ]),
  );

  return codes.map((code) => {
    const central =
      centralizedMap.get(code);

    const decentral =
      decentralizedMap.get(code);

    const source =
      central || decentral;

    if (!source) {
      throw new Error(
        `KPI definition unavailable: ${code}`,
      );
    }

    const centralStatus =
      central?.status || "NOT_READY";

    const decentralizedStatus =
      decentral?.status || "NOT_READY";

    const normalizedCentral = normalizeStatus(centralStatus);
    const normalizedDecentral = normalizeStatus(decentralizedStatus);
    const overallStatus: DataStatus =
      normalizedCentral === "NOT_READY" || normalizedDecentral === "NOT_READY"
        ? "NOT_READY"
        : normalizedCentral === "PROVISIONAL" || normalizedDecentral === "PROVISIONAL"
          ? "PROVISIONAL"
          : "READY";

    return {
      code,
      key: frontendKpiKey(code),
      label: source.name,
      unit: kpiUnit(source.unit),
      centralized: metricValue(
        central?.value ?? null,
        centralStatus,
      ),
      decentralized: metricValue(
        decentral?.value ?? null,
        decentralizedStatus,
      ),
      status: overallStatus,
      direction:
        kpiDirection(code),
      evidence: {
        Centralized: kpiEvidence(central),
        Decentralized: kpiEvidence(decentral),
      },

      /*
       * No benchmark is supplied here.
       * It must come from a defensible approved
       * business rule or project requirement.
       */
    };
  });
}

function kpiEvidence(kpi?: BackendKPI): KPIEvidence | null {
  return kpi ? {
    value: kpi.value ?? null,
    status: normalizeStatus(kpi.status),
    rawStatus: kpi.status ?? null,
    calculationBasis: kpi.calculation_basis ?? null,
    notes: kpi.notes ?? null,
  } : null;
}

// ============================================================
// COST ADAPTER
// ============================================================

function buildCosts(
  response: CostResponse,
): Comparison["costs"] {
  const centralized =
    response.scenarios.find(
      (scenario) =>
        scenario.scenario.toUpperCase() ===
        "CENTRALIZED",
    );

  const decentralized =
    response.scenarios.find(
      (scenario) =>
        scenario.scenario.toUpperCase() ===
        "DECENTRALIZED",
    );


  const centralMap = new Map(
    (centralized?.costs ?? []).map((cost) => [
      cost.code,
      cost,
    ]),
  );

  const decentralMap = new Map(
    (decentralized?.costs ?? []).map((cost) => [
      cost.code,
      cost,
    ]),
  );

  /*
   * Avoid double-counting aggregate/diagnostic rows.
   *
   * KNOWN_PROVISIONAL_SUBTOTAL is diagnostic.
   * REPLENISHMENT_TRANSPORT can overlap with
   * underlying replenishment components.
   */
  const displayedCodes = [
    "SUPPLIER_INBOUND_TRANSPORT",
    "STOCK_TRANSFER_TRANSPORT",
    "CUSTOMER_DELIVERY_TRANSPORT",
    "INVENTORY_HOLDING",
    "FACILITY_WAREHOUSE",
    "OTHER_APPROVED_LOGISTICS",
    "TOTAL_LOGISTICS_COST",
  ];

  return displayedCodes
    .filter(
      (code) =>
        centralMap.has(code) ||
        decentralMap.has(code),
    )
    .map((code) => {
      const central =
        centralMap.get(code);

      const decentral =
        decentralMap.get(code);

      const source =
        central || decentral;

      if (!source) {
        throw new Error(
          `Cost definition unavailable: ${code}`,
        );
      }

      return {
        name: source.name,

        Centralized:
          costMetricValue(
            central?.amount ?? null,
            central?.status ||
              "NOT_READY",
            central?.provisional,
          ),

        Decentralized:
          costMetricValue(
            decentral?.amount ?? null,
            decentral?.status ||
              "NOT_READY",
            decentral?.provisional,
          ),
      };
    });
}

function buildCostEvidence(response: CostResponse): NonNullable<Comparison["costEvidence"]> {
  return response.scenarios.flatMap((scenario) => {
    const name = normalizeScenario(scenario.scenario);
    if (!name) return [];
    return [{
      scenario: name,
      status: normalizeStatus(scenario.status),
      rawStatus: scenario.status ?? null,
      costs: scenario.costs.map((cost) => ({
        code: cost.code,
        name: cost.name,
        amount: cost.amount ?? null,
        currency: cost.currency ?? null,
        status: normalizeStatus(cost.status) === "READY" && cost.provisional
          ? "PROVISIONAL" as const
          : normalizeStatus(cost.status),
        rawStatus: cost.status ?? null,
        provisional: cost.provisional ?? null,
        costBasis: cost.cost_basis ?? null,
        blockerMessage: cost.blocker_message ?? null,
        notes: cost.notes ?? null,
      })),
    }];
  });
}

// ============================================================
// RECOMMENDATION ADAPTER
// ============================================================

function buildRecommendation(
  response: RecommendationResponse,
): Recommendation {
  return {
    status: normalizeStatus(
      response.status,
    ),
    rawStatus: response.status ?? null,
    serviceComparisonStatus: normalizeStatus(response.service_comparison_status),
    rawServiceComparisonStatus: response.service_comparison_status ?? null,
    costComparisonStatus: normalizeStatus(response.cost_comparison_status),
    rawCostComparisonStatus: response.cost_comparison_status ?? null,
    serviceWinner: normalizeScenario(response.service_winner),
    costWinner: normalizeScenario(response.cost_winner),

    scenario: normalizeScenario(
      response.recommended_scenario,
    ),

    summary: response.summary ?? null,
    tradeoff: response.tradeoff ?? null,
    rationale: response.rationale ?? null,
    basis: response.basis ?? [],
  };
}

// ============================================================
// BUILD FRONTEND COMPARISON
// ============================================================

async function loadLatestComparison(): Promise<
  Comparison | null
> {
  const run =
    await simulationRequest<SimulationRunResponse>(
      "/simulation/runs/latest",
    );

  if (!run) {
    return null;
  }

  const id =
    run.simulation_run_id;

  const [
    kpiResponse,
    costResponse,
    recommendationResponse,
  ] = await Promise.allSettled([
    simulationRequest<KPIResponse>(
      `/simulation/runs/${id}/kpis`,
    ),

    simulationRequest<CostResponse>(
      `/simulation/runs/${id}/costs`,
    ),

    simulationRequest<RecommendationResponse>(
      `/simulation/runs/${id}/recommendation`,
    ),
  ]);

  const loadErrors: NonNullable<Comparison["loadErrors"]> = {};
  for (const [key, result] of [
    ["kpis", kpiResponse], ["costs", costResponse], ["recommendation", recommendationResponse],
  ] as const) {
    if (result.status === "rejected") loadErrors[key] = result.reason instanceof Error ? result.reason.message : "Unable to load evidence.";
  }

  return {
    id: String(id),

    createdAt: run.created_at ?? null,

    storedRun: {
      simulationRunId: id,
      forecastRunId: run.forecast_run_id ?? null,
      status: normalizeStatus(run.status),
      rawStatus: run.status ?? null,
      seed: run.random_seed ?? null,
      horizonDays: run.simulation_horizon_days ?? null,
      workloadHash: run.workload_hash ?? null,
      createdAt: run.created_at ?? null,
      startedAt: run.started_at ?? null,
      completedAt: run.completed_at ?? null,
      scenarios: run.scenarios.flatMap((scenario) => {
        const name = normalizeScenario(scenario.scenario);
        return name ? [{
          scenarioResultId: scenario.scenario_result_id,
          scenario: name,
          status: normalizeStatus(scenario.status),
          rawStatus: scenario.status ?? null,
        }] : [];
      }),
      linkedForecast: run.linked_forecast ? {
        forecastRunId: run.linked_forecast.forecast_run_id,
        status: run.linked_forecast.status ?? null,
        startDate: run.linked_forecast.forecast_start_date ?? null,
        endDate: run.linked_forecast.forecast_end_date ?? null,
        inputHash: run.linked_forecast.input_dataset_hash ?? null,
      } : null,
    },

    /*
     * A stored simulation is linked to its forecast
     * in the database, but the complete frontend
     * Forecast contract is not yet exposed through
     * the API.
     */
    forecast: null,

    settings: {
      ...(run.random_seed != null
        ? {
            seed:
              run.random_seed,
          }
        : {}),
    },

    kpis: kpiResponse.status === "fulfilled" && kpiResponse.value ? buildKpis(kpiResponse.value) : [],

    costs: costResponse.status === "fulfilled" && costResponse.value ? buildCosts(costResponse.value) : [],

    costEvidence: costResponse.status === "fulfilled" && costResponse.value ? buildCostEvidence(costResponse.value) : [],

    recommendation: recommendationResponse.status === "fulfilled" && recommendationResponse.value ? buildRecommendation(recommendationResponse.value) : null,
    loadErrors,
  };
}

// ============================================================
// EXISTING FORECAST API
// ============================================================

export const forecastService = {
  options: async () => {
    const options =
      await simulationRequest<ForecastOptions>(
        "/forecast-options",
      );

    if (
      !options ||
      ![
        options.periods,
        options.products,
        options.regions,
      ].every(
        (values) =>
          Array.isArray(values) &&
          values.every(
            (value) =>
              typeof value === "string" &&
              value.length > 0,
          ),
      )
    ) {
      throw new Error(
        "Forecast filters unavailable. Please try again.",
      );
    }

    return options;
  },

  get: (filters: Filters) =>
    simulationRequest<Forecast | null>(
      `/forecasts?${new URLSearchParams({
        ...filters,
      })}`,
    ),
};

// ============================================================
// SIMULATION API
// ============================================================

export const simulationService = {
  latest:
    loadLatestComparison,

  /*
   * Do NOT pretend the latest stored simulation is
   * a newly executed comparison.
   *
   * The POST simulation execution endpoint still
   * needs to be implemented in FastAPI.
   */
  run: async (
    _forecast: Forecast,
    _settings: Settings,
  ): Promise<Comparison> => {
    throw new Error(
      "Running a new comparison from the frontend is not connected yet. The latest stored simulation results are available.",
    );
  },
};

// ============================================================
// EXISTING ANALYTICS / ASSUMPTION SERVICES
// ============================================================

export const analyticsService = {
  get: async (period?: Historical["period"]): Promise<Historical | null> => {
    // A cold validated Excel read can take longer than cached support requests.
    const data = await simulationRequest<Historical | null>(
      `/analytics${period ? `?${new URLSearchParams(period)}` : ""}`,
      120000,
    );
    if (!data) return null;
    const availability = (section: "monthly" | "regions" | "products") => ({
      ...data.availability[section],
      rawStatus: data.availability[section].status ?? null,
      status: normalizeStatus(data.availability[section].status),
    });
    return { ...data, availability: {
      monthly: availability("monthly"),
      regions: availability("regions"),
      products: availability("products"),
    } };
  },
};

export const assumptionsService = {
  get: async (simulationRunId: number): Promise<AssumptionsData | null> => {
    const data = await simulationRequest<AssumptionsData | null>(
      `/assumptions?${new URLSearchParams({ simulation_run_id: String(simulationRunId) })}`,
    );
    if (!data) return null;
    return {
      ...data,
      assumptions: data.assumptions.map((assumption) => ({
        ...assumption,
        value: assumption.value ?? null,
        applied: assumption.applied ?? null,
        readiness: normalizeStatus(assumption.readiness),
      })),
      costEvidence: {
        ...data.costEvidence,
        status: normalizeStatus(data.costEvidence.status),
      },
    };
  },
};

// ============================================================
// DECISION SUPPORT
// ============================================================

export const decisionSupportService = {
  get: async (
    comparison: Comparison,
  ) => {
    if (
      comparison.recommendation
    ) {
      return comparison.recommendation;
    }

    const response =
      await simulationRequest<RecommendationResponse>(
        `/simulation/runs/${encodeURIComponent(
          comparison.id,
        )}/recommendation`,
      );

    return buildRecommendation(
      response,
    );
  },
};
