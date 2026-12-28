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
  WeightedEvaluation,
  WeightedCriterion,
  WeightedKPIEvaluation,
  EvidenceJSON,
  ExploratoryDecision,
} from "../types";
import { request, SESSION_EXPIRED } from "./http";
import { validateResearchAdvisory } from "./researchValidation";

const env = (
  import.meta as ImportMeta & {
    env: Record<string, string>;
  }
).env;

const simulationApiUrl = (env.VITE_SIMULATION_API_URL || "/api").replace(
  /\/$/,
  "",
);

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
  recommendation_summary?: string | null;
  evaluation_status?: string | null;
  scoring_rule_version?: string | null;
  scoring_blockers?: string[];
  rationale: string | null;
  tradeoff?: string | null;
  basis?: string[] | null;
}

export interface ResearchKpiItem {
  kpi_code: string;
  raw_value: number;
  unit: string;
  weight: number;
  weighted_contribution: number;
  normalized_score?: number;
}

export interface ResearchAdvisoryResponse {
  advisory_id: string;
  central_random_seed?: number;
  random_seed?: number;
  input_tables_artifact?: string;
  demand_sha256?: string;
  research_sensitivity_sha256?: string;
  official: false;
  forecast_package_id: string;
  scope: string;
  products: number;
  executed_demand_quantity: number;
  forecast_sha256: string;
  input_tables_sha256: string;
  evaluation_status: "READY";
  evaluation_scope: "RESEARCH_SCENARIO_ONLY";
  official_approval_status: "NOT_GRANTED";
  final_recommendation: {
    status: "READY";
    distribution_model: "CENTRALIZED" | "DECENTRALIZED";
    basis: string;
  };
  weighted_scores: { centralized: number; decentralized: number };
  scenario_evidence: Record<
    "CENTRALIZED" | "DECENTRALIZED",
    { items: ResearchKpiItem[]; overall_score: number }
  >;
  result: {
    Strict_Operational_TLC_Status?: string;
    Final_Operating_Recommendation_Status?: string;
    Strict_Weighted_Evaluation?: { evaluation_status: string; evaluation_blockers: unknown[] };
    Conditional_Cost_Comparison: {
      Centralized_Full_TLC: number;
      Proposed_Decentralized_Full_TLC: number;
      Incremental_Decentralized_Minus_Centralized_PHP: number;
      Currency: string;
      Cost_Boundary: string;
    };
    Conditional_Weighted_Evaluation: {
      scoring_rule: {
        items: Array<{
          kpi_code: string;
          weight: number;
          normalization_parameters: Record<string, number>;
        }>;
      };
      scenarios: Array<{
        scenario_id_aliases?: unknown;
        items: ResearchKpiItem[];
        overall_score: number;
      }>;
    };
    Decision_Evidence: {
      Conditional_Seven_KPI_Evidence: Array<{ items: ResearchKpiItem[] }>;
      Weights_Percent: Record<string, number>;
      Applied_Assumptions: Record<string, unknown>;
      Recommendation_Explanation: string;
      Order_Diagnostics?: Record<
        string,
        {
          Stockout_Logical_Count: number;
          Stockout_Logical_Rate: number;
          Raw_Stockout_Logical_Rate?: number;
          Tolerance_Adjusted_Stockout_Count?: number;
          Stockout_Logical_Rate_Tolerance?: number;
          Logical_Order_Denominator: number;
        }
      >;
    };
    Scenario_Costs: Record<
      string,
      Array<{
        Conditional_Total_Logistics_Cost: number;
        Conditional_Cost_Components: Record<string, number>;
        Conditional_Cost_Detail_Count: number;
        Simulation_Horizon_Days?: number;
      }>
    >;
    research_model_scope: Record<string, unknown>;
  };
  research_sensitivity?: {
    evidence_scope: string;
    one_at_a_time: Array<{
      name: string;
      costs: Record<string, number>;
      score: { centralized: number; decentralized: number; winner: string };
    }>;
    fixed_1_2_3_team_per_hub_capacity_sensitivity?: Record<string, Record<string, {
      teams_per_hub: number; network_utilization_percent: number; capacity_valid: boolean;
    }>>;
    independent_transport_reconciliation?: Record<string, { counts: Record<string, number> }>;
    joint_assumption_corners: Array<{
      assumptions?: Record<string, number>;
      centralized_TLC_php: number;
      decentralized_TLC_php: number;
      score: { centralized: number; decentralized: number; winner: string };
    }>;
  };
}

