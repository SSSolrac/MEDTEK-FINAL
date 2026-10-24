import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowRight,
  TrendingUp,
  CalendarDays,
  ChartNoAxesCombined,
  PackageCheck,
  Boxes,
  SlidersHorizontal,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Card, salesQuantity, PageHeader, State } from "../components/ui";
import { ForecastChart, ForecastHistoryNotice } from "../components/charts";
import { useAnalysisContext } from "../services/state";
import { analyticalNumber, isAvailable } from "../utils/format";
import { fulfillmentWorkload } from "../utils/logistics";
import type { Forecast } from "../types";

const accuracy = (value: unknown, percentage = false) =>
  isAvailable(value)
    ? percentage
      ? `${analyticalNumber(value, 1)}%`
      : analyticalNumber(value, 1)
    : "Not available";

function ForecastStat({
  label,
  value,
  note,
  icon,
  primary = false,
}: {
  label: string;
  value: ReactNode;
  note: string;
  icon: ReactNode;
  primary?: boolean;
}) {
  return (
    <div
      className={`card stat forecast-kpi${primary ? " forecast-kpi-primary" : ""}`}
    >
      <div className="forecast-kpi-heading">
        <div className="stat-label">{label}</div>
        {icon}
      </div>
      <strong>{value}</strong>
      <span>{note}</span>
    </div>
  );
}

function ModelLabel({ model }: { model: string }) {
  return (
    <span
      className={`forecast-model-label ${model === "SARIMA" ? "model-sarima" : model === "Exponential Smoothing" ? "model-smoothing" : ""}`}
    >
      {model}
    </span>
  );
}

// Group only dates actually present in the response, without local timezone shifts.
const monthKey = (period: string) =>
  /^\d{4}-(0[1-9]|1[0-2])-\d{2}$/.test(period) ? period.slice(0, 7) : "undated";
