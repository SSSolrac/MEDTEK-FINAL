import { assumptionsResponse } from "./assumptions.mjs";

// Test-only network evidence. Regional names differ from production configuration.
export function distributionResponse({
  hub = "API_REGIONAL_ALPHA",
  share = 0.61,
} = {}) {
  const data = assumptionsResponse();
  const decentralized = data.networks[0];
  decentralized.hubs = ["Manila", hub];
  decentralized.mappings = [
    {
      region: "API_CUSTOMER_REGION",
      hub,
      share,
      fallbackHub: "Manila",
      sourceId: "current",
      rawStatus: "REFERENCE_MAPPING",
      notes: "Exact supplied customer-serving note.",
    },
  ];
  decentralized.fallbackRules = [
    "Manila also serves applicable demand; non-stocked satellite products fall back to Manila.",
  ];
  data.networks.unshift({
    scenario: "Centralized",
    flow: "Supplier → Manila → Customer",
    rawFlow: "SUPPLIER->MANILA->CUSTOMER",
    hubs: ["Manila"],
    mappings: [
      {
        region: "API_CUSTOMER_REGION",
        hub: "Manila",
        share: 1,
        fallbackHub: null,
        sourceId: "current",
        rawStatus: "REFERENCE_MAPPING",
        notes: "Exact supplied central serving note.",
      },
    ],
    fallbackRules: [],
    sourceId: "current",
    evidenceScope: "CURRENT_CONFIGURATION",
    runBinding: false,
  });
  data.assumptions.push({
    id: "regional-replenishment",
    parameter: "Satellite replenishment reference",
    value: "API_MONTHLY_REVIEW",
    unit: null,
    scenario: "Decentralized",
    sourceId: "current",
    group: "NETWORK_CONFIGURATION",
    rawStatus: "READY_CLIENT_POLICY",
    readiness: "READY",
    applied: null,
    notes:
      "Replenishment source: MANILA_STOCK_TRANSFER. Exact supplied inventory policy note.",
  });
  return data;
}
