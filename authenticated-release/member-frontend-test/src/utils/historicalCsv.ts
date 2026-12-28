import { datasetName } from "./displayLabels";
import type { Historical } from "../types";
import type { RevisedHistoricalScenario } from "../services/revisedHistory";
import type { RevisedAnnualRow } from "../components/HistoricalCharts";
import { isAvailable } from "./format";
import { downloadCsv, csvAvailability } from "./csv";
import {
  historicalMonthlySeries,
  productCategoryLabel,
} from "./historicalPresentation";

export interface HistoricalMonthRow {
  period: string;
  sales: number | null;
  recordCount: number | null;
  sourceRecordCount: number | null;
  evidence: string;
}

export function monthlyRowsForYear(data: Historical, year: number) {
  const available = new Map(
    historicalMonthlySeries(data).map((row) => [row.period, row]),
  );
  return Array.from({ length: 12 }, (_, index) => {
    const period = `${year}-${String(index + 1).padStart(2, "0")}`;
    const row = available.get(period);
    return {
      period,
      sales: row && isAvailable(row.sales) ? row.sales : null,
      recordCount: row ? row.recordCount : null,
      sourceRecordCount: row ? row.sourceRecordCount : null,
      evidence: year === 2025 ? "Observed sales" : "Historical sales reference",
    } satisfies HistoricalMonthRow;
  });
}

const modeled = "Modeled Historical Data";
const observed = "Historical sales reference";
const sourceNames = (data?: Historical | null, year?: number) =>
  data?.sources?.filter(source => !year || !source.periodFrom || !source.periodTo ||
    (source.periodFrom.slice(0, 4) <= String(year) && source.periodTo.slice(0, 4) >= String(year)))
    .map(source => datasetName(source.name)).join(" | ") || "Historical sales records";

export function downloadAnnualSalesCsv(
  rows: RevisedAnnualRow[],
  scenario: RevisedHistoricalScenario,
  reference: Historical | null | undefined,
) {
  downloadCsv(
    "medtek-historical-annual-2021-2025.csv",
    [
      "Year",
      "Quantity",
      "Quantity basis",
      "Classification",
      "Availability",
      "Records",
      "Products",
      "Weeks",
      "Source records", "Source",
    ],
    rows.map((row) => {
      const model = scenario.years.find((item) => item.year === row.year);
      const months =
        row.year === 2025 && isAvailable(row.quantity)
          ? reference?.monthly.filter((item) => item.period.startsWith("2025-"))
          : undefined;
      return [
        row.year,
        row.quantity,
        row.year === 2025 ? reference?.quantityBasis : "Eligible Base Units",
        row.year === 2025 ? "Observed sales" : modeled,
        isAvailable(row.quantity) ? "Available" : "Unavailable",
        model?.record_count ??
          months?.reduce((sum, item) => sum + item.recordCount, 0),
        model?.product_count,
        model?.week_count,
        months?.reduce((sum, item) => sum + item.sourceRecordCount, 0),
        row.year === 2025 ? sourceNames(reference, 2025) : datasetName(scenario.source_file),
      ];
    }),
  );
}

export function downloadMonthlySalesCsv(
  year: number,
  rows: HistoricalMonthRow[] | null,
  reference: Historical | null | undefined,
  annualQuantity?: number,
  modeledFile?: string,
) {
  const source = year === 2025 ? sourceNames(reference, year) : modeledFile ? datasetName(modeledFile) : modeled;
  const classification = year === 2025 ? "Observed sales" : modeled;
  downloadCsv(
    `medtek-historical-monthly-${year}.csv`,
    [
      "Year",
      "Month",
      "Quantity",
      "Annual quantity (context)",
      "Quantity basis",
      "Eligible records",
      "Source records",
      "Classification",
      "Availability", "Source",
    ],
    rows
      ? rows.map((row) => [
          year,
          row.period,
          row.sales,
          null,
          year === 2025
            ? reference?.quantityBasis
            : "Eligible base units allocated by calendar days in each ISO week",
          row.recordCount,
          row.sourceRecordCount,
          classification,
          year === 2025
            ? row.sales === null
              ? "Not reported"
              : csvAvailability(reference?.availability.monthly.status)
            : "Modeled allocation",
          source,
        ])
      : [
          [
            year,
            null,
            null,
            annualQuantity,
            year === 2025 ? reference?.quantityBasis : "Eligible base units",
            null,
            null,
            classification,
            "Unavailable",
            source,
          ],
        ],
  );
}

export function downloadHistoricalBreakdownCsv(data: Historical) {
  const period = `${data.period.from} to ${data.period.to}`;
  const availability = data.availability;
  downloadCsv(
    "medtek-historical-sales-breakdown.csv",
    [
      "Breakdown",
      "Period",
      "Name",
      "Quantity",
      "Quantity basis",
      "Eligible records",
      "Source records",
      "Classification",
      "Availability", "Applied period", "Source",
    ],
    [
      [
        "Total",
        period,
        null,
        data.quality.totalUnits,
        data.quantityBasis,
        data.quality.recordCount,
        data.quality.sourceRecordCount,
        observed,
        csvAvailability(availability.monthly.status),
      ],
      ...(["monthly", "regions", "products"] as const).map((section) => [
        "Coverage",
        period,
        {
          monthly: "Monthly Sales",
          regions: "Sales by Region",
          products: "Sales by Category",
        }[section],
        null,
        null,
        null,
        null,
        observed,
        csvAvailability(availability[section].status),
      ]),
      ...data.monthly.map((row) => [
        "Monthly Sales",
        row.period,
        null,
        row.sales,
        data.quantityBasis,
        row.recordCount,
        row.sourceRecordCount,
        observed,
        csvAvailability(availability.monthly.status),
      ]),
      ...(data.quality.missingMonths ?? []).map((month) => [
        "Monthly Sales",
        month,
        null,
        null,
        data.quantityBasis,
        null,
        null,
        observed,
        "Unavailable",
      ]),
      ...data.regions.map((row) => [
        "Sales by Region",
        period,
        row.name,
        row.units,
        data.quantityBasis,
        row.recordCount,
        null,
        observed,
        csvAvailability(availability.regions.status),
      ]),
      ...data.products.map((row) => [
        "Sales by Category",
        period,
        productCategoryLabel(row.name),
        row.units,
        data.quantityBasis,
        row.recordCount,
        null,
        observed,
        csvAvailability(availability.products.status),
      ]),
    ].map(row => [...row, period, sourceNames(data, data.period.from.slice(0, 4) === data.period.to.slice(0, 4) ? Number(data.period.from.slice(0, 4)) : undefined)]),
  );
}