const monthLabel = (key: string) =>
  key === "undated"
    ? "Date unavailable"
    : new Intl.DateTimeFormat("en-PH", {
        month: "long",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(`${key}-01T00:00:00Z`));

function ForecastResults({ forecast }: { forecast: Forecast }) {
  const [month, setMonth] = useState("");
  const allProducts = forecast.filters.product === "All Products";
  const regional = forecast.filters.region !== "All Regions";
  const selectedModel = allProducts
    ? "Per-product selection"
    : forecast.selectedModel || "Not available";
  const selectedPerformance = forecast.performance.find(
    (model) => model.model === selectedModel,
  );
  const series = [...forecast.series].sort((a, b) =>
    a.period.localeCompare(b.period),
  );
  const rows = series.filter((row) => row.forecast !== undefined);
  const months = [...new Set(rows.map((row) => monthKey(row.period)))];
  const selectedMonth = months.includes(month) ? month : (months[0] ?? "");
  const visibleRows = rows.filter(
    (row) => monthKey(row.period) === selectedMonth,
  );
  const monthMaximum = Math.max(
    0,
    ...visibleRows
      .filter((row) => isAvailable(row.forecast))
      .map((row) => Math.abs(row.forecast as number)),
  );
  const forecastRunId = /^forecast-run-(\d+):/.exec(forecast.id)?.[1];
  const historicalPeriods = series
    .filter((row) => isAvailable(row.historical))
    .map((row) => row.period);
  const metrics = [
    { label: "MAE", value: accuracy(selectedPerformance?.mae), unit: "Units" },
    {
      label: "RMSE",
      value: accuracy(selectedPerformance?.rmse),
      unit: "Units",
    },
    {
      label: "MAPE",
      value: accuracy(selectedPerformance?.mape, true),
      unit: "Percent",
    },
    {
      label: "Forecast Bias",
      value: accuracy(selectedPerformance?.bias),
      unit: forecast.methodology.biasUnit || "Unit not available",
    },
  ];
  return (
    <div className="forecast-results">
      <p className="forecast-scope-label">
        {forecast.filters.period} · {forecast.filters.product} ·{" "}
        {forecast.filters.region}
      </p>
      <div className="stats three forecast-summary">
        <ForecastStat
          primary
          icon={<TrendingUp size={18} aria-hidden="true" />}
          label="Forecasted Sales"
          value={salesQuantity(forecast.demand)}
          note={`${forecast.filters.period} · units${regional ? " · Regional allocation" : ""}`}
        />
        <ForecastStat
          icon={<CalendarDays size={18} aria-hidden="true" />}
          label="Forecast Horizon"
          value={salesQuantity(
            forecast.horizon,
            forecast.horizon === 1 ? " week" : " weeks",
          )}
          note={forecast.filters.period}
        />
        <ForecastStat
          icon={<ChartNoAxesCombined size={18} aria-hidden="true" />}
          label="Selected Forecast Model"
          value={<ModelLabel model={selectedModel} />}
          note="Product-level selection"
        />
      </div>
      <Card
        title={`Forecasted Sales Trend (${forecast.filters.period})`}
        subtitle="Weekly sales quantity · units"
        className="forecast-trend-panel"
      >
        <ForecastHistoryNotice forecast={forecast} />
        <ForecastChart forecast={{ ...forecast, series }} dashboard />
      </Card>
      <div
        className={`grid forecast-analysis-grid${allProducts ? " forecast-analysis-portfolio" : ""}`}
      >
        <details className="card forecast-performance-panel">
          <summary>Model Performance</summary>
          <div className="forecast-performance-content">
            {allProducts ? (
              <div className="forecast-performance-empty">
                <ChartNoAxesCombined size={22} aria-hidden="true" />
                <p>Select a product to view its model performance.</p>
              </div>
            ) : (
              <>
                <ModelLabel model={selectedModel} />
                <dl className="forecast-metrics">
                  {metrics.map((metric) => (
                    <div key={metric.label}>
                      <dt>{metric.label}</dt>
                      <dd>{metric.value}</dd>
                      <small>{metric.unit}</small>
                    </div>
                  ))}
                </dl>
                {!forecast.performance.length && (
                  <p className="table-note">
                    Accuracy metrics are unavailable; history sufficiency is
                    unconfirmed.
                  </p>
                )}
                {forecast.performance.length > 0 && (
                  <details className="forecast-model-comparison">
                    <summary>Compare evaluated models</summary>
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Model</th>
                            <th>MAE (units)</th>
                            <th>RMSE (units)</th>
                            <th>MAPE</th>
                            <th>
                              Forecast Bias (
                              {forecast.methodology.biasUnit ||
                                "Unit not available"}
                              )
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {forecast.performance.map((model) => (
                            <tr key={model.model}>
                              <th>
                                {model.model}
                                {model.model === selectedModel && (
                                  <small className="selected">Selected</small>
                                )}
                              </th>
                              <td>{accuracy(model.mae)}</td>
                              <td>{accuracy(model.rmse)}</td>
                              <td>{accuracy(model.mape, true)}</td>
                              <td>{accuracy(model.bias)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                )}
              </>
            )}
          </div>
        </details>
        <Card
          title="Weekly Forecast Breakdown"
          className="forecast-breakdown-panel"
        >
          {months.length ? (
            <>
              <label className="forecast-month-control">
                Forecast month
                <select
                  aria-label="Forecast month"
                  value={selectedMonth}
                  onChange={(event) => setMonth(event.target.value)}
                >
                  {months.map((key) => (
                    <option key={key} value={key}>
                      {monthLabel(key)}
                    </option>
                  ))}
                </select>
              </label>
              <p className="forecast-week-caption">
                Week beginning · {regional ? "allocated sales" : "forecast"}{" "}
                (units)
              </p>
              <ul
                className="forecast-week-list"
                aria-label="Weekly forecast breakdown"
              >
                {visibleRows.map((row) => {
                  const available = isAvailable(row.forecast);
                  const width =
                    available && monthMaximum > 0
                      ? (Math.abs(row.forecast as number) / monthMaximum) * 100
                      : 0;
                  return (
                    <li
                      key={row.period}
                      className={`forecast-week-row${available ? "" : " is-missing"}`}
                    >
                      <div className="forecast-week-labels">
                        <time dateTime={row.period}>{row.period}</time>
                        <strong>{salesQuantity(row.forecast)}</strong>
                      </div>
                      <div className="forecast-week-track" aria-hidden="true">
                        {available && <span style={{ width: `${width}%` }} />}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <p className="forecast-week-scale">
                Bar lengths show quantity magnitude within this month.
              </p>
            </>
          ) : (
            <p className="muted">No forecast rows available.</p>
          )}
        </Card>
      </div>
      <Card
        title="Forecast to Simulation"
        className="forecast-to-simulation-panel"
      >
        <dl className="forecast-workload-summary forecast-workload-flow">
          <div>
            <dt>
              <TrendingUp size={17} aria-hidden="true" />
              Forecasted Sales
            </dt>
            <dd>
              {salesQuantity(forecast.demand, " units")}
              <ArrowRight
                className="forecast-flow-arrow"
                size={19}
                aria-hidden="true"
              />
            </dd>
          </div>
          <div>
            <dt>
              <PackageCheck size={17} aria-hidden="true" />
              Simulation Eligibility
            </dt>
            <dd>
              {salesQuantity(forecast.simulationEligibleProducts)} of{" "}
              {salesQuantity(forecast.products)} products
              <ArrowRight
                className="forecast-flow-arrow"
                size={19}
                aria-hidden="true"
              />
            </dd>
          </div>
          <div>
            <dt>
              <Boxes size={17} aria-hidden="true" />
              Estimated Fulfillment Workload
            </dt>
            <dd
              className={
                forecast.simulationEligibleProducts === 0
                  ? "forecast-ineligible"
                  : undefined
              }
            >
              {forecast.simulationEligibleProducts === 0 ? (
                <>
                  <span>Not eligible for simulation</span>
                  <small>
                    No simulation-eligible products in the selected scope.
                  </small>
                </>
              ) : (
                fulfillmentWorkload(forecast)
              )}
            </dd>
          </div>
        </dl>
        <p className="forecast-flow-note">
          Selected forecast view · Eligibility identifies included products;
          workload also reflects backend quantity and location allocations.
        </p>
        <p className="forecast-flow-note">
          Stored comparisons retain the same original workload for both
          configurations. Changing forecast filters does not rerun the stored
          simulation.
        </p>
        <details className="forecast-technical">
          <summary>Technical Details</summary>
          <dl className="details forecast-context">
            <div>
              <dt>Forecast run ID</dt>
              <dd>{forecastRunId || "Not available"}</dd>
            </div>
            <div>
              <dt>Forecast period</dt>
              <dd>{forecast.filters.period || "Not available"}</dd>
            </div>
            <div>
              <dt>Allocation / location</dt>
              <dd>{forecast.filters.region || "Not available"}</dd>
            </div>
            <div>
              <dt>Historical training coverage</dt>
              <dd>Not available</dd>
            </div>
            {historicalPeriods.length > 0 && (
              <div>
                <dt>Historical observations shown</dt>
                <dd>
                  {historicalPeriods[0]} →{" "}
                  {historicalPeriods[historicalPeriods.length - 1]}
                </dd>
              </div>
            )}
          </dl>
          <p className="forecast-reference">
            Forecast reference: {forecast.id || "Not available"}
          </p>
        </details>
        <div className="card-bottom">
          <Link className="secondary" to="/simulation">
            View Stored Simulation <ArrowRight size={16} />
          </Link>
        </div>
      </Card>
    </div>
  );
}

export default function SalesForecast() {
  const { filters, setFilters, catalog, forecast: f } = useAnalysisContext();
  const [draft, setDraft] = useState(filters);
  useEffect(() => setDraft(filters), [filters]);
  const controls = [
    {
      key: "period",
      label: "Forecast year",
      options: catalog.data?.periods ?? [],
    },
    { key: "product", label: "Product", options: catalog.data?.products ?? [] },
    {
      key: "region",
      label: "Region / Location",
      options: catalog.data?.regions ?? [],
    },
  ] as const;
  return (
    <div className="sales-forecast-page">
      <PageHeader
        eyebrow="FORECASTING"
        title="Sales Forecast"
        description="Review the selected forecast, its accuracy and demand allocation."
      />
      <form
        className="card filters forecast-filters"
        onSubmit={(event) => {
          event.preventDefault();
          setFilters({ ...draft });
        }}
      >
        {controls.map((control) => (
          <label key={control.key}>
            {control.label}
            <select
              aria-label={control.label}
              value={draft[control.key]}
              disabled={!control.options.length || catalog.loading}
              onChange={(event) =>
                setDraft({ ...draft, [control.key]: event.target.value })
              }
            >
              {!control.options.length && (
                <option value="">No options available</option>
              )}
              {control.options.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </label>
        ))}
        <button
          className="primary"
          disabled={
            f.loading || !draft.period || !draft.product || !draft.region
          }
        >
          <SlidersHorizontal size={15} aria-hidden="true" /> Apply Filters
        </button>
      </form>
      {f.loading || f.error || !f.data ? (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="No forecast available"
        />
      ) : (
        <ForecastResults key={f.data.id} forecast={f.data} />
      )}
    </div>
  );
}
