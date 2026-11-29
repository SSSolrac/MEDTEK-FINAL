import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  Rectangle,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Historical } from "../types";
import { isAvailable } from "../utils/format";
import {
  compactHistoricalQuantity,
  historicalAnnualCoverage,
  historicalCount,
  historicalMonthlySeries,
  historicalQuantity,
  monthLabel,
} from "../utils/historicalPresentation";

function MonthlyTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly {
    payload: ReturnType<typeof historicalMonthlySeries>[number];
  }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="historical-tooltip">
      <strong>{monthLabel(row.period, true)}</strong>
      <dl>
        <div>
          <dt>Sales quantity</dt>
          <dd>{historicalQuantity(row.sales)} units</dd>
        </div>
        <div>
          <dt>Eligible records</dt>
          <dd>{historicalCount(row.recordCount)}</dd>
        </div>
        <div>
          <dt>Source records</dt>
          <dd>{historicalCount(row.sourceRecordCount)}</dd>
        </div>
      </dl>
    </div>
  );
}
export function HistoricalTrendChart({ data }: { data: Historical }) {
  const rows = historicalMonthlySeries(data);
  return (
    <>
      <div
        className="chart historical-trend-chart"
        role="img"
        aria-label="Monthly historical sales volume in base-UOM units"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={rows}
            margin={{ top: 8, right: 14, bottom: 4, left: 4 }}
          >
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis
              dataKey="period"
              tickFormatter={(period) => monthLabel(String(period))}
              minTickGap={36}
              interval="preserveStartEnd"
            />
            <YAxis tickFormatter={compactHistoricalQuantity} width={58} />
            <Tooltip content={<MonthlyTooltip />} />
            <Line
              type="linear"
              dataKey="sales"
              name="Sales quantity"
              stroke="var(--scenario-centralized)"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ul className="historical-accessible-values">
        {data.monthly.map((row) => (
          <li key={row.period}>
            {row.period}: {historicalQuantity(row.sales)} units ·{" "}
            {historicalCount(row.recordCount)} eligible records
          </li>
        ))}
      </ul>
    </>
  );
}
function QuantityTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly {
    payload: {
      name: string;
      units: number | null;
      recordCount?: number | null;
    };
  }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="historical-tooltip">
      <strong>{row.name}</strong>
      <dl>
        <div>
          <dt>Sales quantity</dt>
          <dd>{historicalQuantity(row.units)} units</dd>
        </div>
        {isAvailable(row.recordCount) && (
          <div>
            <dt>Records</dt>
            <dd>{historicalCount(row.recordCount)}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}
function CategoryLabel({
  x = 0,
  y = 0,
  payload,
}: {
  x?: number;
  y?: number;
  payload?: { value: string };
}) {
  const lines: string[] = [];
  for (const word of (payload?.value ?? "").split(" ")) {
    for (const part of word.match(/.{1,17}/g) ?? []) {
      const last = lines.length - 1;
      if (last >= 0 && `${lines[last]} ${part}`.length <= 17)
        lines[last] += ` ${part}`;
      else lines.push(part);
    }
  }
  return (
    <text
      x={x - 6}
      y={y}
      textAnchor="end"
      fontSize={10.5}
      fill="var(--chart-axis)"
    >
      {lines.map((line, index) => (
        <tspan
          key={index}
          x={x - 6}
          dy={index === 0 ? -(lines.length - 1) * 6 + 3 : 12}
        >
          {line}
        </tspan>
      ))}
    </text>
  );
}
export function HistoricalCategoryChart({
  data,
  region = false,
}: {
  data: Historical["regions"];
  region?: boolean;
}) {
  const rows = data
    .map((row) => ({
      ...row,
      units: isAvailable(row.units) ? row.units : null,
      label:
        region && row.name.toUpperCase() === "INTERCO"
          ? `${row.name} (non-geographic)`
          : row.name,
    }))
    .sort((a, b) => (b.units ?? -Infinity) - (a.units ?? -Infinity));
  return (
    <>
      <div
        className="chart historical-category-chart"
        role="img"
        aria-label={
          region
            ? "Historical customer-region volume in units"
            : "Historical product-category volume in base-UOM units"
        }
        style={{ height: Math.max(190, rows.length * 40 + 35) }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            layout="vertical"
            margin={{ top: 6, right: 20, bottom: 4, left: 0 }}
          >
            <CartesianGrid horizontal={false} strokeDasharray="3 3" />
            <XAxis
              type="number"
              scale={region ? "auto" : "sqrt"}
              domain={[0, "auto"]}
              tickFormatter={compactHistoricalQuantity}
              minTickGap={20}
            />
            <YAxis
              dataKey="label"
              type="category"
              width={112}
              tick={<CategoryLabel />}
              interval={0}
            />
            <Tooltip content={<QuantityTooltip />} />
            <Bar
              dataKey="units"
              name="Sales quantity"
              fill="var(--scenario-centralized)"
              barSize={14}
              shape={<Rectangle />}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      {rows.some((row) => row.units === null) && (
        <p className="historical-unavailable">
          Some quantities are not available.
        </p>
      )}
      <ul className="historical-accessible-values">
        {rows.map((row) => (
          <li key={row.name}>
            {row.name}: {historicalQuantity(row.units)} units ·{" "}
            {historicalCount(row.recordCount)} records
          </li>
        ))}
      </ul>
    </>
  );
}
export function AnnualSourceChart({ data }: { data: Historical }) {
  const coverage = historicalAnnualCoverage(data.sources);
  const available = coverage.rows.some(
    (row) => isAvailable(row.source) || isAvailable(row.eligible),
  );
  return (
    <>
      {available ? (
        <div
          className="chart historical-annual-chart"
          role="img"
          aria-label="Annual source and eligible historical records"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={coverage.rows}
              margin={{ top: 6, right: 12, bottom: 4, left: 0 }}
            >
              <CartesianGrid vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="year" />
              <YAxis
                tickFormatter={historicalCount}
                allowDecimals={false}
                width={58}
              />
              <Tooltip formatter={(amount) => historicalCount(amount)} />
              <Legend />
              <Bar
                dataKey="source"
                name="Source records"
                fill="var(--scenario-centralized)"
                barSize={14}
                shape={<Rectangle />}
                isAnimationActive={false}
              />
              <Bar
                dataKey="eligible"
                name="Eligible records"
                fill="var(--scenario-decentralized)"
                barSize={14}
                shape={<Rectangle />}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="historical-unavailable">
          Annual source coverage unavailable.
        </p>
      )}
      {available &&
        coverage.rows.some(
          (row) => row.source === null || row.eligible === null,
        ) && (
          <p className="historical-unavailable">
            Some annual record counts are unavailable.
          </p>
        )}
      {coverage.unassigned > 0 && available && (
        <p className="historical-unavailable">
          Sources without annual dates: {historicalCount(coverage.unassigned)}
        </p>
      )}
      <ul className="historical-accessible-values">
        {coverage.rows.map((row) => (
          <li key={row.year}>
            {row.year}: {historicalCount(row.source)} source records ·{" "}
            {historicalCount(row.eligible)} eligible records
          </li>
        ))}
      </ul>
    </>
  );
}

export interface RevisedAnnualRow {
  year: number;
  quantity: number | null;
  source: string;
  evidence: string;
}

function RevisedAnnualTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly { payload: RevisedAnnualRow }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="historical-tooltip">
      <strong>{row.year}</strong>
      <dl>
        <div>
          <dt>Base-UOM quantity</dt>
          <dd>
            {row.quantity === null
              ? "Not available"
              : `${historicalQuantity(row.quantity)} units`}
          </dd>
        </div>
        <div>
          <dt>Source classification</dt>
          <dd>{row.evidence}</dd>
        </div>
      </dl>
    </div>
  );
}

