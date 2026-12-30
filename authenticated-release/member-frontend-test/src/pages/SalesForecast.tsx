import { datasetName, displayLabel, evidenceText } from "../utils/displayLabels";
import { useEffect, useState, type ReactNode } from "react";
import "../styles/sales-forecast.css";
import {
  ArrowRight,
  TrendingUp,
  CalendarDays,
  ChartNoAxesCombined,
  SlidersHorizontal,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { Card, salesQuantity, PageHeader, State } from "../components/ui";
import { ForecastChart, ForecastHistoryNotice } from "../components/charts";
import { useAnalysisContext, useResource } from "../services/state";
import {
  analyticalNumber,
  isAvailable,
  twoDecimalQuantity,
  whole,
} from "../utils/format";
import type { Forecast, SalesCategory } from "../types";
import { productCategoryLabel } from "../utils/historicalPresentation";
import { request } from "../services/http";
import ForecastTraceSearch from "../components/ForecastTraceSearch";
import HostedHistoricalContext from "../components/HostedHistoricalContext";
import { calendarWeeks, periodSums } from "../utils/forecastPeriods";
import { downloadCsv } from "../utils/csv";
import {
  getRevisedForecastScenarios,
  toRevisedForecast,
  type RevisedForecastScenario,
} from "../services/revisedForecast";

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
}: {
  label: string;
  value: ReactNode;
  note: string;
  icon: ReactNode;
}) {
  return (
    <div className="card stat forecast-kpi">
      <div className="forecast-kpi-heading">
        <div className="stat-label">{label}</div>
        {icon}
      </div>
      <strong>{value}</strong>
      {note && <span>{note}</span>}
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
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(`${key}-01T00:00:00Z`));

const displayForecastQuantity = (value: unknown) =>
  isAvailable(value) ? analyticalNumber(value, 3) : "Not available";

type ForecastContext = {
  categoryGroups: string[];
  categoryStatuses: string[];
  categoryFilter: string;
  categorySource: string;
  selectionReason: string | null;
  classifications: Record<string, SalesCategory>;
  unit: string | null;
  units: Record<string, number>;
  eligible: number;
  unresolved: number;
  products: number;
  unitHash: string;
  total: number;
  coverage: number | null;
  unallocated: number;
  series: Forecast["series"];
  history: Forecast["series"];
  historyAvailable?: boolean;
  historyReason?: string;
  observedProducts: number;
  members: string[];
  recordedSkuWeeks: number;
  missing: string[];
  missingMape: number;
  folds: number | null;
  observations: number | null;
  conversionTargets?: string[];
  conversion?: { target: string; total: string | null; products: number; sha256: string } | null;
  observedConversionTargets?: string[];
  observedConversionPreview?: { target: string; subtotal: string | null; covered: number; excluded: number; products: number; sha256: string } | null;
};

function LocalForecast({ source, category, classifications }: {
  source: Forecast; category: string; classifications: Record<string, SalesCategory>;
}) {
  const [unit, setUnit] = useState("");
  const [targetUnit, setTargetUnit] = useState("");
  const [observedTarget, setObservedTarget] = useState("");
  const query = new URLSearchParams({ ...source.filters, unit, category, target_unit: targetUnit, observed_target: observedTarget });
  const { data, loading, error, retry } = useResource(
    () => request<Omit<ForecastContext, "classifications">>("/forecast-context?" + query), [source.id, unit, category, targetUnit, observedTarget],
  );
  if (loading || !data || (unit && data.unit !== unit))
    return <State loading={loading} error={error} retry={retry} />;
  const portfolio = source.filters.product === "All Products";
  const classification = classifications[source.filters.product];
  const statusCounts = data.members.reduce<Record<string, number>>((counts, sku) => {
    const status = classifications[sku]?.status ?? "Unclassified";
    counts[status] = (counts[status] ?? 0) + 1;
    return counts;
  }, {});
  const scoped = {
    ...source, demand: data.total, products: data.products,
    series: [...data.history, ...data.series],
  };
  return <>
    <p className="forecast-scope-label">
      {portfolio ? <>Applied category: {category ? productCategoryLabel(category) : "All categories"}.</> :
        classification && <>Category: {classification.labels.map(productCategoryLabel).join(" / ") || "Unclassified"} ({classification.status}).</>}
      {" "}Source: {data.categorySource}. Only approved SKU mappings qualify as verified.
      {!portfolio && classification?.basis && <> Evidence: {classification.basis}.
        {" "}Sales labels: {classification.salesLabels?.join(" / ") || "None"}.
        {" "}Master labels: {classification.masterLabels?.join(" / ") || "None"}.</>}
    </p>
    {portfolio && <p className="forecast-scope-label">
      <label>Base unit{" "}
        <select value={data.unit ?? ""} onChange={(event) => { setUnit(event.target.value); setObservedTarget(""); }}>
          {Object.entries(data.units).map(([code, count]) =>
            <option key={code} value={code}>{code} ({count} {count === 1 ? "SKU" : "SKUs"})</option>)}
        </select>
      </label>{" "}
      Quantities cover {data.products} of {data.eligible} SKUs with a forecast for this region.
      {" "}{data.unresolved} lack a confirmed unit and are available individually.
      {!data.conversionTargets?.length && " No reviewed pack conversions are configured."}
    </p>}
    {portfolio && <p className="forecast-scope-label">
      Totals sum the existing SKU forecasts for the selected category and base unit.
      {" "}Categories are grouping labels; the forecasts are not trained as category-level models.
      {" "}Included SKU classifications: {Object.entries(statusCounts)
        .map(([status, count]) => `${status} ${count}`).join(" · ") || "None"}.
      {" "}Provisional labels do not establish brand or replacement-model equivalence.
    </p>}
    {!!data.conversionTargets?.length && <p className="forecast-scope-label">
      <label>Conversion preview{" "}
        <select value={targetUnit} onChange={event => setTargetUnit(event.target.value)}>
          <option value="">Source units</option>
          {data.conversionTargets.map(code => <option key={code} value={code}>{code}</option>)}
        </select>
      </label>{" "}
      {data.conversion && (data.conversion.total === null
        ? "Conversion unavailable for this entire selection. Some SKUs lack confirmed units or factors."
        : `Full filtered selection: ${displayForecastQuantity(Number(data.conversion.total))} ${data.conversion.target} across ${data.conversion.products} SKUs. Reference ${data.conversion.sha256}.`)}
    </p>}
    {!!data.observedConversionTargets?.length && <div className="forecast-scope-label">
      <label>Exploratory transaction unit{" "}<select value={observedTarget} onChange={event => setObservedTarget(event.target.value)}>
        <option value="">No preview</option>
        {data.observedConversionTargets.map(code => <option key={code} value={code}>{code}</option>)}
      </select></label>
      <p>Invoice-derived ratios are unapproved and may vary by SKU. This preview covers only the selected base-unit cohort.</p>
      {data.observedConversionPreview && <p>
        Covered subtotal {data.observedConversionPreview.subtotal === null ? "unavailable" : displayForecastQuantity(Number(data.observedConversionPreview.subtotal))} {data.observedConversionPreview.target} across {data.observedConversionPreview.covered} of {data.observedConversionPreview.products} SKUs.
        {" "}{data.observedConversionPreview.excluded} excluded. Reference {data.observedConversionPreview.sha256}.
      </p>}
    </div>}
    {data.coverage !== null && <p className="forecast-scope-label">
      Geographic shares cover {data.coverage.toFixed(1)}% of the national forecast for these SKUs.
      {" "}{displayForecastQuantity(data.unallocated)} {data.unit ?? "source quantities"} remain unallocated.
    </p>}
    <ForecastResults key={data.unit} forecast={scoped} context={{ ...data, classifications }} />
  </>;
}

function ForecastResults({ forecast, context }: { forecast: Forecast; context?: ForecastContext }) {
  const [month, setMonth] = useState("");
  const [periodView, setPeriodView] = useState<"weekly" | "monthly" | "annual">("weekly");
  const allProducts = forecast.filters.product === "All Products";
  const regional = forecast.filters.region !== "All Regions";
  const selectedModel =
    forecast.selectedModel && forecast.selectedModel !== "Per-product selection"
      ? forecast.selectedModel
      : forecast.productModels?.find(
          ({ product }) => product === forecast.filters.product,
        )?.model;
  const modelFamilies = [
    ...new Set(forecast.productModels?.map(({ model }) => model) ?? []),
  ];
  const quantityUnit =
    context ? context.unit ?? "Source quantity · unit unresolved" :
      allProducts && forecast.products > 1 ? "Mixed Base Units" : "Base Units";
  const productTrace = !allProducts
    ? forecast.provenance?.modelDetails?.find((model) => model.Product_ID === forecast.filters.product)
    : undefined;
  const validationModel = productTrace?.Selected_Model === "EXPONENTIAL_SMOOTHING"
    ? "Exponential Smoothing" : productTrace?.Selected_Model ?? selectedModel;
  const selectedPerformance = forecast.performance.find((model) => model.model === validationModel);
  function exportModelTrace() {
    const members = context && new Set(context.members);
    const models = (forecast.provenance?.modelDetails ?? []).filter(
      (model) => !members || members.has(model.Product_ID),
    );
    downloadCsv("medtek-forecast-model-trace.csv",
      ["Product", "Selected model", "Selected configuration", "Final model", "Final configuration",
        "Fit status", "Fallback reason", "Training start", "Training end", "Training weeks", "Source SHA256", "Selection SHA256", "Region filter", "Forecast year", "Unit basis", "Category", "Category status", "Category source"],
      models.map((model) => [
        model.Product_ID, model.Selected_Model, model.Selected_Configuration, model.Final_Model_Used,
        model.Final_Configuration_Used, model.Final_Fit_Status, evidenceText(model.Fallback_Reason ?? ""),
        model.Training_Start_Week, model.Training_End_Week, model.Training_Weeks,
        forecast.provenance?.sha256, forecast.provenance?.selectionSha256,
        forecast.filters.region, forecast.filters.period, quantityUnit,
        context?.classifications[model.Product_ID]?.labels.map(productCategoryLabel).join(" / ") || "Unclassified",
        context?.classifications[model.Product_ID]?.status ?? "Unavailable", context?.categorySource,
      ]));
  }
  const series = [...forecast.series].sort((a, b) =>
    a.period.localeCompare(b.period),
  );
  const forecastRows = series.filter((row) => "forecast" in row);
  const rows = context ? calendarWeeks(forecastRows, forecast.filters.period) : forecastRows;
  const periodTotals = periodSums(rows, periodView === "annual");
  const months = [...new Set(rows.map((row) => monthKey(row.period)))];
  const selectedMonth = months.includes(month) ? month : (months[0] ?? "");
  const visibleRows = rows.filter(
    (row) => monthKey(row.period) === selectedMonth,
  );
  function exportCurrentView() {
    const entries = periodView === "weekly"
      ? visibleRows.map((row) => ({
          period: row.period,
          quantity: isAvailable(row.forecast) ? row.forecast : null,
          weeks: 1,
          status: isAvailable(row.forecast) ? "Available" : "Incomplete",
        }))
      : [...periodTotals.entries()].map(([period, entry]) => ({
          period,
          quantity: entry.incomplete ? null : entry.total,
          weeks: entry.weeks,
          status: entry.incomplete ? "Incomplete" : "Available",
        }));
    downloadCsv(`medtek-forecast-${periodView}.csv`,
      ["Period", "View", "Product filter", "Region filter", "Quantity", "Weeks", "Status", "Unit basis", "Grouping", "Source SHA256", "SKU count", "Unit reference SHA256", "Regional shares SHA256", "Category status", "Category filter", "Categories included", "Category source"],
      entries.map((entry) => [
        entry.period, periodView, forecast.filters.product, forecast.filters.region,
        entry.quantity, entry.weeks, entry.status, quantityUnit,
        "Sunday start", forecast.provenance?.sha256 ?? "Not supplied",
        forecast.products, context?.unitHash, regional ? forecast.regionalAllocation?.sha256 : "",
        context?.categoryStatuses.join(" / ") ?? "Unavailable",
        context?.categoryFilter ? productCategoryLabel(context.categoryFilter) : "All categories",
        context?.categoryGroups.map(productCategoryLabel).join(" / "), context?.categorySource,
      ]));
  }
  const monthMaximum = Math.max(
    0,
    ...visibleRows
      .filter((row) => isAvailable(row.forecast))
      .map((row) => Math.abs(row.forecast as number)),
  );
  const metrics = [
    { label: "MAE", value: accuracy(selectedPerformance?.mae), unit: quantityUnit },
    {
      label: "RMSE",
      value: accuracy(selectedPerformance?.rmse),
      unit: quantityUnit,
    },
    {
      label: "MAPE",
      value: accuracy(selectedPerformance?.mape, true),
      unit: "Percent",
    },
    {
      label: "Forecast Bias",
      value: accuracy(selectedPerformance?.bias),
      unit: quantityUnit,
    },
  ];
  return (
    <div className="forecast-results">
      <p className="forecast-scope-label" role="note">
        Weekly quantities estimate demand using historical sales as a proxy. Sales can omit
        lost orders and unmet demand during stockouts. Regional estimates apply historical
        sales shares to national product forecasts.
      </p>
      {forecast.provenance && <div className="forecast-actions">
        <a className="secondary" href="/api/forecasts/export" download>Download full source product-week CSV (unfiltered)</a>
        <ForecastTraceSearch key={forecast.id} filters={forecast.filters}
          category={context?.categoryFilter} unit={context?.unit ?? undefined} />
        <details>
          <summary>Forecast source and approval</summary>
          <p>Training histories vary by product and end on December 28, 2025. The research
            history includes modeled quantities for 2021–2024 based on 2025 sales. Observed 2025
            sales provide context. Forecasts are estimates, not orders or observed future sales.</p>
          <dl>
            <dt>Dataset</dt><dd>{datasetName(forecast.provenance.artifact)}</dd>
            <dt>Source checksum (SHA-256)</dt><dd>{forecast.provenance.sha256}</dd>
            <dt>Research selection</dt><dd>{displayLabel(forecast.provenance.researchSelection)}</dd>
            <dt>Company implementation approval</dt><dd>{displayLabel(forecast.provenance.companyImplementationApproval)}</dd>
            <dt>Scope</dt><dd>{displayLabel(forecast.provenance.scope)}</dd>
          </dl>
        </details>
        {!!forecast.provenance.modelDetails?.length && <button type="button" className="secondary" onClick={exportModelTrace}>
          Download model trace CSV
        </button>}
        {!allProducts && forecast.provenance.modelDetails?.map(model => <dl key={model.Product_ID}>
          <dt>Selected model</dt><dd>{displayLabel(model.Selected_Model)}</dd>
          <dt>Selected configuration</dt><dd>{model.Selected_Configuration}</dd>
          <dt>Final model used</dt><dd>{displayLabel(model.Final_Model_Used)}</dd>
          <dt>Final model configuration</dt><dd>{model.Final_Configuration_Used}</dd>
          <dt>Fit status</dt><dd>{displayLabel(model.Final_Fit_Status)}</dd>
          <dt>Fallback reason</dt><dd>{evidenceText(model.Fallback_Reason || 'No fallback recorded')}</dd>
          <dt>Training period</dt><dd>{model.Training_Start_Week}–{model.Training_End_Week} · {model.Training_Weeks} weeks</dd>
        </dl>)}
      </div>}
      <div className="stats three forecast-summary">
        <ForecastStat
          icon={<TrendingUp size={18} aria-hidden="true" />}
          label="Forecast Quantity"
          value={displayForecastQuantity(forecast.demand)}
          note={`${quantityUnit}${regional ? " · Regional allocation" : ""}`}
        />
        <ForecastStat
          icon={<CalendarDays size={18} aria-hidden="true" />}
          label="Forecast Horizon"
          value={salesQuantity(
            forecast.horizon,
            forecast.horizon === 1 ? " Week" : " Weeks",
          )}
          note={forecast.filters.period}
        />
        <ForecastStat
          icon={<ChartNoAxesCombined size={18} aria-hidden="true" />}
          label={allProducts ? "Forecast Models" : "Final Forecast Model"}
          value={
            allProducts
              ? modelFamilies.length > 0
                ? `${modelFamilies.length} Model ${modelFamilies.length === 1 ? "Family" : "Families"}`
                : "Not available"
              : (selectedModel ?? "Not available")
          }
          note={allProducts ? modelFamilies.join(" · ") : ""}
        />
      </div>
      <div className="saved-forecast-visuals">
        <Card
          title={`Demand Forecast Trend (${forecast.filters.period})`}
          subtitle={`Weekly forecast quantity · ${quantityUnit}`}
          className="forecast-trend-panel"
        >
          {context?.historyAvailable === false ? <div className="chart-note">
            <p>{context.historyReason} Historical quantities are excluded from this chart.</p>
          </div> : context ? <div className="chart-note">
            <p>Observed 2025 sales · {context.observedProducts} of {context.products} forecast SKUs
              have eligible records for this region. {53 - context.missing.length} of 53 Sunday-start
              weeks have records. Boundary weeks include only 2025 dates. Missing weeks stay blank.
              {allProducts && ` Records cover ${context.recordedSkuWeeks.toLocaleString()} of ${(53 * context.products).toLocaleString()} SKU-weeks. Weekly totals include only recorded sales.`}</p>
            {!!context.missing.length && <details><summary>Missing weeks ({context.missing.length})</summary>
              {context.missing.join(", ")}</details>}
            <p>The 2021–2024 revised scenario is modeled and uses ISO weeks. It is excluded from observed sales.
              {!context.unit && " Unit not confirmed. Historical quantities cannot be compared."}</p>
          </div> : <ForecastHistoryNotice forecast={forecast} />}
          <ForecastChart forecast={{ ...forecast, series }} dashboard />
        </Card>
        <Card className="forecast-breakdown-panel">
          <div className="card-heading saved-forecast-breakdown-heading">
            <h2>{periodView === "weekly" ? "Weekly" : periodView === "monthly" ? "Monthly" : "Annual"} Forecast Breakdown</h2>
            <select aria-label="Forecast time view" value={periodView}
              onChange={(event) => setPeriodView(event.target.value as typeof periodView)}>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="annual">Annual</option>
            </select>
            {periodView === "weekly" && months.length > 0 && (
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
            )}
          </div>
          <button type="button" className="secondary" onClick={exportCurrentView}
            disabled={periodView === "weekly" ? !visibleRows.length : !periodTotals.size}>
            Download current view CSV
          </button>
          <p className="forecast-week-caption">Weekly export follows the selected month. Monthly and annual exports include all displayed periods.</p>
          {periodView !== "weekly" ? (
            <>
              <p className="forecast-week-caption">
                Sum of forecast weeks by week-start {periodView === "annual" ? "year" : "month"} · {quantityUnit}.
                Boundary weeks belong to their start period. Coverage may be partial.
              </p>
              {periodTotals.size ? (
                <ul className="forecast-week-list" aria-label={`${periodView} forecast totals`}>
                  {[...periodTotals.entries()].map(([period, entry]) => (
                    <li className="forecast-week-row" key={period}>
                      <div className="forecast-week-labels">
                        <span>{periodView === "monthly" ? monthLabel(period) : period} · {entry.weeks} weeks</span>
                        <strong>{entry.incomplete ? "Incomplete data" : displayForecastQuantity(entry.total)}</strong>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : <p className="muted">No dated forecast rows available.</p>}
            </>
          ) : months.length ? (
            <>
              <p className="forecast-week-caption">
                Week beginning · {quantityUnit}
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
                        <time dateTime={row.period} title={row.period}>
                          {displayBreakdownDate(row.period)}
                        </time>
                        <strong>{displayForecastQuantity(row.forecast)}</strong>
                      </div>
                      <div className="forecast-week-track" aria-hidden="true">
                        {available && <span style={{ width: `${width}%` }} />}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <p className="forecast-week-scale">Scale: Monthly maximum.</p>
            </>
          ) : (
            <p className="muted">No forecast rows available.</p>
          )}
        </Card>
      </div>
      <details
        className="card forecast-performance-panel"
        open={allProducts || undefined}
      >
        <summary>Model Performance</summary>
        <div className="forecast-performance-content">
          {forecast.modelAssignmentCounts && (
            <div className="table-scroll" role="region" aria-label="Model assignment counts" tabIndex={0}>
              <table>
                <caption>{forecast.filters.region === "All Regions" ? "National" : forecast.filters.region} model assignments for {forecast.modelAssignmentCounts.products} products{allProducts && " · all units"} · before category and base-unit filters</caption>
                <thead><tr><th>Model</th><th>Selected</th><th>Final used</th></tr></thead>
                <tbody>
                  {[...Object.keys(forecast.modelAssignmentCounts.selected), ...Object.keys(forecast.modelAssignmentCounts.final)]
                    .filter((key, index, keys) => keys.indexOf(key) === index)
                    .map((key) => [key, key === "EXPONENTIAL_SMOOTHING" ? "Exponential Smoothing" : key] as const)
                    .map(([key, label]) => (
                    <tr key={key}><th scope="row">{label}</th>
                      <td>{whole(forecast.modelAssignmentCounts!.selected[key] ?? 0)}</td>
                      <td>{whole(forecast.modelAssignmentCounts!.final[key] ?? 0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>Fallback products · {whole(forecast.modelAssignmentCounts.fallbacks)}</p>
            </div>
          )}
          <p>Saved national SKU backtests. MAPE excludes zero actuals. Bias is mean(actual − forecast); positive values indicate underforecasting. Rolling validation compares predictions against later weeks. The model with more wins on MAE,
            RMSE and absolute bias is selected for each product. RMSE breaks ties. MAPE is descriptive.</p>
          {context?.selectionReason && <p>Why this model was selected: {context.selectionReason.replace(/\bES\b/g, "Exponential Smoothing")}</p>}
          {allProducts ? (
            <p className="forecast-performance-empty">
              Select a product to compare saved errors. MAPE can exceed 100%.
              {context && ` ${context.missingMape} products lack MAPE for both families.`}
            </p>
          ) : (
            <>
              {selectedPerformance && <ModelLabel model={selectedPerformance.model} />}
              <p>Selected-model validation.
                {context && ` ${context.folds} folds · ${context.observations} observations.`}
                {productTrace?.Final_Fit_Status === "FALLBACK_ES" && " Final fit fell back to Exponential Smoothing. The scores below belong to the original SARIMA selection."}
              </p>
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
                  <div
                    className="table-scroll"
                    role="region"
                    aria-label="Forecast model comparison"
                    tabIndex={0}
                  >
                    <table>
                      <thead>
                        <tr>
                          <th>Model</th>
                          <th>MAE ({quantityUnit})</th>
                          <th>RMSE ({quantityUnit})</th>
                          <th>MAPE</th>
                          <th>
                            Forecast Bias (
                            {quantityUnit}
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
                                <small className="selected">Final used</small>
                              )}
                              {productTrace?.Selected_Model === (model.model === "Exponential Smoothing" ? "EXPONENTIAL_SMOOTHING" : model.model) && (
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
    </div>
  );
}

function packageScope(scenario: RevisedForecastScenario, product: string) {
  const rows =
    product === "All Products"
      ? scenario.rows
      : scenario.rows.filter((row) => row.productId === product);
  return {
    products: new Set(rows.map((row) => row.productId)).size,
    records: rows.length,
    weeks: new Set(rows.map((row) => row.week)).size,
  };
}

function weeklyTotals(scenario: RevisedForecastScenario, product: string) {
  const totals = new Map<string, number>();
  for (const row of scenario.rows) {
    if (product !== "All Products" && row.productId !== product) continue;
    totals.set(row.week, (totals.get(row.week) ?? 0) + row.quantity);
  }
  return scenario.weeks.map((week) => ({
    period: week,
    forecast: totals.get(week) ?? 0,
  }));
}

function ModelInformation({
  scenario,
  product,
}: {
  scenario: RevisedForecastScenario;
  product: string;
}) {
  const productDetail =
    product === "All Products"
      ? null
      : (scenario.rows.find((row) => row.productId === product) ?? null);
  const modelName = (name: string) =>
    name === "EXPONENTIAL_SMOOTHING" ? "Exponential Smoothing" : name;
  const validation = [
    ["MAE", scenario.meanMae],
    ["RMSE", scenario.meanRmse],
    ["Bias", scenario.meanBias],
  ] as const;
  return (
    <div className="sales-model-content">
      {productDetail ? (
        <>
          <h3>{product}</h3>
          <dl className="sales-product-model">
            <div>
              <dt>Selected model</dt>
              <dd>{modelName(productDetail.selectedModel)}</dd>
            </div>
            <div>
              <dt>Final Model Used</dt>
              <dd>{modelName(productDetail.finalModel)}</dd>
            </div>
            <div>
              <dt>Selected configuration</dt>
              <dd>{productDetail.selectedConfiguration ?? "Not returned"}</dd>
            </div>
            <div>
              <dt>Final configuration</dt>
              <dd>{productDetail.finalConfiguration ?? "Not returned"}</dd>
            </div>
            <div>
              <dt>Final fit status</dt>
              <dd>{productDetail.finalFitStatus}</dd>
            </div>
            <div>
              <dt>Fallback reason</dt>
              <dd>{productDetail.fallbackReason ?? "No fallback recorded"}</dd>
            </div>
          </dl>
        </>
      ) : (
        <>
          <h3>All-Product Model Counts</h3>
          <div className="sales-model-table-wrap">
            <table className="sales-model-table">
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Selected</th>
                  <th scope="col">Final Model Used</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">SARIMA</th>
                  <td>{whole(scenario.selectedModels.SARIMA ?? 0)}</td>
                  <td>{whole(scenario.finalModels.SARIMA ?? 0)}</td>
                </tr>
                <tr>
                  <th scope="row">Exponential Smoothing</th>
                  <td>
                    {whole(scenario.selectedModels.EXPONENTIAL_SMOOTHING ?? 0)}
                  </td>
                  <td>
                    {whole(scenario.finalModels.EXPONENTIAL_SMOOTHING ?? 0)}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <dl className="sales-model-diagnostics">
            <div>
              <dt>Fallback products</dt>
              <dd>{whole(scenario.fallbackProducts)}</dd>
            </div>
            <div>
              <dt>Final-fit failures</dt>
              <dd>{whole(scenario.fitFailures)}</dd>
            </div>
            <div>
              <dt>Clipped forecast points</dt>
              <dd>{whole(scenario.clippedPoints)}</dd>
            </div>
          </dl>
        </>
      )}
      {validation.some(([, value]) => isAvailable(value)) ? (
        <div className="sales-validation">
          <h3>All-Product Retrospective Validation</h3>
          <dl className="sales-model-diagnostics">
            {validation
              .filter(([, value]) => isAvailable(value))
              .map(([label, value]) => (
                <div key={label}>
                  <dt>{label} (base UOM)</dt>
                  <dd>{salesQuantity(value)}</dd>
                </div>
              ))}
          </dl>
          <p>
            Retrospective validation does not measure realized forecast
            accuracy.
          </p>
        </div>
      ) : (
        <p className="sales-model-note">
          Retrospective validation scores are unavailable for this forecast.
        </p>
      )}
    </div>
  );
}

const displayBreakdownDate = (period: string) => {
  const date = new Date(`${period}T00:00:00Z`);
  return /^\d{4}-\d{2}-\d{2}$/.test(period) && !Number.isNaN(date.getTime())
    ? new Intl.DateTimeFormat("en-PH", {
        month: "short",
        day: "numeric",
        timeZone: "UTC",
      }).format(date)
    : period;
};

const displayWeek = (period: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(period)
    ? new Intl.DateTimeFormat("en-PH", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(`${period}T00:00:00Z`))
    : period;

function CurrentForecastAnalysis({ forecast }: { forecast: Forecast }) {
  const [month, setMonth] = useState("");
  const series = [...forecast.series].sort((a, b) =>
    a.period.localeCompare(b.period),
  );
  const rows = series.filter((row) => row.forecast !== undefined);
  const months = [...new Set(rows.map((row) => monthKey(row.period)))];
  const selectedMonth = months.includes(month) ? month : (months[0] ?? "");
  const visibleRows = rows.filter(
    (row) => monthKey(row.period) === selectedMonth,
  );
  return (
    <div className="sales-analysis-layout">
      <Card title="Weekly Forecast" className="sales-trend-panel">
        <div className="sales-chart-scope">
          <span>{forecast.filters.product}</span>
          <span>Base-UOM quantity</span>
        </div>
        <ForecastChart
          forecast={{ ...forecast, series }}
          dashboard
          variant="sales"
        />
      </Card>
      <Card title="Weekly Forecast Breakdown" className="sales-breakdown-panel">
        {months.length ? (
          <>
            <label className="sales-month-control">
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
            <table
              className="sales-week-table"
              aria-label="Weekly forecast breakdown"
            >
              <thead>
                <tr>
                  <th scope="col">Week</th>
                  <th scope="col">Forecasted Quantity</th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => (
                  <tr key={row.period}>
                    <th scope="row">
                      <time dateTime={row.period} title={row.period}>
                        {displayWeek(row.period)}
                      </time>
                    </th>
                    <td
                      title={
                        isAvailable(row.forecast)
                          ? String(row.forecast)
                          : undefined
                      }
                    >
                      {salesQuantity(row.forecast)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="sales-table-note">Base-UOM quantities</p>
          </>
        ) : (
          <p className="muted">No forecast rows available.</p>
        )}
      </Card>
    </div>
  );
}

function CurrentSalesForecast() {
  const resource = useResource(() => getRevisedForecastScenarios());
  // Keep the existing evaluated package and all product/quantity bindings.
  const scenario = resource.data?.scenarios.baseline;
  const [product, setProduct] = useState("All Products");
  const productOptions = scenario
    ? [
        "All Products",
        ...Array.from(
          new Set(scenario.rows.map((row) => row.productId)),
        ).sort(),
      ]
    : ["All Products"];
  const selectedProduct = product !== "All Products";
  const scope = scenario ? packageScope(scenario, product) : null;
  return (
    <div className="sales-forecast-page sales-forecast-dashboard">
      <PageHeader
        eyebrow=""
        title="Demand Forecast"
        action={
          <Link className="sales-archive-link" to="/forecast?source=legacy">
            Archived Forecasts <ArrowRight size={14} />
          </Link>
        }
      />
      <div className="sales-selection-band">
        <form
          className="sales-product-control"
          onSubmit={(event) => event.preventDefault()}
        >
          <label>
            Product
            <select
              aria-label="Product"
              value={product}
              onChange={(event) => setProduct(event.target.value)}
              disabled={!resource.data}
            >
              {productOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <span>
            {selectedProduct
              ? "Product-level forecast"
              : scope
                ? `${scope.products} products`
                : resource.loading
                  ? "Loading product scope…"
                  : "Product scope unavailable"}
          </span>
        </form>
        <div className="sales-quantity-metric">
          <span>Forecasted Quantity</span>
          <strong>
            {scenario
              ? salesQuantity(
                  weeklyTotals(scenario, product).reduce(
                    (sum, row) => sum + row.forecast,
                    0,
                  ),
                )
              : resource.loading
                ? "Loading"
                : "Unavailable"}
          </strong>
          <small>
            {selectedProduct
              ? "Base-UOM quantity · not revenue"
              : "Mixed base-UOM quantities; units vary by product"}
          </small>
        </div>
        <div className="sales-horizon-metric">
          <span>Forecast horizon</span>
          <strong>
            {scenario
              ? `${scenario.weeks.length} weeks`
              : resource.loading
                ? "Loading"
                : "Unavailable"}
          </strong>
          <small>
            {scenario
              ? `${displayWeek(scenario.weeks[0])} – ${displayWeek(scenario.weeks.at(-1)!)}`
              : "Date range unavailable"}
          </small>
        </div>
      </div>
      {!scenario ? (
        <State
          loading={resource.loading}
          error={resource.error}
          retry={resource.retry}
          empty="Forecast results are unavailable."
        />
      ) : (
        <>
          <CurrentForecastAnalysis
            key={`${scenario.key}-${product}`}
            forecast={toRevisedForecast(scenario, product)}
          />
          <details className="card sales-model-details">
            <summary>
              Model Details<span aria-hidden="true">+</span>
            </summary>
            <ModelInformation scenario={scenario} product={product} />
          </details>
        </>
      )}
    </div>
  );
}

function ArchivedSalesForecast() {
  const { filters, setFilters, catalog, forecast: f } = useAnalysisContext();
  const [draft, setDraft] = useState(filters);
  const [category, setCategory] = useState("");
  const [pendingCategory, setPendingCategory] = useState("");
  const classifications = catalog.data?.salesCategories;
  const displayNames = catalog.data?.productDisplay;
  const categories = [...new Set(Object.values(classifications ?? {}).map(item => item.group))].sort();
  const productOptions = (catalog.data?.products ?? []).filter(sku =>
    sku === "All Products" || !pendingCategory || classifications?.[sku]?.group === pendingCategory);
  useEffect(() => setDraft(filters), [filters]);
  const periods = catalog.data?.periods ?? [];
  const singlePeriod = periods.length === 1 ? periods[0] : null;
  const regionalOptions = catalog.data?.regions ?? [];
  const controls = [
    {
      key: "period",
      label: "Forecast Period",
      options: periods,
    },
    { key: "product", label: "Product", options: productOptions },
    {
      key: "region",
      label: "Region",
      options: regionalOptions,
    },
  ] as const;
  return (
    <div className="sales-forecast-page saved-forecast-dashboard">
      <PageHeader
        eyebrow=""
        title="Demand Forecast"
        action={
          singlePeriod && (
            <span className="saved-forecast-period">
              <CalendarDays size={15} aria-hidden="true" />
              {singlePeriod} Forecast
            </span>
          )
        }
      />
      <form
        className={`card filters forecast-filters${singlePeriod && !classifications ? " single-period" : ""}`}
        onSubmit={(event) => {
          event.preventDefault();
          setCategory(pendingCategory);
          setFilters({ ...draft });
        }}
      >
        {classifications && <label>Category
          <select aria-label="Category" value={pendingCategory} onChange={event => {
            const next = event.target.value;
            setPendingCategory(next);
            if (next && classifications[draft.product]?.group !== next)
              setDraft({ ...draft, product: "All Products" });
          }}>
            <option value="">All categories</option>
            {categories.map(group => <option key={group} value={group}>
              {productCategoryLabel(group)} ({Object.values(classifications).filter(item => item.group === group).length})
            </option>)}
          </select>
        </label>}
        {controls
          .filter(({ key }) => key !== "period" || !singlePeriod)
          .map((control) => (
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
                  <option key={option} value={option}>
                    {control.key === "product" && displayNames?.[option]?.name
                      ? `${displayNames[option].name} · ${option}`
                      : option}
                  </option>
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
      {displayNames && <details className="forecast-scope-label">
        <summary>Product display names</summary>
        Names come from the existing product master. Conflicting or missing names
        are shown by ID only. Brand names are not inferred. All forecasts retain
        their original product IDs.
      </details>}
      {classifications && <details className="forecast-scope-label">
        <summary>How products are classified</summary>
        Sales labels are compared with the product master when available. Reconciled labels remain provisional.
        Products without a source label are unclassified. Unresolved disagreements are shown as conflicting.
        These groups remain separate. Counts cover all regions and units. Reviewed SKU mappings
        are marked Verified when a reviewed mapping is configured.
      </details>}
      {f.loading || f.error || !f.data ? (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="No forecast available"
        />
      ) : (
        <>
          {controls.some(({ key }) => draft[key] !== f.data?.filters[key]) && (
            <p className="forecast-scope-label">
              Applied filters · {f.data.filters.period} ·{" "}
              {f.data.filters.product} · {f.data.filters.region}
            </p>
          )}
          {!catalog.data?.localForecastContext && f.data.regionalAllocation && (
            <p className="forecast-scope-label" role="note">
              Geographic share coverage: {f.data.regionalAllocation.coveragePercent.toFixed(1)}% of the national forecast.{" "}
              {f.data.regionalAllocation.unallocatedQuantity.toLocaleString(undefined, { maximumFractionDigits: 3 })}{" "}
              units remain non-geographic or unmapped; regional estimates do not redistribute them.
            </p>
          )}
          {catalog.data?.localForecastContext
            ? <LocalForecast key={JSON.stringify([f.data.id, category])} source={f.data} category={category} classifications={classifications ?? {}} />
            : <>
                <ForecastResults key={f.data.id} forecast={f.data} />
                <HostedHistoricalContext key={f.data.filters.period + f.data.filters.region}
                  period={f.data.filters.period} region={f.data.filters.region} />
              </>}
        </>
      )}
    </div>
  );
}

export default function SalesForecast() {
  return <ArchivedSalesForecast />;
}
