export type Scenario = "Centralized" | "Decentralized";
export type Model = "SARIMA" | "Exponential Smoothing";
export interface ConditionalAdvisory {
  schema: "SCENARIO_A_CONDITIONAL_ADVISORY_V1";
  forecast_package_id: string;
  forecast_sha256: string;
  scope: string;
  products: number;
  official: false;
  result: {
    Conditional_Cost_Comparison: {
      Status: string;
      Centralized_Full_TLC: number | null;
      Proposed_Decentralized_Full_TLC: number | null;
    };
    Conditional_Weighted_Evaluation: {
      evaluation_status: string;
      cost_evidence_scope: string;
      centralized_score: number | null;
      decentralized_score: number | null;
      scenarios: {
        scenario: string;
        items: {
          kpi_code: string;
          weight: number;
          raw_value: number | null;
          unit: string;
          normalized_score: number | null;
          weighted_contribution: number | null;
        }[];
      }[];
    };
    Decision_Evidence: {
      Conditional_Preference: {
        Status: string;
        Preferred_Scenario: string | null;
      };
      Applied_Assumptions: unknown;
      Sensitivity: unknown;
      Scoring_Sensitivity: unknown;
    };
  };
}
export interface Filters {
  period: string;
  product: string;
  region: string;
}
export interface Forecast {
  id: string;
  filters: Filters;
  demand: number;
  simulationDemand: number | null;
  products: number;
  simulationEligibleProducts: number | null;
  regions: number | null;
  selectedModel: Model | "Per-product selection";
  modelAssignmentCounts?: {
    products: number;
    selected: Record<string, number>;
    final: Record<string, number>;
    fallbacks: number;
  };
  productModels: { product: string; model: Model }[];
  methodology: {
    frequency: "weekly";
    forecastYear: number;
    demandBasis?: string;
    initialTrainingWeeks: number | null;
    validationHorizonWeeks: number | null;
    completedFolds: number | null;
    biasUnit: string;
    biasDefinition: string;
  };
  regionalAllocation?: {
    source: string;
    sha256: string;
    coveragePercent: number;
    unallocatedQuantity: number;
    disclosure: string;
  };
  horizon: number;
  provenance?: { artifact: string; sha256: string; packageId: string; selectionSha256: string; researchSelection: string; companyImplementationApproval: string; scope: string; modelDetails?: Record<string,string>[] };
  series: {
    period: string;
    historical?: number | null;
    forecast?: number | null;
  }[];
  historicalContext?: {
    status: "AVAILABLE" | "UNAVAILABLE";
    source: string;
    reason: string | null;
    start: string | null;
    end: string | null;
    productsWithRecords: number | null;
    cohortMatched?: boolean;
    weekConvention?: string;
    sourceRecordCount?: number;
    eligibleRecordCount?: number;
    totalQuantity?: number;
    forecastProducts: number;
  };
  performance: {
    model: Model;
    mae?: number | null;
    rmse?: number | null;
    mape?: number | null;
    bias?: number | null;
  }[];
}
export type DataStatus =
  "READY" | "PROVISIONAL" | "NOT_READY" | "LOADING" | "ERROR";