export function RevisedScenarioAnnualChart({
  rows,
}: {
  rows: RevisedAnnualRow[];
}) {
  return (
    <>
      <div
        className="chart historical-annual-scenario-chart"
        role="img"
        aria-label="Annual sales quantities for modeled history from 2021 through 2024 and unchanged 2025 reference"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={rows}
            margin={{ top: 8, right: 18, bottom: 4, left: 4 }}
          >
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis dataKey="year" />
            <YAxis tickFormatter={compactHistoricalQuantity} width={62} />
            <Tooltip content={<RevisedAnnualTooltip />} />
            <Legend />
            <Line
              type="linear"
              dataKey="quantity"
              name="Annual base-UOM quantity"
              stroke="var(--scenario-centralized)"
              strokeWidth={2.5}
              dot={{ r: 4 }}
              activeDot={{ r: 5 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div
        className="historical-revised-year-table-wrap"
        role="region"
        aria-label="Annual historical quantities"
        tabIndex={0}
      >
        <table className="historical-revised-year-table">
          <thead>
            <tr>
              <th scope="col">Year</th>
              <th scope="col" className="numeric">
                Base-UOM quantity
              </th>
              <th scope="col">Evidence type</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.year}>
                <th scope="row">{row.year}</th>
                <td className="numeric">
                  {row.quantity === null
                    ? "Not available"
                    : `${historicalQuantity(row.quantity)} units`}
                </td>
                <td>{row.evidence}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
