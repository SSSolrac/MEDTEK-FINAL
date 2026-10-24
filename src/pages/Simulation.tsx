import { SimulationRunEvidence } from "../components/SimulationRunEvidence";
import { SimulationServiceChart } from "../components/ServiceKpiCharts";
import { ArrowRight, RefreshCw, FileText, Info } from "lucide-react";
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
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  const run = comparison?.storedRun;
  const status = runState(run?.rawStatus, run?.completedAt);
  return (
    <div className="simulation-page">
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
        description="Stored simulation evidence for both distribution models, using the linked forecast."
      />
      <Card className="simulation-overview">
        <div className="simulation-overview-heading">
          <h2>Simulation Overview</h2>
          <span
            className={`run-state ${status.toLowerCase().replace(/ /g, "-")}`}
            role="status"
          >
            {comparisonLoading
              ? "Loading"
              : comparisonError || !run
                ? "Not Available"
                : status}
          </span>
        </div>
        <dl className="simulation-overview-grid">
          <div>
            <dt>Simulation run ID</dt>
            <dd>{run?.simulationRunId ?? "Not available"}</dd>
          </div>
          <div>
            <dt>Linked forecast run</dt>
            <dd>{run?.forecastRunId ?? "Not available"}</dd>
          </div>
          <div>
            <dt>Stored forecast period</dt>
            <dd>{storedPeriod(run)}</dd>
          </div>
          <div>
            <dt>Simulation horizon</dt>
            <dd>{salesQuantity(run?.horizonDays, " days")}</dd>
          </div>
          <div>
            <dt>Replications</dt>
            <dd>{salesQuantity(comparison?.settings.replications)}</dd>
          </div>
        </dl>
        {comparisonLoading || comparisonError ? (
          <State
            loading={comparisonLoading}
            error={comparisonError}
            retry={retryComparison}
          />
        ) : null}
        <div className="simulation-overview-actions">
          <Link className="text-link" to="/forecast">
            Review forecast
            <ArrowRight size={14} />
          </Link>
          <button
            className="secondary"
            type="button"
            onClick={retryComparison}
            disabled={comparisonLoading}
          >
            <RefreshCw size={14} />
            Refresh stored run
          </button>
        </div>
      </Card>
      <div className="simulation-results-layout">
        <Card
          title="Scenario KPI Results"
          subtitle="Simulated service and resource KPIs"
          className="simulation-kpis-panel"
        >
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
            <SimulationServiceChart comparison={comparison} />
          )}
          <p className="simulation-evidence-notice" role="note">
            <Info size={16} aria-hidden="true" />
            Some stored evidence may be unavailable for a run — missing items
            are labelled instead of hidden.
          </p>
          {comparison && !comparisonLoading && !comparisonError && (
            <ScenarioReadiness comparison={comparison} />
          )}
          {comparison && (
            <div id="simulation-evidence">
              <SimulationRunEvidence comparison={comparison} />
            </div>
          )}
          <SimulationInputs runId={run?.simulationRunId} />
        </div>
      </div>
    </div>
  );
}
