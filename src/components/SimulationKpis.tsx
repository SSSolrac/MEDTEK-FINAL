import {
  Target,
  Package,
  TestTube,
  AlertTriangle,
  Clock3,
  Truck,
  Wallet,
  type LucideIcon,
} from "lucide-react";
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
const icons: Record<string, LucideIcon> = {
  service: Target,
  orderFulfillmentRate: Package,
  productAvailability: TestTube,
  stockoutOccurrence: AlertTriangle,
  leadTime: Clock3,
  resourceUtilization: Truck,
  cost: Wallet,
};
const displayOrder = [
  "service",
  "orderFulfillmentRate",
  "productAvailability",
  "stockoutOccurrence",
  "leadTime",
  "resourceUtilization",
  "cost",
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
        <span>KPI</span>
        {scenarios.map((scenario) => (
          <div key={scenario} className={scenario.toLowerCase()}>
            <i aria-hidden="true" />
            <strong>{scenario}</strong>
          </div>
        ))}
      </div>
      {displayOrder.map((key) => {
        const group = groups.find((item) => item.key === key)!;
        const kpi = comparison.kpis.find((item) => item.key === key);
        const Icon = icons[key];
        const direction =
          kpi?.direction === "range"
            ? "Approved target range required"
            : kpi?.direction === "lower"
              ? "Lower is better"
              : kpi?.direction === "higher"
                ? "Higher is better"
                : `Unit: ${group.unit}`;
        return (
          <article
            className="simulation-kpi-card"
            key={key}
            aria-label={group.label}
          >
            <div className="simulation-kpi-heading">
              <span className="simulation-metric-icon">
                <Icon size={19} aria-hidden="true" />
              </span>
              <div>
                <h4>{group.label}</h4>
                <span>{direction}</span>
              </div>
            </div>
            <Measurement comparison={comparison} metricKey={key} />
            {key === "stockoutOccurrence" &&
              comparison.kpis.some(
                (item) => item.key === "stockoutEventRate",
              ) && (
                <Measurement
                  comparison={comparison}
                  metricKey="stockoutEventRate"
                />
              )}
          </article>
        );
      })}
    </div>
  );
}