export interface ResearchAdvisorySummary {
  official: false;
  evaluation_status: "READY";
  evaluation_scope: "RESEARCH_SCENARIO_ONLY";
  official_approval_status: "NOT_GRANTED";
  products: number;
  scenario_count: number;
  final_recommendation: {
    status: "READY";
    distribution_model: "CENTRALIZED" | "DECENTRALIZED";
    basis: string;
  };
}

export interface EvaluationCriterionResponse {
  kpi_code: string;
  weight: number | null;
  direction: string | null;
  normalization_status: string | null;
  normalization_method: string | null;
  normalization_parameters?: Record<string, EvidenceJSON>;
  normalization_provenance?: string | null;
  benchmark?: Record<string, EvidenceJSON> | null;
  benchmark_provenance?: string | null;
  provenance?: string | null;
  notes?: string | null;
}
export interface EvaluationKPIResponse extends EvaluationCriterionResponse {
  raw_value: number | null;
  raw_status: string | null;
  unit: string | null;
  normalized_score: number | null;
  weighted_contribution: number | null;
  benchmark_status: string | null;
  blocker: string | null;
  evaluation_item_status: string | null;
  evidence_source: string | null;
}
export interface EvaluationResponse {
  simulation_run_id: number;
  evaluation_id?: number | null;
  evaluation_status: string;
  scoring_rule_version: string | null;
  scoring_rule_sha256?: string | null;
  scoring_rule?: {
    status?: string | null;
    provenance?: string | null;
    notes?: string | null;
    items?: EvaluationCriterionResponse[];
  };
  missing_kpi_policy?: string | null;
  scenarios?: {
    scenario: string;
    evaluation_status: string | null;
    overall_score: number | null;
    items: EvaluationKPIResponse[];
  }[];
  centralized_score: number | null;
  decentralized_score: number | null;
  score_difference: number | null;
  evaluation_blockers?: string[];
  missing_evidence?: { scenario: string; kpi_code: string; reason: string }[];
  normalization_blockers?: {
    scenario: string;
    kpi_code: string;
    reason: string;
  }[];
  evidence_origin?: string | null;
  created_at?: string | null;
  recommendation_status?: string | null;
  recommended_scenario?: string | null;
}

const evaluationNumber = (input: unknown): number | null =>
  typeof input === "number" && Number.isFinite(input) ? input : null;
const evaluationCriterion = (
  row: EvaluationCriterionResponse,
): WeightedCriterion => ({
  code: row.kpi_code,
  weight: evaluationNumber(row.weight),
  direction: row.direction ?? null,
  normalizationStatus: row.normalization_status ?? null,
  normalizationMethod: row.normalization_method ?? null,
  normalizationParameters: row.normalization_parameters ?? {},
  normalizationProvenance: row.normalization_provenance ?? null,
  benchmark: row.benchmark ?? null,
  benchmarkProvenance: row.benchmark_provenance ?? null,
  provenance: row.provenance ?? null,
  notes: row.notes ?? null,
});
export function buildEvaluation(
  response: EvaluationResponse,
): WeightedEvaluation {
  const blockers = (rows: EvaluationResponse["missing_evidence"]) =>
    (rows ?? []).map((row) => ({
      scenario: normalizeScenario(row.scenario),
      code: row.kpi_code ?? null,
      reason: row.reason ?? null,
    }));
  return {
    simulationRunId: response.simulation_run_id,
    evaluationId: evaluationNumber(response.evaluation_id),
    evaluationStatus: response.evaluation_status ?? null,
    scoringRuleVersion: response.scoring_rule_version ?? null,
    scoringRuleHash: response.scoring_rule_sha256 ?? null,
    missingKPIPolicy: response.missing_kpi_policy ?? null,
    scoringRule: {
      status: response.scoring_rule?.status ?? null,
      provenance: response.scoring_rule?.provenance ?? null,
      notes: response.scoring_rule?.notes ?? null,
      items: (response.scoring_rule?.items ?? []).map(evaluationCriterion),
    },
    scenarios: (response.scenarios ?? []).flatMap((row) => {
      const scenario = normalizeScenario(row.scenario);
      return scenario
        ? [
            {
              scenario,
              evaluationStatus: row.evaluation_status ?? null,
              overallScore: evaluationNumber(row.overall_score),
              items: (row.items ?? []).map((item): WeightedKPIEvaluation => ({
                ...evaluationCriterion(item),
                rawValue: evaluationNumber(item.raw_value),
                rawStatus: item.raw_status ?? null,
                unit: item.unit ?? null,
                normalizedScore: evaluationNumber(item.normalized_score),
                weightedContribution: evaluationNumber(
                  item.weighted_contribution,
                ),
                benchmarkStatus: item.benchmark_status ?? null,
                blocker: item.blocker ?? null,
                itemStatus: item.evaluation_item_status ?? null,
                evidenceSource: item.evidence_source ?? null,
              })),
            },
          ]
        : [];
    }),
    centralizedScore: evaluationNumber(response.centralized_score),
    decentralizedScore: evaluationNumber(response.decentralized_score),
    scoreDifference: evaluationNumber(response.score_difference),
    blockers: response.evaluation_blockers ?? [],
    missingEvidence: blockers(response.missing_evidence),
    normalizationBlockers: blockers(response.normalization_blockers),
    evidenceOrigin: response.evidence_origin ?? null,
    createdAt: response.created_at ?? null,
    recommendationStatus: response.recommendation_status ?? null,
    recommendedScenario: normalizeScenario(response.recommended_scenario),
  };
}

