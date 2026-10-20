import type { Comparison, Scenario } from "../types";
import { isAvailable } from "./format";
import { resourceUtilizationMetric } from "./comparisonEvidence";
import { scenarioMetric, scenarios, totalLogisticsCost } from "./logistics";

const requiredKpis = [
  { key: "cost", label: "Total logistics cost" },
  { key: "service", label: "OTIF" },
  { key: "leadTime", label: "Lead time" },
  { key: "stockoutOccurrence", label: "Stockout occurrence" },
  { key: "orderFulfillmentRate", label: "Order fulfillment rate" },
  { key: "productAvailability", label: "Product availability" },
  { key: "resourceUtilization", label: "Resource utilization" },
] as const;

function readyForScenario(
  comparison: Comparison,
  key: string,
  scenario: Scenario,
) {
  const metric =
    key === "cost"
      ? totalLogisticsCost(comparison, scenario)
      : key === "resourceUtilization"
        ? resourceUtilizationMetric(
            comparison.kpis.find((kpi) => kpi.key === key),
            scenario,
          )
        : scenarioMetric(
            comparison.kpis.find((kpi) => kpi.key === key),
            scenario,
          );
  return metric.status === "READY" && isAvailable(metric.amount);
}

export function scenarioEvidenceReadiness(comparison: Comparison) {
  const incomplete = requiredKpis.flatMap((kpi) =>
    scenarios
      .filter((scenario) => !readyForScenario(comparison, kpi.key, scenario))
      .map((scenario) => `${scenario} · ${kpi.label}`),
  );
  return { ready: incomplete.length === 0, incomplete };
}
