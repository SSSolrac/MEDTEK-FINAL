// Test-only API evidence. Values deliberately differ from production data.
export function decisionResponses({
  leadTime = [17.3, 7.7],
  serviceStatus = "PROVISIONAL",
  recommendationStatus = "NOT_READY",
  recommendedScenario = null,
} = {}) {
  const service = [
    ["LEAD_TIME", "Lead Time", "DAYS", leadTime],
    [
      "DELIVERY_SERVICE_LEVEL_OTIF",
      "OTIF / Delivery Service Level",
      "%",
      [61.7, 91.3],
    ],
    ["STOCKOUT_OCCURRENCE", "Stockout Occurrence", "count", [47, 12]],
    ["ORDER_FULFILLMENT_RATE", "Order Fulfillment Rate", "%", [66.2, 89.1]],
    ["PRODUCT_AVAILABILITY", "Product Availability", "%", [83.4, 97.2]],
    ["STOCKOUT_EVENT_RATE", "Stockout Event Rate", "%", [19.4, 8.2]],
  ];
  const blockers =
    "Supplier → Manila transport unresolved; holding rate unapproved; employee cost missing, not zero.";
  const scenarios = ["CENTRALIZED", "DECENTRALIZED"];
  return {
    "/api/forecast-options": {
      periods: ["2027"],
      products: ["All Products"],
      regions: ["All Regions"],
    },
    "/api/forecasts": null,
    "/api/simulation/runs/latest": {
      simulation_run_id: 19,
      forecast_run_id: 7,
      status: "READY",
      random_seed: 8,
      workload_hash: "stored-test-workload",
      simulation_horizon_days: 364,
      created_at: "2026-10-02T11:19:04",
      started_at: null,
      completed_at: null,
      linked_forecast: {
        forecast_run_id: 7,
        status: "READY",
        forecast_start_date: "2026-01-04",
        forecast_end_date: "2026-12-27",
        input_dataset_hash: null,
      },
      scenarios: scenarios.map((scenario, i) => ({
        scenario_result_id: 31 + i,
        scenario,
        status: "READY",
      })),
    },
    "/api/simulation/runs/19/kpis": {
      scenarios: scenarios.map((scenario, i) => ({
        scenario,
        status: "READY",
        kpis: [
          ...service.map(([code, name, unit, amounts]) => ({
            code,
            name,
            unit,
            value: amounts[i],
            status: "READY",
            calculation_basis: `${code} stored definition`,
            notes: `${code} stored notes`,
          })),
          {
            code: "TOTAL_LOGISTICS_COST",
            name: "Total Logistics Cost",
            unit: "PHP",
            value: null,
            status: "NOT_READY",
            calculation_basis: "Complete approved costs only",
            notes: blockers,
          },
          {
            code: "RESOURCE_UTILIZATION",
            name: "Resource Utilization",
            unit: "%",
            value: null,
            status: "NOT_READY",
            calculation_basis: "Resource load / approved capacity",
            notes:
              "No defensible resource-capacity denominator is currently available.",
          },
        ],
      })),
    },
    "/api/simulation/runs/19/costs": {
      scenarios: scenarios.map((scenario) => ({
        scenario,
        status: "READY",
        costs: [
          {
            code: "TOTAL_LOGISTICS_COST",
            name: "Total Logistics Cost",
            amount: null,
            currency: "PHP",
            status: "NOT_READY",
            provisional: false,
            cost_basis: "All approved components required",
            blocker_message: blockers,
            notes: "No partial cost winner",
          },
          {
            code: "CUSTOMER_DELIVERY_TRANSPORT",
            name: "Customer delivery transport",
            amount: 2468.13,
            currency: "PHP",
            status: "READY_PROVISIONAL_CUSTOMER_MODEL",
            provisional: true,
            cost_basis: "Stored prepared model",
            blocker_message: "Customer model requires approval.",
            notes: "Diagnostic only",
          },
          {
            code: "FACILITY_WAREHOUSE",
            name: "Facility cost",
            amount: 175.25,
            currency: "PHP",
            status: "READY",
            provisional: true,
            cost_basis: "Recorded facility baseline",
            blocker_message: "Manila employee cost missing.",
            notes: "Provisional flag must be preserved",
          },
        ],
      })),
    },
    "/api/simulation/runs/19/recommendation": {
      simulation_run_id: 19,
      status: recommendationStatus,
      recommended_scenario: recommendedScenario,
      cost_winner: null,
      service_winner: null,
      cost_comparison_status: "NOT_READY",
      service_comparison_status: serviceStatus,
      summary: "Stored final recommendation is unavailable.",
      rationale:
        "Complete unresolved TLC inputs before a final cost-service recommendation.",
    },
  };
}
