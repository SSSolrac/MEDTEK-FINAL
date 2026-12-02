import { useMemo } from "react";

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
import ArchivedOverview from "./ArchivedOverview";
import { Link, useSearchParams } from "react-router-dom";
import { Card, PageHeader, State, Stat } from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { finalRecommendationReadiness } from "../utils/recommendation";
import { ForecastChart } from "../components/charts";
import "../styles/overview.css";
import { forecastService } from "../services/api";
import { isAvailable, twoDecimalQuantity } from "../utils/format";

function CurrentOverview() {
  const {
    comparison,
    researchAdvisory,
    comparisonLoading,
    comparisonError,
    forecast: savedForecast,
  } = useAnalysisContext();
  // Main Overview is backed by saved, verified records. The revised forecast
  // package remains separate and pending until its staging acceptance passes.
  const forecast = savedForecast.data ?? null;
  const recommendation = comparison
    ? finalRecommendationReadiness(comparison)
    : null;
  const research = researchAdvisory?.data;
  const history = useResource(
    () =>
      forecast
        ? forecast.series.some((row) => isAvailable(row.historical))
          ? Promise.resolve(forecast)
          : forecastService.get(forecast.filters, true)
        : Promise.resolve(null),
    [forecast?.id, forecast?.filters.period],
  );
  const chartForecast = useMemo(() => {
    if (!forecast) return null;
    const points = new Map<
      string,
      { period: string; historical?: number | null; forecast?: number | null }
    >();
    for (const row of history.data?.series ?? []) {
      points.set(row.period, {
        period: row.period,
        historical: row.historical ?? null,
      });
    }
    for (const row of forecast.series) {
      points.set(row.period, {
        ...(points.get(row.period) ?? { period: row.period }),
        forecast: row.forecast,
      });
    }
    return {
      ...forecast,
      historicalContext: history.data?.historicalContext,
      series: [...points.values()].sort((a, b) =>
        a.period.localeCompare(b.period),
      ),
    };
  }, [forecast, history.data]);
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
    : researchAdvisory?.loading || comparisonLoading
      ? "Loading"
      : "Unavailable";
  const evaluationStatus =
    research || comparison?.evaluation?.evaluationStatus === "READY"
      ? "Available"
      : recommendationStatus;
  const storedRun = comparison?.storedRun;
  const scenarioCount = research
    ? Object.keys(research.scenario_evidence).length
    : storedRun &&
      new Set(storedRun.scenarios.map(({ scenario }) => scenario)).size;
  const simulationAvailable =
    research ||
    storedRun?.status === "READY" ||
    storedRun?.rawStatus?.trim().toUpperCase() === "COMPLETED";
  const simulationStatus = simulationAvailable
    ? "Available"
    : researchAdvisory?.loading || comparisonLoading
      ? "Loading"
      : comparisonError || !storedRun
        ? "Unavailable"
        : storedRun.status === "PROVISIONAL"
          ? "Provisional"
          : "Not Ready";
  const statuses = [
    {
      label: "Sales Forecast",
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
                ? twoDecimalQuantity(forecast.demand)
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
            recommendationName ? "Based on Weighted KPI Evaluation" : undefined
          }
        />
      </div>
      <div className="overview-content-grid">
        <Card
          className="overview-trend"
          title="Historical & Forecast Sales"
          subtitle="Weekly quantities · product-level base UOM"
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
              {history.loading ? (
                <p className="chart-note" role="status">
                  Loading historical sales…
                </p>
              ) : history.error ? (
                <p className="chart-note" role="status">
                  Historical sales could not be loaded.{" "}
                  <button
                    className="overview-history-retry"
                    onClick={history.retry}
                  >
                    Retry history
                  </button>
                </p>
              ) : !chartForecast?.series.some(
                  (point) =>
                    typeof point.historical === "number" &&
                    Number.isFinite(point.historical),
                ) ? (
                <p className="chart-note" role="note">
                  Historical sales unavailable for this period. Only the sales
                  forecast is shown.
                </p>
              ) : null}
              {chartForecast && (
                <ForecastChart
                  forecast={chartForecast}
                  dashboard
                  variant="overview"
                />
              )}
              <div className="overview-chart-notes">
                {history.data?.historicalContext?.status === "AVAILABLE" && (
                  <p role="note">
                    Historical sales:{" "}
                    {history.data.historicalContext.productsWithRecords}{" "}
                    products; sales forecast:{" "}
                    {forecast.products} products.
                    {history.data.historicalContext.productsWithRecords !==
                      forecast.products && " Different product coverage."}{" "}
                    Missing weeks remain gaps.
                  </p>
                )}
                <p>
                  Base-UOM quantities are combined across products with
                  different units; this is not revenue.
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
                    {status}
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
  const [params] = useSearchParams();
  return params.get("source") === "legacy" ? (
    <>
      <p role="note">
        Archived workload overview. See the main Overview for the current
        evaluation.
      </p>
      <ArchivedOverview />
    </>
  ) : (
    <CurrentOverview />
  );
}
