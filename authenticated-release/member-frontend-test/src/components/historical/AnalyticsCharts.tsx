import { useState } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  LabelList,
  Rectangle,
} from "recharts";
import type { Historical } from "../../types";
import type { RevisedAnnualRow } from "../HistoricalCharts";
import {
  historicalMonthlySeries,
  historicalCount,
  historicalQuantity,
  monthLabel,
  productCategoryLabel,
} from "../../utils/historicalPresentation";
import { isAvailable } from "../../utils/format";
import {
  quantityAxis,
  quantityTick,
  exactQuantity,
  forecastChartStyle,
} from "../forecastChartStyle";

// Display-only calendar placeholders. Missing months are never synthetic zero quantities.
export function monthlyDisplayRows(data: Historical) {
  const rows = historicalMonthlySeries(data);
  const valid = rows.filter((r) => /^\d{4}-(0[1-9]|1[0-2])$/.test(r.period));
  if (!valid.length) return rows;
  const byPeriod = new Map(rows.map((r) => [r.period, r]));
  const [start, end] = [valid[0].period, valid.at(-1)!.period].map(
    (p) => Number(p.slice(0, 4)) * 12 + Number(p.slice(5)) - 1,
  );
  return Array.from({ length: end - start + 1 }, (_, i) => {
    const month = start + i;
    const period = `${Math.floor(month / 12)}-${String((month % 12) + 1).padStart(2, "0")}`;
    return (
      byPeriod.get(period) ?? {
        period,
        sales: null,
        recordCount: null,
        sourceRecordCount: null,
      }
    );
  });
}
function SalesTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly {
    payload: {
      year?: number;
      period?: string;
      quantity?: number | null;
      sales?: number | null;
      evidence?: string;
      kind?: string;
    };
  }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  const value = row.period ? row.sales : row.quantity;
  return (
    <div className="historical-tooltip">
      <strong>
        {row.period
          ? `${monthLabel(row.period, true)} · ${row.period}`
          : row.year}
      </strong>
      <dl>
        <div>
          <dt>Sales Quantity · Mixed Base Units</dt>
          <dd>
            {isAvailable(value)
              ? `${row.year ? value.toLocaleString("en-PH", { maximumFractionDigits: 2 }) : exactQuantity(value)} units`
              : "Not available"}
          </dd>
        </div>
      </dl>
      <p>
        {row.year === 2025
          ? "2025 historical reference"
          : (row.kind ??
            row.evidence ??
            "Historical sales · reference records")}
      </p>
    </div>
  );
}
export function annualDisplayRows(rows: RevisedAnnualRow[]) {
  const hasConnector = [2024, 2025].every((year) =>
    rows.some((row) => row.year === year && isAvailable(row.quantity)),
  );
  return rows.map((row) => ({
    ...row,
    modeled: row.year === 2025 ? null : row.quantity,
    reference: row.year === 2025 ? row.quantity : null,
    referenceConnector:
      hasConnector && (row.year === 2024 || row.year === 2025)
        ? row.quantity
        : null,
  }));
}
export function AnnualSalesChart({ rows }: { rows: RevisedAnnualRow[] }) {
  const [height, setHeight] = useState(340);
  const axis = quantityAxis(
    rows.map((r) => r.quantity),
    height,
  );
  const points = annualDisplayRows(rows);
  return (
    <>
      {axis.cropped && (
        <div className="history-chart-legend">
          <small>
            Y-axis starts at {quantityTick(axis.domain[0], axis.step)}
          </small>
        </div>
      )}
      <div
        className="chart history-primary-chart"
        role="img"
        aria-label="Annual modeled quantities and separately identified 2025 reference"
      >
        <ResponsiveContainer
          width="100%"
          height="100%"
          onResize={(_, h) => setHeight(h)}
        >
          <LineChart
            data={points}
            margin={{ top: 20, right: 28, bottom: 8, left: 8 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="#e2e7ee"
              strokeDasharray="3 5"
              syncWithTicks
            />
            <XAxis
              dataKey="year"
              type="number"
              domain={
                rows.length > 1
                  ? ["dataMin", "dataMax"]
                  : [
                      (rows[0]?.year ?? 2025) - 0.5,
                      (rows[0]?.year ?? 2025) + 0.5,
                    ]
              }
              ticks={rows.map((r) => r.year)}
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 12 }}
              tickMargin={12}
            />
            <YAxis
              domain={axis.domain}
              ticks={axis.ticks}
              tickFormatter={(n) => quantityTick(n, axis.step)}
              width={66}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 12 }}
              padding={{ top: 6, bottom: 6 }}
            />
            <Tooltip content={<SalesTooltip />} />
            <Line
              dataKey="quantity"
              name="Annual Sales Quantity"
              type="linear"
              stroke="var(--color-navy)"
              strokeWidth={forecastChartStyle.weight}
              dot={{ r: 4 }}
              activeDot={{ r: 5 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}
export function ReferenceSalesChart({ data }: { data: Historical }) {
  const [height, setHeight] = useState(340);
  const rows = monthlyDisplayRows(data);
  const axis = quantityAxis(
    rows.map((r) => r.sales),
    height,
  );
  return (
    <>
      <div className="history-chart-legend">
        <span>
          <i className="reference" />
          Historical Sales
        </span>
        {axis.cropped && (
          <small>
            Y-axis starts at {quantityTick(axis.domain[0], axis.step)}
          </small>
        )}
      </div>
      <div
        className="chart history-primary-chart"
        role="img"
        aria-label="Monthly historical sales quantities from reference records"
      >
        <ResponsiveContainer
          width="100%"
          height="100%"
          onResize={(_, h) => setHeight(h)}
        >
          <LineChart
            data={rows}
            margin={{ top: 20, right: 24, bottom: 8, left: 8 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="#e2e7ee"
              strokeDasharray="3 5"
              syncWithTicks
            />
            <XAxis
              dataKey="period"
              tickFormatter={(p) => monthLabel(String(p))}
              minTickGap={48}
              interval="preserveStartEnd"
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 12 }}
              tickMargin={12}
            />
            <YAxis
              ticks={axis.ticks}
              domain={axis.domain}
              tickFormatter={(n) => quantityTick(n, axis.step)}
              width={66}
              padding={{ top: 6, bottom: 6 }}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 12 }}
            />
            <Tooltip content={<SalesTooltip />} />
            <Line
              dataKey="sales"
              name="Historical Sales"
              type="linear"
              stroke={forecastChartStyle.historical}
              strokeWidth={forecastChartStyle.weight}
              dot={false}
              activeDot={{ r: 4 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}
function RankingTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: readonly {
    payload: { label: string; units: number | null; recordCount: number };
  }[];
}) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="historical-tooltip">
      <strong>{row.label}</strong>
      <p>
        {row.units === null
          ? "Not available"
          : `${exactQuantity(row.units)} mixed base units`}
      </p>
      <p>
        {historicalCount(row.recordCount)} eligible records · full reference
        period
      </p>
    </div>
  );
}
function RankingCategoryLabel({
  x = 0,
  y = 0,
  payload,
}: {
  x?: number;
  y?: number;
  payload?: { value: string };
}) {
  const words = (payload?.value ?? "").split(" ");
  const lines: string[] = [];
  for (const word of words) {
    const last = lines.length - 1;
    if (last >= 0 && `${lines[last]} ${word}`.length <= 17)
      lines[last] += ` ${word}`;
    else lines.push(word);
  }
  return (
    <text x={x - 6} y={y} textAnchor="end" fontSize={11} fill="#627084">
      {lines.map((line, index) => (
        <tspan
          x={x - 6}
          dy={index === 0 ? 3 - (lines.length - 1) * 6 : 12}
          key={index}
        >
          {line}
        </tspan>
      ))}
    </text>
  );
}
export function ReferenceRanking({
  rows,
  region = false,
}: {
  rows: Historical["regions"];
  region?: boolean;
}) {
  const sorted = rows
    .map((row) => ({
      ...row,
      units: isAvailable(row.units) ? row.units : null,
      label: region
        ? row.name.toUpperCase() === "INTERCO"
          ? "INTERCO (non-geographic)"
          : row.name
        : productCategoryLabel(row.name),
    }))
    .sort((a, b) => (b.units ?? -Infinity) - (a.units ?? -Infinity));
  const maximum = Math.max(0, ...sorted.map((r) => r.units ?? 0));
  return (
    <>
      <div
        className="chart history-ranking-chart"
        role="img"
        aria-label={
          region
            ? "Historical sales by customer region"
            : "Historical sales by product category"
        }
        style={{ height: Math.max(230, sorted.length * 37 + 45) }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={sorted}
            layout="vertical"
            margin={{ top: 8, right: 100, bottom: 4, left: 0 }}
          >
            <CartesianGrid
              horizontal={false}
              stroke="#e2e7ee"
              strokeDasharray="3 5"
            />
            <XAxis
              type="number"
              domain={[
                Math.min(0, ...sorted.map((r) => r.units ?? 0)),
                maximum || 1,
              ]}
              tickFormatter={(n) => quantityTick(n, maximum / 4 || 1)}
              minTickGap={24}
              label={{
                value: "Quantity · mixed base units",
                position: "insideBottom",
                offset: -4,
                fontSize: 11,
                fill: "#627084",
              }}
              height={42}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11 }}
            />
            <YAxis
              dataKey="label"
              type="category"
              width={122}
              tick={<RankingCategoryLabel />}
              tickLine={false}
              axisLine={false}
              interval={0}
            />
            <Tooltip content={<RankingTooltip />} />
            <Bar
              dataKey="units"
              fill="var(--color-navy)"
              barSize={12}
              shape={<Rectangle />}
              isAnimationActive={false}
            >
              <LabelList
                dataKey="units"
                position="right"
                fontSize={11}
                formatter={(n) =>
                  isAvailable(n) ? historicalQuantity(n) : "Not available"
                }
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="history-exact-values">
        <summary>Exact Values &amp; Record Counts</summary>
        <div className="history-table-scroll">
          <table>
            <thead>
              <tr>
                <th>{region ? "Customer Region" : "Product Category"}</th>
                <th>Quantity</th>
                <th>Eligible Records</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((row) => (
                <tr key={row.name}>
                  <th>{row.label}</th>
                  <td
                    title={
                      row.units === null ? "Not available" : String(row.units)
                    }
                  >
                    {historicalQuantity(row.units)}
                  </td>
                  <td>{historicalCount(row.recordCount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
