import type { Forecast } from "../../types";

// Display-only weekly timeline. Missing observations stay null, never zero.
// Keep explicit null rows and insert absent weeks so a line cannot bridge a gap.
export function overviewForecastSeries(
  series: Forecast["series"],
): Forecast["series"] {
  const sorted = [...series].sort((a, b) => a.period.localeCompare(b.period));
  const result: Forecast["series"] = [];
  const week = 7 * 24 * 60 * 60 * 1000;
  for (const row of sorted) {
    const previous = result.at(-1);
    if (
      previous &&
      /^\d{4}-\d{2}-\d{2}$/.test(previous.period) &&
      /^\d{4}-\d{2}-\d{2}$/.test(row.period)
    ) {
      const end = Date.parse(`${row.period}T00:00:00Z`);
      for (
        let time = Date.parse(`${previous.period}T00:00:00Z`) + week;
        time < end;
        time += week
      ) {
        result.push({
          period: new Date(time).toISOString().slice(0, 10),
          historical: null,
          forecast: null,
        });
      }
    }
    result.push(row);
  }
  return result;
}
