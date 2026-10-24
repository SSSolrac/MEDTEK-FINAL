import { forecastService } from "../services/api";
import { isAvailable } from "../utils/format";
import { Tekky } from "../components/Tekky";
import { ArrowRight, CircleCheck, CircleHelp } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  NextLink,
  PageHeader,
  State,
  Stat,
  salesQuantity,
} from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { finalRecommendationReadiness } from "../utils/recommendation";
import { storedPeriod } from "../utils/storedRun";
import { ForecastChart, ForecastHistoryNotice } from "../components/charts";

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
  const recommendationStatus = comparisonLoading
    ? "Loading"
    : comparisonError || !recommendation
      ? "Not Available"
      : recommendation.status;
  const storedStatus = (status?: string | null) =>
    comparisonLoading
      ? "Loading"
      : comparisonError
        ? "Not Available"
        : status || "Not Available";
  const forecast = !f.loading && !f.error ? f.data : null;
  const history = useResource(
    () =>
      !forecast
        ? Promise.resolve(null)
        : forecast.series.some((row) => isAvailable(row.historical))
          ? Promise.resolve(forecast)
          : forecastService.get(forecast.filters, true),
    [forecast],
  );
  const chartForecast =
    forecast && history.data?.id === forecast.id ? history.data : forecast;
  const forecastUnavailable = f.loading ? "Loading" : "Not Available";
  const statuses = [
    {
      label: "Forecast",
      status: storedStatus(run?.linkedForecast?.status),
      detail: "Stored forecast",
    },
    {
      label: "Simulation",
      status: storedStatus(run?.rawStatus),
      detail: "Stored simulation run",
    },
    {
      label: "Recommendation",
      status: recommendationStatus,
      detail: "Final recommendation readiness",
    },
  ];
  return (
    <div className="overview-page">
      <PageHeader
        eyebrow="PLANNING WORKSPACE"
        title="Decision Support Overview"
        description="Your forecast, simulation and recommendation status at a glance."
        action={
          <Link className="primary" to="/simulation">
            View Stored Simulation
            <ArrowRight size={16} />
          </Link>
        }
      />
      <div className="context-line">
        <span>
          <strong>{forecast?.filters.period || forecastUnavailable}</strong>
        </span>
        {forecast && (
          <span>
            {forecast.filters.product} · {forecast.filters.region}
          </span>
        )}
        <Link to="/forecast">Change Forecast</Link>
      </div>
      <section className="welcome-banner">
        <div>
          <h2>Good day! Here is where your analysis stands.</h2>
          <p>
            Review your selected forecast and stored simulation evidence before
            making a decision.
          </p>
          <div className="welcome-statuses">
            {statuses.map(({ label, status, detail }) => (
              <span key={label}>
                {detail}: {status}
              </span>
            ))}
          </div>
        </div>
        <Tekky />
      </section>
      <div className="stats overview-stats">
        <Stat
          label="Forecasted Sales"
          value={
            forecast ? salesQuantity(forecast.demand) : forecastUnavailable
          }
          note={
            forecast
              ? `${forecast.filters.period} · units${forecast.filters.region !== "All Regions" ? " · Historical-share regional allocation" : ""}`
              : "Selected forecast quantity unavailable"
          }
        />
        <Stat
          label="Forecast Coverage"
          value={
            forecast ? (
              <>
                {salesQuantity(forecast.products)} products ·{" "}
                {salesQuantity(forecast.regions)} regions
              </>
            ) : (
              forecastUnavailable
            )
          }
          note={
            forecast
              ? `${forecast.filters.product} · ${forecast.filters.region}`
              : "Selected forecast coverage unavailable"
          }
        />
        <Stat
          label="Recommendation Readiness"
          value={recommendationStatus}
          note={
            recommendation?.ready
              ? `Final recommendation: ${recommendation.scenario}`
              : "Requires backend final recommendation evidence"
          }
        />
      </div>
      {(f.loading || f.error || !f.data) && (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="No forecast available"
        />
      )}
      <div className="grid overview-grid">
        <Card
          title="Historical & Forecast Sales"
          subtitle="Weekly quantities · units"
        >
          {forecast ? (
            <>
              {history.loading ? (
                <p className="chart-note" role="status">
                  Loading historical sales context…
                </p>
              ) : (
                <ForecastHistoryNotice forecast={chartForecast ?? forecast} />
              )}
              {history.error && (
                <p className="chart-note" role="status">
                  Historical sales context could not be loaded.{" "}
                  <button
                    className="overview-history-retry"
                    onClick={history.retry}
                  >
                    Retry history
                  </button>
                </p>
              )}
              <ForecastChart forecast={chartForecast ?? forecast} dashboard />
              {chartForecast?.historicalContext?.status === "AVAILABLE" && (
                <p className="overview-history-source">
                  Historical actuals: {chartForecast.historicalContext.start} →{" "}
                  {chartForecast.historicalContext.end}. Current curated sales
                  records, weeks ending Sunday; missing weeks remain gaps.
                  Records present for{" "}
                  {chartForecast.historicalContext.productsWithRecords} of{" "}
                  {chartForecast.historicalContext.forecastProducts} forecast
                  products.
                </p>
              )}
            </>
          ) : (
            <p className="muted">Forecast series not available</p>
          )}
          <div className="card-bottom">
            <NextLink to="/forecast">View forecast</NextLink>
          </div>
        </Card>
        <Card title="Analysis Readiness" className="overview-readiness">
          <div className="overview-readiness-grid">
            {statuses.map(({ label, status, detail }) => (
              <div className="overview-readiness-item" key={label}>
                {status === "READY" || status === "Ready" ? (
                  <CircleCheck size={18} aria-hidden="true" />
                ) : (
                  <CircleHelp size={18} aria-hidden="true" />
                )}
                <div>
                  <h3>{label}</h3>
                  <strong
                    className={`overview-readiness-status ${
                      status === "READY" || status === "Ready"
                        ? "is-ready"
                        : status === "NOT_READY" ||
                            status === "Not Ready" ||
                            status === "ERROR" ||
                            status === "FAILED"
                          ? "is-not-ready"
                          : status.startsWith("PROVISIONAL") ||
                              status.startsWith("READY_PROVISIONAL")
                            ? "is-provisional"
                            : "is-unavailable"
                    }`}
                  >
                    {status}
                  </strong>
                  <p className="muted">{detail}</p>
                </div>
              </div>
            ))}
          </div>
          <p className="overview-stored-context">
            Stored forecast period: {storedPeriod(run)}
          </p>
        </Card>
      </div>
      <Card title="Distribution Configurations">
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
            <p>Supplier → Distribution Hubs (Manila and Regional) → Customer</p>
          </div>
        </div>
        <p className="muted">
          Both scenarios use the same forecast-derived estimated fulfillment
          workload.
        </p>
        <Link className="secondary full" to="/comparison">
          View Scenario Comparison
          <ArrowRight size={16} />
        </Link>
      </Card>
    </div>
  );
}
