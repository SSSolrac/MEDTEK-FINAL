import { Download } from "lucide-react";
import { Card, PageHeader, State } from "../components/ui";
import {
  HistoricalTrendChart,
  HistoricalCategoryChart,
  AnnualSourceChart,
} from "../components/HistoricalCharts";
import { analyticsService } from "../services/api";
import { useResource } from "../services/state";
import type { Historical } from "../types";
import {
  downloadHistoricalEvidence,
  historicalCount,
  historicalQuantity,
  historicalRecordShares,
  historicalYears,
  monthLabel,
} from "../utils/historicalPresentation";

function MissingSection({
  availability,
  hasData,
}: {
  availability: Historical["availability"]["monthly"];
  hasData: boolean;
}) {
  return availability.status === "NOT_READY" || !hasData ? (
    <p className="historical-unavailable">
      {availability.reason ?? "Historical records unavailable."}
    </p>
  ) : null;
}
function Evidence({ data }: { data: Historical }) {
  const hasMonthly =
    data.availability.monthly.status !== "NOT_READY" && data.monthly.length > 0;
  const quality = data.quality;
  const counts = [
    {
      label: "Source records",
      value: quality.sourceRecordCount,
      key: "source",
    },
    { label: "Eligible records", value: quality.recordCount, key: "eligible" },
    {
      label: "Excluded records",
      value: quality.excludedRecordCount,
      key: "excluded",
    },
  ];
  const shares = historicalRecordShares(quality);
  return (
    <>
      <Card title="Historical Sales Trend" className="historical-trend-card">
        <MissingSection
          availability={data.availability.monthly}
          hasData={Boolean(data.monthly.length)}
        />
        {hasMonthly && <HistoricalTrendChart data={data} />}
        {hasMonthly && data.availability.monthly.status === "PROVISIONAL" && (
          <span className="historical-partial">Partial coverage</span>
        )}
      </Card>
      <div className="grid historical-breakdowns">
        <Card title="Sales by Region" subtitle="Units">
          <MissingSection
            availability={data.availability.regions}
            hasData={Boolean(data.regions.length)}
          />
          {data.availability.regions.status !== "NOT_READY" &&
            data.regions.length > 0 && (
              <HistoricalCategoryChart data={data.regions} region />
            )}
        </Card>
        <Card title="Product-Category Mix" subtitle="Square-root scale · Units">
          <MissingSection
            availability={data.availability.products}
            hasData={Boolean(data.products.length)}
          />
          {data.availability.products.status !== "NOT_READY" &&
            data.products.length > 0 && (
              <HistoricalCategoryChart data={data.products} />
            )}
        </Card>
      </div>
      <Card title="Data Coverage / Quality" className="historical-quality-card">
        <dl className="historical-summary-grid">
          <div>
            <dt>Historical Period</dt>
            <dd>{historicalYears(data.period.from, data.period.to)}</dd>
          </div>
          <div>
            <dt>Calendar Coverage</dt>
            <dd>
              {historicalCount(quality.coveredMonths)} /{" "}
              {historicalCount(quality.expectedMonths)} months
            </dd>
          </div>
          <div>
            <dt>Eligible Historical Records</dt>
            <dd>{historicalCount(quality.recordCount)}</dd>
          </div>
          <div>
            <dt>Total Historical Sales Quantity</dt>
            <dd>
              {historicalQuantity(quality.totalUnits, 2)}
              <small> units</small>
            </dd>
          </div>
        </dl>

        <dl className="historical-quality-counts">
          {counts.map((row) => (
            <div key={row.key}>
              <dt>{row.label}</dt>
              <dd>{historicalCount(row.value)}</dd>
              {shares && row.key !== "source" && (
                <small className={`historical-share ${row.key}`}>
                  {shares[row.key as "eligible" | "excluded"].toFixed(2)}%
                </small>
              )}
            </div>
          ))}
        </dl>
        {shares ? (
          <div
            className="historical-quality-stacked"
            role="img"
            aria-label={`Eligible records ${shares.eligible.toFixed(2)}%; excluded records ${shares.excluded.toFixed(2)}%`}
          >
            <span
              className="eligible"
              style={{ width: `${shares.eligible}%` }}
            />
            <span
              className="excluded"
              style={{ width: `${shares.excluded}%` }}
            />
          </div>
        ) : (
          <p className="historical-unavailable">
            Record proportions unavailable.
          </p>
        )}
        <dl className="historical-quality-exceptions">
          {[
            {
              label: "Missing-region records",
              value: quality.missingRegionRows,
            },
            { label: "INTERCO records", value: quality.intercoRows },
            {
              label: "Unclassified records",
              value: quality.unclassifiedCategoryRows,
            },
          ].map((row) => (
            <div key={row.label}>
              <dt>{row.label}</dt>
              <dd>{historicalCount(row.value)}</dd>
            </div>
          ))}
        </dl>
        {quality.missingMonths !== null && quality.missingMonths.length > 0 && (
          <p className="historical-unavailable">
            Missing months:{" "}
            {quality.missingMonths
              .map((month) => monthLabel(month, true))
              .join(", ")}
          </p>
        )}
      </Card>
      <Card title="Annual Source Coverage">
        <AnnualSourceChart data={data} />
        <div className="historical-source-action">
          <button
            className="text-link"
            onClick={() => downloadHistoricalEvidence(data)}
          >
            <Download size={14} />
            Download source evidence
          </button>
        </div>
      </Card>
    </>
  );
}
export default function HistoricalAnalytics() {
  const resource = useResource(() => analyticsService.get());
  return (
    <div className="historical-analytics-page">
      <PageHeader
        eyebrow="SUPPORT"
        title="Historical Analytics"
        description="Past sales, product mix and regional demand from the source records."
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
    </div>
  );
}
