import type { Comparison, Recommendation } from "../types";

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
    return `Diagnostic selection: ${rec.scenario}`;
  if ((rec.status === "READY" || rec.status === "PROVISIONAL") && !rec.scenario)
    return "Comparable / Inconclusive";
  return "Not Ready / Insufficient Evidence";
}

export function recommendationBlockers(
  comparison: Comparison,
  rec?: Recommendation | null,
) {
  const evaluation = comparison.evaluation;
  const blockers: string[] = [];
  if (!evaluation || evaluation.evaluationStatus !== "READY") {
    blockers.push(
      "Normalized KPI scores, weighted contributions, and overall scores require READY backend weighted evaluation." +
        (comparison.loadErrors?.evaluation
          ? ` Weighted evaluation request: ${comparison.loadErrors.evaluation}`
          : ""),
    );
    blockers.push(...(evaluation?.blockers ?? []));
  }
  if (rec?.scoringRuleVersion && evaluation?.scoringRuleVersion && rec.scoringRuleVersion !== evaluation.scoringRuleVersion)
    blockers.push("The recommendation and weighted evaluation reference different backend scoring rule versions.");
  if (rec?.evaluationStatus === "NOT_READY" && evaluation?.evaluationStatus === "READY")
    blockers.push("The backend recommendation still reports weighted evaluation as NOT_READY.");
  if (!rec && !evaluation?.recommendedScenario)
    blockers.push("Recommendation evidence is not available.");
  if (rec && (rec.status !== "READY" || !rec.scenario))
    blockers.push(
      "A final recommended scenario has not been explicitly supplied as READY by the backend.",
    );
  if (comparison.loadErrors?.recommendation)
    blockers.push(
      `Recommendation request: ${comparison.loadErrors.recommendation}`,
    );
  return [...new Set(blockers)];
}

export function finalRecommendationReadiness(
  comparison: Comparison,
  rec = comparison.recommendation,
) {
  const evaluation = comparison.evaluation;
  const scenario =
    rec?.status === "READY"
      ? rec.scenario
      : evaluation?.recommendationStatus === "READY"
        ? evaluation.recommendedScenario
        : null;
  const sameRule =
    !rec?.scoringRuleVersion ||
    !evaluation?.scoringRuleVersion ||
    rec.scoringRuleVersion === evaluation.scoringRuleVersion;
  const ready =
    evaluation?.evaluationStatus === "READY" &&
    rec?.evaluationStatus !== "NOT_READY" &&
    sameRule &&
    Boolean(scenario);
  return {
    ready,
    status: ready ? ("Ready" as const) : ("Not Ready" as const),
    scenario: ready ? scenario : null,
    blockers: ready ? [] : recommendationBlockers(comparison, rec),
  };
}
