import type { ReactNode } from "react";
import type { ResearchAdvisoryResponse } from "../../services/api";
import {
  researchComparison,
  downloadResearchEvidence,
} from "../../services/researchEvaluation";
import { Download } from "lucide-react";
import {
  DecisionSummary,
  DecisionRationale,
  DecisionConditions,
  DecisionEvidence,
} from "./DecisionLayout";
import { comparisonRationale } from "./presentation";
export function ResearchDecision({
  data,
  evidence,
}: {
  data: ResearchAdvisoryResponse;
  evidence: ReactNode;
}) {
  const comparison = researchComparison(data);
  const rationale = comparisonRationale(comparison, data);
  const recommendation =
    data.final_recommendation.distribution_model === "CENTRALIZED"
      ? "Centralized"
      : "Decentralized";
  const cases = [
    ...(data.research_sensitivity?.joint_assumption_corners ?? []),
    ...(data.research_sensitivity?.one_at_a_time ?? []),
  ];
  const reverses = cases.some(
    (c) =>
      c.score.winner !== data.final_recommendation.distribution_model &&
      c.score.winner !== "TIE",
  );
  const run = data.result.Scenario_Costs.CENTRALIZED[0];
  const horizon = (run as typeof run & { Simulation_Horizon_Days?: number })
    .Simulation_Horizon_Days;
  return (
    <div className="decision-results research-decision-results">
      <DecisionSummary
        recommendation={`${recommendation} Recommended`}
        status="Ready · Research only"
        scope={`${data.products} modeled products${typeof horizon === "number" ? ` · ${horizon} days` : ""} · Fixed paired workload`}
        approval={
          data.official_approval_status === "NOT_GRANTED"
            ? "Not granted"
            : data.official_approval_status
        }
      />
      <div className="decision-main-grid">
        <DecisionRationale {...rationale} />
        <DecisionConditions
          items={[
            {
              label: "Company approval",
              status: "Not granted",
              detail: "The research result does not authorize adoption.",
            },
            {
              label: "Cost and capacity assumptions",
              status: "Review required",
              detail:
                "Modeled proxies; not observed company costs or staffing.",
            },
            {
              label: "Sensitivity",
              status: cases.length
                ? reverses
                  ? "Preference can reverse"
                  : "Supplied cases available"
                : "Not supplied",
              detail: reverses
                ? "Combined or individual assumption changes can alter the preference."
                : "Review the documented assumption range before adoption.",
            },
          ]}
        />
      </div>
      <DecisionEvidence>
        <div className="decision-evidence-toolbar">
          <span>
            Research evaluation · {data.scope} · {data.evaluation_status}
          </span>
          <button
            className="secondary"
            onClick={() => downloadResearchEvidence(data)}
          >
            <Download size={14} />
            Download research evaluation
          </button>
        </div>
        {evidence}
      </DecisionEvidence>
    </div>
  );
}
