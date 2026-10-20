import { AlertCircle, CircleCheck } from "lucide-react";
import type { Comparison } from "../types";
import { scenarioEvidenceReadiness } from "../utils/scenarioReadiness";

export function ScenarioReadiness({ comparison }: { comparison: Comparison }) {
  const result = scenarioEvidenceReadiness(comparison);
  return (
    <section
      className={`scenario-readiness ${result.ready ? "is-ready" : "is-not-ready"}`}
      role="status"
      aria-label={`Seven-KPI comparison evidence ${result.ready ? "READY" : "NOT_READY"}`}
    >
      {result.ready ? (
        <CircleCheck size={18} aria-hidden="true" />
      ) : (
        <AlertCircle size={18} aria-hidden="true" />
      )}
      <div>
        <strong>
          Seven-KPI input evidence: {result.ready ? "READY" : "NOT_READY"}
        </strong>
        {!result.ready && (
          <p>
            Evidence is unavailable for {result.incomplete.length} scenario/KPI
            result{result.incomplete.length === 1 ? "" : "s"}. The weighted
            evaluation remains NOT_READY while required evidence is missing.
          </p>
        )}
        {result.ready && (
          <p>
            KPI values are present for both scenarios. Final evaluation
            readiness still depends on the approved scales and backend status.
          </p>
        )}
      </div>
    </section>
  );
}
