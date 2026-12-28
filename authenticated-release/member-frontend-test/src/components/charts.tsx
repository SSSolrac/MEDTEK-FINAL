import { evidenceText } from "../utils/displayLabels";
import { useState } from "react";
import {
  forecastChartStyle,
  quantityAxis,
  quantityTick,
  exactQuantity,
} from "./forecastChartStyle";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  BarChart,
  Bar,
  ScatterChart,
  Scatter,
  ZAxis,
  ReferenceLine,
  ReferenceArea,
} from "recharts";
import { overviewForecastSeries } from "./overview/forecastSeries";
import type { Comparison, Forecast } from "../types";
import { peso, whole, isAvailable, analyticalNumber } from "../utils/format";
import { State } from "./ui";
import {
  costComponents,
  totalLogisticsCost,
  scenarioMetric,
} from "../utils/logistics";

const navy = "var(--scenario-centralized)";
const gold = "var(--scenario-decentralized)";
const forecastDateTick = (period: string, includeYear = false) => {
  const date = /^\d{4}-\d{2}-\d{2}$/.test(period)
    ? new Date(`${period}T00:00:00Z`)
    : null;
  return date && Number.isFinite(date.getTime())
    ? new Intl.DateTimeFormat("en-PH", {
        month: "short",
        day: "numeric",
        ...(includeYear ? { year: "2-digit" as const } : {}),
        timeZone: "UTC",
      }).format(date)
    : period;
};

export function ForecastHistoryNotice({ forecast }: { forecast: Forecast }) {
  const hasHistorical = forecast.series.some((row) =>
    isAvailable(row.historical),
  );
  const hasForecast = forecast.series.some((row) => isAvailable(row.forecast));
  if (hasHistorical) {
    return (
      <p className="chart-note" role="note">
        {evidenceText(forecast.historicalContext?.source ?? "") || "Historical sales context"}.
        {" "}{evidenceText(forecast.historicalContext?.reason ?? "") ||
          "Historical coverage and its relationship to the forecast cohort have not been supplied."}
      </p>
    );
  }
  if (!hasForecast) return null;
  return (
    <p className="chart-note">
      {evidenceText(forecast.historicalContext?.reason ?? "") ||
        "Historical weekly values are not included with this forecast; only forecast values are shown."}
    </p>
  );
}

