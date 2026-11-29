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
            : "Backend scoring rule unavailable · KPI value coverage cannot be counted"}
        </strong>
        {!result.ready && (
          <p>
            The counts above use the criteria and scenarios returned by the backend. {" "}
            Available values support side-by-side review. Missing: {result.incomplete.join("; ")}.
            Backend weighted evaluation: {comparison.evaluation?.evaluationStatus ?? "NOT_READY"}.
            {" "}Missing-evidence policy: {comparison.evaluation?.missingKPIPolicy ?? "not returned"}.
            {" "}Approved normalization scales are still required before a weighted recommendation can be ready.
          </p>
        )}
        {result.ready && (
          <p>
            KPI values are present for both scenarios. The weighted evaluation
            still depends on approved scoring scales and backend readiness.
          </p>
        )}
      </div>
    </section>
  );
}
