import type { ReactNode } from "react";
import type { ExploratoryDecision as Evidence } from "../../types";
import {
  DecisionSummary,
  DecisionRationale,
  DecisionConditions,
  DecisionEvidence,
} from "./DecisionLayout";
import { costRationale, leadRationale } from "./presentation";
export function ExploratoryDecisionSummary({
  data,
  refresh,
  evidence,
}: {
  data: Evidence;
  refresh: () => void;
  evidence: ReactNode;
}) {
  const keys = ["CENTRALIZED", "PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB"];
  const preferred = keys.indexOf(data.exploratory_scoring.preference ?? "");
  const costs = keys.map((k) => {
    const n = data.costs[k]?.total_php;
    return typeof n === "number" && Number.isFinite(n) ? n : null;
  });
  const leads = keys.map((k) => {
    const n = data.exploratory_scoring.breakdown[k]?.LEAD_TIME?.raw_value;
    return typeof n === "number" && Number.isFinite(n) ? n : null;
  });
  return (
    <div className="decision-results" data-testid="exploratory-decision">
      <DecisionSummary
        recommendation={
          preferred >= 0
            ? `Provisional preference: ${preferred === 0 ? "Centralized" : "Decentralized"}`
            : data.exploratory_scoring.preference === "TIE"
              ? "Provisional comparison: Tie"
              : "Provisional preference unavailable"
        }
        status="Exploratory / Pending Adviser Review"
        scope={`Proposed network comparison · ${data.physical.demand_rows.toLocaleString()} demand rows · ${data.physical.comparison_checks}/34 comparison checks`}
      />
      <div className="decision-main-grid">
        <DecisionRationale
          support={costRationale(costs, true)}
          tradeoff={leadRationale(leads)}
        />
        <DecisionConditions
          items={[
            {
              label: "Accepted recommendation",
              status: data.accepted_conditional_recommendation,
            },
            {
              label: "Strict operational TLC",
              status: data.strict_operational_TLC_status,
            },
            {
              label: "Accepted conditional TLC",
              status: data.accepted_conditional_TLC_status,
            },
            { label: "Adviser review", status: "Pending" },
            ...(data.missing_inputs.length
              ? [
                  {
                    label: "Calculation inputs",
                    status: "Incomplete",
                    detail: data.missing_inputs.join("; "),
                  },
                ]
              : []),
          ]}
        />
      </div>
      <DecisionEvidence>
        <div className="decision-evidence-toolbar">
          <span>Assumptions: {data.assumption_status}</span>
          <button type="button" className="secondary" onClick={refresh}>
            Reload assumptions
          </button>
        </div>
        <dl className="decision-identifiers">
          <div>
            <dt>Assumption version</dt>
            <dd>{data.assumption_version}</dd>
          </div>
          <div>
            <dt>Input fingerprint</dt>
            <dd>{data.input_revision_sha256}</dd>
          </div>
        </dl>
        {evidence}
      </DecisionEvidence>
    </div>
  );
}
