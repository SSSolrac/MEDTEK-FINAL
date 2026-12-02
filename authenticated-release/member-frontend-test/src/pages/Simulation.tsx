import "../styles/simulation.css";
import { ResearchSimulationResults } from "../components/ResearchSimulationResults";
import {
  SimulationResultsActions,
  SimulationSummary,
} from "../components/SimulationResultsControls";
import { SimulationServiceComparison } from "../components/SimulationServiceComparison";
import { ArrowRight, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  PageHeader,
  State,
  PartialEvidenceNotice,
} from "../components/ui";
import { SimulationInputs } from "../components/SimulationInputs";
import { SimulationKpis } from "../components/SimulationKpis";
import { runState } from "../utils/logistics";
import { useAnalysisContext } from "../services/state";
import { ScenarioReadiness } from "../components/ScenarioReadiness";

export default function Simulation() {
  const {
    comparison,
    comparisonLoading,
    comparisonError,
    retryComparison,
    researchAdvisory,
    researchComparison,
  } = useAnalysisContext();
  if (researchAdvisory?.data && researchComparison)
    return <ResearchSimulationResults comparison={researchComparison} />;
  const run = comparison?.storedRun;
  const status = runState(run?.rawStatus, run?.completedAt);
  return (
    <div className="simulation-page simulation-dashboard">
      <PageHeader
        eyebrow="SIMULATION"
        title="Logistics Simulation"
        action={
          comparison && <SimulationResultsActions comparison={comparison} />
        }
      />
      <SimulationSummary
        horizon={run?.horizonDays}
        replications={comparison?.settings.replications}
      />
      <div className="simulation-overview-actions">
        <span
          className={`run-state ${status.toLowerCase().replace(/ /g, "-")}`}
          role="status"
        >
          {comparisonLoading
            ? "Loading"
            : comparisonError || !run
              ? "Not available"
              : status}
        </span>
        <Link className="text-link" to="/forecast">
          Review forecast <ArrowRight size={14} />
        </Link>
        <button
          className="secondary"
          type="button"
          onClick={retryComparison}
          disabled={comparisonLoading}
        >
          <RefreshCw size={14} />
          Refresh stored results
        </button>
      </div>
      {(comparisonLoading || comparisonError) && (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      )}
      <div className="simulation-results-layout">
        <Card title="Simulation KPI Results" className="simulation-kpis-panel">
          {comparison &&
            Object.keys(comparison.loadErrors ?? {}).length > 0 && (
              <details className="simulation-partial-details">
                <summary>Some stored evidence is unavailable</summary>
                <PartialEvidenceNotice
                  comparison={comparison}
                  retry={retryComparison}
                />
              </details>
            )}
          {comparisonLoading || comparisonError ? (
            <p className="muted">
              {comparisonError
                ? "Scenario results are not available. Refresh the stored run to retry."
                : "Loading stored scenario results…"}
            </p>
          ) : comparison ? (
            <SimulationKpis comparison={comparison} />
          ) : (
            <State empty="No stored scenario results available" />
          )}
        </Card>
        <div className="simulation-support-column">
          {comparison && !comparisonLoading && !comparisonError && (
            <SimulationServiceComparison comparison={comparison} />
          )}
        </div>
      </div>
      <div className="simulation-run-details">
        {comparison && !comparisonLoading && !comparisonError && (
          <details className="card simulation-readiness-details">
            <summary>Analysis Readiness</summary>
            <ScenarioReadiness comparison={comparison} />
          </details>
        )}
        <SimulationInputs runId={run?.simulationRunId} />
      </div>
    </div>
  );
}
