import "../styles/simulation.css";
import { ResearchSimulationResults } from "../components/ResearchSimulationResults";
import { SimulationRunEvidence } from "../components/SimulationRunEvidence";
import { SimulationServiceComparison } from "../components/SimulationServiceComparison";
import { ArrowRight, RefreshCw, FileText } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  salesQuantity,
  PageHeader,
  State,
  PartialEvidenceNotice,
} from "../components/ui";
import { SimulationInputs } from "../components/SimulationInputs";
import { SimulationKpis } from "../components/SimulationKpis";
import { runState } from "../utils/logistics";
import { storedPeriod } from "../utils/storedRun";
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
        title="Simulation"
        action={
          <div className="simulation-heading-actions">
            {comparison && (
              <>
                <button
                  className="secondary"
                  onClick={() => {
                    const element = document.querySelector<HTMLDetailsElement>(
                      "#simulation-evidence details",
                    );
                    if (element) {
                      element.open = true;
                      element.scrollIntoView({
                        behavior: "smooth",
                        block: "start",
                      });
                    }
                  }}
                >
                  <FileText size={15} />
                  Run evidence
                </button>
                <Link className="primary" to="/comparison">
                  Compare scenarios
                  <ArrowRight size={16} />
                </Link>
              </>
            )}
          </div>
        }
      />
      <Card className="simulation-overview">
        <div className="simulation-overview-heading">
          <h2>Stored run</h2>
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
        </div>
        <dl className="simulation-overview-grid">
          <div>
            <dt>Horizon</dt>
            <dd>{salesQuantity(run?.horizonDays, " days")}</dd>
            <small>{storedPeriod(run)}</small>
          </div>
          <div>
            <dt>Workload</dt>
            <dd>Recorded forecast</dd>
            <small>Stored run uses a separate workload.</small>
          </div>
          <div>
            <dt>Replications</dt>
            <dd>{salesQuantity(comparison?.settings.replications)}</dd>
          </div>
        </dl>
        {(comparisonLoading || comparisonError) && (
          <State
            loading={comparisonLoading}
            error={comparisonError}
            retry={retryComparison}
          />
        )}
        <div className="simulation-overview-actions">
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
      </Card>
      <div className="simulation-results-layout">
        <Card title="Scenario KPI Results" className="simulation-kpis-panel">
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
            <summary>Analysis readiness</summary>
            <ScenarioReadiness comparison={comparison} />
          </details>
        )}
        {comparison && (
          <div id="simulation-evidence">
            <SimulationRunEvidence comparison={comparison} />
          </div>
        )}
        <SimulationInputs runId={run?.simulationRunId} />
      </div>
    </div>
  );
}
