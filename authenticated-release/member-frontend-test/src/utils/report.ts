import type {
  Comparison,
  CostEvidence,
  DataStatus,
  KPI,
  Scenario,
} from "../types";
import { better, isAvailable } from "./format";
import { finalRecommendationReadiness } from "./recommendation";
import { totalLogisticsCost } from "./logistics";
import { resourceUtilizationMetric } from "./comparisonEvidence";
import { storedPeriod } from "./storedRun";

type Cell = string | number | boolean | null | undefined;
type Row = Cell[];
const scenarios: Scenario[] = ["Centralized", "Decentralized"];
const missing = "Not supplied";
const comparableKeys = new Set([
  "cost",
  "leadTime",
  "service",
  "stockoutOccurrence",
  "stockoutEventRate",
  "orderFulfillmentRate",
  "productAvailability",
]);

function readiness(statuses: (DataStatus | undefined)[]): DataStatus {
  if (statuses.some((status) => !status || status === "NOT_READY"))
    return "NOT_READY";
  if (statuses.includes("PROVISIONAL")) return "PROVISIONAL";
  return statuses.find((status) => status !== "READY") ?? "READY";
}

function metric(
  kpi: KPI | undefined,
  scenario: Scenario,
  comparison: Comparison,
  key = kpi?.key,
) {
  const evidence = kpi?.evidence?.[scenario];
  const rawValue = kpi?.evidence
    ? evidence?.value
    : scenario === "Centralized"
      ? kpi?.centralized
      : kpi?.decentralized;
  const guarded =
    key === "cost"
      ? totalLogisticsCost(comparison, scenario)
      : key === "resourceUtilization"
        ? resourceUtilizationMetric(kpi, scenario)
        : null;
  const guardedStatus: DataStatus | undefined =
    guarded?.status === "READY" && !isAvailable(guarded.amount)
      ? "NOT_READY"
      : guarded?.status;
  return {
    storedValue: isAvailable(rawValue) ? rawValue : null,
    value: guarded
      ? guarded.status === "READY" && isAvailable(guarded.amount)
        ? guarded.amount
        : null
      : isAvailable(rawValue)
        ? rawValue
        : null,
    status:
      guardedStatus ??
      (kpi?.evidence ? evidence?.status : kpi?.status) ??
      ("NOT_READY" as DataStatus),
    rawStatus: evidence?.rawStatus,
    basis: evidence?.calculationBasis,
    notes: evidence?.notes,
  };
}

function costStatus(cost?: CostEvidence): DataStatus {
  if (!cost) return "NOT_READY";
  if (cost.status !== "READY") return cost.status;
  if (!isAvailable(cost.amount)) return "NOT_READY";
  if (cost.provisional === true) return "PROVISIONAL";
  return cost.provisional === false && cost.currency === "PHP"
    ? "READY"
    : "NOT_READY";
}

const numeric = (value: unknown): number | null =>
  isAvailable(value) ? value : null;
const unit = (kpi: KPI) =>
  ({ peso: "PHP", percent: "%", days: "days", count: "count" })[kpi.unit];

