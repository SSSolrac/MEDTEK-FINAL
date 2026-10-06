import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, PageHeader, State, Stat } from "../components/ui";
import { ForecastMethodology } from "../components/ForecastMethodology";
import { ForecastChart } from "../components/charts";
import { useAnalysisContext } from "../services/state";
import { decimal, percent, whole } from "../utils/format";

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
    <>
      <PageHeader eyebrow="FORECASTING" title="Sales Forecast" />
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
          <div className="stats three">
            <Stat
              label={
                f.data.filters.region === "All Regions"
                  ? "Forecasted demand"
                  : "Allocated regional demand"
              }
              value={whole(f.data.demand)}
              note="Units · selected scope"
            />
            <Stat
              label="Selected forecast model"
              value={f.data.selectedModel}
              note="Product-level selection"
            />
            <Stat
              label="Forecast horizon"
              value={`${f.data.horizon} weeks`}
              note={f.data.filters.period}
            />
          </div>
          <Card
            title={
              f.data.filters.region === "All Regions"
                ? "Forecast demand outlook"
                : "Regional demand allocation"
            }
            subtitle={
              f.data.filters.region === "All Regions"
                ? "Weekly forecast units"
                : "Weekly units allocated using historical regional shares"
            }
          >
            <ForecastChart forecast={f.data} />
          </Card>
          <div className="demand-banner">
            <div>
              <strong>Simulation-eligible demand · selected scope</strong>
              <p>
                {whole(f.data.simulationDemand)} units · {f.data.simulationEligibleProducts} of {f.data.products} products eligible.
                Stored comparisons retain their original workload; applying
                filters does not execute a simulation.
              </p>
            </div>
            <Link className="secondary" to="/simulation">
              View Stored Simulation <ArrowRight size={16} />
            </Link>
          </div>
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
          <div className="grid">
            <Card
              title="Model performance"
              subtitle="Product-level rolling-origin validation"
            >
              {f.data.performance.length ? (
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
                          <td>{whole(model.mae)}</td>
                          <td>{whole(model.rmse)}</td>
                          <td>{percent(model.mape)}</td>
                          <td>{decimal(model.bias)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="table-note">
                    {f.data.methodology.biasDefinition}
                  </p>
                </div>
              ) : (
                <p className="muted">
                  {f.data.products > 1
                    ? "Select a product to view validation metrics."
                    : "Model metrics unavailable."}
                </p>
              )}
            </Card>
            <Card
              title={
                f.data.filters.region === "All Regions"
                  ? "Forecast breakdown"
                  : "Regional allocation breakdown"
              }
              subtitle="Weekly demand"
            >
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
                          : "Allocated demand (units)"}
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
                          <td className="numeric">{whole(s.forecast!)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        </>
      )}
    </>
  );
}
