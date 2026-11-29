import { validateResearchAdvisory } from "./researchValidation";
import type { Comparison, KPI } from "../types";
import type { ResearchAdvisoryResponse } from "./api";

const definitions: Array<[string, string, string, KPI["unit"], KPI["direction"]]> = [
  ["TOTAL_LOGISTICS_COST", "cost", "Total Logistics Cost", "peso", "lower"],
  ["DELIVERY_SERVICE_LEVEL_OTIF", "service", "Delivery Service Level / OTIF", "percent", "higher"],
  ["LEAD_TIME", "leadTime", "Delivery Lead Time", "days", "lower"],
  ["ORDER_FULFILLMENT_RATE", "orderFulfillmentRate", "Order Fulfillment Rate", "percent", "higher"],
  ["PRODUCT_AVAILABILITY", "productAvailability", "Product Availability", "percent", "higher"],
  ["STOCKOUT_EVENT_RATE", "stockoutEventRate", "Stockout Event Rate", "percent", "lower"],
  ["RESOURCE_UTILIZATION", "resourceUtilization", "Resource Utilization", "percent", "range"],
];
const costNames: Record<string, string> = {
  SUPPLIER_INBOUND: "Supplier inbound freight", CUSTOMER_DELIVERY: "Customer delivery freight",
  INVENTORY_HOLDING: "Inventory holding", FACILITY_WAREHOUSE: "Facility utilities",
  LOGISTICS_LABOUR: "Logistics payroll", OTHER_LOGISTICS: "Other facility allowance",
};

// A read-only presentation adapter. No stored simulation/forecast IDs are assigned.
export function researchComparison(data: ResearchAdvisoryResponse): Comparison {
  validateResearchAdvisory(data);
  const c = data.scenario_evidence.CENTRALIZED;
  const d = data.scenario_evidence.DECENTRALIZED;
  const amount = (scenario: typeof c, code: string) => scenario.items.find(x => x.kpi_code === code)?.raw_value ?? null;
  const kpis: KPI[] = definitions.map(([code, key, label, unit, direction]) => ({
    code, key, label, unit, direction, status: "READY",
    centralized: amount(c, code), decentralized: amount(d, code),
    evidence: Object.fromEntries([["Centralized", c], ["Decentralized", d]].map(([name, s]) => [name, {
      value: amount(s as typeof c, code), status: "READY", rawStatus: "RESEARCH_SCENARIO_ONLY",
      calculationBasis: "Authenticated archived paired execution; COSTED476; 364 days.",
      notes: code === "RESOURCE_UTILIZATION" ? "Modeled rotating staff roster; report-only activity capacity, not observed company staffing." : "Research scenario result; not company approval.",
    }])) as KPI["evidence"],
  }));
  const diagnostics=data.result.Decision_Evidence?.Order_Diagnostics;
  if (diagnostics) kpis.push({key:"stockoutOccurrence",code:"STOCKOUT_OCCURRENCE",label:"Raw stockout residual diagnostics",unit:"count",direction:"lower",status:"READY",centralized:diagnostics.CENTRALIZED?.Stockout_Logical_Count ?? null,decentralized:diagnostics.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB?.Stockout_Logical_Count ?? null});
  const central = data.result.Scenario_Costs.CENTRALIZED[0].Conditional_Cost_Components;
  const direct = data.result.Scenario_Costs.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB[0].Conditional_Cost_Components;
  return {
    id: `research-advisory:${data.advisory_id}`, createdAt: null, forecast: null, storedRun: null,
    settings: { replications: 1 }, kpis,
    costs: Object.entries(costNames).map(([code, name]) => ({name, Centralized: central[code] ?? null, Decentralized: direct[code] ?? null})),
    costEvidence: (["Centralized", "Decentralized"] as const).map(scenario => ({
      scenario, status: "READY", rawStatus: "RESEARCH_SCENARIO_ONLY", costs: [
        {code: "TOTAL_LOGISTICS_COST", name: "Modeled Total Logistics Cost", amount: amount(scenario === "Centralized" ? c : d, "TOTAL_LOGISTICS_COST"), currency: "PHP", status: "READY", rawStatus: "RESEARCH_SCENARIO_ONLY", provisional: false, costBasis: "Complete within the documented six-component research boundary.", blockerMessage: null, notes: "Assumption-based modeled costs; not observed company expenses."},
        ...Object.entries(costNames).map(([code, name]) => ({code, name, amount: (scenario === "Centralized" ? central : direct)[code] ?? null, currency: "PHP", status: "READY" as const, rawStatus: "RESEARCH_SCENARIO_ONLY", provisional: false, costBasis: "Documented research cost component.", blockerMessage: null, notes: null})),
      ],
    })), recommendation: null,
  };
}

export function downloadResearchEvidence(data: ResearchAdvisoryResponse) {
  validateResearchAdvisory(data);
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}));
  const anchor=document.createElement("a");anchor.href=url;anchor.download=`medtek-research-evaluation-${data.advisory_id}.json`;
  anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
