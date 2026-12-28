import { useState } from "react";
import { Download } from "lucide-react";
import { isAvailable } from "../utils/format";
import {
  historicalQuantity,
  historicalCount,
  productCategoryLabel,
  historicalMonthRange,
  monthLabel,
} from "../utils/historicalPresentation";
import {
  AnnualSalesChart,
  MonthlySalesChart,
  ReferenceSalesChart,
  ReferenceRanking,
  monthlyDisplayRows,
} from "../components/historical/AnalyticsCharts";
import "../styles/historical-analytics.css";
import { Card, PageHeader, State } from "../components/ui";
import { type RevisedAnnualRow } from "../components/HistoricalCharts";
import { analyticsService } from "../services/api";
import { useResource } from "../services/state";
import { getRevisedHistoricalScenario } from "../services/revisedHistory";
import {
  downloadAnnualSalesCsv,
  downloadHistoricalBreakdownCsv,
  downloadMonthlySalesCsv,
  monthlyRowsForYear,
} from "../utils/historicalCsv";

const years = [2021, 2022, 2023, 2024, 2025];

export default function HistoricalAnalytics() {
  const resource = useResource(() => analyticsService.get());
  const [referenceYear, setReferenceYear] = useState("all");
  const filteredReference = useResource(async () => {
    if (referenceYear === "all") return null;
    const data = await analyticsService.get({
      from: `${referenceYear}-01-01`,
      to: `${referenceYear}-12-31`,
    });
    return { year: referenceYear, data };
  }, [referenceYear]);
  const referenceResource =
    referenceYear === "all" ? resource : filteredReference;
  const breakdown =
    referenceYear === "all"
      ? resource.data
      : filteredReference.data?.year === referenceYear
        ? filteredReference.data.data
        : undefined;
  const revised = useResource(() => getRevisedHistoricalScenario());
  const revisedRows: RevisedAnnualRow[] = [
    ...(revised.data?.years?.map((row) => ({
      year: row.year,
      quantity: row.quantity,
      source: "2025-based modeled scenario",
      evidence: "Modeled Historical Data",
    })) ?? []),
    (() => {
      const months =
        resource.data?.monthly.filter((row) =>
          row.period.startsWith("2025-"),
        ) ?? [];
      const complete =
        resource.data?.availability.monthly.status !== "NOT_READY" &&
        months.length === 12 &&
        new Set(months.map((row) => row.period)).size === 12 &&
        months.every(
          (row) =>
            /^2025-(0[1-9]|1[0-2])$/.test(row.period) &&
            Number.isFinite(row.sales),
        );
      return {
        year: 2025,
        quantity: complete
          ? months.reduce((sum, row) => sum + row.sales, 0)
          : null,
        source: "Observed sales",
        evidence: "Observed sales",
      };
    })(),
  ];
  const [view, setView] = useState<"annual" | "reference">("annual");
  const [year, setYear] = useState("all");
  const reference = resource.data;
  const selectedYear = year === "all" ? null : Number(year);
  const selectedMonths =
    selectedYear === 2025 && reference
      ? monthlyRowsForYear(reference, selectedYear)
      : null;
  const selectedModelYear =
    selectedYear === null || revised.error
      ? undefined
      : revised.data?.years.find((row) => row.year === selectedYear);
  const selectedModeledMonths =
    selectedYear !== null && selectedYear !== 2025
      ? selectedModelYear?.months.map((row) => ({
          period: `${selectedYear}-${String(row.month).padStart(2, "0")}`,
          sales: row.quantity,
          recordCount: null,
          sourceRecordCount: null,
          evidence: "Modeled sales allocated by calendar day",
        })) ?? null
      : null;
  const selectedMonthlyAvailable =
    selectedYear !== 2025
      ? !!selectedModeledMonths?.length
      : !!reference &&
        reference.availability.monthly.status !== "NOT_READY" &&
        (selectedMonths?.some((row) => isAvailable(row.sales)) ?? false);
  const availableMonths =
    selectedYear === 2025
      ? selectedMonthlyAvailable && !resource.loading && !resource.error
        ? selectedMonths
        : null
      : selectedMonthlyAvailable && !revised.loading && !revised.error
        ? selectedModeledMonths
        : null;
  const canExport =
    view === "reference"
      ? !!breakdown && !referenceResource.loading && !referenceResource.error
      : year === "all"
        ? !!revised.data && !revised.loading && !revised.error
        : selectedYear === 2025
          ? !resource.loading
          : !!selectedModeledMonths?.length && !revised.loading && !revised.error;

  const exportCurrentView = () => {
    if (view === "reference") {
      if (breakdown) downloadHistoricalBreakdownCsv(breakdown);
      return;
    }
    if (year === "all") {
      if (revised.data)
        downloadAnnualSalesCsv(
          revisedRows,
          revised.data,
          resource.error ? undefined : reference,
        );
      return;
    }
    if (selectedYear !== null) {
      downloadMonthlySalesCsv(
        selectedYear,
        availableMonths,
        reference,
        selectedModelYear?.quantity,
        revised.data?.source_file,
      );
    }
  };

  return (
    <div className="historical-analytics-page historical-dashboard">
      <PageHeader
        eyebrow=""
        title="Historical Analytics"
        action={
          <button
            className="secondary"
            onClick={exportCurrentView}
            disabled={!canExport}
          >
            <Download size={14} />
            {view === "reference"
              ? "Export breakdown as CSV"
              : year === "all"
                ? "Export annual CSV"
                : "Export monthly CSV"}
          </button>
        }
      />
      <p className="history-chart-context">Historical totals combine product-specific units.
        Use them for sales trends only. They cannot establish a pack count or shipment size.</p>
      <div className="history-toolbar">
        <label>
          View
          <select
            aria-label="Historical data view"
            value={view}
            onChange={(event) =>
              setView(event.target.value as "annual" | "reference")
            }
          >
            <option value="annual">Annual Sales Quantities</option>
            <option value="reference">Historical Sales Breakdown</option>
          </select>
        </label>
        {view === "annual" ? (
          <label>
            Period
            <select
              aria-label="Historical period"
              value={year}
              onChange={(event) => setYear(event.target.value)}
            >
              <option value="all">2021–2025</option>
              {years.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <label>
            Reference Period
            <select
              aria-label="Reference year"
              value={referenceYear}
              onChange={(event) => setReferenceYear(event.target.value)}
            >
              <option value="all">All available years</option>
              {[
                ...new Set(
                  resource.data?.monthly.map((row) => row.period.slice(0, 4)) ??
                    [],
                ),
              ]
                .sort()
                .map((value) => (
                  <option key={value}>{value}</option>
                ))}
            </select>
          </label>
        )}
      </div>
      {view === "annual" ? (
        year === "all" ? (
          <div
            className="history-view"
            aria-label="Annual sales quantities by year"
          >
            {revised.loading || revised.error || !revised.data ? (
              <State
                loading={revised.loading}
                error={revised.error}
                retry={revised.retry}
                empty="Historical data is unavailable"
              />
            ) : (
              <div className="history-annual-grid">
                <Card
                  title="Annual Sales Quantities"
                  className="history-trend-panel"
                >
                  <AnnualSalesChart
                    rows={revisedRows.filter(
                      (row) => row.year !== 2025 || row.quantity !== null,
                    )}
                  />
                  {revisedRows.some(
                    (row) => row.year === 2025 && row.quantity === null,
                  ) && (
                    <p className="history-coverage-note">
                      {resource.loading
                        ? "Loading 2025 reference…"
                        : "2025 reference unavailable."}
                      {resource.error && (
                        <button className="text-link" onClick={resource.retry}>
                          Retry reference source
                        </button>
                      )}
                    </p>
                  )}
                </Card>
                <Card
                  title="Annual Totals"
                  className="history-annual-breakdown"
                >
                  <div className="history-table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Year</th>
                          <th>Quantity · mixed base units</th>
                        </tr>
                      </thead>
                      <tbody>
                        {revisedRows.map((row) => (
                          <tr key={row.year}>
                            <th scope="row">{row.year}</th>
                            <td
                              title={
                                row.quantity === null
                                  ? "Not available"
                                  : String(row.quantity)
                              }
                            >
                              {row.year === 2025 && resource.loading
                                ? "Loading…"
                                : row.quantity === null
                                  ? "Not available"
                                  : historicalQuantity(row.quantity)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </div>
            )}
          </div>
        ) : (
          <div
            className="history-view"
            aria-label={`Monthly sales quantities for ${year}`}
          >
            {availableMonths ? (
              <div className="history-annual-grid">
                <Card
                  title={`Monthly Sales Quantities · ${year}`}
                  className="history-trend-panel"
                >
                  {selectedYear !== 2025 && (
                    <p className="history-chart-context">
                      Modeled monthly allocation from weekly scenario totals ·
                      not observed monthly sales
                    </p>
                  )}
                  <MonthlySalesChart rows={availableMonths} />
                </Card>
                <Card
                  title="Monthly Totals"
                  className="history-annual-breakdown history-monthly-totals"
                >
                  <div className="history-table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Month</th>
                          <th>Quantity · mixed base units</th>
                        </tr>
                      </thead>
                      <tbody>
                        {availableMonths.map((row) => (
                          <tr key={row.period}>
                            <th scope="row">{monthLabel(row.period, true)}</th>
                            <td
                              title={
                                row.sales === null
                                  ? "Not available"
                                  : String(row.sales)
                              }
                            >
                              {row.sales === null
                                ? "Not available"
                                : historicalQuantity(row.sales)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </div>
            ) : (
              <Card
                title={`Monthly Sales Quantities · ${year}`}
                className="history-trend-panel"
              >
                {selectedYear === 2025 ? (
                  <State
                    loading={resource.loading}
                    error={resource.error}
                    retry={resource.retry}
                    empty={
                      reference?.availability.monthly.reason ??
                      "Monthly reference values are unavailable."
                    }
                  />
                ) : (
                  <State
                    loading={revised.loading}
                    error={revised.error}
                    retry={revised.retry}
                    empty={`Monthly values for ${year} are not available from the modeled source.`}
                  />
                )}
              </Card>
            )}
          </div>
        )
      ) : (
        <div className="history-view" aria-label="Historical reference sales">
          {referenceResource.loading ||
          referenceResource.error ||
          !breakdown ? (
            <State
              loading={referenceResource.loading}
              error={referenceResource.error}
              retry={referenceResource.retry}
              empty="Historical breakdown sales unavailable"
            />
          ) : (
            <>
              <div className="history-metrics">
                <div className="card history-metric">
                  <span>Total Sales Quantity · mixed base units</span>
                  <strong title={String(breakdown.quality.totalUnits)}>
                    {historicalQuantity(breakdown.quality.totalUnits)}
                  </strong>
                </div>
                <div className="card history-metric">
                  <span>Months covered</span>
                  <strong>
                    {historicalCount(breakdown.quality.coveredMonths)} /{" "}
                    {historicalCount(breakdown.quality.expectedMonths)}
                  </strong>
                  {breakdown.quality.coveredPeriod && (
                    <span>
                      {historicalMonthRange(
                        breakdown.quality.coveredPeriod.from,
                        breakdown.quality.coveredPeriod.to,
                      )}
                    </span>
                  )}
                </div>
                <div className="card history-metric">
                  <span>Sales Records Included</span>
                  <strong>
                    {historicalCount(breakdown.quality.recordCount)}
                  </strong>
                </div>
              </div>
              <div className="history-analysis-grid">
                <Card
                  title="Monthly Sales Trend"
                  className="history-trend-panel"
                >
                  <p className="history-chart-context">Mixed base units</p>
                  {breakdown.availability.monthly.status === "NOT_READY" ||
                  !breakdown.monthly.some((row) => isAvailable(row.sales)) ? (
                    <State
                      empty={
                        breakdown.availability.monthly.reason ??
                        "Monthly sales unavailable"
                      }
                    />
                  ) : (
                    <ReferenceSalesChart data={breakdown} />
                  )}
                  <details className="history-exact-values">
                    <summary>Monthly Quantities &amp; Record Counts</summary>
                    <div className="history-table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Month</th>
                            <th>Quantity · mixed base units</th>
                            <th>Records included</th>
                            <th>Source Records</th>
                          </tr>
                        </thead>
                        <tbody>
                          {monthlyDisplayRows(breakdown).map((row) => (
                            <tr key={row.period}>
                              <th>{row.period}</th>
                              <td
                                title={
                                  row.sales === null
                                    ? "Not available"
                                    : String(row.sales)
                                }
                              >
                                {row.sales === null
                                  ? "Not available"
                                  : historicalQuantity(row.sales)}
                              </td>
                              <td>{historicalCount(row.recordCount)}</td>
                              <td>{historicalCount(row.sourceRecordCount)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </Card>
                <Card
                  title="Sales by Region / Group"
                  className="history-region-panel"
                >
                  {breakdown.availability.regions.status === "NOT_READY" ? (
                    <State
                      empty={
                        breakdown.availability.regions.reason ??
                        "Regional quantities unavailable"
                      }
                    />
                  ) : (
                    <ReferenceRanking rows={breakdown.regions} region />
                  )}
                </Card>
              </div>
              <Card
                title="Product Categories by Sales Quantity"
                className="history-category-table"
              >
                {breakdown.availability.products.status === "NOT_READY" ? (
                  <State
                    empty={
                      breakdown.availability.products.reason ??
                      "Product categories unavailable"
                    }
                  />
                ) : (
                  <>
                    <p className="history-chart-context">
                      Quantities are shown in mixed base units.
                    </p>
                    <div className="history-table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Product Category</th>
                            <th>Sales Quantity · mixed base units</th>
                            <th>Eligible Records</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...breakdown.products]
                            .sort(
                              (a, b) =>
                                (isAvailable(b.units) ? b.units : -Infinity) -
                                (isAvailable(a.units) ? a.units : -Infinity),
                            )
                            .map((row) => (
                              <tr key={row.name}>
                                <th scope="row">
                                  {productCategoryLabel(row.name)}
                                </th>
                                <td
                                  title={
                                    isAvailable(row.units)
                                      ? String(row.units)
                                      : "Not available"
                                  }
                                >
                                  {isAvailable(row.units)
                                    ? historicalQuantity(row.units)
                                    : "Not available"}
                                </td>
                                <td>{historicalCount(row.recordCount)}</td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </Card>
            </>
          )}
        </div>
      )}
    </div>
  );
}