/** Build only from stored comparison evidence; selected forecast views are never consulted. */
export function buildReport(comparison: Comparison): {
  filename: string;
  csv: string;
} {
  const run = comparison.storedRun;
  const forecast = run?.linkedForecast;
  const recommendation = comparison.recommendation;
  const costGroups = new Map<string, Partial<Record<Scenario, CostEvidence>>>();
  for (const scenario of comparison.costEvidence ?? []) {
    for (const cost of scenario.costs) {
      const group = costGroups.get(cost.code) ?? {};
      group[scenario.scenario] = cost;
      costGroups.set(cost.code, group);
    }
  }
  const tlc = comparison.kpis.find(
    (kpi) => kpi.code === "TOTAL_LOGISTICS_COST" || kpi.key === "cost",
  );
  const resource = comparison.kpis.find(
    (kpi) =>
      kpi.code === "RESOURCE_UTILIZATION" || kpi.key === "resourceUtilization",
  );
  const finalReadiness = finalRecommendationReadiness(comparison);
  const finalReady = finalReadiness.ready;
  const rows: Row[] = [
    ["MedTek DSS — Scenario comparison"],
    ["Data and Methodology"],
    ["Workload scope", "Saved results use their recorded forecast workload. Older runs are not recalculated from the current forecast."],
    ["Evidence interpretation", "Forecasts are estimates; simulation outcomes and assumed costs retain their recorded evidence and approval status."],
    ["RUN METADATA"],
    ["Field", "Stored value"],
    ["Simulation run ID", run?.simulationRunId],
    ["Linked forecast run ID", run?.forecastRunId],
    ["Linked forecast period", storedPeriod(run)],
    ["Linked forecast start date", forecast?.startDate],
    ["Linked forecast end date", forecast?.endDate],
    // These fields are not supplied by the current stored-run contract.
    ["Forecast year", missing],
    ["Forecast model", missing],
    ["Forecast frequency", missing],
    ["Forecast validation methodology", missing],
    ["Linked forecast status", forecast?.status],
    ["Linked forecast input hash", forecast?.inputHash],
    ["Simulation horizon (days)", run?.horizonDays],
    ["Seed", run?.seed],
    ["Workload hash", run?.workloadHash],
    ["Run readiness", run?.status],
    ["Run stored status", run?.rawStatus],
    ["Stored created timestamp", run?.createdAt],
    ["Stored started timestamp", run?.startedAt],
    ["Stored completed timestamp", run?.completedAt],
    ...scenarios.flatMap((scenario): Row[] => {
      const entry = run?.scenarios.find((entry) => entry.scenario === scenario);
      return [
        [`${scenario} result ID`, entry?.scenarioResultId],
        [`${scenario} readiness`, entry?.status],
        [`${scenario} stored status`, entry?.rawStatus],
      ];
    }),
    [],
    ["KPI COMPARISON"],
    [
      "KPI code",
      "KPI name",
      "Unit",
      "Centralized value",
      "Decentralized value",
      "Readiness",
      "Centralized status",
      "Decentralized status",
      "Centralized stored status",
      "Decentralized stored status",
      "Direction",
      "Benchmark",
      "Upper benchmark",
      "Better performer (per KPI only)",
      "Centralized definition",
      "Decentralized definition",
      "Centralized notes",
      "Decentralized notes",
    ],
    ...comparison.kpis.map((kpi): Row => {
      const central = metric(kpi, "Centralized", comparison);
      const decentral = metric(kpi, "Decentralized", comparison);
      const status = readiness([
        kpi.status ?? "READY",
        central.status,
        decentral.status,
      ]);
      const directionKnown =
        comparableKeys.has(kpi.key) || kpi.key === "resourceUtilization";
      const performer =
        status === "READY" &&
        comparableKeys.has(kpi.key) &&
        isAvailable(central.value) &&
        isAvailable(decentral.value) &&
        kpi.direction !== "range"
          ? better({
              ...kpi,
              centralized: central.value,
              decentralized: decentral.value,
              status,
            })
          : null;
      return [
        kpi.code,
        kpi.label,
        unit(kpi),
        central.value,
        decentral.value,
        status,
        central.status,
        decentral.status,
        central.rawStatus,
        decentral.rawStatus,
        directionKnown ? kpi.direction : null,
        numeric(kpi.benchmark),
        numeric(kpi.upper),
        performer,
        central.basis,
        decentral.basis,
        central.notes,
        decentral.notes,
      ];
    }),
    [],
    ["COST EVIDENCE"],
    [
      "Cost code",
      "Cost component",
      "Centralized value",
      "Decentralized value",
      "Readiness",
      "Centralized status",
      "Decentralized status",
      "Centralized stored status",
      "Decentralized stored status",
      "Centralized currency",
      "Decentralized currency",
      "Centralized provisional",
      "Decentralized provisional",
      "Centralized cost basis",
      "Decentralized cost basis",
      "Centralized blockers",
      "Decentralized blockers",
      "Centralized notes",
      "Decentralized notes",
    ],
    ...Array.from(costGroups, ([code, group]): Row => {
      const central = group.Centralized;
      const decentral = group.Decentralized;
      return [
        code,
        central?.name ?? decentral?.name,
        numeric(central?.amount),
        numeric(decentral?.amount),
        readiness([costStatus(central), costStatus(decentral)]),
        costStatus(central),
        costStatus(decentral),
        central?.rawStatus,
        decentral?.rawStatus,
        central?.currency,
        decentral?.currency,
        central?.provisional,
        decentral?.provisional,
        central?.costBasis,
        decentral?.costBasis,
        central?.blockerMessage,
        decentral?.blockerMessage,
        central?.notes,
        decentral?.notes,
      ];
    }),
    ...(!costGroups.size ? [["Cost evidence", missing]] : []),
    [],
    ["TLC / RESOURCE READINESS"],
    [
      "Metric code",
      "Metric name",
      "Scenario",
      "Readiness",
      "Stored KPI status",
      "Stored cost status",
      "Stored value",
      "Calculation basis",
      "Cost basis",
      "Blockers",
      "Notes",
      "Readiness explanation",
    ],
    ...scenarios.flatMap((scenario): Row[] => {
      const cost = costGroups.get("TOTAL_LOGISTICS_COST")?.[scenario];
      const total = metric(tlc, scenario, comparison, "cost");
      const utilization = metric(
        resource,
        scenario,
        comparison,
        "resourceUtilization",
      );
      const totalStatus = total.status;
      return [
        [
          "TOTAL_LOGISTICS_COST",
          "Total Logistics Cost",
          scenario,
          totalStatus,
          total.rawStatus,
          cost?.rawStatus,
          total.storedValue,
          total.basis,
          cost?.costBasis,
          cost?.blockerMessage,
          total.notes,
          totalStatus !== "READY"
            ? "Total Logistics Cost is not final. Incomplete or provisional components do not establish a cost winner."
            : missing,
        ],
        [
          "RESOURCE_UTILIZATION",
          "Resource Utilization",
          scenario,
          utilization.status,
          utilization.rawStatus,
          missing,
          utilization.storedValue,
          utilization.basis,
          missing,
          missing,
          utilization.notes,
          resourceUtilizationMetric(resource, scenario).reason ?? missing,
        ],
      ];
    }),
    [],
    ["WEIGHTED EVALUATION"],
    ["Field", "Backend value"],
    [
      "Evaluation status",
      comparison.evaluation?.evaluationStatus ?? "NOT_READY",
    ],
    ["Scoring rule version", comparison.evaluation?.scoringRuleVersion],
    ["Scoring rule hash", comparison.evaluation?.scoringRuleHash],
    ["Scoring rule provenance", comparison.evaluation?.scoringRule.provenance],
    ["Missing KPI policy", comparison.evaluation?.missingKPIPolicy],
    [
      "Centralized overall score",
      numeric(comparison.evaluation?.centralizedScore),
    ],
    [
      "Decentralized overall score",
      numeric(comparison.evaluation?.decentralizedScore),
    ],
    ["Score difference", numeric(comparison.evaluation?.scoreDifference)],
    ["Evaluation blockers", comparison.evaluation?.blockers.join(" | ")],
    [],
    ["WEIGHTED KPI ITEMS"],
    [
      "Scenario",
      "KPI code",
      "Raw value",
      "Raw status",
      "Weight",
      "Direction",
      "Normalization status",
      "Normalization method",
      "Normalization parameters",
      "Normalization provenance",
      "Normalized score",
      "Weighted contribution",
      "Benchmark status",
      "Benchmark provenance",
      "Blocker",
    ],
    ...(comparison.evaluation?.scenarios.flatMap((scenario) =>
      scenario.items.map((item): Row => [
        scenario.scenario,
        item.code,
        item.rawValue,
        item.rawStatus,
        item.weight,
        item.direction,
        item.normalizationStatus,
        item.normalizationMethod,
        JSON.stringify(item.normalizationParameters),
        item.normalizationProvenance,
        item.normalizedScore,
        item.weightedContribution,
        item.benchmarkStatus,
        item.benchmarkProvenance,
        item.blocker,
      ]),
    ) ?? []),
    [],
    ["RECOMMENDATION"],
    ["Field", "Stored value"],
    ["Recommendation status", recommendation?.status ?? "NOT_READY"],
    ["Final DSS recommendation readiness", finalReadiness.status],
    ["Final DSS recommendation blockers", finalReadiness.blockers.join(" | ")],
    ["Recommendation stored status", recommendation?.rawStatus],
    ["Scenario (stored; not a final decision)", recommendation?.scenario ?? ""],
    [
      "Service comparison status",
      recommendation?.serviceComparisonStatus ?? "NOT_READY",
    ],
    [
      "Service comparison stored status",
      recommendation?.rawServiceComparisonStatus,
    ],
    [
      "Cost comparison status",
      recommendation?.costComparisonStatus ?? "NOT_READY",
    ],
    ["Cost comparison stored status", recommendation?.rawCostComparisonStatus],
    ["Service winner (stored)", recommendation?.serviceWinner ?? ""],
    ["Cost winner (stored)", recommendation?.costWinner ?? ""],
    ["Summary", recommendation?.summary],
    ["Rationale", recommendation?.rationale],
    ...(recommendation?.basis.length
      ? recommendation.basis.map((basis): Row => ["Basis", basis])
      : [["Basis", missing]]),
    ["Tradeoff", recommendation?.tradeoff],
    ["Final recommendation", finalReady ? finalReadiness.scenario : ""],
    [
      "Recommendation availability",
      finalReady
        ? "Stored recommendation is available for management review."
        : "No final recommendation is available. Complete cost, KPI, and authoritative scoring/readiness evidence is required.",
    ],
    [
      "Decision support",
      "The DSS provides evidence for decision support. Final operational decisions remain with MedTek management.",
    ],
  ];
  const csv =
    "\uFEFF" +
    rows
      .map((row) =>
        row
          .map((cell) => `"${String(cell ?? missing).replaceAll('"', '""')}"`)
          .join(","),
      )
      .join("\r\n");
  const runId = run?.simulationRunId;
  const filename =
    runId !== undefined && Number.isSafeInteger(runId) && runId > 0
      ? `medtek_scenario_comparison_run_${runId}.csv`
      : "medtek_scenario_comparison.csv";
  return { filename, csv };
}

export function exportReport(comparison: Comparison) {
  const report = buildReport(comparison);
  const url = URL.createObjectURL(
    new Blob([report.csv], { type: "text/csv;charset=utf-8" }),
  );
  try {
    const link = document.createElement("a");
    link.href = url;
    link.download = report.filename;
    link.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}
