import type { Forecast } from "../types";
import { salesQuantity } from "./ui";
export function ForecastMethodology({
  forecast,
  loading = false,
  error,
}: {
  forecast?: Forecast | null;
  loading?: boolean;
  error?: string;
}) {
  const method = forecast?.methodology;
  return (
    <details className="card methodology-disclosure">
      <summary>Forecasting Methodology</summary>
      <p className="muted">
        Models: SARIMA · Exponential Smoothing. Selected per product.
      </p>
      <p className="muted">
        Forecasting configuration reference from the selected forecast;
        product-specific evaluation results remain in Demand Forecast.
      </p>
      <p className="muted">
        {loading
          ? "Loading forecast configuration…"
          : error
            ? `Forecast configuration unavailable: ${error}`
            : forecast
              ? `${forecast.filters.period} · ${forecast.filters.product} · ${forecast.filters.region}`
              : "Forecast configuration is not available."}
      </p>
      <dl className="methodology-details">
        <div>
          <dt>Validation</dt>
          <dd>Rolling-origin</dd>
        </div>
        <div>
          <dt>Initial training window</dt>
          <dd>{salesQuantity(method?.initialTrainingWeeks, " weeks")}</dd>
        </div>
        <div>
          <dt>Validation horizon</dt>
          <dd>{salesQuantity(method?.validationHorizonWeeks, " weeks")}</dd>
        </div>
        <div>
          <dt>Completed folds</dt>
          <dd>{salesQuantity(method?.completedFolds)}</dd>
        </div>
      </dl>
      {forecast && forecast.filters.region !== "All Regions" && (
        <p className="muted">
          Regional sales quantities are allocated from product forecasts using
          historical regional shares; regions are not forecast independently.
        </p>
      )}
      <p className="muted">
        Final models refitted on full history · stored weekly forecasts
      </p>
    </details>
  );
}
