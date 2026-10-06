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
  kpiUnavailable,
} from "../utils/format";
import { State } from "./ui";

const navy = "var(--scenario-centralized)";
const gold = "var(--scenario-decentralized)";

export function ForecastChart({
  forecast,
}: {
  forecast: Forecast;
}) {
  if (!forecast.series.length) {
    return <State />;
  }

  const hasHistorical = forecast.series.some(
    (row) => row.historical !== undefined,
  );

  const forecastStart = hasHistorical
    ? forecast.series.find(
        (row) => row.forecast !== undefined,
      )?.period
    : undefined;

  return (
    <div
      className="chart"
      role="img"
      aria-label={
        forecast.filters.region !== "All Regions"
          ? "Weekly regional demand allocated from product forecasts using historical regional shares, in units."
          : hasHistorical
            ? "Weekly historical sales and forecast demand in units."
            : "Weekly forecast demand in units."
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={forecast.series}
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
              whole(Number(v)),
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

          {hasHistorical && (
            <Line
              isAnimationActive={false}
              name="Historical sales"
              type="monotone"
              dataKey="historical"
              stroke={navy}
              strokeWidth={2.5}
              dot={false}
            />
          )}

          <Line
            isAnimationActive={false}
            name={
              forecast.filters.region === "All Regions"
                ? "Forecasted demand"
                : "Allocated regional demand"
            }
            type="monotone"
            dataKey="forecast"
            stroke={gold}
            strokeWidth={2.5}
            strokeDasharray="5 4"
            dot={false}
          />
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
  const totalCost = comparison.kpis.find(
    (k) => k.key === "cost",
  );

  // Do not show a partial cost comparison while final TLC is unresolved.
  if (
    !totalCost ||
    kpiUnavailable(totalCost)
  ) {
    return (
      <State empty="Final logistics cost comparison is not ready." />
    );
  }

  const data = comparison.costs.map(
    (row) => ({
      ...row,

      Centralized: isAvailable(
        row.Centralized,
      )
        ? row.Centralized
        : null,

      Decentralized: isAvailable(
        row.Decentralized,
      )
        ? row.Decentralized
        : null,
    }),
  );

  const hasAvailableCost = data.some(
    (row) =>
      row.Centralized !== null ||
      row.Decentralized !== null,
  );

  if (!hasAvailableCost) {
    return (
      <State empty="Cost results are not ready." />
    );
  }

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
              peso(Number(v))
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
  const cost = c.kpis.find(
    (k) => k.key === "cost",
  );

  const service = c.kpis.find(
    (k) => k.key === "service",
  );

  if (!cost || !service) {
    return (
      <p className="muted">
        Cost and service results unavailable.
      </p>
    );
  }

  const costUnavailable =
    kpiUnavailable(cost);

  const serviceUnavailable =
    kpiUnavailable(service);

  if (
    costUnavailable ||
    serviceUnavailable
  ) {
    return (
      <State
        empty={
          costUnavailable ||
          serviceUnavailable
        }
      />
    );
  }

  if (
    !isAvailable(cost.centralized) ||
    !isAvailable(cost.decentralized) ||
    !isAvailable(service.centralized) ||
    !isAvailable(service.decentralized)
  ) {
    return (
      <State empty="Cost-service trade-off is not ready." />
    );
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
            name="Delivery service"
            domain={[0, 100]}
            unit="%"
          />

          <ZAxis
            range={[130, 130]}
          />

          <Tooltip
            formatter={(v, name) =>
              name === "Logistics cost"
                ? peso(Number(v))
                : `${v}%`
            }
          />

          <Legend
            verticalAlign="top"
          />

          {service.benchmark !==
            undefined && (
            <ReferenceLine
              y={service.benchmark}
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
                  cost.centralized,
                service:
                  service.centralized,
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
                  cost.decentralized,
                service:
                  service.decentralized,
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
    <div className="chart">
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
          />

          <Tooltip
            formatter={(v) => [
              whole(Number(v)),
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
