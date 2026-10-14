import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Comparison } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarioMetric, scenarios } from "../utils/logistics";
import { Card, State } from "./ui";

const percentageMetrics = [
  { key: "service", label: "OTIF" },
  { key: "orderFulfillmentRate", label: "Order fulfillment" },
  { key: "productAvailability", label: "Availability" },
  { key: "stockoutEventRate", label: "Stockout rate" },
];
const leadTimeMetrics = [{ key: "leadTime", label: "Lead time" }];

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
      evidence: { Centralized: central, Decentralized: decentral },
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
          aria-label={`Stored Centralized and Decentralized ${unit === "%" ? "service percentages" : "lead time in days"}; numerical details in the KPI comparison table`}
          style={{ height: Math.max(210, metrics.length * 85 + 70) }}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              layout="vertical"
              margin={{ top: 10, right: 20, bottom: 10, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis
                type="number"
                domain={unit === "%" ? [0, 100] : [0, "auto"]}
                tickFormatter={(n) =>
                  `${analyticalNumber(n)}${unit === "%" ? "%" : ""}`
                }
              />
              <YAxis
                type="category"
                dataKey="label"
                width={105}
                tick={{ fontSize: 11 }}
                interval={0}
              />
              <Tooltip
                formatter={(n) =>
                  isAvailable(n)
                    ? `${analyticalNumber(n)} ${unit}`
                    : "Not supplied"
                }
              />
              <Legend />
              <Bar
                dataKey="Centralized"
                fill="var(--scenario-centralized)"
                isAnimationActive={false}
                barSize={16}
              />
              <Bar
                dataKey="Decentralized"
                fill="var(--scenario-decentralized)"
                isAnimationActive={false}
                barSize={16}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <State
          empty={`Service ${unit === "%" ? "percentages" : "lead time"} are NOT_READY or not supplied.`}
        />
      )}
      <ul className="chart-missing-evidence">
        {rows.flatMap((row) =>
          scenarios.flatMap((scenario) => {
            if (isAvailable(row[scenario])) return [];
            const evidence = row.evidence[scenario];
            return [
              <li key={`${row.label}:${scenario}`}>
                {scenario} · {row.label}:{" "}
                <strong>
                  {evidence.status === "READY"
                    ? "Not supplied"
                    : (evidence.status ?? "NOT_READY")}
                </strong>
              </li>,
            ];
          }),
        )}
      </ul>
    </>
  );
}

export function ServiceKpiCharts({ comparison }: { comparison: Comparison }) {
  return (
    <div className="grid service-comparison">
      <Card title="Service KPIs · %" resultType="Simulated">
        <MetricBars
          comparison={comparison}
          metrics={percentageMetrics}
          unit="%"
        />
        <p className="table-note">
          Higher is better for OTIF, fulfillment, and availability; lower is
          better for stockout rate. Metrics do not establish an overall winner.
        </p>
      </Card>
      <Card title="Lead time · days" resultType="Simulated">
        <MetricBars
          comparison={comparison}
          metrics={leadTimeMetrics}
          unit="days"
        />
        <p className="table-note">
          Lower is better. Only READY backend values are plotted; unavailable
          values are not zero.
        </p>
      </Card>
    </div>
  );
}
