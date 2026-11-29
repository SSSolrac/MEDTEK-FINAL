import { useMemo } from "react";

import {
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  ClipboardCheck,
  Layers3,
  PackageCheck,
} from "lucide-react";
import ArchivedOverview from "./ArchivedOverview";
import { Link, useSearchParams } from "react-router-dom";
import { Card, PageHeader, State, Stat, salesQuantity } from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { finalRecommendationReadiness } from "../utils/recommendation";
import { storedPeriod } from "../utils/storedRun";
import { ForecastChart } from "../components/charts";
import "../styles/overview.css";
import { forecastService } from "../services/api";
import { isAvailable } from "../utils/format";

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
  const recommendationStatus = research
    ? "READY"
    : comparisonLoading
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
      : "Ready";
  const recommendationName = research
    ? research.final_recommendation.distribution_model === "CENTRALIZED"
      ? "Centralized"
      : "Decentralized"
    : recommendation?.scenario;
  const statusClass = (status: string) => {
    const normalized = status.toUpperCase();
    if (normalized.includes("PROVISIONAL")) return "is-provisional";
    if (normalized === "READY" || normalized === "COMPLETED") return "is-ready";
    if (
      normalized.includes("NOT_READY") ||
      normalized === "NOT READY" ||
      normalized === "FAILED" ||
      normalized === "ERROR"
    )
      return "is-not-ready";
    return "is-unavailable";
  };
  const simulationStatus = storedStatus(comparison?.storedRun?.rawStatus);
  const statuses = [
    {
      label: "Sales forecast",
      status: forecastStatus,
      icon: ChartNoAxesCombined,
      detail: forecast
        ? `${forecast.filters.period} · ${forecast.horizon} forecast weeks`
        : "Forecast not available",
    },
    {
      label: "Stored simulation",
      status: simulationStatus,
      icon: Layers3,
      detail: `Period: ${storedPeriod(comparison?.storedRun)}`,
      note: comparison?.storedRun
        ? "Stored run uses a separate workload."
        : "Stored workload metadata unavailable.",
    },
    {
      label: "Recommendation",
      status: recommendationStatus,
      icon: ClipboardCheck,
      detail: recommendationName
        ? `${recommendationName} preferred`
        : "Insufficient recommendation evidence",
      note: research
        ? "Research only · company approval not granted."
        : recommendation?.ready
          ? undefined
          : "Requires final recommendation evidence.",
    },
  ];

  return (
    <div className="overview-page overview-dashboard">
      <PageHeader eyebrow="" title="Overview" />
      <div className="stats overview-stats overview-summary">
        <Stat
          label="Forecast quantity"
          icon={<ChartNoAxesCombined size={19} strokeWidth={1.7} />}
          value={
            forecast ? salesQuantity(forecast.demand) : forecastUnavailable
          }
          note={
            forecast
              ? `${forecast.filters.period} · base-UOM quantities; units vary by product`
              : savedForecast.error || "Forecast unavailable"
          }
        />
        <Stat
          label="Forecast coverage"
          icon={<PackageCheck size={19} strokeWidth={1.7} />}
          value={
            forecast ? `${forecast.products} products` : forecastUnavailable
          }
          note={
            forecast
              ? `${forecast.horizon} weeks · saved forecast coverage`
              : "Forecast coverage unavailable"
          }
        />
        <Stat
          label="Recommendation readiness"
          icon={<ClipboardCheck size={19} strokeWidth={1.7} />}
          value={research ? "Research only" : recommendationStatus}
          note={
            research
              ? "Weighted evaluation ready"
              : recommendation?.ready
                ? "Recommendation evidence available"
                : "Requires final recommendation evidence"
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
          title="Analysis Readiness"
          className="overview-readiness overview-evidence"
        >
          <div className="overview-evidence-list">
            {statuses.map(({ label, status, icon: Icon, detail, note }) => (
              <div className="overview-evidence-item" key={label}>
                <div className="overview-evidence-title">
                  <Icon size={16} aria-hidden="true" />
                  <h3>{label}</h3>
                  <strong
                    className={`overview-readiness-status ${statusClass(status)}`}
                  >
                    {status
                      .replaceAll("_", " ")
                      .toLowerCase()
                      .replace(/^./, (letter) => letter.toUpperCase())}
                  </strong>
                </div>
                <p>{detail}</p>
                {note && (
                  <p
                    className={
                      label === "Recommendation" && research
                        ? "overview-approval-note"
                        : "overview-evidence-note"
                    }
                  >
                    {note}
                  </p>
                )}
              </div>
            ))}
          </div>
          {comparisonError && (
            <p className="overview-evidence-note" role="status">
              {comparisonError}
            </p>
          )}
          {research && (
            <p className="overview-research-scope">
              Research simulation available · {research.products} physical
              products.
            </p>
          )}
          <div className="overview-evidence-actions">
            <Link className="overview-text-link" to="/simulation">
              View simulation <ArrowRight size={14} />
            </Link>
            <Link className="overview-text-link" to="/decision">
              View recommendation evidence <ArrowRight size={14} />
            </Link>
          </div>
        </Card>
      </div>
      <Card
        title="Distribution Configurations"
        className="overview-configurations"
      >
        <div
          className="overview-configuration-table"
          role="table"
          aria-label="Distribution configurations"
        >
          <div role="row">
            <strong role="cell">
              <i className="overview-scenario-dot centralized" />
              Centralized
            </strong>
            <p role="cell">
              Supplier <ArrowRight size={14} aria-label="to" />
              Manila <ArrowRight size={14} aria-label="to" />
              Customer
            </p>
          </div>
          <div role="row">
            <strong role="cell">
              <i className="overview-scenario-dot decentralized" />
              Decentralized
            </strong>
            <p role="cell">
              Supplier <ArrowRight size={14} aria-label="to" />
              <span>Manila &amp; regional hubs</span>
              <ArrowRight size={14} aria-label="to" />
              Customer
            </p>
          </div>
        </div>
        <Link className="primary" to="/comparison">
          View scenario comparison <ArrowRight size={16} />
        </Link>
      </Card>
    </div>
  );
}

export default function Overview() {
  const [params] = useSearchParams();
  return params.get("source") === "legacy" ? (
    <>
      <p role="note">
        Archived workload overview; the research evaluation is shown on the main
        Overview.
      </p>
      <ArchivedOverview />
    </>
  ) : (
    <CurrentOverview />
  );
}
