import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  ForecastSummary,
  NextLink,
  PageHeader,
  State,
  ResultBadge,
} from "../components/ui";
import { useAnalysisContext } from "../services/state";
import { finalRecommendationReadiness } from "../utils/recommendation";
import { ForecastChart } from "../components/charts";
const steps = [
  ["01", "Historical Sales", "/historical"],
  ["02", "Sales Forecast", "/forecast"],
  ["03", "Estimated Fulfillment Workload", "/forecast"],
  ["04", "Logistics Simulation", "/simulation"],
  ["05", "KPI Comparison", "/comparison"],
  ["06", "Decision Support", "/decision"],
];
export default function Overview() {
  const {
    forecast: f,
    comparison,
    comparisonLoading,
    comparisonError,
  } = useAnalysisContext();
  const run = comparison?.storedRun;
  const recommendation = comparison
    ? finalRecommendationReadiness(comparison)
    : null;
  const storedStatus = (status?: string | null) =>
    comparisonLoading
      ? "Loading"
      : comparisonError
        ? "Not available"
        : status || "Not available";
  const ready = !f.loading && !f.error && Boolean(f.data);
  return (
    <>
      <PageHeader
        eyebrow="PLANNING WORKSPACE"
        title="Decision Support Overview"
        action={
          <Link className="primary" to={ready ? "/simulation" : "/forecast"}>
            {ready ? "View Stored Simulation" : "View Forecasts"}
            <ArrowRight size={16} />
          </Link>
        }
      />
      {f.loading || f.error || !f.data ? (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="No forecast available"
        />
      ) : (
        <>
          <div className="context-line">
            <span>
              <strong>{f.data.filters.period}</strong>
            </span>
            <span>
              {f.data.filters.product} · {f.data.filters.region}
            </span>
            <Link to="/forecast">Change forecast</Link>
          </div>
          <ForecastSummary forecast={f.data} />
        </>
      )}
      <Card title="Analysis status">
        <dl className="details overview-status">
          <div>
            <dt>Selected forecast period</dt>
            <dd>
              {f.loading
                ? "Loading"
                : f.error
                  ? "Not available"
                  : f.data?.filters.period || "Not available"}
            </dd>
          </div>
          <div>
            <dt>Latest forecast status</dt>
            <dd>Not available</dd>
          </div>
          <div>
            <dt>Stored run forecast period</dt>
            <dd>
              {run?.linkedForecast?.startDate && run.linkedForecast.endDate
                ? `${run.linkedForecast.startDate} → ${run.linkedForecast.endDate}`
                : "Not available"}
            </dd>
          </div>
          <div>
            <dt>Stored run forecast status</dt>
            <dd>{storedStatus(run?.linkedForecast?.status)}</dd>
          </div>
          <div>
            <dt>Latest simulation status</dt>
            <dd>{storedStatus(run?.rawStatus)}</dd>
          </div>
          <div>
            <dt>Recommendation readiness</dt>
            <dd>
              {comparisonLoading ? (
                "Loading"
              ) : comparisonError ? (
                "Not available"
              ) : !recommendation?.ready ? (
                <ResultBadge type="Not Ready" />
              ) : (
                `${recommendation.status} · ${recommendation.scenario}`
              )}
            </dd>
          </div>
        </dl>
        <p className="muted">
          Selected forecast filters do not update the stored run. Latest
          forecast-run status is unavailable.
        </p>
      </Card>
      <Card title="Analysis workflow">
        <div className="workflow">
          {steps.map(([number, title, to], i) => (
            <Link className="workflow-step" to={to} key={number}>
              <span className="step-number">{number}</span>
              <h3>{title}</h3>
              {i < steps.length - 1 && (
                <ArrowRight className="workflow-arrow" size={17} />
              )}
            </Link>
          ))}
        </div>
      </Card>
      {ready && f.data && (
        <div className="grid overview-grid">
          <Card
            title="Sales Forecast Outlook"
            subtitle="Weekly units"
            resultType="Forecasted"
          >
            <ForecastChart forecast={f.data} />
            <div className="card-bottom">
              <span className="muted">{f.data.selectedModel}</span>
              <NextLink to="/forecast">View forecast</NextLink>
            </div>
          </Card>
          <Card title="Distribution comparison">
            <div className="scenario-summary">
              <span className="scenario-line centralized" />
              <div>
                <h3>Centralized</h3>
                <p>Supplier → Manila → Customer</p>
              </div>
            </div>
            <div className="scenario-summary">
              <span className="scenario-line decentralized" />
              <div>
                <h3>Decentralized</h3>
                <p>Supplier → Manila → Regional Hub → Customer</p>
                <p className="muted">
                  Both configurations are evaluated using the same
                  forecast-derived fulfillment workload.
                </p>
              </div>
            </div>
            <div className="run-summary">
              <strong>
                {comparison
                  ? "Stored results available"
                  : "No stored comparison available"}
              </strong>
            </div>
            <Link
              className="secondary full"
              to={comparison ? "/comparison" : "/models"}
            >
              {comparison
                ? "View Scenario Comparison"
                : "View Distribution Models"}
              <ArrowRight size={16} />
            </Link>
          </Card>
        </div>
      )}
    </>
  );
}
