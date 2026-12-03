import { ResearchScopeNotice } from "../components/ResearchScopeNotice";
import { NoResults, PageHeader, State } from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { simulationService } from "../services/api";
import { ResearchDecision } from "../components/decision/ResearchDecision";
import { StoredDecision } from "../components/decision/StoredDecision";
import "../styles/decision-support.css";

export default function DecisionSupport() {
  const context = useAnalysisContext();
  const fallbackAdvisory = useResource(() =>
    context.researchAdvisory
      ? Promise.resolve(null)
      : simulationService.advisory(),
  );
  const researchAdvisory = context.researchAdvisory ?? fallbackAdvisory;
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  return (
    <div className="decision-support-page decision-dashboard">
      <PageHeader eyebrow="" title="Decision Support" />
      <ResearchScopeNotice />
      {researchAdvisory.data ? (
        <ResearchDecision data={researchAdvisory.data} />
      ) : researchAdvisory.loading ? (
        <State loading />
      ) : (
        <>
          {!comparisonLoading && (!comparison || researchAdvisory.error) && (
            <p className="research-evaluation-notice" role="status">
              {!comparison && "Weighted KPI evaluation unavailable."}
              {researchAdvisory.error && (
                <button
                  type="button"
                  className="text-link"
                  onClick={researchAdvisory.retry}
                >
                  Retry evaluation
                </button>
              )}
            </p>
          )}
          {comparisonLoading || comparisonError ? (
            <State
              loading={comparisonLoading}
              error={comparisonError}
              retry={retryComparison}
            />
          ) : comparison ? (
            <StoredDecision comparison={comparison} />
          ) : (
            <NoResults />
          )}
        </>
      )}
    </div>
  );
}
