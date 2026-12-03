import { useState } from "react";
import { Download } from "lucide-react";
import { isAvailable } from "../utils/format";
import {
  historicalQuantity,
  historicalCount,
  productCategoryLabel,
} from "../utils/historicalPresentation";
import {
  AnnualSalesChart,
  ReferenceSalesChart,
  ReferenceRanking,
  monthlyDisplayRows,
} from "../components/historical/AnalyticsCharts";
import "../styles/historical-analytics.css";
import { Card, PageHeader, State } from "../components/ui";
import { type RevisedAnnualRow } from "../components/HistoricalCharts";
import { analyticsService } from "../services/api";
import { useResource } from "../services/state";
import { downloadHistoricalEvidence } from "../utils/historicalPresentation";
import { getRevisedHistoricalScenario } from "../services/revisedHistory";

export default function HistoricalAnalytics() {
  const resource = useResource(() => analyticsService.get());
  const [referenceYear,setReferenceYear] = useState('all');
  const filteredReference = useResource(() => referenceYear==='all' ? Promise.resolve(null) : analyticsService.get({from:`${referenceYear}-01-01`,to:`${referenceYear}-12-31`}),[referenceYear]);
  const referenceResource = referenceYear==='all' ? resource : filteredReference;
  const revised = useResource(() => getRevisedHistoricalScenario());
  const revisedRows: RevisedAnnualRow[] = [
    ...(revised.data?.years?.map((row) => ({
      year: row.year,
      quantity: row.quantity,
      source: "Modeled historical estimate",
      evidence: "Modeled historical estimate",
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
        source: "Historical Data Mart",
        evidence: "2025 historical reference",
      };
    })(),
  ];
  const [view, setView] = useState<"annual" | "reference">("annual");
  const [year, setYear] = useState("all");
  const rows =
    year === "all"
      ? revisedRows
      : revisedRows.filter((row) => String(row.year) === year);
  const available = rows.filter((row) => row.quantity !== null).length;
  const reference = referenceResource.data;
  return (
    <div className="historical-analytics-page historical-dashboard">
      <PageHeader
        eyebrow=""
        title="Historical Analytics"
        action={
          reference && (
            <button
              className="secondary"
              onClick={() => downloadHistoricalEvidence(reference)}
            >
              <Download size={14} />
              Download reference evidence
            </button>
          )
        }
      />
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
            <option value="reference">Historical Sales · Reference</option>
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
              {revisedRows.map((row) => (
                <option key={row.year} value={row.year}>
                  {row.year}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <div className="history-period">
            <span>Reference Period</span>
            <select aria-label="Reference year" value={referenceYear} onChange={event=>setReferenceYear(event.target.value)}>
              <option value="all">All available years</option>
              {[...new Set(resource.data?.monthly.map(row=>row.period.slice(0,4)) ?? [])].sort().map(value=><option key={value}>{value}</option>)}
            </select>
            <strong>
              {reference
                ? `${reference.period.from} → ${reference.period.to}`
                : "Not available"}
            </strong>
          </div>
        )}
      </div>
      {view === "annual" ? (
        <div className="history-view" aria-label="Modeled annual quantities">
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
                <p className="history-chart-context">
                  {year === "all"
                    ? "2021–2024 modeled historical estimates · 2025 historical reference"
                    : year === "2025"
                      ? "Historical reference"
                      : "Modeled historical estimate"}
                </p>
                {available ? (
                  <AnnualSalesChart rows={rows} />
                ) : (
                  <State
                    loading={year === "2025" && resource.loading}
                    empty="Selected annual quantity unavailable"
                  />
                )}
                {rows.some((row) => row.quantity === null) && (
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
                title="Annual Quantities"
                className="history-annual-breakdown"
              >
                <div className="history-table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Year</th>
                        <th>Quantity · Mixed Base Units</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row) => (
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
        <div className="history-view" aria-label="Historical reference sales">
          {referenceResource.loading || referenceResource.error || !reference ? (
            <State
              loading={referenceResource.loading}
              error={referenceResource.error}
              retry={referenceResource.retry}
              empty="Historical reference sales unavailable"
            />
          ) : (
            <>
              <div className="history-metrics">
                <div className="card history-metric">
                  <span>Sales quantity (mixed base units)</span>
                  <strong title={String(reference.quality.totalUnits)}>
                    {historicalQuantity(reference.quality.totalUnits)}
                  </strong>
                </div>
                <div className="card history-metric">
                  <span>Monthly coverage</span>
                  <strong>
                    {historicalCount(reference.quality.coveredMonths)} /{" "}
                    {historicalCount(reference.quality.expectedMonths)}
                  </strong>
                </div>
                <div className="card history-metric">
                  <span>Eligible sales records</span>
                  <strong>
                    {historicalCount(reference.quality.recordCount)}
                  </strong>
                </div>
                <div className="card history-metric">
                  <span>Region groups</span>
                  <strong>
                    {reference.availability.regions.status === "NOT_READY"
                      ? "Not available"
                      : reference.regions.length}
                  </strong>
                </div>
              </div>
              <div className="history-analysis-grid">
                <Card title="Historical Sales" className="history-trend-panel">
                  <p className="history-chart-context">Mixed base units</p>
                  {reference.availability.monthly.status === "NOT_READY" ||
                  !reference.monthly.some((row) => isAvailable(row.sales)) ? (
                    <State
                      empty={
                        reference.availability.monthly.reason ??
                        "Monthly sales unavailable"
                      }
                    />
                  ) : (
                    <ReferenceSalesChart data={reference} />
                  )}
                  <details className="history-exact-values">
                    <summary>Monthly Quantities & Record Counts</summary>
                    <div className="history-table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Month</th>
                            <th>Quantity · Mixed Base Units</th>
                            <th>Eligible Records</th>
                            <th>Source Records</th>
                          </tr>
                        </thead>
                        <tbody>
                          {monthlyDisplayRows(reference).map((row) => (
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
                <Card title="Sales by Region" className="history-region-panel">
                  {reference.availability.regions.status === "NOT_READY" ? (
                    <State
                      empty={
                        reference.availability.regions.reason ??
                        "Regional quantities unavailable"
                      }
                    />
                  ) : (
                    <ReferenceRanking rows={reference.regions} region />
                  )}
                </Card>
              </div>
              <Card
                title="Product Categories by Sales Quantity"
                className="history-category-table"
              >
                {reference.availability.products.status === "NOT_READY" ? (
                  <State
                    empty={
                      reference.availability.products.reason ??
                      "Product categories unavailable"
                    }
                  />
                ) : (
                  <>
                    <p className="history-chart-context">
                      {historicalCount(reference.products.length)}{" "}
                      {reference.products.length === 1
                        ? "category"
                        : "categories"}{" "}
                      · Mixed base units
                    </p>
                    <div className="history-table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Product Category</th>
                            <th>Sales Quantity · Mixed Base Units</th>
                            <th>Eligible Records</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...reference.products]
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
