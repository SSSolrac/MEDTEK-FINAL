import type { Comparison, Recommendation, ConditionalAdvisory } from "../types";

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

export function conditionalAdvisoryReady(data?: ConditionalAdvisory | null) {
  if (data?.schema !== "SCENARIO_A_CONDITIONAL_ADVISORY_V1" || data.official !== false || data.scope !== "COSTED476" || data.products !== 476 ||
      data.forecast_package_id !== "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982" ||
      data.forecast_sha256 !== "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9") return false;
  const result=data.result, evaluation=result?.Conditional_Weighted_Evaluation;
  const preference=result?.Decision_Evidence?.Conditional_Preference;
  const finite=(x:unknown)=>typeof x==='number' && Number.isFinite(x) && x>=0;
  const codes=['TOTAL_LOGISTICS_COST','DELIVERY_SERVICE_LEVEL_OTIF','LEAD_TIME','ORDER_FULFILLMENT_RATE','PRODUCT_AVAILABILITY','STOCKOUT_EVENT_RATE','RESOURCE_UTILIZATION'];
  return preference?.Status==='CONDITIONAL_SCENARIO_PREFERENCE' && ['CENTRALIZED','PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB','TIE'].includes(preference.Preferred_Scenario ?? '') &&
    evaluation?.evaluation_status==='READY' && evaluation.cost_evidence_scope==='CONDITIONAL_SCENARIO_ONLY' &&
    result.Conditional_Cost_Comparison?.Status==='CONDITIONAL_PAIRED_COSTS_READY' &&
    finite(result.Conditional_Cost_Comparison.Centralized_Full_TLC) && finite(result.Conditional_Cost_Comparison.Proposed_Decentralized_Full_TLC) &&
    finite(evaluation.centralized_score) && finite(evaluation.decentralized_score) && evaluation.scenarios?.length===2 &&
    ['CENTRALIZED','DECENTRALIZED'].every(name=>{const s=evaluation.scenarios.find(x=>x.scenario===name);return s?.items.length===7 && codes.every((code,i)=>{const matches=s.items.filter(x=>x.kpi_code===code);return matches.length===1 && matches[0].weight===manuscriptWeights[i].weight && finite(matches[0].raw_value) && finite(matches[0].normalized_score) && finite(matches[0].weighted_contribution);});});
}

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
