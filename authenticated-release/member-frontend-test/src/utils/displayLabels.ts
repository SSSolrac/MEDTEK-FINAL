// Presentation only. Source records and identifiers are used unchanged for lookups and validation.
const sources: Record<string, string> = {
  "sales_sku_week_scenarios.csv": "Modeled Historical Data",
  "scenario_a_forecast.csv": "Demand Forecast \u2013 Scenario A",
  "scenario_b_forecast.csv": "Demand Forecast \u2013 Scenario B",
  "model_selection.csv": "Forecast Model Selection",
  "shares.csv": "Regional Sales Shares",
  "base_uom_evidence.csv": "Product Base Units",
  "sim_hub_region_map_approved.csv": "Regional Hub Assignments",
  "synthetic.csv": "Illustrative Dataset",
};

export function datasetName(source: string) {
  const name = source.split(/[\\/]/).pop() || source;
  const annual = /^sales[_ -]+model[_ -]+ready[_ -]+(\d{4})(?:\.[a-z0-9]+)?$/i.exec(name);
  if (annual) return "Sales Dataset \u2013 " + annual[1];
  const known = sources[name.toLowerCase()];
  if (typeof known === "string") return known;
  if (/model_ready/i.test(name)) {
    return name.replace(/\.(?:csv|xlsx?|json)$/i, "").replace(/model_ready/gi, "")
      .replace(/(?:^|_)final(?=_|$)/gi, "").replace(/[_ -]+/g, " ").trim() || "Dataset";
  }
  return evidenceText(name);
}

const terms: Record<string, string> = {
  hub_region_map: "Regional hub assignments",
  lanes: "Supplier routes",
  client_lead_time_rules: "Delivery time ranges",
  serving_policy: "Inventory and fulfillment rules",
  resource_summary: "Staff capacity",
  prospective_shipments: "Shipment estimates",
  prospective_tariffs: "Freight rates",
  prospective_holding_rates: "Inventory holding rates",
  "stored-run": "Saved simulation",
  "linked-forecast": "Linked forecast",
  "assumption-register": "Simulation assumptions",
  "lead-times": "Delivery times",
  "scenario-config": "Network settings",
  "hub-map": "Regional hub assignments",
  "inventory-policy": "Inventory rules",
  "stored-costs": "Saved costs",
  "stored-resource": "Saved capacity data",
  COSTED476: "476-product cost comparison",
  PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB: "Decentralized (direct supply)",
  MANILA_TO_CUSTOMER: "Manila to customer",
  SATELLITE_TO_CUSTOMER: "Regional hub to customer",
  READY_CLIENT_IMPORT_LT: "Import lead time supplied",
  READY_CLIENT_MONTHLY_TWO_MONTH_POLICY: "Monthly review, two months of coverage",
  MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE: "Manila serves products unavailable at the regional hub",
  CUSTOMER_DELIVERY: "Customer delivery",
  SUPPLIER_INBOUND: "Inbound supply",
  ACTUAL_WEIGHT_ONLY: "Weight only",
  FIRST_5KG_CEIL_EXCESS_KG: "First 5 kg plus excess weight rounded up to whole kg",
  PER_SHIPMENT: "Per shipment",
  PER_KG: "Per kilogram",
  EXPONENTIAL_SMOOTHING: "Exponential Smoothing",
  FALLBACK_ES: "Switched to Exponential Smoothing",
  RESEARCH_ONLY: "Research only",
  RESEARCH_SCENARIO_ONLY: "Research scenario only",
  SYNTHETIC_INITIAL_STOCK: "Assumed initial inventory",
  NOT_READY: "Not ready",
  NOT_GRANTED: "Not granted",
  GRANTED: "Granted",
  APPROVED: "Approved",
  READY: "Ready",
  COMPLETED: "Completed",
  PROVISIONAL: "Provisional",
  UNAVAILABLE: "Unavailable",
  FLOW549: "549-product flow comparison",
  UNIFORM: "Uniform distribution",
  CENTRALIZED: "Centralized",
  DECENTRALIZED: "Decentralized",
};

export function displayLabel(value: string) {
  const label = terms[value];
  if (typeof label === "string") return label;
  return evidenceText(value).replace(/\b(?:CENTRALIZED|DECENTRALIZED|UNIFORM|[A-Z]+(?:_[A-Z0-9]+)+)\b/g, code =>
    terms[code] ?? code.replaceAll("_", " ").toLowerCase().replace(/^./, first => first.toUpperCase()));
}

export function evidenceText(text: string) {
  return text
    .replace(/\b[\w-]*model_ready[\w-]*(?:\.(?:csv|xlsx?|json))?/gi, datasetName)
    .replace(/\bSYNTHETIC_INITIAL_STOCK\b/g, "Assumed initial inventory")
    .replace(/\bsynthetic historical (?:data|sales)\b/gi, "Modeled Historical Data")
    .replace(/\bsynthetic (?:initial stock|opening inventory)\b/gi, "Assumed initial inventory")
    .replace(/\bsynthetic\b/gi, "Illustrative")
    .replace(/\b(?:authorized |current )?sales data mart\b/gi, "historical sales dataset")
    .replace(/\bdata mart\b/gi, "historical dataset")
    .replace(/\bproduct coverage is not supplied by the historical dataset\b/gi, "individual products cannot be matched in this view");
}
