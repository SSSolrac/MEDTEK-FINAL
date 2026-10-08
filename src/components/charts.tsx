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
} from "recharts";
import type { Comparison, Forecast } from "../types";
import {
  peso,
  whole,
  isAvailable,
  analyticalNumber,
} from "../utils/format";
import { State } from "./ui";
import { costComponents, totalLogisticsCost, scenarioMetric } from "../utils/logistics";

const navy = "var(--scenario-centralized)";
const gold = "var(--scenario-decentralized)";

export function ForecastChart({
  forecast,
}: {
  forecast: Forecast;
}) {
  // Series definitions stay separate from rendering so additional backend
  // evidence (such as validation predictions) can be added without mock data.
  const seriesDefinitions = [
    { key: "historical", label: "Historical Actual", stroke: navy, dash: undefined },
    { key: "forecast", label: forecast.filters.region === "All Regions" ? "Future Forecast" : "Future Forecast · Regional Allocation", stroke: gold, dash: "5 4" },
  ] as const;
  const visibleSeries = seriesDefinitions.filter((series) =>
    forecast.series.some((row) => isAvailable(row[series.key])),
  );
  if (!visibleSeries.length) return <State empty="Forecast series not available" />;
  const data = forecast.series.map((row) => ({
    ...row,
    historical: isAvailable(row.historical) ? row.historical : null,
    forecast: isAvailable(row.forecast) ? row.forecast : null,
  }));
  const hasHistorical = visibleSeries.some((series) => series.key === "historical");
  const forecastStart = hasHistorical
    ? forecast.series.find((row) => isAvailable(row.forecast))?.period
    : undefined;

  return (
    <div
      className="chart"
      role="img"
      aria-label={`Weekly ${visibleSeries.map((series) => series.label).join(" and ")} sales quantities in units.${forecast.filters.region !== "All Regions" ? " Regional forecasts use historical-share allocation." : ""}`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={data}
          margin={{
            top: 15,
            right: 25,
            bottom: 10,
            left: 10,
          }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
          />

          <XAxis
            dataKey="period"
            minTickGap={35}
          />

          <YAxis
            tickFormatter={(n) => `${n / 1000}k`}
            label={{
              value: "Units",
              angle: -90,
              position: "insideLeft",
            }}
          />

          <Tooltip
            formatter={(v) => [
              isAvailable(v) ? analyticalNumber(v) : "Not available",
              "Units",
            ]}
          />

          <Legend />

          {forecastStart && (
            <ReferenceLine
              x={forecastStart}
              stroke="#98a2b3"
              strokeDasharray="4 4"
              label={{
                value: "Forecast →",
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
              type="monotone"
              dataKey={series.key}
              stroke={series.stroke}
              strokeWidth={2.5}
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

export function CostChart({
  comparison,
}: {
  comparison: Comparison;
}) {
  const data = costComponents(comparison);
  if (!data.length) return <State empty="No approved cost components are available." />;

  return (
    <div className="chart">
      <ResponsiveContainer
        width="100%"
        height="100%"
      >
        <BarChart
          data={data}
          margin={{
            left: 5,
            right: 20,
            bottom: 5,
          }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
          />

          <XAxis
            dataKey="name"
            tick={{ fontSize: 11 }}
          />

          <YAxis
            tickFormatter={(n) =>
              `₱${n / 1000000}m`
            }
          />

          <Tooltip
            formatter={(v) =>
              isAvailable(v) ? peso(v) : "Not available"
            }
          />

          <Legend />

          <Bar
            isAnimationActive={false}
            dataKey="Centralized"
            fill={navy}
            radius={[3, 3, 0, 0]}
          />

          <Bar
            isAnimationActive={false}
            dataKey="Decentralized"
            fill={gold}
            radius={[3, 3, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TradeoffChart({
  comparison: c,
}: {
  comparison: Comparison;
}) {
  const centralCost = totalLogisticsCost(c, "Centralized");
  const decentralizedCost = totalLogisticsCost(c, "Decentralized");
  const service = c.kpis.find((k) => k.key === "service");
  const centralService = scenarioMetric(service, "Centralized");
  const decentralizedService = scenarioMetric(service, "Decentralized");
  if ([centralCost, decentralizedCost, centralService, decentralizedService].some((metric) => metric.status !== "READY" || !isAvailable(metric.amount))) {
    return <State empty="Cost–Service Trade-off is not ready because complete Total Logistics Cost is unavailable. Delivery Service Level results are available, but cost evidence is required to compare configurations." />;
  }

  return (
    <div className="chart">
      <ResponsiveContainer
        width="100%"
        height="100%"
      >
        <ScatterChart
          margin={{
            top: 20,
            left: 5,
            right: 35,
            bottom: 25,
          }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
          />

          <XAxis
            type="number"
            dataKey="cost"
            name="Logistics cost"
            domain={[0, "auto"]}
            tickFormatter={(n) =>
              `₱${(
                n / 1000000
              ).toFixed(1)}m`
            }
            label={{
              value:
                "Total logistics cost (PHP)",
              position: "bottom",
              offset: 6,
            }}
          />

          <YAxis
            type="number"
            dataKey="service"
            name="Delivery Service Level"
            label={{ value: "Delivery Service Level (%)", angle: -90, position: "insideLeft" }}
            domain={[0, 100]}
            unit="%"
          />

          <ZAxis
            range={[130, 130]}
          />

          <Tooltip
            formatter={(v, name) =>
              name === "Logistics cost"
                ? isAvailable(v) ? peso(v) : "Not available"
                : isAvailable(v) ? `${analyticalNumber(v)}%` : "Not available"
            }
          />

          <Legend
            verticalAlign="top"
          />

          {isAvailable(service?.benchmark) && (
            <ReferenceLine
              y={service?.benchmark}
              stroke="#98a2b3"
              strokeDasharray="4 4"
              label={{
                value: "Service target",
                fontSize: 10,
                position:
                  "insideBottomRight",
              }}
            />
          )}

          <Scatter
            isAnimationActive={false}
            name="Centralized"
            fill={navy}
            data={[
              {
                cost:
                  centralCost.amount,
                service:
                  centralService.amount,
              },
            ]}
          />

          <Scatter
            isAnimationActive={false}
            name="Decentralized"
            fill={gold}
            data={[
              {
                cost:
                  decentralizedCost.amount,
                service:
                  decentralizedService.amount,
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
    <div className="chart" style={{ height: Math.max(300, data.length * 42 + 50) }}>
      <ResponsiveContainer
        width="100%"
        height="100%"
      >
        <BarChart
          data={data}
          layout="vertical"
          margin={{
            left: 15,
            right: 30,
          }}
        >
          <CartesianGrid
            horizontal={false}
            strokeDasharray="3 3"
          />

          <XAxis
            type="number"
            tickFormatter={whole}
          />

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
