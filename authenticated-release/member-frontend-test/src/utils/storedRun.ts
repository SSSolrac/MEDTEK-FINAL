import type { Forecast, StoredRunMetadata } from "../types";

export function storedPeriod(run?: StoredRunMetadata | null): string {
  const forecast = run?.linkedForecast;
  if (!forecast?.startDate && !forecast?.endDate) return "Not supplied";
  return `${forecast.startDate ?? "Not supplied"} → ${forecast.endDate ?? "Not supplied"}`;
}

export function storedSelectionWarning(
  forecast?: Forecast | null,
  run?: StoredRunMetadata | null,
): string | null {
  if (!forecast) return null;
  if (!run) {
    return "Stored scope metadata is not supplied. Changing forecast filters does not update these results.";
  }
  const selectedRunId = /^forecast-run-(\d+):/.exec(forecast.id)?.[1];
  const differentRun =
    selectedRunId !== undefined &&
    run.forecastRunId !== null &&
    Number(selectedRunId) !== run.forecastRunId;
  const start = run.linkedForecast?.startDate;
  const end = run.linkedForecast?.endDate;
  const year = Number(forecast.filters.period);
  const differentPeriod = Boolean(
    start &&
    end &&
    Number.isFinite(year) &&
    (year < Number(start.slice(0, 4)) || year > Number(end.slice(0, 4))),
  );
  const filtered =
    forecast.filters.product !== "All Products" ||
    forecast.filters.region !== "All Regions";
  if (differentRun || differentPeriod || filtered) {
    return `The current forecast selection is a separate view. Stored simulation run ${run.simulationRunId} retains its recorded workload; this selection has not been re-simulated.`;
  }
  return null;
}