export function ForecastChart({
  forecast,
  dashboard = false,
  variant,
}: {
  forecast: Forecast;
  dashboard?: boolean;
  variant?: "overview" | "sales";
}) {
  const overview = variant === "overview";
  const sales = variant === "sales";
  const detailed = overview || sales;
  const [chartHeight, setChartHeight] = useState(340);
  // Series definitions stay separate from rendering so additional backend
  // evidence (such as validation predictions) can be added without mock data.
  const seriesDefinitions = [
    {
      key: "historical",
      label: detailed ? "Historical sales" : "Historical Actual",
      stroke: detailed ? forecastChartStyle.historical : navy,
      dash: undefined,
    },
    {
      key: "forecast",
      label: detailed
        ? "Sales forecast"
        : forecast.filters.region === "All Regions"
          ? "Future Forecast"
          : "Future Forecast · Regional Allocation",
      stroke: detailed ? forecastChartStyle.forecast : gold,
      dash: forecastChartStyle.dash,
    },
  ] as const;
  const visibleSeries = seriesDefinitions.filter((series) =>
    forecast.series.some((row) => isAvailable(row[series.key])),
  );
  if (!visibleSeries.length)
    return <State empty="Forecast series not available" />;
  const data = [
    ...(detailed ? overviewForecastSeries(forecast.series) : forecast.series),
  ]
    .sort((a, b) => a.period.localeCompare(b.period))
    .map((row) => ({
      ...row,
      historical: isAvailable(row.historical) ? row.historical : null,
      forecast: isAvailable(row.forecast) ? row.forecast : null,
    }));
  const axis = detailed
    ? quantityAxis(
        data.flatMap((row) => [row.historical, row.forecast]),
        chartHeight,
      )
    : null;
  const multipleYears =
    new Set(data.map((row) => row.period.slice(0, 4))).size > 1;
  const hasHistorical = visibleSeries.some(
    (series) => series.key === "historical",
  );
  const forecastPoints = forecast.series.filter((row) =>
    isAvailable(row.forecast),
  );
  const forecastStart = hasHistorical
    ? (detailed ? data : forecast.series).find((row) =>
        isAvailable(row.forecast),
      )?.period
    : undefined;

  return (
    <div
      className={`chart${overview ? " overview-sales-chart" : sales ? " sales-analysis-chart" : ""}`}
      role="img"
      aria-label={`Weekly ${visibleSeries.map((series) => series.label).join(" and ")} sales quantities in units.${forecast.filters.region !== "All Regions" ? " Regional forecasts use historical-share allocation." : ""}`}
    >
      <ResponsiveContainer
        width="100%"
        height="100%"
        onResize={
          detailed
            ? (_, height) => setChartHeight(Math.round(height))
            : undefined
        }
      >
        <LineChart
          data={data}
          margin={{
            top: 15,
            right: 25,
            bottom: 10,
            left: 10,
          }}
        >
          {forecastPoints.length > 1 && (!sales || hasHistorical) && (
            <ReferenceArea
              x1={forecastPoints[0].period}
              x2={forecastPoints[forecastPoints.length - 1].period}
              fill="var(--color-gold)"
              fillOpacity={0.09}
              strokeOpacity={0}
            />
          )}
          <CartesianGrid
            strokeDasharray={detailed ? "2 5" : "3 3"}
            syncWithTicks={detailed ? true : undefined}
            vertical={false}
            stroke={detailed ? "var(--chart-grid)" : undefined}
          />

          <XAxis
            dataKey="period"
            interval={detailed ? "preserveStartEnd" : undefined}
            minTickGap={detailed ? 36 : dashboard ? 45 : 35}
            tick={
              detailed ? { fontSize: 11, fill: "var(--chart-axis)" } : undefined
            }
            tickMargin={detailed ? 10 : undefined}
            tickFormatter={
              dashboard
                ? (period) => forecastDateTick(period, multipleYears)
                : undefined
            }
            axisLine={dashboard ? false : undefined}
            tickLine={dashboard ? false : undefined}
          />

          <YAxis
            domain={axis?.domain}
            ticks={axis?.ticks}
            interval={detailed ? 0 : undefined}
            padding={detailed ? { top: 6, bottom: 6 } : undefined}
            width={detailed ? 76 : undefined}
            tick={
              detailed ? { fontSize: 11, fill: "var(--chart-axis)" } : undefined
            }
            tickFormatter={(n) =>
              axis
                ? quantityTick(n, axis.step)
                : dashboard
                  ? Math.abs(n) >= 1000
                    ? `${analyticalNumber(n / 1000)}k`
                    : analyticalNumber(n)
                  : `${n / 1000}k`
            }
            axisLine={dashboard ? false : undefined}
            tickLine={dashboard ? false : undefined}
            label={{
              value: detailed ? "Base UOM" : "Units",
              angle: -90,
              position: "insideLeft",
            }}
          />

          <Tooltip
            labelFormatter={
              sales
                ? (period) => `Week ${String(period)}`
                : overview
                  ? (period) => `Week beginning ${String(period)}`
                  : undefined
            }
            contentStyle={
              dashboard
                ? {
                    border: "1px solid var(--color-border)",
                    borderRadius: 8,
                    boxShadow: "0 4px 16px #26375d12",
                    fontSize: 12,
                    backgroundColor: "var(--color-surface)",
                    color: "var(--color-text-primary)",
                  }
                : undefined
            }
            labelStyle={
              dashboard
                ? {
                    color: "var(--color-text-primary)",
                    fontWeight: 600,
                    marginBottom: 4,
                  }
                : undefined
            }
            formatter={(v, name) => [
              isAvailable(v)
                ? `${detailed ? exactQuantity(v) : analyticalNumber(v)} units`
                : "Not available",
              name,
            ]}
          />

          <Legend
            verticalAlign={detailed ? "top" : undefined}
            height={detailed ? 38 : undefined}
            content={
              detailed
                ? () => (
                    <div
                      className={
                        sales ? "sales-chart-legend" : "overview-chart-legend"
                      }
                      aria-label="Chart legend"
                    >
                      {visibleSeries.map((series) => (
                        <span key={series.key}>
                          <svg
                            width="26"
                            height="10"
                            viewBox="0 0 26 10"
                            aria-hidden="true"
                          >
                            <line
                              x1="0"
                              y1="5"
                              x2="26"
                              y2="5"
                              stroke={series.stroke}
                              strokeWidth={forecastChartStyle.weight}
                              strokeDasharray={series.dash}
                            />
                          </svg>
                          {series.label}
                        </span>
                      ))}
                      {axis?.cropped && (
                        <span className="quantity-axis-note">
                          Y-axis starts at{" "}
                          {quantityTick(axis.ticks[0], axis.step)}
                        </span>
                      )}
                    </div>
                  )
                : undefined
            }
            itemSorter={
              dashboard
                ? (item) => (item.value === "Historical Actual" ? 0 : 1)
                : "value"
            }
            iconType={dashboard ? "plainline" : undefined}
            iconSize={dashboard ? 14 : undefined}
          />

          {forecastStart && (
            <ReferenceLine
              x={forecastStart}
              stroke="var(--chart-axis)"
              strokeDasharray="4 4"
              label={{
                value: detailed ? "Forecast begins" : "Forecast →",
                position: "insideTopRight",
                fontSize: 11,
              }}
            />
          )}

          {visibleSeries.map((series) => (
            <Line
              key={series.key}
              isAnimationActive={false}
              name={series.label}
              type={dashboard ? "linear" : "monotone"}
              dataKey={series.key}
              stroke={series.stroke}
              strokeWidth={forecastChartStyle.weight}
              strokeDasharray={series.dash}
              connectNulls={false}
              dot={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

const compactCost = (amount: number) =>
  `₱${Math.abs(amount) < 1 ? analyticalNumber(amount) : amount.toLocaleString("en-PH", { notation: "compact", maximumFractionDigits: 2 })}`;
const exactCost = (amount: number) =>
  amount.toLocaleString("en-PH", {
    style: "currency",
    currency: "PHP",
    minimumFractionDigits: 2,
    maximumFractionDigits: 20,
  });

function CostComponentLabel({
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
    const chunks = word.match(/.{1,16}/g) ?? [];
    for (const chunk of chunks) {
      const last = lines.length - 1;
      if (last >= 0 && `${lines[last]} ${chunk}`.length <= 16)
        lines[last] += ` ${chunk}`;
      else lines.push(chunk);
    }
  }
  return (
    <text
      x={x - 6}
      y={y}
      textAnchor="end"
      fontSize={10}
      fill="var(--chart-axis)"
    >
      {lines.map((line, index) => (
        <tspan
          x={x - 6}
          dy={index === 0 ? -((lines.length - 1) * 12) / 2 + 3 : 12}
          key={index}
        >
          {line}
        </tspan>
      ))}
    </text>
  );
}

export function CostChart({ comparison }: { comparison: Comparison }) {
  const data = costComponents(comparison);
  if (!data.length)
    return (
      <p className="comparison-unavailable" role="status">
        No approved cost components are available.
      </p>
    );
  return (
    <>
      <div
        className="chart comparison-cost-chart"
        role="img"
        aria-label="Ready cost components in PHP by scenario"
        style={{ height: Math.max(240, data.length * 60 + 40) }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ left: 0, right: 16, top: 10, bottom: 4 }}
          >
            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
            <XAxis
              type="number"
              domain={[0, "auto"]}
              tickFormatter={compactCost}
              interval="preserveStartEnd"
              minTickGap={16}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={104}
              tick={<CostComponentLabel />}
              interval={0}
            />
            <Tooltip
              formatter={(v) =>
                isAvailable(v) ? exactCost(v) : "Not available"
              }
            />
            <Bar
              isAnimationActive={false}
              dataKey="Centralized"
              fill={navy}
              barSize={14}
              radius={[0, 3, 3, 0]}
            />
            <Bar
              isAnimationActive={false}
              dataKey="Decentralized"
              fill={gold}
              barSize={14}
              radius={[0, 3, 3, 0]}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="comparison-chart-values">
        {data.flatMap((row) =>
          (["Centralized", "Decentralized"] as const).map((scenario) => (
            <li key={`${row.code}:${scenario}`}>
              {row.name} · {scenario}:{" "}
              {isAvailable(row[scenario])
                ? exactCost(row[scenario] as number)
                : "Not Available"}
            </li>
          )),
        )}
      </ul>
    </>
  );
}

export function TradeoffChart({ comparison: c }: { comparison: Comparison }) {
  const centralCost = totalLogisticsCost(c, "Centralized");
  const decentralizedCost = totalLogisticsCost(c, "Decentralized");
  const service = c.kpis.find((k) => k.key === "service");
  const centralService = scenarioMetric(service, "Centralized");
  const decentralizedService = scenarioMetric(service, "Decentralized");
  if (
    [centralCost, decentralizedCost, centralService, decentralizedService].some(
      (metric) => metric.status !== "READY" || !isAvailable(metric.amount),
    )
  ) {
    return (
      <p className="comparison-unavailable" role="status">
        Cost–service comparison unavailable.
      </p>
    );
  }

  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart
          margin={{
            top: 20,
            left: 5,
            right: 35,
            bottom: 25,
          }}
        >
          <CartesianGrid strokeDasharray="3 3" />

          <XAxis
            type="number"
            dataKey="cost"
            name="Logistics cost"
            domain={[0, "auto"]}
            tickFormatter={(n) => compactCost(n)}
            label={{
              value: "Total logistics cost (PHP)",
              position: "bottom",
              offset: 6,
            }}
          />

          <YAxis
            type="number"
            dataKey="service"
            name="Delivery Service Level"
            label={{
              value: "Delivery Service Level (%)",
              angle: -90,
              position: "insideLeft",
            }}
            domain={[0, 100]}
            tickFormatter={(n) =>
              Number(n).toLocaleString("en-PH", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })
            }
            unit="%"
          />

          <ZAxis range={[130, 130]} />

          <Tooltip
            formatter={(v, name) =>
              name === "Logistics cost"
                ? isAvailable(v)
                  ? exactCost(v)
                  : "Not available"
                : isAvailable(v)
                  ? `${v.toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`
                  : "Not available"
            }
          />

          {isAvailable(service?.benchmark) && (
            <ReferenceLine
              y={service?.benchmark}
              stroke="var(--chart-axis)"
              strokeDasharray="4 4"
              label={{
                value: "Service target",
                fontSize: 10,
                position: "insideBottomRight",
              }}
            />
          )}

          <Scatter
            isAnimationActive={false}
            name="Centralized"
            fill={navy}
            data={[
              {
                cost: centralCost.amount,
                service: centralService.amount,
              },
            ]}
          />

          <Scatter
            isAnimationActive={false}
            name="Decentralized"
            fill={gold}
            data={[
              {
                cost: decentralizedCost.amount,
                service: decentralizedService.amount,
              },
            ]}
          />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SimpleBars({
  data,
}: {
  data: {
    name: string;
    units: number;
  }[];
}) {
  if (!data.length) {
    return <State />;
  }

  return (
    <div
      className="chart"
      style={{ height: Math.max(300, data.length * 42 + 50) }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{
            left: 15,
            right: 30,
          }}
        >
          <CartesianGrid horizontal={false} strokeDasharray="3 3" />

          <XAxis type="number" tickFormatter={whole} />

          <YAxis
            type="category"
            dataKey="name"
            width={145}
            tick={{ fontSize: 11 }}
            interval={0}
          />

          <Tooltip
            formatter={(v) => [
              isAvailable(v) ? analyticalNumber(v) : "Not available",
              "Units",
            ]}
          />

          <Bar
            isAnimationActive={false}
            dataKey="units"
            fill={navy}
            barSize={20}
            radius={[0, 3, 3, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
