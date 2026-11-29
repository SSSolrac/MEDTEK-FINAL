import type { ResearchAdvisoryResponse } from "./api";
const expected = [
  ["TOTAL_LOGISTICS_COST",30,"PHP"], ["DELIVERY_SERVICE_LEVEL_OTIF",20,"%"],
  ["LEAD_TIME",15,"days"], ["ORDER_FULFILLMENT_RATE",15,"%"],
  ["PRODUCT_AVAILABILITY",10,"%"], ["STOCKOUT_EVENT_RATE",5,"%"], ["RESOURCE_UTILIZATION",5,"%"],
] as const;
const components = ["SUPPLIER_INBOUND","CUSTOMER_DELIVERY","INVENTORY_HOLDING","FACILITY_WAREHOUSE","LOGISTICS_LABOUR","OTHER_LOGISTICS"];
const finite = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x) && x >= 0;
export function validateResearchAdvisory(value: ResearchAdvisoryResponse): ResearchAdvisoryResponse {
  if (value?.evaluation_status !== "READY" || value.evaluation_scope !== "RESEARCH_SCENARIO_ONLY" || value.official !== false ||
      value.forecast_package_id !== "a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982" || value.scope !== "COSTED476" || value.products !== 476 ||
      value.official_approval_status !== "NOT_GRANTED" || value.final_recommendation?.status !== "READY" ||
      value.forecast_sha256 !== "985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9") {
    throw new Error("The research evaluation is not available for display.");
  }
  for (const key of ["CENTRALIZED","DECENTRALIZED"] as const) {
    const evidence=value.scenario_evidence?.[key];
    if (!evidence || evidence.items?.length!==7 || !finite(evidence.overall_score) || evidence.overall_score>100) throw new Error("Incomplete seven-KPI research evidence.");
    for (const [code,weight,unit] of expected) {
      const rows=evidence.items.filter(x=>x.kpi_code===code);
      if (rows.length!==1 || !finite(rows[0].raw_value) || rows[0].weight!==weight || rows[0].unit!==unit || (unit==="%" && rows[0].raw_value>100)) throw new Error("Invalid research KPI units, values or weights.");
    }
    const score=key==="CENTRALIZED" ? value.weighted_scores?.centralized : value.weighted_scores?.decentralized;
    if (!finite(score) || Math.abs(score-evidence.overall_score)>1e-9) throw new Error("Research score evidence mismatch.");
    const costs=value.result?.Scenario_Costs?.[key==="CENTRALIZED" ? key : "PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB"]?.[0];
    if (!costs || !components.every(c=>finite(costs.Conditional_Cost_Components?.[c]))) throw new Error("Incomplete research TLC components.");
    const total=costs.Conditional_Total_Logistics_Cost;
    if (!finite(total) || Math.abs(components.reduce((n,c)=>n+costs.Conditional_Cost_Components[c],0)-total)>0.01 || Math.abs(evidence.items.find(x=>x.kpi_code==="TOTAL_LOGISTICS_COST")!.raw_value-total)>0.01) throw new Error("Research TLC arithmetic mismatch.");
  }
  const scores=value.weighted_scores;
  const calculated=scores.centralized>scores.decentralized ? "CENTRALIZED" : scores.decentralized>scores.centralized ? "DECENTRALIZED" : "TIE";
  if (value.final_recommendation.distribution_model!==calculated) throw new Error("Research recommendation does not match the evaluated scores.");
  return value;
}
