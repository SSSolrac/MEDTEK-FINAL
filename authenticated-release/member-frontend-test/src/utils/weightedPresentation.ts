import type { Comparison, Scenario } from "../types";

export const weightedLabels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Total Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "Delivery Service Level / OTIF",
  LEAD_TIME: "Delivery Lead Time",
  ORDER_FULFILLMENT_RATE: "Order Fulfillment Rate",
  PRODUCT_AVAILABILITY: "Product Availability",
  STOCKOUT_EVENT_RATE: "Stockout Event Rate",
  RESOURCE_UTILIZATION: "Resource Utilization",
};
export function backendScenarioScore(
  comparison: Comparison,
  scenario: Scenario,
) {
  const evaluation = comparison.evaluation;
  const row = evaluation?.scenarios.find(
    (entry) => entry.scenario === scenario,
  );
  if (row) return row.evaluationStatus === "READY" ? row.overallScore : null;
  return evaluation?.evaluationStatus === "READY"
    ? scenario === "Centralized"
      ? evaluation.centralizedScore
      : evaluation.decentralizedScore
    : null;
}
