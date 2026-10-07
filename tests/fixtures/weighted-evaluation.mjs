import { decisionResponses } from "./decision-support.mjs";

// Backend response fixtures only; no frontend scoring code is involved.
export function weightedResponses({
  ready = false,
  selected = ready ? "DECENTRALIZED" : null,
} = {}) {
  const responses = decisionResponses({
    serviceStatus: "READY",
    recommendationStatus: ready ? "READY" : "NOT_READY",
    recommendedScenario: selected,
  });
  const codes = [
    "TOTAL_LOGISTICS_COST",
    "DELIVERY_SERVICE_LEVEL_OTIF",
    "LEAD_TIME",
    "ORDER_FULFILLMENT_RATE",
    "PRODUCT_AVAILABILITY",
    "STOCKOUT_EVENT_RATE",
    "RESOURCE_UTILIZATION",
  ];
  const weights = [30, 20, 15, 15, 10, 5, 5];
  const directions = [
    "LOWER",
    "HIGHER",
    "LOWER",
    "HIGHER",
    "HIGHER",
    "LOWER",
    "TARGET_RANGE",
  ];
  const definitions = codes.map((code, index) => ({
    kpi_code: code,
    weight: weights[index],
    direction: directions[index],
    normalization_status: ready ? "APPROVED" : "NOT_CONFIGURED",
    normalization_method: ready ? "TEST_FIXED_REFERENCE" : null,
    normalization_parameters: ready
      ? { test_reference: "synthetic-backend-only" }
      : {},
    normalization_provenance: ready ? "TEST_APPROVED_REFERENCES" : null,
    benchmark: null,
    benchmark_provenance: "MANUSCRIPT_PROPOSED_BENCHMARK",
    provenance: "MANUSCRIPT_WEIGHTS",
    notes: "Synthetic backend fixture",
  }));
  responses["/api/simulation/runs/19/evaluation"] = {
    simulation_run_id: 19,
    evaluation_id: ready ? 4 : null,
    scoring_rule_version: "MANUSCRIPT_WEIGHTED_V1",
    scoring_rule_sha256: "test-rule-hash",
    evaluation_status: ready ? "READY" : "NOT_READY",
    missing_kpi_policy: "REQUIRE_ALL_SEVEN_NO_REWEIGHTING",
    scoring_rule: {
      status: ready ? "APPROVED" : "NOT_CONFIGURED",
      provenance: "MANUSCRIPT_WEIGHTS_AND_REVISION_GUIDANCE",
      notes: "Backend metadata",
      items: definitions,
    },
    scenarios: ["CENTRALIZED", "DECENTRALIZED"].map((scenario, s) => ({
      scenario,
      evaluation_status: ready ? "READY" : "NOT_READY",
      overall_score: ready ? [72.45, 88.91][s] : null,
      items: definitions.map((criterion, index) => ({
        ...criterion,
        raw_value:
          !ready && [0, 6].includes(index)
            ? null
            : [2100, 94, 6, 96, 93, 4, 80][index],
        raw_status: !ready && [0, 6].includes(index) ? "NOT_READY" : "READY",
        unit: index === 0 ? "PHP" : index === 2 ? "days" : "%",
        normalization_status: ready ? "READY" : "NOT_CONFIGURED",
        normalized_score: ready ? [84.27, 91.16][s] : null,
        weighted_contribution: ready ? [3.21, 5.67][s] : null,
        benchmark_status:
          !ready && [0, 6].includes(index) ? "NOT_EVALUATED" : "PASS",
        blocker: ready
          ? null
          : index === 0
            ? "Strict TOTAL_LOGISTICS_COST is NOT_READY; comparable cost is diagnostic only."
            : index === 6
              ? "Resource Utilization requires a defensible capacity denominator; its 5% weight is retained."
              : "Approved fixed normalization rules are not configured.",
        evaluation_item_status: ready ? "READY" : "NOT_READY",
        evidence_source:
          index === 0 ? "STRICT_TOTAL_LOGISTICS_COST" : "SIMULATION_KPI_RECORD",
      })),
    })),
    centralized_score: ready ? 72.45 : null,
    decentralized_score: ready ? 88.91 : null,
    score_difference: ready ? 16.46 : null,
    evaluation_blockers: ready
      ? []
      : [
          "Strict Total Logistics Cost is not READY.",
          "Resource Utilization requires defensible capacity evidence.",
          "Approved fixed normalization rules are not configured.",
        ],
    missing_evidence: [],
    normalization_blockers: [],
    evidence_origin: "TEST_BACKEND_EVIDENCE",
    created_at: null,
  };
  const rec = responses["/api/simulation/runs/19/recommendation"];
  Object.assign(rec, {
    cost_winner: "DECENTRALIZED",
    service_winner: "DECENTRALIZED",
    cost_comparison_status: "PROVISIONAL",
    service_comparison_status: "READY",
    evaluation_status: ready ? "READY" : "NOT_READY",
    scoring_rule_version: "MANUSCRIPT_WEIGHTED_V1",
    summary:
      ready && selected
        ? "Recommended under the modeled conditions."
        : "Decentralized has the stronger diagnostic profile; final recommendation withheld.",
  });
  return responses;
}