export type MetricValue = number | null | "NOT_READY";
export interface KPIEvidence {
  value: number | null;
  status: DataStatus;
  rawStatus: string | null;
  calculationBasis: string | null;
  notes: string | null;
}
export interface KPI {
  status?: DataStatus;
  code?: string;
  key: string;
  label: string;
  unit: "peso" | "percent" | "days" | "count";
  centralized: MetricValue;
  decentralized: MetricValue;
  direction: "lower" | "higher" | "range";
  benchmark?: number;
  upper?: number;
  evidence?: {
    Centralized: KPIEvidence | null;
    Decentralized: KPIEvidence | null;
  };
}
export interface Settings {
  replications?: number;
  seed?: number;
}
export interface Recommendation {
  status?: DataStatus;
  rawStatus: string | null;
  evaluationStatus?: string | null;
  scoringRuleVersion?: string | null;
  scoringBlockers?: string[];
  serviceComparisonStatus: DataStatus;
  rawServiceComparisonStatus: string | null;
  costComparisonStatus: DataStatus;
  rawCostComparisonStatus: string | null;
  serviceWinner: Scenario | null;
  costWinner: Scenario | null;
  scenario: Scenario | null;
  summary: string | null;
  tradeoff: string | null;
  rationale: string | null;
  basis: string[];
}
export interface StoredRunMetadata {
  simulationRunId: number;
  forecastRunId: number | null;
  status: DataStatus;
  rawStatus: string | null;
  seed: number | null;
  horizonDays: number | null;
  workloadHash: string | null;
  createdAt: string | null;
  startedAt: string | null;
  completedAt: string | null;
  scenarios: {
    scenarioResultId: number;
    scenario: Scenario;
    status: DataStatus;
    rawStatus: string | null;
  }[];
  linkedForecast: {
    forecastRunId: number;
    status: string | null;
    startDate: string | null;
    endDate: string | null;
    inputHash: string | null;
  } | null;
}
export interface CostEvidence {
  code: string;
  name: string;
  amount: number | null;
  currency: string | null;
  status: DataStatus;
  rawStatus: string | null;
  provisional: boolean | null;
  costBasis: string | null;
  blockerMessage: string | null;
  notes: string | null;
}
export interface Comparison {
  // Frontend request diagnostics, not backend analytical fields.
  loadErrors?: Partial<
    Record<"kpis" | "costs" | "recommendation" | "evaluation", string>
  >;
  id: string;
  createdAt: string | null;
  forecast: Forecast | null;
  storedRun?: StoredRunMetadata | null;
  settings: Settings;
  kpis: KPI[];
  costs: {
    name: string;
    Centralized: MetricValue;
    Decentralized: MetricValue;
  }[];
  recommendation: Recommendation | null;
  evaluation?: WeightedEvaluation | null;
  costEvidence?: {
    scenario: Scenario;
    status: DataStatus;
    rawStatus: string | null;
    costs: CostEvidence[];
  }[];
}
export type EvidenceScope =
  "STORED_RUN" | "CURRENT_CONFIGURATION" | "SUPPORTING_REFERENCE";
export type AssumptionGroup =
  | "STORED_RUN_PARAMETERS"
  | "NETWORK_CONFIGURATION"
  | "METHODOLOGY"
  | "COST_READINESS"
  | "UNRESOLVED_INPUTS";
export interface Assumption {
  id: string;
  parameter: string;
  value:
    | string
    | number
    | boolean
    | { min: number | null; max: number | null }
    | null;
  unit: string | null;
  scenario: Scenario | null;
  sourceId: string;
  rawStatus: string | null;
  readiness: DataStatus;
  applied: boolean | null;
  notes: string | null;
  group: AssumptionGroup;
}
export interface Historical {
  period: { from: string; to: string };
  scope: string;
  quantityBasis: string;
  regionField: string;
  categoryField: string;
  monthly: {
    period: string;
    sales: number;
    recordCount: number;
    sourceRecordCount: number;
  }[];
  regions: { name: string; units: number; recordCount: number }[];
  products: { name: string; units: number; recordCount: number }[];
  quality: {
    coveredPeriod: { from: string; to: string } | null;
    coveredMonths: number | null;
    expectedMonths: number;
    missingMonths: string[] | null;
    recordCount: number | null;
    sourceRecordCount: number | null;
    excludedRecordCount: number | null;
    totalUnits: number | null;
    missingRegionRows: number | null;
    intercoRows: number | null;
    unclassifiedCategoryRows: number | null;
    notes: string[];
  };
  availability: Record<
    "monthly" | "regions" | "products",
    {
      status: DataStatus;
      rawStatus?: string | null;
      reason: string | null;
    }
  >;
  sources: {
    name: string;
    periodFrom: string | null;
    periodTo: string | null;
    sourceRecordCount: number | null;
    eligibleRecordCount: number | null;
  }[];
}

export type SalesCategory = {
  group: string;
  status: "Verified" | "Provisional" | "Conflicting" | "Unclassified";
  labels: string[];
  basis?: string;
  salesLabels?: string[];
  masterLabels?: string[];
};

