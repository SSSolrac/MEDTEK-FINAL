import { AlertCircle, CircleCheck } from "lucide-react";
import type { Comparison } from "../types";
import { scenarioEvidenceReadiness } from "../utils/scenarioReadiness";

export function ScenarioReadiness({ comparison }: { comparison: Comparison }) {
  const result = scenarioEvidenceReadiness(comparison);
  return (
    <section
      className={`scenario-readiness ${result.ready ? "is-ready" : "is-not-ready"}`}
      role="status"
      aria-label={`Decision-support evidence: ${result.availableValues} of ${result.possibleValues} scenario-specific KPI values available across ${result.criterionCount} criteria and ${result.scenarioCount} scenarios`}
    >
      {result.ready ? (
        <CircleCheck size={18} aria-hidden="true" />
      ) : (
        <AlertCircle size={18} aria-hidden="true" />
      )}
      <div>
        <strong>
          {result.scoringRuleAvailable
            ? `${result.criterionCount} KPI criteria · ${result.availableValues} of ${result.possibleValues} scenario-specific values available`
            : "Scoring rule unavailable"}
        </strong>
        {!result.ready && (
          <p>
            Missing: {result.incomplete.join("; ")}. Scoring requires approved
            normalization scales.
          </p>
        )}
      </div>
    </section>
  );
}
