import { ArrowRight, RefreshCw } from "lucide-react";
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
      <PageHeader eyebrow="STORED SCENARIO ANALYSIS" title="Simulation" />
      {comparison && !comparisonLoading && !comparisonError && (
        <ScenarioReadiness comparison={comparison} />
      )}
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
      <Card title="Scenario KPI Results" resultType="Simulated">
        {comparison && Object.keys(comparison.loadErrors ?? {}).length > 0 && (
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
        {comparison && (
          <div className="card-bottom">
            <Link className="primary" to="/comparison">
              View Scenario Comparison
              <ArrowRight size={16} />
            </Link>
          </div>
        )}
      </Card>
      <SimulationInputs runId={run?.simulationRunId} />
    </div>
  );
}
