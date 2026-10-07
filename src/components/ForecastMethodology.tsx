import type { Forecast } from "../types";
import { salesQuantity } from "./ui";
export function ForecastMethodology({ forecast }: { forecast: Forecast }) {
  const method = forecast.methodology;
  return (
    <details className="card methodology-disclosure">
      <summary>Forecast methodology</summary>
      <p className="muted">
        SARIMA and Exponential Smoothing are evaluated. The model selected for
        each product supplies its sales forecast, which is used to estimate
        fulfillment workload for logistics simulation.
      </p>
      <dl className="methodology-details">
        <div>
          <dt>Validation</dt>
          <dd>Rolling-origin</dd>
        </div>
        <div>
          <dt>Initial training window</dt>
          <dd>{salesQuantity(method.initialTrainingWeeks, " weeks")}</dd>
        </div>
        <div>
          <dt>Validation horizon</dt>
          <dd>{salesQuantity(method.validationHorizonWeeks, " weeks")}</dd>
        </div>
        <div>
          <dt>Completed folds</dt>
          <dd>{salesQuantity(method.completedFolds)}</dd>
        </div>
      </dl>
      {forecast.filters.region !== "All Regions" && (
        <p className="muted">
          Regional sales quantities are allocated from product forecasts using
          historical regional shares; regions are not forecast independently.
        </p>
      )}
      <p className="muted">
        Selected per product · refitted on full history · stored weekly
        forecasts
      </p>
    </details>
  );
}