// ============================================================
// SIMULATION HTTP
// ============================================================

const inFlightSimulationRequests = new Map<string, Promise<unknown>>();
const simulationResponseCache = new Map<
  string,
  { expiresAt: number; value: unknown }
>();
const SIMULATION_CACHE_TTL_MS = 60_000;
const SIMULATION_CACHE_MAX_ENTRIES = 96;
let simulationCacheGeneration = 0;

export function clearSimulationResponseCache() {
  simulationCacheGeneration += 1;
  simulationResponseCache.clear();
  inFlightSimulationRequests.clear();
}

function cachedSimulationResponse<T>(path: string):
  | { hit: true; value: T }
  | { hit: false } {
  const entry = simulationResponseCache.get(path);
  if (!entry) return { hit: false };
  if (entry.expiresAt <= Date.now()) {
    simulationResponseCache.delete(path);
    return { hit: false };
  }
  // Refresh insertion order so the bounded map behaves as an LRU.
  simulationResponseCache.delete(path);
  simulationResponseCache.set(path, entry);
  return { hit: true, value: entry.value as T };
}

function cacheSimulationResponse(path: string, value: unknown) {
  simulationResponseCache.delete(path);
  simulationResponseCache.set(path, {
    expiresAt: Date.now() + SIMULATION_CACHE_TTL_MS,
    value,
  });
  while (simulationResponseCache.size > SIMULATION_CACHE_MAX_ENTRIES) {
    const oldest = simulationResponseCache.keys().next().value;
    if (oldest === undefined) break;
    simulationResponseCache.delete(oldest);
  }
}

