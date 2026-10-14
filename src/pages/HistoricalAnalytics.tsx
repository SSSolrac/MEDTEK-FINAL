import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, PageHeader, State } from "../components/ui";
import { SimpleBars } from "../components/charts";
import { analyticsService } from "../services/api";
import { useResource } from "../services/state";
import type { Historical } from "../types";
import { isAvailable, whole } from "../utils/format";

const units = (n: unknown) =>
  isAvailable(n)
    ? new Intl.NumberFormat("en-PH", { maximumFractionDigits: 6 }).format(n)
    : "Not supplied";
const count = (n: number | null) =>
  isAvailable(n) ? whole(n) : "Not supplied";

function SectionState({
  availability,
  hasData,
}: {
  availability: Historical["availability"]["monthly"];
  hasData: boolean;
}) {
  return availability.status === "NOT_READY" || !hasData ? (
    <State
      empty={
        availability.reason ??
        "Historical records for this section are unavailable."
      }
    />
  ) : (
    <p>
      <strong>{availability.status}</strong>
      {availability.reason ? ` · ${availability.reason}` : ""}
    </p>
  );
}
function MonthlyChart({ monthly }: { monthly: Historical["monthly"] }) {
  return (
    <div
      className="chart"
      role="img"
      aria-label="Monthly historical sales volume in base-UOM units"
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={monthly}
          margin={{ top: 15, right: 25, bottom: 10, left: 10 }}
        >
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="period" minTickGap={30} />
          <YAxis
            tickFormatter={whole}
            label={{ value: "Units", angle: -90, position: "insideLeft" }}
          />
          <Tooltip formatter={(quantity) => [units(quantity), "Units"]} />
          <Bar
            dataKey="sales"
            name="Historical sales units"
            fill="var(--scenario-centralized)"
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
function Evidence({ data }: { data: Historical }) {
  return (
    <>
      <div className="context-line">
        <span>
          HISTORICAL PERIOD{" "}
          <strong>
            {data.period.from} → {data.period.to}
          </strong>
        </span>
        <span>{data.scope}</span>
      </div>
      <Card
        title="Historical sales trend"
        subtitle="Recorded monthly sales quantity in base-UOM units"
        resultType="Historical"
      >
        <SectionState
          availability={data.availability.monthly}
          hasData={Boolean(data.monthly.length)}
        />
        {data.availability.monthly.status !== "NOT_READY" &&
          Boolean(data.monthly.length) && (
            <>
              <MonthlyChart monthly={data.monthly} />
              <details>
                <summary>Monthly historical records</summary>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Month</th>
                        <th className="numeric">Units</th>
                        <th className="numeric">Eligible records</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.monthly.map((month) => (
                        <tr key={month.period}>
                          <th>{month.period}</th>
                          <td className="numeric">{units(month.sales)}</td>
                          <td className="numeric">
                            {count(month.recordCount)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </>
          )}
      </Card>
      <div className="grid">
        <Card
          title="Sales by Region"
          resultType="Historical"
          subtitle={`Recorded sales by customer location · ${data.regionField}`}
        >
          <SectionState
            availability={data.availability.regions}
            hasData={Boolean(data.regions.length)}
          />
          {data.availability.regions.status !== "NOT_READY" &&
            Boolean(data.regions.length) && (
              <>
                <div
                  role="img"
                  aria-label="Historical customer-region volume in units"
                >
                  <SimpleBars data={data.regions} />
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Customer region</th>
                        <th className="numeric">Units</th>
                        <th className="numeric">Records</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.regions.map((region) => (
                        <tr key={region.name}>
                          <th>{region.name}</th>
                          <td className="numeric">{units(region.units)}</td>
                          <td className="numeric">
                            {count(region.recordCount)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
        </Card>
        <Card
          title="Historical product-category mix"
          subtitle={`Recorded sales quantity by product group · ${data.categoryField}`}
          resultType="Historical"
        >
          <SectionState
            availability={data.availability.products}
            hasData={Boolean(data.products.length)}
          />
          {data.availability.products.status !== "NOT_READY" &&
            Boolean(data.products.length) && (
              <>
                <div
                  role="img"
                  aria-label="Historical product-category volume in base-UOM units"
                >
                  <SimpleBars data={data.products} />
                </div>
                <details>
                  <summary>Category quantities and records</summary>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Product category</th>
                          <th className="numeric">Units</th>
                          <th className="numeric">Records</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.products.map((category) => (
                          <tr key={category.name}>
                            <th>{category.name}</th>
                            <td className="numeric">{units(category.units)}</td>
                            <td className="numeric">
                              {count(category.recordCount)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              </>
            )}
        </Card>
      </div>
      <Card title="Data coverage / quality">
        <dl className="details">
          <div>
            <dt>Observed invoice-date coverage</dt>
            <dd>
              {data.quality.coveredPeriod
                ? `${data.quality.coveredPeriod.from} → ${data.quality.coveredPeriod.to}`
                : "Not supplied"}
            </dd>
          </div>
          <div>
            <dt>Covered / expected calendar months</dt>
            <dd>
              {count(data.quality.coveredMonths)} /{" "}
              {count(data.quality.expectedMonths)}
            </dd>
          </div>
        </dl>
        <details>
          <summary>Data quality and source details</summary>
          <dl className="details">
            <div>
              <dt>Eligible historical records</dt>
              <dd>{count(data.quality.recordCount)}</dd>
            </div>
            <div>
              <dt>Source records in selected dates</dt>
              <dd>{count(data.quality.sourceRecordCount)}</dd>
            </div>
            <div>
              <dt>Excluded by cleaned-sales eligibility</dt>
              <dd>{count(data.quality.excludedRecordCount)}</dd>
            </div>
            <div>
              <dt>Total historical units</dt>
              <dd>{units(data.quality.totalUnits)} units</dd>
            </div>
            <div>
              <dt>Quantity basis</dt>
              <dd>{data.quantityBasis}</dd>
            </div>
            <div>
              <dt>Customer-region field</dt>
              <dd>{data.regionField}</dd>
            </div>
            <div>
              <dt>Product-category field</dt>
              <dd>{data.categoryField}</dd>
            </div>
            <div>
              <dt>Missing-region rows</dt>
              <dd>{count(data.quality.missingRegionRows)}</dd>
            </div>
            <div>
              <dt>INTERCO rows</dt>
              <dd>{count(data.quality.intercoRows)}</dd>
            </div>
            <div>
              <dt>Unclassified-category rows</dt>
              <dd>{count(data.quality.unclassifiedCategoryRows)}</dd>
            </div>
            <div>
              <dt>Months without source coverage</dt>
              <dd>
                {data.quality.missingMonths === null
                  ? "Not supplied"
                  : data.quality.missingMonths.length
                    ? data.quality.missingMonths.join(", ")
                    : "None"}
              </dd>
            </div>
          </dl>
          <ul>
            {data.quality.notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
          <h3>Historical source workbook coverage</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Observed source dates</th>
                  <th className="numeric">Source records</th>
                  <th className="numeric">Eligible records</th>
                </tr>
              </thead>
              <tbody>
                {data.sources.map((source) => (
                  <tr key={source.name}>
                    <th>{source.name}</th>
                    <td>
                      {source.periodFrom && source.periodTo
                        ? `${source.periodFrom} → ${source.periodTo}`
                        : "Not supplied"}
                    </td>
                    <td className="numeric">
                      {count(source.sourceRecordCount)}
                    </td>
                    <td className="numeric">
                      {count(source.eligibleRecordCount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </Card>
    </>
  );
}
export default function HistoricalAnalytics() {
  const resource = useResource(() => analyticsService.get());
  return (
    <>
      <PageHeader
        eyebrow="SUPPORT"
        title="Historical Analytics"
        description="Recorded sales quantity and data coverage supporting logistics analysis."
      />
      {resource.loading || resource.error || !resource.data ? (
        <State
          loading={resource.loading}
          error={resource.error}
          retry={resource.retry}
          empty="Historical records are unavailable"
        />
      ) : (
        <Evidence data={resource.data} />
      )}
    </>
  );
}