export interface ForecastOptions {
  productDisplay?: Record<string, {
    name: string | null;
    status: "Source name" | "Conflicting names" | "No source name";
  }>;
  salesCategories?: Record<string, SalesCategory>;
  localForecastContext?: boolean;
  periods: string[];
  products: string[];
  regions: string[];
  defaultForecast?: Forecast;
}
export interface User {
  id: string;
  name: string;
  email: string;
}
export interface DataSource {
  id: string;
  name: string;
  availability: string | null;
  evidenceScope: EvidenceScope | null;
  runBinding: boolean | null;
}
export interface AssumptionsData {
  context: { simulationRunId: number; forecastRunId: number | null };
  assumptions: Assumption[];
  sources: DataSource[];
  networks: {
    scenario: Scenario;
    flow: string | null;
    rawFlow: string | null;
    sourceId: string;
    evidenceScope: EvidenceScope;
    runBinding: boolean;
    hubs: string[];
    mappings: {
      region: string | null;
      hub: string | null;
      share: number | null;
      fallbackHub: string | null;
      rawStatus: string | null;
      notes: string | null;
      sourceId: string;
    }[];
    fallbackRules: string[];
  }[];
  costEvidence: {
    status: DataStatus;
    blockers: { scenario: Scenario | null; text: string }[];
    notes: { scenario: Scenario | null; text: string }[];
  };
}

export type EvidenceJSON =
  | null
  | boolean
  | number
  | string
  | EvidenceJSON[]
  | { [key: string]: EvidenceJSON };
export interface WeightedCriterion {
  code: string;
  weight: number | null;
  direction: string | null;
  normalizationStatus: string | null;
  normalizationMethod: string | null;
  normalizationParameters: Record<string, EvidenceJSON>;
  normalizationProvenance: string | null;
  benchmark: Record<string, EvidenceJSON> | null;
  benchmarkProvenance: string | null;
  provenance: string | null;
  notes: string | null;
}
export interface WeightedKPIEvaluation extends WeightedCriterion {
  rawValue: number | null;
  rawStatus: string | null;
  unit: string | null;
  normalizedScore: number | null;
  weightedContribution: number | null;
  benchmarkStatus: string | null;
  blocker: string | null;
  itemStatus: string | null;
  evidenceSource: string | null;
}
export interface WeightedScenarioEvaluation {
  scenario: Scenario;
  evaluationStatus: string | null;
  overallScore: number | null;
  items: WeightedKPIEvaluation[];
}
export interface WeightedBlocker {
  scenario: Scenario | null;
  code: string | null;
  reason: string | null;
}
export interface WeightedEvaluation {
  simulationRunId: number;
  evaluationId: number | null;
  scoringRuleVersion: string | null;
  scoringRuleHash: string | null;
  evaluationStatus: string | null;
  missingKPIPolicy: string | null;
  scoringRule: {
    status: string | null;
    provenance: string | null;
    notes: string | null;
    items: WeightedCriterion[];
  };
  scenarios: WeightedScenarioEvaluation[];
  centralizedScore: number | null;
  decentralizedScore: number | null;
  scoreDifference: number | null;
  blockers: string[];
  missingEvidence: WeightedBlocker[];
  normalizationBlockers: WeightedBlocker[];
  evidenceOrigin: string | null;
  createdAt: string | null;
  recommendationStatus: string | null;
  recommendedScenario: Scenario | null;
}
export interface ExploratoryDecision {
  assumption_status: string;
  assumption_version: string;
  input_revision_sha256: string;
  calculation_readiness: string;
  exploratory_paired_TLC_status: string;
  strict_operational_TLC_status: string;
  accepted_conditional_TLC_status: string;
  accepted_conditional_recommendation: string;
  physical: { demand_rows: number; demand_units: number; comparison_checks: number };
  costs: Record<string, { components: Record<string, number>; total_php: number | null; blockers: string[] }>;
  exploratory_scoring: {
    status: string;
    preference: string | null;
    scores: Record<string, number | null>;
    score_delta_D_minus_C: number | null;
    breakdown: Record<string, Record<string, {
      raw_value: number | null; normalized_score: number | null; weighted_contribution: number | null; weight: number;
    }>>;
  };
  criteria: { code: string; weight: number; unit: string }[];
  missing_inputs: string[];
  tradeoff: string;
  kpi_relationship: { interpretation: string; observed_complement: Record<string, boolean> };
}
