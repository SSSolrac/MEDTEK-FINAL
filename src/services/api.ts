import type {
  AssumptionsData,
  Comparison,
  Filters,
  Forecast,
  ForecastOptions,
  Historical,
  Settings,
} from "../types";
import { request } from "./http";

// These contracts are the integration boundary; no sample data or fallback results.
export const forecastService = {
  options: async () => {
    const options = await request<ForecastOptions>("/forecast-options");
    if (
      !options ||
      ![options.periods, options.products, options.regions].every(
        (values) =>
          Array.isArray(values) &&
          values.every(
            (value) => typeof value === "string" && value.length > 0,
          ),
      )
    )
      throw new Error("Forecast filters unavailable. Please try again.");
    return options;
  },
  // Read stored forecasts only. Filtering never starts model training.
  get: (filters: Filters) =>
    request<Forecast | null>(
      `/forecasts?${new URLSearchParams({ ...filters })}`,
    ),
};
export const simulationService = {
  latest: () => request<Comparison | null>("/comparisons/latest"),
  // Resolve only after both scenarios complete. Adapt to job polling if needed.
  run: (forecast: Forecast, settings: Settings) =>
    request<Comparison>("/comparisons", {
      forecastId: forecast.id,
      settings,
      scenarios: ["Centralized", "Decentralized"],
    }),
};
export const analyticsService = {
  get: () => request<Historical | null>("/analytics"),
};
export const assumptionsService = {
  get: () => request<AssumptionsData | null>("/assumptions"),
};
export const decisionSupportService = {
  get: (comparison: Comparison) =>
    request<Comparison["recommendation"] | null>(
      `/comparisons/${encodeURIComponent(comparison.id)}/recommendation`,
    ),
};
