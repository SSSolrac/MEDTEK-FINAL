import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  salesQuantity,
  PageHeader,
  ScenarioBadge,
  State,
  PartialEvidenceNotice,
} from "../components/ui";
import {
  StoredSelectionWarning,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";
import {
  LogisticsKpiComparison,
  ScenarioIdentity,
} from "../components/LogisticsResults";
import { SimulationInputs } from "../components/SimulationInputs";
import { fulfillmentWorkload, runState } from "../utils/logistics";
import { useAnalysisContext } from "../services/state";

export default function Simulation() {
  const {
    forecast: f,
    comparison,
    comparisonLoading,
    comparisonError,
    retryComparison,
  } = useAnalysisContext();

  const run = comparison?.storedRun;
  const status = runState(run?.rawStatus, run?.completedAt);
  return (
    <>
      <PageHeader eyebrow="SIMULATION" title="Simulation" />
      {comparison && (
        <PartialEvidenceNotice
          comparison={comparison}
          retry={retryComparison}
        />
      )}
      <section aria-label="Simulation Context">
        <h2 className="section-label">Simulation Context</h2>
        <div className="grid simulation-grid">
          <Card
            title="Current forecast view"
            subtitle="Selected forecast scope · not re-simulated"
          >
            <p className="context-label">Forecast view · filters apply here</p>
            {f.loading || f.error || !f.data ? (
              <State
                loading={f.loading}
                error={f.error}
                retry={f.retry}
                empty="Select a forecast to review its estimated fulfillment workload"
              />
            ) : (
              <>
                <dl className="details">
                  <div>
                    <dt>Selected forecast year</dt>
                    <dd>{f.data.filters.period}</dd>
                  </div>
                  <div>
                    <dt>Forecasted Sales · selected scope</dt>
                    <dd>{salesQuantity(f.data.demand, " units")}</dd>
                  </div>
                  <div>
                    <dt>Estimated Fulfillment Workload · selected scope</dt>
                    <dd>{fulfillmentWorkload(f.data)}</dd>
                  </div>
                  <div>
                    <dt>Simulation-eligible products</dt>
                    <dd>
                      {salesQuantity(f.data.simulationEligibleProducts)} of{" "}
                      {salesQuantity(f.data.products)}
                    </dd>
                  </div>
                  <div>
                    <dt>Product-level forecast model</dt>
                    <dd>{f.data.selectedModel}</dd>
                  </div>
                  <div>
                    <dt>Selected scope</dt>
                    <dd>
                      {f.data.filters.product} · {f.data.filters.region}
                    </dd>
                  </div>
                </dl>
                {f.data.filters.region !== "All Regions" && (
                  <p className="muted">
                    Regional Forecasted Sales use historical-share allocation of
                    product forecasts. The simulation-eligible portion is the
                    Regional Workload.
                  </p>
                )}
              </>
            )}
            <Link className="text-link" to="/forecast">
              Review forecast <ArrowRight size={16} />
            </Link>
          </Card>

          <Card
            title="Stored comparison"
            subtitle="Stored simulation scope · recorded workload"
          >
            <p className="context-label context-label-stored">
              Stored results · filters do not change this run
            </p>
            {comparisonLoading || comparisonError ? (
              <State
                loading={comparisonLoading}
                error={comparisonError}
                retry={retryComparison}
              />
            ) : !comparison ? (
              <State empty="No stored scenario comparison available" />
            ) : (
              <>
                <StoredSimulationDetails run={comparison.storedRun} />
                <dl className="details">
                  <div>
                    <dt>Simulation horizon</dt>
                    <dd>{salesQuantity(run?.horizonDays, " days")}</dd>
                  </div>
                  <div>
                    <dt>Replications</dt>
                    <dd>
                      {comparison.settings.replications ?? "Not supplied"}
                    </dd>
                  </div>
                </dl>
                <StoredSelectionWarning
                  forecast={f.data}
                  run={comparison.storedRun}
                />
                <div className="run-status">
                  <span className="muted">Stored results available</span>
                  <Link className="primary" to="/comparison">
                    View Scenario Comparison <ArrowRight size={16} />
                  </Link>
                </div>
              </>
            )}
          </Card>
        </div>
      </section>
      <SimulationInputs runId={run?.simulationRunId} />
      <Card title="Run Status">
        {comparisonLoading || comparisonError ? (
          <State
            loading={comparisonLoading}
            error={comparisonError}
            retry={retryComparison}
          />
        ) : (
          <>
            <div className="run-status">
              <span
                className={`run-state ${status.toLowerCase().replace(/ /g, "-")}`}
                role="status"
              >
                {status}
              </span>
              <button
                className="secondary"
                type="button"
                onClick={retryComparison}
              >
                Refresh stored run
              </button>
            </div>
            <p className="muted">
              {run
                ? `Stored run ${run.simulationRunId} · ${run.rawStatus || "Status not available"}`
                : "No stored run is available."}
            </p>
            {status === "Running" && (
              <p>
                Run progress is not supplied. No progress percentage is
                available.
              </p>
            )}
            {status === "Failed" && (
              <p>
                The stored run reports a failure. Review the supplied result
                notes and validation evidence.
              </p>
            )}
            <p className="muted">
              Run status and KPI/cost readiness are separate. Ready stored
              results may contain metrics that are Not Ready.
            </p>
          </>
        )}
        <p className="muted">Stored-run review only.</p>
        <button className="primary" disabled type="button">
          New Simulation Execution — Not Connected
        </button>
      </Card>
      <Card title="Scenario Results" resultType="Simulated">
        <ScenarioIdentity />
        {comparisonLoading || comparisonError ? (
          <p className="muted">
            {comparisonError
              ? "Scenario results are not available. Retry the stored-run request to view them."
              : "Scenario results are not available while the stored run is being loaded."}
          </p>
        ) : comparison ? (
          <>
            {run?.scenarios.map((scenario) => (
              <div className="included" key={scenario.scenarioResultId}>
                <ScenarioBadge scenario={scenario.scenario} />
                <span
                  className={`run-state ${runState(scenario.rawStatus).toLowerCase().replace(/ /g, "-")}`}
                >
                  {runState(scenario.rawStatus)}
                </span>
              </div>
            ))}
            <LogisticsKpiComparison comparison={comparison} />
            <div className="card-bottom">
              <Link className="primary" to="/comparison">
                View Scenario Comparison <ArrowRight size={16} />
              </Link>
            </div>
          </>
        ) : (
          <State empty="No stored scenario results available" />
        )}
      </Card>
    </>
  );
}
