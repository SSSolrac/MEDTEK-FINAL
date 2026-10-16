import type { Comparison, KPI, Scenario } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../utils/logistics";

const groups = [
  { label: "Total Logistics Cost", key: "cost", unit: "PHP" },
  { label: "Delivery Service Level / OTIF", key: "service", unit: "%" },
  { label: "Delivery Lead Time", key: "leadTime", unit: "days" },
  { label: "Stockout Occurrence", key: "stockoutOccurrence", unit: "count" },
  { label: "Order Fulfillment Rate", key: "orderFulfillmentRate", unit: "%" },
  { label: "Product Availability", key: "productAvailability", unit: "%" },
  { label: "Resource Utilization", key: "resourceUtilization", unit: "%" },
];
const sections = [
  { label: "Cost Efficiency", keys: ["cost"] },
  { label: "Delivery Performance", keys: ["service", "leadTime"] },
  {
    label: "Inventory & Fulfillment Performance",
    keys: ["stockoutOccurrence", "orderFulfillmentRate", "productAvailability"],
  },
  { label: "Resource Efficiency", keys: ["resourceUtilization"] },
];
const twoDecimals = (n: number) =>
  new Intl.NumberFormat("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n);
const comparisonStatement = (difference: number, unit: KPI["unit"]) => {
  if (difference === 0) return "Same value";
  const amount = twoDecimals(Math.abs(difference));
  if (unit === "percent")
    return `Decentralized: ${difference > 0 ? "+" : "−"}${amount} percentage points`;
  if (unit === "days")
    return `Decentralized: ${amount} days ${difference < 0 ? "shorter" : "longer"}`;
  if (unit === "count")
    return `Decentralized: ${analyticalNumber(Math.abs(difference))} ${difference < 0 ? "fewer" : "more"} stockout occurrences`;
  return `Decentralized: ₱${amount} ${difference < 0 ? "less" : "more"}`;
};
const metricFor = (comparison: Comparison, key: string, scenario: Scenario) =>
  key === "cost"
    ? totalLogisticsCost(comparison, scenario)
    : scenarioMetric(
        comparison.kpis.find((kpi) => kpi.key === key),
        scenario,
      );
const formatted = (amount: number, unit: KPI["unit"]) =>
  unit === "peso"
    ? `₱${analyticalNumber(amount)}`
    : `${unit === "percent" ? twoDecimals(amount) : analyticalNumber(amount)}${unit === "percent" ? "%" : unit === "days" ? " days" : ""}`;

function Measurement({
  comparison,
  metricKey,
}: {
  comparison: Comparison;
  metricKey: string;
}) {
  const kpi = comparison.kpis.find((item) => item.key === metricKey);
  const metrics = scenarios.map((scenario) =>
    metricFor(comparison, metricKey, scenario),
  );
  const valid = metrics.map(
    (metric) => metric.status === "READY" && isAvailable(metric.amount),
  );
  const unit = kpi?.unit ?? (metricKey === "cost" ? "peso" : "count");
  const comparable =
    valid.every(Boolean) &&
    metrics.every(
      (metric) =>
        (metric.amount as number) >= 0 &&
        (unit !== "percent" || (metric.amount as number) <= 100),
    );
  const maximum = Math.max(
    0,
    ...metrics.map((metric, index) =>
      valid[index] ? Math.abs(metric.amount as number) : 0,
    ),
  );
  const difference = comparable
    ? (metrics[1].amount as number) - (metrics[0].amount as number)
    : null;
  const hideUnavailableComparison =
    (metricKey === "cost" || metricKey === "resourceUtilization") &&
    valid.every((available) => !available);
  return (
    <div className="simulation-kpi-measurement">
      {metricKey === "stockoutEventRate" && (
        <h4>Stockout Event Rate · Lower is better · %</h4>
      )}
      <div className="simulation-kpi-pair">
        {scenarios.map((scenario, index) => {
          const metric = metrics[index];
          const amount = valid[index] ? (metric.amount as number) : null;
          const width =
            amount !== null && amount >= 0 && (unit === "percent" || comparable)
              ? unit === "percent"
                ? amount <= 100
                  ? amount
                  : null
                : maximum > 0
                  ? (amount / maximum) * 100
                  : 0
              : null;
          const missing =
            metric.status === "PROVISIONAL"
              ? "Provisional"
              : metricKey === "resourceUtilization" ||
                  metric.status == null ||
                  (metric.amount == null && metricKey !== "cost")
                ? "Not Available"
                : "Not Ready";
          return (
            <div
              className={`simulation-kpi-value ${scenario.toLowerCase()}`}
              key={scenario}
            >
              <span className="simulation-scenario-accessible">{scenario}</span>
              <strong
                className={
                  amount === null ? "simulation-kpi-unavailable" : undefined
                }
              >
                {amount !== null ? formatted(amount, unit) : missing}
              </strong>
              {width !== null && (
                <div className="simulation-kpi-track" aria-hidden="true">
                  <span style={{ width: `${width}%` }} />
                </div>
              )}
            </div>
          );
        })}
      </div>
      {!hideUnavailableComparison && (
        <div className="simulation-kpi-difference">
          <span>
            {isAvailable(difference)
              ? comparisonStatement(difference, unit)
              : "Comparison unavailable"}
          </span>
        </div>
      )}
    </div>
  );
}

export function SimulationKpis({ comparison }: { comparison: Comparison }) {
  return (
    <div className="simulation-kpi-comparison">
      <div className="simulation-comparison-columns">
        {scenarios.map((scenario) => (
          <div key={scenario} className={scenario.toLowerCase()}>
            <strong>{scenario} Distribution</strong>
          </div>
        ))}
      </div>
      {sections.map((section) => (
        <section
          className="simulation-kpi-group"
          key={section.label}
          aria-label={section.label}
        >
          <h3>{section.label}</h3>
          {groups
            .filter((group) => section.keys.includes(group.key))
            .map((group) => (
              <article
                className="simulation-kpi-card"
                key={group.key}
                aria-label={group.label}
              >
                <div className="simulation-kpi-heading">
                  <h4>{group.label}</h4>
                  <span>
                    {group.key === "leadTime" ||
                    group.key === "stockoutOccurrence"
                      ? `Lower is better · ${group.unit}`
                      : group.unit}
                  </span>
                </div>
                <Measurement comparison={comparison} metricKey={group.key} />
                {group.key === "stockoutOccurrence" &&
                  comparison.kpis.some(
                    (kpi) => kpi.key === "stockoutEventRate",
                  ) && (
                    <Measurement
                      comparison={comparison}
                      metricKey="stockoutEventRate"
                    />
                  )}
              </article>
            ))}
        </section>
      ))}
    </div>
  );
}
