import { displayLabel } from "./displayLabels";
import type { ResearchAdvisoryResponse } from "../services/api";

export const researchColumns = [
  "Evidence scope", "Advisory ID", "Input tables SHA256", "Forecast SHA256",
  "Cohort", "Horizon (days)", "Centralized seed", "Decentralized seed",
  "Replication evidence", "Operational status", "Sensitivity SHA256",
];

export function researchValues(data: ResearchAdvisoryResponse) {
  return [
    displayLabel(data.evaluation_scope), data.advisory_id, data.input_tables_sha256, data.forecast_sha256,
    displayLabel(data.scope), data.result.Scenario_Costs.CENTRALIZED[0].Simulation_Horizon_Days ?? null,
    data.central_random_seed ?? null, data.random_seed ?? null,
    "Saved comparison only. Independent replication count unverified.",
    displayLabel(data.result.Final_Operating_Recommendation_Status ?? "Unverified"),
    data.research_sensitivity_sha256 ?? null,
  ];
}
