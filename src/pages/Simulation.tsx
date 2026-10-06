import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, PageHeader, ScenarioBadge, State } from "../components/ui";
import {
  StoredSelectionWarning,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";
import { useAnalysisContext } from "../services/state";
import { whole } from "../utils/format";

export default function Simulation() {
  const {
    forecast: f,
    comparison,
    comparisonLoading,
    comparisonError,
    retryComparison,
  } = useAnalysisContext();

  return (
    <>
      <PageHeader eyebrow="SIMULATION" title="Simulation" />
      <div className="grid simulation-grid">
        <Card
          title="Current forecast view"
          subtitle="Selected forecast filters describe this view only; they do not update stored simulation results."
        >
          {f.loading || f.error || !f.data ? (
            <State
              loading={f.loading}
              error={f.error}
              retry={f.retry}
              empty="Select a forecast to review its eligible demand"
            />
          ) : (
            <>
              <dl className="details">
                <div>
                  <dt>Selected forecast year</dt>
                  <dd>{f.data.filters.period}</dd>
                </div>
                <div>
                  <dt>Forecast demand · selected scope</dt>
                  <dd>{whole(f.data.demand)} units</dd>
                </div>
                <div>
                  <dt>Eligible demand · selected scope</dt>
                  <dd>{whole(f.data.simulationDemand)} units</dd>
                </div>
                <div>
                  <dt>Simulation-eligible products</dt>
                  <dd>
                    {f.data.simulationEligibleProducts} of {f.data.products}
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
              {f.data.filters.region !== "All Regions" &&
                f.data.methodology.demandBasis && (
                  <p className="muted">{f.data.methodology.demandBasis}</p>
                )}
            </>
          )}
          <Link className="text-link" to="/forecast">
            Review forecast <ArrowRight size={16} />
          </Link>
        </Card>

        <Card
          title="Stored comparison"
          subtitle="Metadata from the latest stored simulation run."
        >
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
                  <dt>Replications</dt>
                  <dd>{comparison.settings.replications ?? "Not supplied"}</dd>
                </div>
              </dl>
              <StoredSelectionWarning
                forecast={f.data}
                run={comparison.storedRun}
              />
              <div className="run-status" role="status" aria-live="polite">
                <span className="status-label completed">
                  Stored results available
                </span>
                <Link className="primary" to="/comparison">
                  View Scenario Comparison <ArrowRight size={16} />
                </Link>
              </div>
            </>
          )}
          <p className="muted">
            New simulation execution from the frontend is not connected yet.
          </p>
          <p className="muted">
            <Link to="/assumptions">Review assumptions</Link>.
          </p>
          <button className="primary full" disabled type="button">
            New Simulation Execution — Not Connected
          </button>
        </Card>
      </div>
      {comparison?.storedRun && (
        <Card
          title="Stored scenarios"
          subtitle="Scenarios recorded for this stored comparison."
        >
          {comparison.storedRun.scenarios.map((scenario) => (
            <div className="included" key={scenario.scenarioResultId}>
              <ScenarioBadge scenario={scenario.scenario} />
              <span>
                {scenario.status} · {scenario.rawStatus ?? "Not supplied"}
              </span>
            </div>
          ))}
        </Card>
      )}
    </>
  );
}
