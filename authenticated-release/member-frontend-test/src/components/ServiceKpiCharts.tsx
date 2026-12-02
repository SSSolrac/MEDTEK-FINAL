import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Comparison } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { resourceUtilizationMetric } from "../utils/comparisonEvidence";
import { scenarioMetric, scenarios } from "../utils/logistics";
import { Card, State } from "./ui";

const percentageMetrics = [
  { key: "service", label: "OTIF ↑" },
  { key: "orderFulfillmentRate", label: "Order Fulfillment Rate ↑" },
  { key: "productAvailability", label: "Product Availability ↑" },
  { key: "stockoutEventRate", label: "Stockout Event Rate ↓" },
];
const leadTimeMetrics = [{ key: "leadTime", label: "Lead Time ↓" }];

const twoDecimals = (amount: number) =>
  amount.toLocaleString("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

function MetricLabel({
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
    const last = lines.length - 1;
    if (last >= 0 && `${lines[last]} ${word}`.length <= 16)
      lines[last] += ` ${word}`;
    else lines.push(word);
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
          dy={index === 0 ? -((lines.length - 1) * 12) / 2 + 3 : 12}
        >
          {line}
        </tspan>
      ))}
    </text>
  );
}

function MetricBars({
  comparison,
  metrics,
  unit,
}: {
  comparison: Comparison;
  metrics: typeof percentageMetrics;
  unit: "%" | "days";
}) {
  const rows = metrics.map(({ key, label }) => {
    const kpi = comparison.kpis.find((item) => item.key === key);
    const central = scenarioMetric(kpi, "Centralized");
    const decentral = scenarioMetric(kpi, "Decentralized");
    return {
      label,
      Centralized:
        central.status === "READY" && isAvailable(central.amount)
          ? central.amount
          : null,
      Decentralized:
        decentral.status === "READY" && isAvailable(decentral.amount)
          ? decentral.amount
          : null,
    };
  });
  const available = rows.some((row) =>
    scenarios.some((scenario) => isAvailable(row[scenario])),
  );
  return (
    <>
      {available ? (
        <div
          className="chart service-kpi-chart"
          role="img"
          aria-label={`Stored Centralized and Decentralized ${unit === "%" ? "service percentages" : "lead time in days"}`}
          style={{ height: unit === "%" ? metrics.length * 64 + 46 : 240 }}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              layout="vertical"
              margin={{ top: 10, right: 56, bottom: 4, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis
                ticks={
                  unit === "%"
                    ? [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
                    : undefined
                }
                interval="preserveStartEnd"
                minTickGap={16}
                type="number"
                domain={unit === "%" ? [0, 100] : [0, "auto"]}
                tickFormatter={(n) =>
                  `${analyticalNumber(n)}${unit === "%" ? "%" : ""}`
                }
              />
              <YAxis
                type="category"
                dataKey="label"
                width={104}
                tick={<MetricLabel />}
                interval={0}
              />
              <Tooltip
                formatter={(n) =>
                  isAvailable(n) ? `${twoDecimals(n)} ${unit}` : "Not supplied"
                }
              />
              <Bar
                dataKey="Centralized"
                fill="var(--scenario-centralized)"
                isAnimationActive={false}
                barSize={14}
              >
                <LabelList
                  dataKey="Centralized"
                  position="right"
                  fontSize={10}
                  formatter={(n) =>
                    isAvailable(n)
                      ? `${twoDecimals(n)}${unit === "%" ? "%" : " d"}`
                      : ""
                  }
                />
              </Bar>
              <Bar
                dataKey="Decentralized"
                fill="var(--scenario-decentralized)"
                isAnimationActive={false}
                barSize={14}
              >
                <LabelList
                  dataKey="Decentralized"
                  position="right"
                  fontSize={10}
                  formatter={(n) =>
                    isAvailable(n)
                      ? `${twoDecimals(n)}${unit === "%" ? "%" : " d"}`
                      : ""
                  }
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <State
          empty={`Service ${unit === "%" ? "percentages" : "lead time"} unavailable.`}
        />
      )}
      <ul className="comparison-chart-values">
        {rows.flatMap((row) =>
          scenarios.map((scenario) => (
            <li key={`${row.label}:${scenario}`}>
              {scenario} · {row.label}:{" "}
              {isAvailable(row[scenario])
                ? `${twoDecimals(row[scenario] as number)} ${unit}`
                : "Not Available"}
            </li>
          )),
        )}
      </ul>
      {available &&
        rows.some((row) =>
          scenarios.some((scenario) => !isAvailable(row[scenario])),
        ) && (
          <ul className="chart-missing-evidence">
            {rows.flatMap((row) =>
              scenarios.flatMap((scenario) =>
                isAvailable(row[scenario]) ? (
                  []
                ) : (
                  <li key={`${row.label}:${scenario}`}>
                    {scenario} · {row.label}: Not Available
                  </li>
                ),
              ),
            )}
          </ul>
        )}
    </>
  );
}

function CompactKpiComparison({
  comparison,
  metricKey,
  title,
  unit,
}: {
  comparison: Comparison;
  metricKey: string;
  title: string;
  unit: "count" | "%";
}) {
  const kpi = comparison.kpis.find((item) => item.key === metricKey);
  return (
    <section className="comparison-compact-kpi" aria-label={title}>
      <h3>
        {title}
        <span>{unit === "count" ? "Count · Lower is better" : "%"}</span>
      </h3>
      <dl>
        {scenarios.map((scenario) => {
          const metric =
            metricKey === "resourceUtilization"
              ? resourceUtilizationMetric(kpi, scenario)
              : scenarioMetric(kpi, scenario);
          const available =
            metric.status === "READY" && isAvailable(metric.amount);
          return (
            <div key={scenario} className={scenario.toLowerCase()}>
              <dt>{scenario}</dt>
              <dd className={available ? undefined : "comparison-unavailable"}>
                {available
                  ? unit === "%"
                    ? `${twoDecimals(metric.amount as number)}%`
                    : analyticalNumber(metric.amount as number)
                  : "Not Available"}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

export function ServiceKpiCharts({ comparison }: { comparison: Comparison }) {
  return (
    <Card
      title="Service KPIs · %"
      subtitle="↑ Higher is better · ↓ Lower is better"
      className="comparison-service-card"
    >
      <MetricBars
        comparison={comparison}
        metrics={percentageMetrics}
        unit="%"
      />
      <CompactKpiComparison
        comparison={comparison}
        metricKey="stockoutOccurrence"
        title="Stockout Occurrence"
        unit="count"
      />
      <CompactKpiComparison
        comparison={comparison}
        metricKey="resourceUtilization"
        title="Resource Utilization"
        unit="%"
      />
    </Card>
  );
}

export function LeadTimeChart({ comparison }: { comparison: Comparison }) {
  return (
    <Card
      title="Lead Time · Days"
      subtitle="↓ Lower is better"
      className="comparison-lead-card"
    >
      <MetricBars
        comparison={comparison}
        metrics={leadTimeMetrics}
        unit="days"
      />
    </Card>
  );
}

/** Vertical service summary uses only ready percentages; missing bars remain absent. */
export function SimulationServiceChart({
  comparison,
}: {
  comparison: Comparison;
}) {
  const definitions = [
    { key: "service", label: "OTIF" },
    { key: "orderFulfillmentRate", label: "Fulfillment" },
    { key: "productAvailability", label: "Availability" },
    { key: "resourceUtilization", label: "Utilization" },
  ];
  const rows = definitions.map(({ key, label }) => {
    const kpi = comparison.kpis.find((item) => item.key === key);
    const measures = scenarios.map((scenario) =>
      key === "resourceUtilization"
        ? resourceUtilizationMetric(kpi, scenario)
        : scenarioMetric(kpi, scenario),
    );
    const percentages = measures.map((metric) =>
      kpi?.unit === "percent" &&
      metric.status === "READY" &&
      isAvailable(metric.amount) &&
      metric.amount >= 0 &&
      metric.amount <= 100
        ? metric.amount
        : null,
    );
    return {
      label,
      Centralized: percentages[0],
      Decentralized: percentages[1],
    };
  });
  const available = rows.some((row) =>
    scenarios.some((scenario) => isAvailable(row[scenario])),
  );
  return (
    <Card
      title="Service Performance"
      subtitle="Service and capacity · %"
      className="simulation-service-summary"
    >
      <div className="simulation-chart-legend">
        {scenarios.map((scenario) => (
          <span key={scenario}>
            <i className={scenario.toLowerCase()} />
            {scenario}
          </span>
        ))}
      </div>
      {available ? (
        <div
          className="chart simulation-service-chart"
          role="img"
          aria-label="Service percentages by distribution scenario"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              margin={{ top: 20, right: 8, bottom: 12, left: -14 }}
              barGap={5}
            >
              <CartesianGrid vertical={false} strokeDasharray="4 6" />
              <XAxis
                dataKey="label"
                axisLine={false}
                tickLine={false}
                interval={0}
                tick={{ fontSize: 12 }}
                tickMargin={14}
              />
              <YAxis
                domain={[0, 100]}
                ticks={[0, 25, 50, 75, 100]}
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 12 }}
              />
              <Tooltip
                formatter={(value) =>
                  isAvailable(value)
                    ? `${value.toLocaleString("en-PH", { maximumSignificantDigits: 21 })}%`
                    : "Not available"
                }
              />
              {scenarios.map((scenario) => (
                <Bar
                  key={scenario}
                  dataKey={scenario}
                  fill={
                    scenario === "Centralized"
                      ? "var(--scenario-centralized)"
                      : "var(--scenario-decentralized)"
                  }
                  radius={[3, 3, 0, 0]}
                  maxBarSize={34}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="simulation-chart-missing">
          Service percentages are unavailable for this stored run.
        </p>
      )}
      <p className="simulation-chart-note">
        Utilization is based on modeled capacity.
      </p>
      <ul className="simulation-chart-missing">
        {rows.flatMap((row) =>
          scenarios
            .filter((scenario) => !isAvailable(row[scenario]))
            .map((scenario) => (
              <li key={`${row.label}-${scenario}`}>
                {row.label} · {scenario}: Not Available
              </li>
            )),
        )}
      </ul>
    </Card>
  );
}
