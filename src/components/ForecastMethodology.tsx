import type { Forecast } from "../types";
export function ForecastMethodology({ forecast }: { forecast: Forecast }) {
  const method = forecast.methodology;
  return (
    <details className="card methodology-disclosure">
      <summary>Forecast methodology</summary>
      <dl className="methodology-details">
        <div>
          <dt>Validation</dt>
          <dd>Rolling-origin</dd>
        </div>
        <div>
          <dt>Initial training window</dt>
          <dd>{method.initialTrainingWeeks} weeks</dd>
        </div>
        <div>
          <dt>Validation horizon</dt>
          <dd>{method.validationHorizonWeeks} weeks</dd>
        </div>
        <div>
          <dt>Completed folds</dt>
          <dd>{method.completedFolds ?? "Not supplied"}</dd>
        </div>
      </dl>
      {method.demandBasis && <p className="muted">{method.demandBasis}</p>}
      <p className="muted">
        Selected per product · refitted on full history · stored weekly
        forecasts
      </p>
    </details>
  );
}
