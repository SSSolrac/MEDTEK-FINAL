import { evidenceText } from "../utils/displayLabels";
import { lazy, Suspense, useEffect } from "react";
import {
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  ClipboardCheck,
  Layers3,
  PackageCheck,
  Package,
  UserRound,
  Warehouse,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Card, PageHeader, State, Stat } from "../components/ui";
import { useAnalysisContext } from "../services/state";
import { finalRecommendationReadiness } from "../utils/recommendation";
import type { Forecast } from "../types";
import "../styles/overview.css";
import { isAvailable, analyticalNumber } from "../utils/format";

const ForecastChart = lazy(() =>
  import("../components/charts").then(({ ForecastChart }) => ({
    default: ForecastChart,
  })),
);

function ForecastHistoryNotice({ forecast }: { forecast: Forecast }) {
  const hasHistorical = forecast.series.some((row) =>
    isAvailable(row.historical),
  );
  const hasForecast = forecast.series.some((row) => isAvailable(row.forecast));
  if (hasHistorical || !hasForecast) return null;
  return (
    <p className="chart-note">
      {evidenceText(forecast.historicalContext?.reason ?? "") ||
        "Historical weekly values are not included with this forecast; only forecast values are shown."}
    </p>
  );
}

function CurrentOverview() {
  const {
    comparison,
    overviewAdvisory,
    comparisonLoading,
    comparisonError,
    portfolioForecast: savedForecast,
  } = useAnalysisContext();
  useEffect(() => {
    // Start loading Recharts after the shell and summary have painted, while
    // the Overview data request is in flight.
    void import("../components/charts");
  }, []);
  // Overview always shows the whole approved portfolio, independently of detail filters.
  const forecast = savedForecast.data ?? null;
  const chartForecast = forecast;
  const recommendation = comparison
    ? finalRecommendationReadiness(comparison)
    : null;
  const research = overviewAdvisory.data;
  const forecastUnavailable = savedForecast.loading
    ? "Loading"
    : "Not Available";
  const forecastStatus = savedForecast.loading
    ? "Loading"
    : savedForecast.error || !forecast
      ? "Unavailable"
      : "Available";
  const recommendationName = research
    ? research.final_recommendation.distribution_model === "CENTRALIZED"
      ? "Centralized"
      : "Decentralized"
    : recommendation?.scenario;
  const recommendationStatus = recommendationName
    ? "Available"
    : overviewAdvisory.loading || comparisonLoading
      ? "Loading"
      : "Unavailable";
  const evaluationStatus =
    research || comparison?.evaluation?.evaluationStatus === "READY"
      ? "Available"
      : recommendationStatus;
  const storedRun = comparison?.storedRun;
  const scenarioCount = research
    ? research.scenario_count
    : storedRun &&
      new Set(storedRun.scenarios.map(({ scenario }) => scenario)).size;
  const simulationAvailable =
    research ||
    storedRun?.status === "READY" ||
    storedRun?.rawStatus?.trim().toUpperCase() === "COMPLETED";
  const simulationStatus = simulationAvailable
    ? "Available"
    : overviewAdvisory.loading || comparisonLoading
      ? "Loading"
      : comparisonError || !storedRun
        ? "Unavailable"
        : storedRun.status === "PROVISIONAL"
          ? "Provisional"
          : "Not Ready";
  const statuses = [
    {
      label: "Demand Forecast",
      status: forecastStatus,
      icon: ChartNoAxesCombined,
      detail: forecast
        ? `${forecast.filters.period} · ${forecast.products} products · ${forecast.horizon} weeks`
        : null,
    },
    {
      label: "Logistics Simulation",
      status: simulationStatus,
      icon: Layers3,
      detail: [
        research
          ? `${research.products} evaluated products`
          : storedRun
            ? "Product coverage unavailable"
            : null,
        scenarioCount === undefined
          ? null
          : `${scenarioCount} distribution ${scenarioCount === 1 ? "scenario" : "scenarios"}`,
      ]
        .filter(Boolean)
        .join(" · "),
    },
    {
      label: "Scenario Evaluation",
      status: evaluationStatus,
      icon: ClipboardCheck,
      detail: recommendationName
        ? `${recommendationName} recommended`
        : evaluationStatus === "Available"
          ? "No recommendation available"
          : null,
    },
  ];

  return (
    <div className="overview-page overview-dashboard">
      <PageHeader eyebrow="" title="Overview" />
      <div className="stats overview-stats overview-summary">
        <Stat
          label="Forecast Quantity"
          icon={<ChartNoAxesCombined size={19} strokeWidth={1.7} />}
          value={
            forecast
              ? isAvailable(forecast.demand)
                ? analyticalNumber(forecast.demand, 3)
                : "Not Available"
              : forecastUnavailable
          }
          note={
            forecast
              ? `${forecast.filters.period} · Mixed base units`
              : "Forecast unavailable"
          }
        />
        <Stat
          label="Forecast Coverage"
          icon={<PackageCheck size={19} strokeWidth={1.7} />}
          value={
            forecast ? `${forecast.products} products` : forecastUnavailable
          }
          note={
            forecast
              ? `${forecast.horizon} ${forecast.horizon === 1 ? "Week" : "Weeks"} · ${forecast.filters.period}`
              : "Forecast coverage unavailable"
          }
        />
        <Stat
          label="Recommended Distribution"
          icon={<ClipboardCheck size={19} strokeWidth={1.7} />}
          value={recommendationName ?? recommendationStatus}
          note={
            research
              ? "Based on the saved scenario evaluation"
              : recommendationName
                ? "Stored recommendation; review readiness"
                : undefined
          }
        />
      </div>
      <div className="overview-content-grid">
        <Card
          className="overview-trend"
          title="Historical & Forecast Sales"
          subtitle="Weekly trend · mixed product units"
        >
          <div className="overview-chart-toolbar">
            <span>
              <CalendarDays size={14} aria-hidden="true" />
              Forecast period: {forecast?.filters.period ?? "Unavailable"}
            </span>
            <Link className="overview-text-link" to="/forecast">
              View forecast <ArrowRight size={14} />
            </Link>
          </div>
          {savedForecast.loading || savedForecast.error || !forecast ? (
            <State
              loading={savedForecast.loading}
              error={savedForecast.error}
              retry={savedForecast.retry}
              empty="No forecast available"
            />
          ) : (
            <>
              {chartForecast && (
                <>
                  <ForecastHistoryNotice forecast={chartForecast} />
                  <Suspense
                    fallback={
                      <div
                        className="chart overview-sales-chart"
                        role="status"
                        aria-live="polite"
                      >
                        Loading chart…
                      </div>
                    }
                  >
                    <ForecastChart
                      forecast={chartForecast}
                      dashboard
                      variant="overview"
                    />
                  </Suspense>
                </>
              )}
              <div className="overview-chart-notes">
                {chartForecast?.historicalContext?.status === "AVAILABLE" && (
                  <p role="note">{evidenceText(chartForecast.historicalContext.reason ?? "")}</p>
                )}
                <p>
                  This trend combines different base units. It cannot be used as a count of
                  interchangeable items or packs. Use Demand Forecast for totals by unit.
                </p>
              </div>
            </>
          )}
        </Card>
        <Card
          title="Analysis Summary"
          className="overview-readiness overview-evidence"
        >
          <div className="overview-evidence-list">
            {statuses.map(({ label, status, icon: Icon, detail }) => (
              <div className="overview-evidence-item" key={label}>
                <div className="overview-evidence-title">
                  <Icon size={16} aria-hidden="true" />
                  <h3>{label}</h3>
                  <strong
                    className={`overview-readiness-status ${status === "Available" ? "is-ready" : status === "Provisional" ? "is-provisional" : status === "Not Ready" ? "is-not-ready" : "is-unavailable"}`}
                  >
                    {status === "Not Ready" ? "Unavailable" : status}
                  </strong>
                </div>
                {detail && <p>{detail}</p>}
              </div>
            ))}
          </div>
          <div className="overview-evidence-actions">
            <Link className="overview-text-link" to="/simulation">
              View Simulation <ArrowRight size={14} />
            </Link>
            <Link className="overview-text-link" to="/decision">
              View Recommendation <ArrowRight size={14} />
            </Link>
          </div>
        </Card>
      </div>
      <Card className="overview-configurations">
        <div className="card-heading overview-configurations-heading">
          <h2>Distribution Configurations</h2>
          <Link className="primary" to="/comparison">
            View Scenario Comparison <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
        <div className="overview-flow-grid">
          {[
            { name: "Centralized", hub: "Manila Hub" },
            { name: "Decentralized", hub: "Manila & Regional Hubs" },
          ].map(({ name, hub }) => (
            <section
              className={`overview-flow ${name.toLowerCase()}`}
              key={name}
            >
              <h3>{name}</h3>
              <ol className="overview-flow-nodes" role="list">
                <li>
                  <Package size={20} strokeWidth={1.6} aria-hidden="true" />
                  <span>Supplier</span>
                  <ArrowRight
                    className="overview-flow-arrow"
                    size={14}
                    aria-hidden="true"
                  />
                </li>
                <li>
                  <Warehouse size={20} strokeWidth={1.6} aria-hidden="true" />
                  <span>{hub}</span>
                  <ArrowRight
                    className="overview-flow-arrow"
                    size={14}
                    aria-hidden="true"
                  />
                </li>
                <li>
                  <UserRound size={20} strokeWidth={1.6} aria-hidden="true" />
                  <span>Customer</span>
                </li>
              </ol>
            </section>
          ))}
        </div>
      </Card>
    </div>
  );
}

export default function Overview() {
  return <CurrentOverview />;
}
