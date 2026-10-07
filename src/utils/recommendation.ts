import type { Comparison, Recommendation } from "../types";
import { isAvailable } from "./format";
import { scenarioMetric, scenarios, totalLogisticsCost } from "./logistics";

// Manuscript criteria supplied by the user. These are display references,
// not a frontend scoring algorithm or a claim about backend-applied weights.
export const manuscriptWeights = [
  { key: "cost", label: "Total Logistics Cost", weight: 30 },
  { key: "service", label: "Delivery Service Level", weight: 20 },
  { key: "leadTime", label: "Delivery Lead Time", weight: 15 },
  { key: "orderFulfillmentRate", label: "Order Fulfillment Rate", weight: 15 },
  { key: "productAvailability", label: "Product Availability", weight: 10 },
  { key: "stockoutEventRate", label: "Stockout Rate", weight: 5 },
  { key: "resourceUtilization", label: "Resource Utilization", weight: 5 },
];

export function backendRecommendationState(rec?: Recommendation | null) {
  if (
    !rec ||
    rec.costComparisonStatus !== "READY" ||
    rec.serviceComparisonStatus !== "READY"
  )
    return "Not Ready / Insufficient Evidence";
  if (rec.status === "READY" && rec.scenario)
    return `${rec.scenario} Recommended`;
  if ((rec.status === "READY" || rec.status === "PROVISIONAL") && !rec.scenario)
    return "Comparable / Inconclusive";
  return "Not Ready / Insufficient Evidence";
}

export function recommendationBlockers(
  comparison: Comparison,
  rec?: Recommendation | null,
) {
  const blockers: string[] = Object.entries(comparison.loadErrors ?? {}).map(
    ([resource, error]) => `${resource} request: ${error}`,
  );
  if (!rec) blockers.push("Recommendation evidence is not available.");
  else {
    if (
      rec.status !== "READY" &&
      backendRecommendationState(rec) !== "Comparable / Inconclusive"
    )
      blockers.push(
        `Backend recommendation status: ${rec.rawStatus || rec.status || "Not available"}.`,
      );
    if (rec.costComparisonStatus !== "READY")
      blockers.push(
        `Backend cost comparison: ${rec.rawCostComparisonStatus || rec.costComparisonStatus}.`,
      );
    if (rec.serviceComparisonStatus !== "READY")
      blockers.push(
        `Backend service comparison: ${rec.rawServiceComparisonStatus || rec.serviceComparisonStatus}.`,
      );
  }
  for (const criterion of manuscriptWeights) {
    for (const scenario of scenarios) {
      const metric =
        criterion.key === "cost"
          ? totalLogisticsCost(comparison, scenario)
          : scenarioMetric(
              comparison.kpis.find((k) => k.key === criterion.key),
              scenario,
            );
      if (metric.status !== "READY" || !isAvailable(metric.amount)) {
        const reason = "reason" in metric ? metric.reason : metric.notes;
        blockers.push(
          `${scenario} · ${criterion.label}: ${reason || "Required evidence is not ready."}`,
        );
      }
    }
  }
  // The inspected recommendation API has no scoring contract. Do not invent
  // fields, normalize KPIs, or infer weighted readiness from a cost-service winner.
  blockers.push(
    "Normalized KPI scores, weighted contributions, and overall scores are not available from the recommendation API.",
  );
  return blockers;
}

export function finalRecommendationReadiness(
  comparison: Comparison,
  rec = comparison.recommendation,
) {
  const blockers = recommendationBlockers(comparison, rec);
  const ready =
    blockers.length === 0 && rec?.status === "READY" && Boolean(rec.scenario);
  return {
    ready,
    status: ready ? ("Ready" as const) : ("Not Ready" as const),
    scenario: ready ? rec!.scenario : null,
    blockers,
  };
}
