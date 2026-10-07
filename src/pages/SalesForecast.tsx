import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, salesQuantity, PageHeader, State, Stat } from "../components/ui";
import { ForecastMethodology } from "../components/ForecastMethodology";
import { ForecastChart } from "../components/charts";
import { useAnalysisContext } from "../services/state";
import { analyticalNumber, isAvailable } from "../utils/format";
import { fulfillmentWorkload } from "../utils/logistics";

const accuracy = (value: unknown, percentage = false) =>
  isAvailable(value)
    ? percentage
      ? `${analyticalNumber(value, 1)}%`
      : analyticalNumber(value, 1)
    : "Not available";

export default function SalesForecast() {
  const { filters, setFilters, catalog, forecast: f } = useAnalysisContext();
  const [draft, setDraft] = useState(filters);
  const selectedPerformance = f.data?.performance.find(
    (model) => model.model === f.data?.selectedModel,
  );
  const historicalPeriods =
    f.data?.series
      .filter((row) => isAvailable(row.historical))
      .map((row) => row.period) ?? [];
  const forecastPeriods =
    f.data?.series
      .filter((row) => isAvailable(row.forecast))
      .map((row) => row.period) ?? [];
  const forecastRunId = /^forecast-run-(\d+):/.exec(f.data?.id ?? "")?.[1];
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
    <>
      <PageHeader
        eyebrow="FORECASTING"
        title="Sales Forecast"
        description="Review sales quantity forecasts, model accuracy, and estimated fulfillment workload."
      />
      <form
        className="card filters"
        onSubmit={(e) => {
          e.preventDefault();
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
              onChange={(e) =>
                setDraft({ ...draft, [control.key]: e.target.value })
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
          Apply Filters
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
        <>
          <Card title="Forecast scope">
            <dl className="details forecast-context">
              <div>
                <dt>Selected product</dt>
                <dd>{f.data.filters.product || "Not available"}</dd>
              </div>
              <div>
                <dt>Selected region / location</dt>
                <dd>{f.data.filters.region || "Not available"}</dd>
              </div>
              <div>
                <dt>Forecast period</dt>
                <dd>{f.data.filters.period || "Not available"}</dd>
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
            <p className="muted">
              Sales quantities are forecast at product level. Regional views use
              historical-share allocation.
            </p>
          </Card>
          <div className="stats three">
            <Stat
              label={
                f.data.filters.region === "All Regions"
                  ? "Forecasted Sales"
                  : "Allocated Regional Sales"
              }
              value={salesQuantity(f.data.demand)}
              note="Units · selected scope"
            />
            <Stat
              label="Selected forecast model"
              value={f.data.selectedModel || "Not available"}
              note="Product-level selection"
            />
            <Stat
              label="Forecast horizon"
              value={salesQuantity(f.data.horizon, " weeks")}
              note={f.data.filters.period}
            />
          </div>
          <Card
            title={
              f.data.filters.region === "All Regions"
                ? "Sales Forecast Outlook"
                : "Regional Sales Allocation"
            }
            subtitle={
              f.data.filters.region === "All Regions"
                ? "Weekly forecast units"
                : "Weekly units allocated using historical regional shares"
            }
          >
            <ForecastChart forecast={f.data} />
            <p className="table-note">
              Historical Actual:{" "}
              {historicalPeriods.length
                ? "recorded observations shown"
                : "Not available"}
              . Validation/Test Prediction: Not available. Future Forecast:{" "}
              {forecastPeriods.length
                ? "forecasted sales shown"
                : "Not available"}
              .
            </p>
          </Card>
          <div className="grid">
            <Card
              title="Model performance"
              subtitle="Product-level rolling-origin validation"
            >
              <div className="stats forecast-accuracy">
                <Stat
                  label="MAE"
                  value={accuracy(selectedPerformance?.mae)}
                  note="Units · selected model"
                />
                <Stat
                  label="RMSE"
                  value={accuracy(selectedPerformance?.rmse)}
                  note="Units · selected model"
                />
                <Stat
                  label="MAPE"
                  value={accuracy(selectedPerformance?.mape, true)}
                  note="Selected model"
                />
                <Stat
                  label="Forecast Bias"
                  value={accuracy(selectedPerformance?.bias)}
                  note={`${f.data.methodology.biasUnit || "Unit not available"} · selected model`}
                />
              </div>
              {f.data.selectedModel === "Per-product selection" && (
                <p className="muted">
                  Select one product to view its selected model and accuracy.
                </p>
              )}
              {f.data.performance.length ? (
                <details>
                  <summary>Compare evaluated models</summary>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Model</th>
                          <th>MAE (units)</th>
                          <th>RMSE (units)</th>
                          <th>MAPE</th>
                          <th>Forecast Bias ({f.data.methodology.biasUnit})</th>
                        </tr>
                      </thead>
                      <tbody>
                        {f.data.performance.map((model) => (
                          <tr key={model.model}>
                            <th>
                              {model.model}
                              {model.model === f.data!.selectedModel && (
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
                    <p className="table-note">
                      {f.data.methodology.biasDefinition ||
                        "Bias definition not available"}
                    </p>
                  </div>
                </details>
              ) : (
                <p className="muted">
                  {f.data.products > 1
                    ? "Select a product to view validation metrics."
                    : "Accuracy metrics are not available; history sufficiency cannot be confirmed from this response."}
                </p>
              )}
            </Card>
            <Card
              title={
                f.data.filters.region === "All Regions"
                  ? "Forecast breakdown"
                  : "Regional allocation breakdown"
              }
              subtitle="Weekly sales quantity"
              resultType="Forecasted"
            >
              <details>
                <summary>Weekly forecast quantities</summary>
                <div
                  className="table-scroll forecast-breakdown"
                  tabIndex={0}
                  role="region"
                  aria-label="Weekly forecast breakdown"
                >
                  <table>
                    <thead>
                      <tr>
                        <th>Week</th>
                        <th className="numeric">
                          {f.data.filters.region === "All Regions"
                            ? "Forecast (units)"
                            : "Allocated sales (units)"}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {!f.data.series.some((s) => s.forecast !== undefined) && (
                        <tr>
                          <td colSpan={2}>No data available</td>
                        </tr>
                      )}
                      {f.data.series
                        .filter((s) => s.forecast !== undefined)
                        .map((s) => (
                          <tr key={s.period}>
                            <th>{s.period}</th>
                            <td className="numeric">
                              {salesQuantity(s.forecast)}
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </Card>
          </div>
          <Card
            title="Forecast → Estimated Fulfillment Workload"
            resultType="Forecasted"
          >
            <p>
              Sales forecasts are transformed into simulation-eligible
              quantities and location allocations. This workload is used to
              evaluate both distribution configurations.
            </p>
            <dl className="details forecast-context">
              <div>
                <dt>Forecast run ID</dt>
                <dd>{forecastRunId || "Not available"}</dd>
              </div>
              <div>
                <dt>Forecast period</dt>
                <dd>{f.data.filters.period || "Not available"}</dd>
              </div>
              <div>
                <dt>Estimated fulfillment workload · selected scope</dt>
                <dd>
                  {fulfillmentWorkload(f.data)}
                </dd>
              </div>
              <div>
                <dt>Simulation-eligible products</dt>
                <dd>
                  {salesQuantity(f.data.simulationEligibleProducts)} of{" "}
                  {salesQuantity(f.data.products)}
                </dd>
              </div>
              <div>
                <dt>Allocation / location</dt>
                <dd>{f.data.filters.region || "Not available"}</dd>
              </div>
            </dl>
            {f.data.id && (
              <p className="muted forecast-reference">
                Forecast reference: {f.data.id}
              </p>
            )}
            <p className="muted">
              This is the selected forecast view. Stored comparisons retain
              their original workload; applying filters does not execute a
              simulation or pass a new workload to an existing run.
            </p>
            <div className="card-bottom">
              <Link className="secondary" to="/simulation">
                View Stored Simulation <ArrowRight size={16} />
              </Link>
            </div>
          </Card>
          <ForecastMethodology forecast={f.data} />
          {f.data.productModels.length > 1 && (
            <Card title="Product model selections">
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Selected model</th>
                    </tr>
                  </thead>
                  <tbody>
                    {f.data.productModels.map((p) => (
                      <tr key={p.product}>
                        <th>{p.product}</th>
                        <td>{p.model}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </>
      )}
    </>
  );
}
