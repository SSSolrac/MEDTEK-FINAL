import { evidenceText } from "./displayLabels";
import type {
  Comparison,
  DataStatus,
  Forecast,
  KPI,
  MetricValue,
  Scenario,
} from "../types";
import { analyticalNumber, isAvailable } from "./format";

export const scenarios: Scenario[] = ["Centralized", "Decentralized"];
export const distributionPaths: Record<Scenario, string> = {
  Centralized: "Supplier → Manila → Customer",
  Decentralized: "Supplier → Distribution Hubs (Manila and Regional) → Customer",
};

// Presentation-only terminology; stored evidence and export fields stay intact.
export function simulationEvidenceText(text: string) {
  return evidenceText(text)
    .replace(
      /MONTHS_OF_EXPECTED_DEMAND/g,
      "months of forecasted-sales coverage",
    )
    .replace(
      /regional demand methodology/gi,
      "regional forecasted-sales allocation methodology",
    )
    .replace(/applicable demand/gi, "applicable fulfillment workload")
    .replace(/(Luzon|Visayas) demand/gi, "$1 fulfillment workload")
    .replace(/unmet demand/gi, "unfulfilled simulated quantity")
    .replace(/regional demand/gi, "regional forecasted sales")
    .replace(/forecast(?:ed)? demand/gi, "forecasted sales")
    .replace(/expected demand/gi, "expected forecasted sales")
    .replace(
      /logical customer demand events/gi,
      "logical simulated customer order events",
    )
    .replace(/customer demand events/gi, "simulated customer order events")
    .replace(/logical demand events/gi, "logical simulated order events")
    .replace(/original demand arrival/gi, "original simulated order arrival")
    .replace(/requested demand/gi, "requested simulated quantity");
}

export function fulfillmentWorkload(forecast: Forecast): string {
  if (forecast.simulationEligibleProducts === 0)
    return "Unavailable: no simulation-eligible products";
  return isAvailable(forecast.simulationDemand)
    ? `${analyticalNumber(forecast.simulationDemand)} units`
    : "Not available";
}

export function runState(
  rawStatus?: string | null,
  completedAt?: string | null,
) {
  const status = rawStatus?.trim().toUpperCase() ?? "";
  if (/^(FAILED|ERROR|ABORTED)/.test(status)) return "Failed";
  if (/^(RUNNING|IN_PROGRESS|STARTED)/.test(status)) return "Running";
  if (/^NOT_READY/.test(status) || !status) return "Unavailable";
  if (/^(COMPLETED|COMPLETE|SUCCEEDED)/.test(status)) return "Completed";
  if (/^READY/.test(status)) return completedAt ? "Completed" : "Ready";
  return "Unavailable";
}

export function scenarioMetric(
  kpi: KPI | undefined,
  scenario: Scenario,
): {
  amount: MetricValue;
  status?: DataStatus;
  notes: string | null;
} {
  if (!kpi) return { amount: null, status: "NOT_READY", notes: null };
  const evidence = kpi.evidence?.[scenario];
  if (kpi.evidence)
    return {
      amount: evidence?.value ?? null,
      status: evidence?.status ?? "NOT_READY",
      notes: evidence?.notes ?? null,
    };
  return {
    amount: scenario === "Centralized" ? kpi.centralized : kpi.decentralized,
    status: kpi.status,
    notes: null,
  };
}

export function totalLogisticsCost(comparison: Comparison, scenario: Scenario) {
  const kpi = comparison.kpis.find((k) => k.key === "cost");
  const record = comparison.costEvidence
    ?.find((s) => s.scenario === scenario)
    ?.costs.find((cost) => cost.code === "TOTAL_LOGISTICS_COST");
  const metric = scenarioMetric(kpi, scenario);
  const reason =
    record?.blockerMessage ||
    metric.notes ||
    record?.notes ||
    "Awaiting required cost data.";
  // A provisional/incomplete cost record cannot be made final by a KPI total.
  if (
    record &&
    (record.status !== "READY" ||
      record.provisional !== false ||
      record.currency !== "PHP")
  )
    return {
      amount: null,
      status:
        record.status === "PROVISIONAL"
          ? ("PROVISIONAL" as const)
          : ("NOT_READY" as const),
      reason,
    };
  if ((!kpi || (kpi.evidence && !kpi.evidence[scenario])) && record)
    return { amount: record.amount, status: record.status, reason };
  return {
    amount: metric.amount,
    status: metric.status ?? "NOT_READY",
    reason,
  };
}

export function costComponents(comparison: Comparison) {
  const excluded = new Set([
    "TOTAL_LOGISTICS_COST",
    "KNOWN_PROVISIONAL_SUBTOTAL",
    "REPLENISHMENT_TRANSPORT",
  ]);
  const evidence = comparison.costEvidence ?? [];
  const codes = [
    ...new Set(evidence.flatMap((s) => s.costs.map((cost) => cost.code))),
  ];
  return codes
    .filter((code) => !excluded.has(code))
    .flatMap((code) => {
      const records = scenarios.map((scenario) =>
        evidence
          .find((s) => s.scenario === scenario)
          ?.costs.find((c) => c.code === code),
      );
      const valid = records.map((record) =>
        record?.status === "READY" &&
        record.provisional === false &&
        record.currency === "PHP" &&
        isAvailable(record.amount)
          ? record.amount
          : null,
      );
      if (valid.every((amount) => amount === null)) return [];
      return [
        {
          code,
          name: records.find(Boolean)!.name,
          Centralized: valid[0],
          Decentralized: valid[1],
        },
      ];
    });
}
