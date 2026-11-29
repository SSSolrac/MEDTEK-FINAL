import { useState } from "react";
import { Download } from "lucide-react";
import { isAvailable } from "../utils/format";
import {
  historicalQuantity,
  historicalCount,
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
  const revised = useResource(() => getRevisedHistoricalScenario());
  const revisedRows: RevisedAnnualRow[] = [
    ...(revised.data?.years?.map((row) => ({
      year: row.year,
      quantity: row.quantity,
      source: "Sales_SKU_Week_Scenarios.csv",
      evidence: "Modeled scenario · not observed history",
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
        source:
          resource.data?.sources
            .filter((row) => row.periodFrom?.startsWith("2025-"))
            .map((row) => row.name)
            .join(", ") || "Historical Data Mart",
        evidence: complete
          ? "2025 reference · Data Mart"
          : "2025 reference unavailable · reference Data Mart not ready",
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
  const quantityYear =
    rows.length === 1 ? rows[0] : rows.find((row) => row.year === 2025);
  const selectedQuantity = quantityYear?.quantity ?? null;
  const reference = resource.data;
  const productCounts =
    revised.data?.years
      .filter((row) => year === "all" || String(row.year) === year)
      .map((row) => row.product_count) ?? [];
  const productCoverage = productCounts.length
    ? Math.min(...productCounts) === Math.max(...productCounts)
      ? Math.min(...productCounts).toLocaleString()
      : `${Math.min(...productCounts).toLocaleString()}–${Math.max(...productCounts).toLocaleString()}`
    : "Not supplied";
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
            <option value="annual">Annual sales quantities</option>
            <option value="reference">Historical sales · reference</option>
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
            <span>Reference period</span>
            <strong>
              {reference
                ? `${reference.period.from} → ${reference.period.to}`
                : "Not available"}
            </strong>
          </div>
        )}
        <p>
          {view === "annual"
            ? "Annual totals · product and regional detail unavailable"
            : (reference?.scope ?? "Reference source unavailable")}
        </p>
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
            <>
              <div className="history-metrics">
                <div className="card history-metric">
                  <span>
                    {quantityYear?.year === 2025
                      ? "2025 reference quantity"
                      : "Selected annual quantity"}
                  </span>
                  <strong
                    title={
                      selectedQuantity === null
                        ? undefined
                        : String(selectedQuantity)
                    }
                  >
                    {quantityYear?.year === 2025 && resource.loading
                      ? "Loading…"
                      : selectedQuantity === null
                        ? "Not available"
                        : historicalQuantity(selectedQuantity)}
                  </strong>
                  <small>
                    Mixed base units ·{" "}
                    {quantityYear?.year === 2025
                      ? "historical reference"
                      : `${quantityYear?.year ?? "Selected year"} modeled quantity`}
                  </small>
                </div>
                <div className="card history-metric">
                  <span>Products per modeled year</span>
                  <strong>{productCoverage}</strong>
                  <small>
                    {year === "all"
                      ? "2021–2024 · coverage varies by year"
                      : year === "2025"
                        ? "Product counts are not supplied for the reference"
                        : "Selected modeled year"}
                  </small>
                </div>
              </div>
              <div className="history-annual-grid">
                <Card
                  title="Annual sales quantities"
                  className="history-trend-panel"
                >
                  <p className="history-chart-context">
                    Base units vary by product.
                  </p>
                  <p className="history-source-qualification">
                    2021–2024: modeled quantities, not observed sales. 2025:
                    historical reference with a separate source basis.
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
                        : "2025 reference unavailable; missing quantities are not zero."}
                      {resource.error && (
                        <button className="text-link" onClick={resource.retry}>
                          Retry reference source
                        </button>
                      )}
                    </p>
                  )}
                </Card>
                <Card
                  title="Annual quantities & coverage"
                  className="history-annual-breakdown"
                >
                  <div className="history-table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Year</th>
                          <th>Quantity</th>
                          <th>Products</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((row) => {
                          const scope = revised.data!.years.find(
                            (y) => y.year === row.year,
                          );
                          return (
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
                              <td>
                                {scope?.product_count.toLocaleString() ??
                                  "Not supplied"}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <p className="history-coverage-note">
                    Mixed base units. 2025 product coverage is not supplied.
                  </p>
                </Card>
              </div>
            </>
          )}
        </div>
      ) : (
        <div className="history-view" aria-label="Historical reference sales">
          {resource.loading || resource.error || !reference ? (
            <State
              loading={resource.loading}
              error={resource.error}
              retry={resource.retry}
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
                  <small>Base-UOM units · full reference period</small>
                </div>
                <div className="card history-metric">
                  <span>Monthly coverage</span>
                  <strong>
                    {historicalCount(reference.quality.coveredMonths)} /{" "}
                    {historicalCount(reference.quality.expectedMonths)}
                  </strong>
                  <small>Covered months / expected months</small>
                </div>
                <div className="card history-metric">
                  <span>Eligible sales records</span>
                  <strong>
                    {historicalCount(reference.quality.recordCount)}
                  </strong>
                  <small>Cleaned records · all product groups</small>
                </div>
                <div className="card history-metric">
                  <span>Region groups</span>
                  <strong>
                    {reference.availability.regions.status === "NOT_READY"
                      ? "Not available"
                      : reference.regions.length}
                  </strong>
                  <small>
                    Includes non-geographic and unspecified groups where
                    supplied
                  </small>
                </div>
              </div>
              <div className="history-analysis-grid">
                <Card title="Historical sales" className="history-trend-panel">
                  <p className="history-chart-context">
                    Reference records · {reference.period.from} →{" "}
                    {reference.period.to}. Units vary by product; quantities are
                    not revenue.
                  </p>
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
                    <summary>Monthly quantities & record counts</summary>
                    <div className="history-table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Month</th>
                            <th>Quantity · base UOM</th>
                            <th>Eligible records</th>
                            <th>Source records</th>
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
                  <p className="history-chart-context">
                    All {reference.regions.length} customer-region groups · full
                    reference period. INTERCO is non-geographic; unspecified
                    regions remain separate.
                  </p>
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
                <p className="history-chart-context">
                  All {reference.products.length} categories · full reference
                  period. Categories are not individual products. Product codes,
                  names, base units, and distinct product counts are not
                  supplied; unclassified records remain visible. Quantities
                  combine mixed product base units.
                </p>
                {reference.availability.products.status === "NOT_READY" ? (
                  <State
                    empty={
                      reference.availability.products.reason ??
                      "Product categories unavailable"
                    }
                  />
                ) : (
                  <div className="history-table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Product category</th>
                          <th>Sales quantity · mixed base units</th>
                          <th>Eligible records</th>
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
                              <th scope="row">{row.name}</th>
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
                )}
              </Card>
            </>
          )}
        </div>
      )}
      <details className="card data-methodology history-methodology">
        <summary>Source & coverage</summary>
        <h3>Modeled annual quantities</h3>
        <p>
          2021–2024 are adjusted, modeled historical quantities derived from
          2025-based inputs, not untouched observed company records. Monthly,
          regional, and category breakdowns are unavailable for this source. No
          missing detail is inferred or filled with zeros.
        </p>
        {revised.data && (
          <>
            <dl className="historical-revised-summary">
              {revised.data.years.map((row) => (
                <div key={row.year}>
                  <dt>{row.year}</dt>
                  <dd>
                    {row.record_count.toLocaleString()} product-week records
                  </dd>
                  <small>
                    {row.product_count.toLocaleString()} products ·{" "}
                    {row.week_count} ISO weeks ·{" "}
                    {historicalQuantity(row.quantity)} mixed base units
                  </small>
                </div>
              ))}
            </dl>
            <p>
              Source file: <code>{revised.data.source_file}</code>
            </p>
          </>
        )}
        <h3>Historical reference source</h3>
        <p>
          The 2025 annual reference requires all 12 source months. The
          reference-sales view uses the full period and aggregated groups
          returned by the Data Mart; it is separate from the modeled annual
          series.
        </p>
        {reference && (
          <>
            <p>{reference.quantityBasis}</p>
            <ul>
              {reference.quality.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            <div className="history-table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Reference source</th>
                    <th>From</th>
                    <th>To</th>
                    <th>Source records</th>
                    <th>Eligible records</th>
                  </tr>
                </thead>
                <tbody>
                  {reference.sources.map((source, index) => (
                    <tr key={index}>
                      <th>{source.name}</th>
                      <td>{source.periodFrom ?? "Not supplied"}</td>
                      <td>{source.periodTo ?? "Not supplied"}</td>
                      <td>{historicalCount(source.sourceRecordCount)}</td>
                      <td>{historicalCount(source.eligibleRecordCount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        <p>
          The reference evidence download contains the complete Data Mart
          response, including earlier records. Changing the display period does
          not alter this export or the modeled series.
        </p>
      </details>
    </div>
  );
}
