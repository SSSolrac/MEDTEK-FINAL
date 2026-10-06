// Test-only response; values deliberately differ from production evidence.
export function assumptionsResponse({
  seed = 7,
  horizon = 89,
  inbound = 37,
} = {}) {
  const make = (id, parameter, value, sourceId, group, extra = {}) => ({
    id,
    parameter,
    value,
    unit: null,
    scenario: null,
    sourceId,
    group,
    rawStatus: "READY",
    readiness: "READY",
    applied: null,
    notes: null,
    ...extra,
  });
  return {
    context: { simulationRunId: 19, forecastRunId: 7 },
    sources: [
      {
        id: "stored",
        name: "Stored database metadata",
        availability: "AVAILABLE",
        evidenceScope: "STORED_RUN",
        runBinding: true,
      },
      {
        id: "current",
        name: "Current reference.csv",
        availability: "AVAILABLE",
        evidenceScope: "CURRENT_CONFIGURATION",
        runBinding: false,
      },
      {
        id: "supporting",
        name: "Supporting reference.csv",
        availability: "AVAILABLE",
        evidenceScope: "SUPPORTING_REFERENCE",
        runBinding: false,
      },
      {
        id: "unavailable",
        name: "Unavailable reference.csv",
        availability: "UNAVAILABLE",
        evidenceScope: "CURRENT_CONFIGURATION",
        runBinding: false,
      },
    ],
    assumptions: [
      make("seed", "Simulation seed", seed, "stored", "STORED_RUN_PARAMETERS"),
      make(
        "horizon",
        "Simulation horizon",
        horizon,
        "stored",
        "STORED_RUN_PARAMETERS",
        { unit: "days" },
      ),
      make(
        "completion",
        "Completed timestamp",
        null,
        "stored",
        "STORED_RUN_PARAMETERS",
        { readiness: "NOT_READY" },
      ),
      make("zero", "Stored zero", 0, "stored", "STORED_RUN_PARAMETERS"),
      make(
        "inbound",
        "Supplier → Manila lead time",
        { min: inbound, max: inbound },
        "current",
        "NETWORK_CONFIGURATION",
        { unit: "days", applied: true },
      ),
      make(
        "direct",
        "Supplier → Satellite lead time",
        null,
        "supporting",
        "NETWORK_CONFIGURATION",
        {
          readiness: "NOT_READY",
          applied: false,
          notes:
            "Supporting-only; direct supplier replenishment is not implemented.",
        },
      ),
      make(
        "proxy",
        "Fast-moving active-month cutoff",
        12,
        "current",
        "NETWORK_CONFIGURATION",
        {
          readiness: "PROVISIONAL",
          rawStatus: "MODEL_DESIGN_PROXY",
          notes: "Model proxy, not a client-supplied numeric threshold.",
        },
      ),
      make(
        "policy:initialization",
        "Inventory initialization proxy",
        "FORECAST_DRIVEN_IMPORT_COVERAGE",
        "current",
        "NETWORK_CONFIGURATION",
        {
          notes:
            "Initialization/model proxy, not observed physical starting inventory.",
        },
      ),
      make(
        "forecast",
        "Forecast methodology",
        "SARIMA / Exponential Smoothing",
        "stored",
        "METHODOLOGY",
        { notes: "Product × week methods" },
      ),
      make(
        "allocation",
        "Regional demand methodology",
        "Historical-share allocation",
        "stored",
        "METHODOLOGY",
        {
          notes:
            "Regional demand is allocated, not a regional SARIMA/ES forecast.",
        },
      ),
      make(
        "target",
        "Proposed service reference",
        0.95,
        "supporting",
        "NETWORK_CONFIGURATION",
        {
          rawStatus: "NOT_CONTROLLING_INVENTORY_POLICY",
          readiness: "NOT_READY",
          applied: false,
          notes:
            "Unapplied supporting reference, not an approved MedTek target.",
        },
      ),
      make(
        "z",
        "Proposed z-value",
        1.645,
        "supporting",
        "NETWORK_CONFIGURATION",
        { readiness: "NOT_READY", applied: false },
      ),
      make(
        "component",
        "Customer delivery component",
        2468.13,
        "stored",
        "COST_READINESS",
        {
          readiness: "READY_PROVISIONAL_MODEL",
          rawStatus: "READY_PROVISIONAL_MODEL",
        },
      ),
      ...[
        "Annual holding-cost rate",
        "Supplier → Manila direct transportation cost",
        "Positive unit costs affecting holding cost",
        "Manila/HQ employee operating-cost baseline",
        "Customer-delivery model approval",
        "Resource Utilization capacity denominator",
      ].map((parameter, index) =>
        make(
          `unresolved:${index}`,
          parameter,
          null,
          index ? "stored" : "current",
          "UNRESOLVED_INPUTS",
          {
            readiness: "NOT_READY",
            rawStatus: "NOT_READY",
            notes: "Exact unresolved input evidence",
          },
        ),
      ),
      make(
        "missing",
        "Missing reference value",
        null,
        "unavailable",
        "NETWORK_CONFIGURATION",
        { readiness: "NOT_READY", rawStatus: null },
      ),
      make("false", "Stored false", false, "stored", "METHODOLOGY"),
    ],
    networks: [
      {
        scenario: "Decentralized",
        flow: "Supplier → Manila → Regional Hub → Customer",
        rawFlow: "SUPPLIER->MANILA->SATELLITE->CUSTOMER",
        sourceId: "current",
        evidenceScope: "CURRENT_CONFIGURATION",
        runBinding: false,
        hubs: ["TEST_HUB"],
        mappings: [
          {
            region: "Test region",
            hub: "TEST_HUB",
            share: 0.75,
            fallbackHub: null,
            sourceId: "current",
            rawStatus: "APPROVED",
            notes: null,
          },
        ],
        fallbackRules: ["Manila also serves applicable demand."],
      },
    ],
    costEvidence: {
      status: "NOT_READY",
      blockers: [
        {
          scenario: "Centralized",
          text: "Exact stored TLC blocker; never replace missing cost with zero.",
        },
      ],
      notes: [],
    },
  };
}
