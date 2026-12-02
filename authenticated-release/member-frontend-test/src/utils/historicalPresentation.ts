import type { Historical } from "../types";
import { analyticalNumber, isAvailable, whole } from "./format";

const productCategoryLabels = new Map([
  ["consumable", "Consumable"],
  ["unclassified", "Unclassified"],
  ["engineering services", "Engineering Services"],
  ["meter", "Meter"],
  ["spare parts", "Spare Parts"],
  ["calibration", "Calibration"],
  ["analyzer", "Analyzer"],
  ["accessory", "Accessory"],
]);

export function productCategoryLabel(category: string) {
  return productCategoryLabels.get(category.trim().toLowerCase()) ?? category;
}

export const historicalQuantity = (
  amount: unknown,
  minimumFractionDigits = 0,
) =>
  isAvailable(amount)
    ? amount !== 0 && Math.abs(amount) < 0.005
      ? analyticalNumber(amount)
      : amount.toLocaleString("en-PH", {
          minimumFractionDigits,
          maximumFractionDigits: 2,
        })
    : "Not Available";
// Only consistent backend counts support a complete eligible/excluded split.
export function historicalRecordShares(quality: Historical["quality"]) {
  const {
    sourceRecordCount: source,
    recordCount: eligible,
    excludedRecordCount: excluded,
  } = quality;
  if (
    !isAvailable(source) ||
    !isAvailable(eligible) ||
    !isAvailable(excluded) ||
    source <= 0 ||
    eligible < 0 ||
    excluded < 0 ||
    eligible + excluded !== source
  )
    return null;
  return {
    eligible: (eligible / source) * 100,
    excluded: (excluded / source) * 100,
  };
}
export const historicalCount = (amount: unknown) =>
  isAvailable(amount) ? whole(amount) : "Not Available";
export const compactHistoricalQuantity = (amount: number) =>
  Math.abs(amount) < 1
    ? historicalQuantity(amount)
    : amount.toLocaleString("en-PH", {
        notation: "compact",
        maximumFractionDigits: 1,
      });
export const monthLabel = (period: string, long = false) => {
  const match = /^(\d{4})-(\d{2})$/.exec(period);
  if (!match || Number(match[2]) < 1 || Number(match[2]) > 12) return period;
  return new Intl.DateTimeFormat("en-PH", {
    month: long ? "long" : "short",
    year: long ? "numeric" : "2-digit",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1)));
};
export const historicalYears = (from: string, to: string) => {
  const first = /^(\d{4})-\d{2}-\d{2}$/.exec(from)?.[1];
  const last = /^(\d{4})-\d{2}-\d{2}$/.exec(to)?.[1];
  return first && last
    ? first === last
      ? first
      : `${first}–${last}`
    : "Not Available";
};

// Display-only gaps: absent quantities remain null, never synthetic zero sales.
export function historicalMonthlySeries(data: Historical) {
  const points: {
    period: string;
    sales: number | null;
    recordCount: number | null;
    sourceRecordCount: number | null;
  }[] = data.monthly.map((row) => ({
    ...row,
    sales: isAvailable(row.sales) ? row.sales : null,
  }));
  const present = new Set(points.map((row) => row.period));
  for (const period of data.quality.missingMonths ?? [])
    if (!present.has(period))
      points.push({
        period,
        sales: null,
        recordCount: null,
        sourceRecordCount: null,
      });
  return points.sort((a, b) => a.period.localeCompare(b.period));
}
export function historicalAnnualCoverage(sources: Historical["sources"]) {
  const years = new Map<string, Historical["sources"]>();
  let unassigned = 0;
  for (const source of sources) {
    const from = source.periodFrom?.match(/^(\d{4})-\d{2}-\d{2}$/)?.[1];
    const to = source.periodTo?.match(/^(\d{4})-\d{2}-\d{2}$/)?.[1];
    if (!from || from !== to) {
      unassigned++;
      continue;
    }
    years.set(from, [...(years.get(from) ?? []), source]);
  }
  const sum = (
    rows: Historical["sources"],
    field: "sourceRecordCount" | "eligibleRecordCount",
  ) =>
    rows.every((row) => isAvailable(row[field]))
      ? rows.reduce((total, row) => total + (row[field] as number), 0)
      : null;
  return {
    unassigned,
    rows: Array.from(years, ([year, rows]) => ({
      year,
      source: sum(rows, "sourceRecordCount"),
      eligible: sum(rows, "eligibleRecordCount"),
      sources: rows,
    })).sort((a, b) => a.year.localeCompare(b.year)),
  };
}
export function historicalEvidenceFile(data: Historical) {
  return {
    filename: "medtek_historical_source_evidence.json",
    content: JSON.stringify(data, null, 2),
  };
}
export function downloadHistoricalEvidence(data: Historical) {
  const file = historicalEvidenceFile(data);
  const url = URL.createObjectURL(
    new Blob([file.content], { type: "application/json;charset=utf-8" }),
  );
  try {
    const link = document.createElement("a");
    link.href = url;
    link.download = file.filename;
    link.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Scope-qualified year-over-year quantity change; never infer absent months as zero.
export function historicalYearChange(data: Historical, year: number) {
  if (data.availability.monthly.status === "NOT_READY") return null;
  const totals = [year - 1, year].map((y) => {
    const rows = data.monthly.filter((row) => row.period.startsWith(`${y}-`));
    const expected = new Set(Array.from({length: 12}, (_, i) => `${y}-${String(i + 1).padStart(2, "0")}`));
    if (rows.length !== 12 || new Set(rows.map((row) => row.period)).size !== 12 ||
        rows.some((row) => !expected.has(row.period) || !isAvailable(row.sales) || row.sales < 0)) return null;
    return rows.reduce((sum, row) => sum + row.sales, 0);
  });
  const [previous, current] = totals;
  if (previous === null || current === null || previous <= 0) return null;
  return {previous, current, percent: (current / previous - 1) * 100};
}
