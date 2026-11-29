import { Card, NoResults, PageHeader, State } from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { simulationService } from "../services/api";
import ScenarioAResearchRecommendation from "../components/ScenarioAResearchRecommendation";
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
      {researchAdvisory.data ? (
        <ScenarioAResearchRecommendation data={researchAdvisory.data} />
      ) : researchAdvisory.loading ? (
        <State loading />
      ) : (
        <>
          <p className="research-evaluation-notice" role="status">
            Research evaluation unavailable. The exploratory comparison is not
            included in this authenticated release; only saved research results
            are shown.
            {researchAdvisory.error && (
              <button
                type="button"
                className="text-link"
                onClick={researchAdvisory.retry}
              >
                Retry research evaluation
              </button>
            )}
          </p>
          <Card title="Exploratory comparison unavailable">
            <p>
              This proposal is not served by the approved saved-research API.
              It is not calculated or presented as a MedTek result.
            </p>
          </Card>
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