async function simulationRequest<T>(
  path: string,
  timeoutMs = 30000,
): Promise<T> {
  const cached = cachedSimulationResponse<T>(path);
  if (cached.hit) return cached.value;
  const existing = inFlightSimulationRequests.get(path);
  if (existing) return existing as Promise<T>;
  const cacheGeneration = simulationCacheGeneration;

  const request = (async (): Promise<T> => {
    let response: Response;

    try {
      response = await fetch(`${simulationApiUrl}${path}`, {
        method: "GET",
        credentials: "include",
        headers: {
          Accept: "application/json",
        },
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch {
      throw new Error(
        "Could not reach the MedTek service. Try again.",
      );
    }

    const isJson = response.headers
      .get("content-type")
      ?.includes("application/json");

    if (!isJson) {
      throw new Error("Unable to read the simulation server response.");
    }

    const data = await response.json();

    if (!response.ok) {
      if (response.status === 401) {
        clearSimulationResponseCache();
        window.dispatchEvent(new Event(SESSION_EXPIRED));
        throw new Error("Your session has expired. Please sign in again.");
      }
      const detail = data && typeof data === "object" ? data.detail : undefined;
      const message =
        typeof detail === "string"
          ? detail
          : detail &&
              typeof detail === "object" &&
              "message" in detail &&
              typeof detail.message === "string"
            ? detail.message
            : "Simulation request failed.";

      throw new Error(message);
    }

    if (cacheGeneration === simulationCacheGeneration)
      cacheSimulationResponse(path, data);
    return data as T;
  })();

  inFlightSimulationRequests.set(path, request);
  try {
    return await request;
  } finally {
    if (inFlightSimulationRequests.get(path) === request)
      inFlightSimulationRequests.delete(path);
  }
}

// ============================================================
// NORMALIZATION
// ============================================================

function normalizeStatus(status?: string | null): DataStatus {
  const normalized = (status || "").trim().toUpperCase();

  if (normalized.startsWith("NOT_READY")) {
    return "NOT_READY";
  }

  if (
    normalized.startsWith("PROVISIONAL") ||
    normalized.startsWith("READY_PROVISIONAL")
  ) {
    return "PROVISIONAL";
  }

  if (normalized === "READY" || normalized.startsWith("READY_")) {
    return "READY";
  }

  return "NOT_READY";
}

function normalizeScenario(value?: string | null): Scenario | null {
  const normalized = (value || "").trim().toUpperCase();

  if (normalized === "CENTRALIZED") {
    return "Centralized";
  }

  if (normalized === "DECENTRALIZED") {
    return "Decentralized";
  }

  return null;
}

function metricValue(value: number | null, status: string): MetricValue {
  const normalized = normalizeStatus(status);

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
  if (normalizeStatus(status) !== "READY" || provisional) {
    return "NOT_READY";
  }

  return value;
}

function kpiUnit(unit: string): KPI["unit"] {
  const normalized = (unit || "").trim().toUpperCase();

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

function kpiDirection(code: string): KPI["direction"] {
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

function frontendKpiKey(code: string): string {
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
        .replace(/_([a-z])/g, (_, letter) => letter.toUpperCase());
  }
}

// ============================================================
// KPI ADAPTER
// ============================================================

function buildKpis(response: KPIResponse): KPI[] {
  const centralized = response.scenarios.find(
    (scenario) => scenario.scenario.toUpperCase() === "CENTRALIZED",
  );

  const decentralized = response.scenarios.find(
    (scenario) => scenario.scenario.toUpperCase() === "DECENTRALIZED",
  );

  const centralizedMap = new Map(
    (centralized?.kpis ?? []).map((kpi) => [kpi.code, kpi]),
  );

  const decentralizedMap = new Map(
    (decentralized?.kpis ?? []).map((kpi) => [kpi.code, kpi]),
  );

  const codes = Array.from(
    new Set([...centralizedMap.keys(), ...decentralizedMap.keys()]),
  );

  return codes.map((code) => {
    const central = centralizedMap.get(code);

    const decentral = decentralizedMap.get(code);

    const source = central || decentral;

    if (!source) {
      throw new Error(`KPI definition unavailable: ${code}`);
    }

    const centralStatus = central?.status || "NOT_READY";

    const decentralizedStatus = decentral?.status || "NOT_READY";

    const normalizedCentral = normalizeStatus(centralStatus);
    const normalizedDecentral = normalizeStatus(decentralizedStatus);
    const overallStatus: DataStatus =
      normalizedCentral === "NOT_READY" || normalizedDecentral === "NOT_READY"
        ? "NOT_READY"
        : normalizedCentral === "PROVISIONAL" ||
            normalizedDecentral === "PROVISIONAL"
          ? "PROVISIONAL"
          : "READY";

    return {
      code,
      key: frontendKpiKey(code),
      label: source.name,
      unit: kpiUnit(source.unit),
      centralized: metricValue(central?.value ?? null, centralStatus),
      decentralized: metricValue(decentral?.value ?? null, decentralizedStatus),
      status: overallStatus,
      direction: kpiDirection(code),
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
  return kpi
    ? {
        value: kpi.value ?? null,
        status: normalizeStatus(kpi.status),
        rawStatus: kpi.status ?? null,
        calculationBasis: kpi.calculation_basis ?? null,
        notes: kpi.notes ?? null,
      }
    : null;
}

// ============================================================
// COST ADAPTER
// ============================================================

function buildCosts(response: CostResponse): Comparison["costs"] {
  const centralized = response.scenarios.find(
    (scenario) => scenario.scenario.toUpperCase() === "CENTRALIZED",
  );

  const decentralized = response.scenarios.find(
    (scenario) => scenario.scenario.toUpperCase() === "DECENTRALIZED",
  );

  const centralMap = new Map(
    (centralized?.costs ?? []).map((cost) => [cost.code, cost]),
  );

  const decentralMap = new Map(
    (decentralized?.costs ?? []).map((cost) => [cost.code, cost]),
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
    .filter((code) => centralMap.has(code) || decentralMap.has(code))
    .map((code) => {
      const central = centralMap.get(code);

      const decentral = decentralMap.get(code);

      const source = central || decentral;

      if (!source) {
        throw new Error(`Cost definition unavailable: ${code}`);
      }

      return {
        name: source.name,

        Centralized: costMetricValue(
          central?.amount ?? null,
          central?.status || "NOT_READY",
          central?.provisional,
        ),

        Decentralized: costMetricValue(
          decentral?.amount ?? null,
          decentral?.status || "NOT_READY",
          decentral?.provisional,
        ),
      };
    });
}

function buildCostEvidence(
  response: CostResponse,
): NonNullable<Comparison["costEvidence"]> {
  return response.scenarios.flatMap((scenario) => {
    const name = normalizeScenario(scenario.scenario);
    if (!name) return [];
    return [
      {
        scenario: name,
        status: normalizeStatus(scenario.status),
        rawStatus: scenario.status ?? null,
        costs: scenario.costs.map((cost) => ({
          code: cost.code,
          name: cost.name,
          amount: cost.amount ?? null,
          currency: cost.currency ?? null,
          status:
            normalizeStatus(cost.status) === "READY" && cost.provisional
              ? ("PROVISIONAL" as const)
              : normalizeStatus(cost.status),
          rawStatus: cost.status ?? null,
          provisional: cost.provisional ?? null,
          costBasis: cost.cost_basis ?? null,
          blockerMessage: cost.blocker_message ?? null,
          notes: cost.notes ?? null,
        })),
      },
    ];
  });
}

// ============================================================
// RECOMMENDATION ADAPTER
// ============================================================

function buildRecommendation(response: RecommendationResponse): Recommendation {
  return {
    status: normalizeStatus(response.status),
    rawStatus: response.status ?? null,
    evaluationStatus: response.evaluation_status ?? null,
    scoringRuleVersion: response.scoring_rule_version ?? null,
    scoringBlockers: response.scoring_blockers ?? [],
    serviceComparisonStatus: normalizeStatus(
      response.service_comparison_status,
    ),
    rawServiceComparisonStatus: response.service_comparison_status ?? null,
    costComparisonStatus: normalizeStatus(response.cost_comparison_status),
    rawCostComparisonStatus: response.cost_comparison_status ?? null,
    serviceWinner: normalizeScenario(response.service_winner),
    costWinner: normalizeScenario(response.cost_winner),

    scenario: normalizeScenario(response.recommended_scenario),

    summary: response.recommendation_summary ?? response.summary ?? null,
    tradeoff: response.tradeoff ?? null,
    rationale: response.rationale ?? null,
    basis: response.basis ?? [],
  };
}

// ============================================================
// BUILD FRONTEND COMPARISON
// ============================================================

async function loadLatestComparison(): Promise<Comparison | null> {
  const run = await simulationRequest<SimulationRunResponse>(
    "/simulation/runs/latest",
  );

  if (!run) {
    return null;
  }

  const id = run.simulation_run_id;

  const [
    kpiResponse,
    costResponse,
    recommendationResponse,
    evaluationResponse,
  ] = await Promise.allSettled([
    simulationRequest<KPIResponse>(`/simulation/runs/${id}/kpis`),

    simulationRequest<CostResponse>(`/simulation/runs/${id}/costs`),

    simulationRequest<RecommendationResponse>(
      `/simulation/runs/${id}/recommendation`,
    ),
    simulationService.evaluation(id),
  ]);

  const loadErrors: NonNullable<Comparison["loadErrors"]> = {};
  for (const [key, result] of [
    ["kpis", kpiResponse],
    ["costs", costResponse],
    ["recommendation", recommendationResponse],
    ["evaluation", evaluationResponse],
  ] as const) {
    if (result.status === "rejected")
      loadErrors[key] =
        result.reason instanceof Error
          ? result.reason.message
          : "Unable to load evidence.";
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
        return name
          ? [
              {
                scenarioResultId: scenario.scenario_result_id,
                scenario: name,
                status: normalizeStatus(scenario.status),
                rawStatus: scenario.status ?? null,
              },
            ]
          : [];
      }),
      linkedForecast: run.linked_forecast
        ? {
            forecastRunId: run.linked_forecast.forecast_run_id,
            status: run.linked_forecast.status ?? null,
            startDate: run.linked_forecast.forecast_start_date ?? null,
            endDate: run.linked_forecast.forecast_end_date ?? null,
            inputHash: run.linked_forecast.input_dataset_hash ?? null,
          }
        : null,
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
            seed: run.random_seed,
          }
        : {}),
    },

    kpis:
      kpiResponse.status === "fulfilled" && kpiResponse.value
        ? buildKpis(kpiResponse.value)
        : [],

    costs:
      costResponse.status === "fulfilled" && costResponse.value
        ? buildCosts(costResponse.value)
        : [],

    costEvidence:
      costResponse.status === "fulfilled" && costResponse.value
        ? buildCostEvidence(costResponse.value)
        : [],

    recommendation:
      recommendationResponse.status === "fulfilled" &&
      recommendationResponse.value
        ? buildRecommendation(recommendationResponse.value)
        : null,
    evaluation:
      evaluationResponse.status === "fulfilled"
        ? evaluationResponse.value
        : null,
    loadErrors,
  };
}

// ============================================================
// EXISTING FORECAST API
// ============================================================

export const forecastService = {
  options: async (includeDefaultForecast = false) => {
    const options =
      await simulationRequest<ForecastOptions>(
        `/forecast-options${includeDefaultForecast ? "?include_default_forecast=true" : ""}`,
      );

    if (
      !options ||
      ![options.periods, options.products, options.regions].every(
        (values) =>
          Array.isArray(values) &&
          values.every(
            (value) => typeof value === "string" && value.length > 0,
          ),
      )
    ) {
      throw new Error("Forecast filters unavailable. Please try again.");
    }

    return options;
  },

  get: (filters: Filters, includeHistory = false) =>
    simulationRequest<Forecast | null>(
      `/forecasts?${new URLSearchParams({
        ...filters,
        ...(includeHistory ? { include_history: "true" } : {}),
      })}`,
    ),
};

// ============================================================
// SIMULATION API
// ============================================================

export const simulationService = {
  advisorySummary: async (): Promise<ResearchAdvisorySummary> => {
    const response = await simulationRequest<ResearchAdvisorySummary>(
      "/simulation/capstone/advisory-summary",
      90000,
    );
    if (
      response.official !== false ||
      response.evaluation_status !== "READY" ||
      response.evaluation_scope !== "RESEARCH_SCENARIO_ONLY" ||
      response.official_approval_status !== "NOT_GRANTED" ||
      !["CENTRALIZED", "DECENTRALIZED"].includes(
        response.final_recommendation?.distribution_model,
      ) ||
      !Number.isFinite(response.products) ||
      !Number.isFinite(response.scenario_count)
    ) {
      throw new Error("The saved recommendation summary is unavailable.");
    }
    return response;
  },
  advisory: async (): Promise<ResearchAdvisoryResponse> => {
    const response = await simulationRequest<ResearchAdvisoryResponse>(
      "/simulation/capstone/advisory",
      90000, // First read authenticates a large immutable evidence blob.
    );
    return validateResearchAdvisory(response);
  },
  evaluation: async (id: number): Promise<WeightedEvaluation> => {
    const response = await simulationRequest<EvaluationResponse | null>(
      `/simulation/runs/${encodeURIComponent(String(id))}/evaluation`,
    );
    if (!response || response.simulation_run_id !== id)
      throw new Error(
        "Weighted evaluation is not available for this simulation run.",
      );
    return buildEvaluation(response);
  },
  latest: loadLatestComparison,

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
    return {
      ...data,
      availability: {
        monthly: availability("monthly"),
        regions: availability("regions"),
        products: availability("products"),
      },
    };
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
  latest: async (): Promise<AssumptionsData | null> => {
    const run = await simulationRequest<{ simulation_run_id: number }>(
      "/simulation/runs/latest",
    );
    if (!Number.isSafeInteger(run.simulation_run_id) || run.simulation_run_id < 1)
      throw new Error("No completed simulation run is available.");
    return assumptionsService.get(run.simulation_run_id);
  },
};

// ============================================================
// DECISION SUPPORT
// ============================================================

export const decisionSupportService = {
  conditionalAdvisory: () =>
    simulationRequest<import("../types").ConditionalAdvisory | null>(
      "/simulation/capstone/advisory",
    ),
  exploratory: () =>
    simulationRequest<ExploratoryDecision>("/simulation/exploratory-decision"),
  get: async (comparison: Comparison) => {
    if (comparison.recommendation) {
      return comparison.recommendation;
    }

    const response = await simulationRequest<RecommendationResponse>(
      `/simulation/runs/${encodeURIComponent(comparison.id)}/recommendation`,
    );

    return buildRecommendation(response);
  },
};
