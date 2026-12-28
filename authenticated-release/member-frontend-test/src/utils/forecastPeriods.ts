type Week = { period: string; forecast?: number | null };

export function calendarWeeks(rows: Week[], year: string): Week[] {
  const available = new Map<string, Week>();
  for (const row of rows) {
    const day = new Date(row.period + "T00:00:00Z");
    if (!Number.isFinite(day.getTime()) || day.getUTCDay() !== 0 ||
        day.toISOString().slice(0, 10) !== row.period || !row.period.startsWith(year + "-"))
      throw new Error("Invalid Sunday forecast date");
    if (available.has(row.period)) throw new Error("Duplicate forecast week");
    available.set(row.period, row);
  }
  const start = new Date(year + "-01-01T00:00:00Z");
  start.setUTCDate(1 + (7 - start.getUTCDay()) % 7);
  const result: Week[] = [];
  while (start.getUTCFullYear() === Number(year)) {
    const period = start.toISOString().slice(0, 10);
    result.push(available.get(period) ?? { period, forecast: null });
    start.setUTCDate(start.getUTCDate() + 7);
  }
  return result;
}

export function periodSums(rows: Week[], annual: boolean) {
  const totals = new Map<string, { total: number; weeks: number; incomplete: boolean }>();
  for (const row of rows) {
    const key = row.period.slice(0, annual ? 4 : 7);
    const entry = totals.get(key) ?? { total: 0, weeks: 0, incomplete: false };
    entry.weeks++;
    if (typeof row.forecast === "number" && Number.isFinite(row.forecast)) entry.total += row.forecast;
    else entry.incomplete = true;
    totals.set(key, entry);
  }
  return totals;
}
