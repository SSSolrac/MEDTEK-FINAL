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
const metricFor = (comparison: Comparison, key: string, scenario: Scenario) =>
  key === "cost"
    ? totalLogisticsCost(comparison, scenario)
    : scenarioMetric(
        comparison.kpis.find((kpi) => kpi.key === key),
        scenario,
      );
const formatted = (amount: number, unit: KPI["unit"]) =>
  unit === "peso"
    ? `₱${twoDecimals(amount)}`
    : `${unit === "percent" || unit === "days" ? twoDecimals(amount) : analyticalNumber(amount)}${unit === "percent" ? "%" : unit === "days" ? " days" : ""}`;

export function SimulationKpis({ comparison }: { comparison: Comparison }) {
  const research = comparison.id.startsWith("research-advisory:");
  const keys = displayOrder.flatMap((key) =>
    key === "stockoutOccurrence" &&
    comparison.kpis.some((k) => k.key === "stockoutEventRate")
      ? ["stockoutEventRate", key]
      : [key],
  );
  return (
    <div className="simulation-table-wrap">
      <table className="simulation-results-table">
        <thead>
          <tr>
            <th scope="col">Metric</th>
            {scenarios.map((s) => (
              <th scope="col" key={s}>
                <i className={s.toLowerCase()} />
                {s}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {keys.map((key) => {
            const kpi = comparison.kpis.find((k) => k.key === key);
            const unit = kpi?.unit ?? (key === "cost" ? "peso" : "count");
            const label =
              key === "stockoutEventRate"
                ? "Stockout event rate"
                : key === "stockoutOccurrence" &&
                    keys.includes("stockoutEventRate")
                  ? research
                    ? "Raw stockout residuals"
                    : "Stockout Occurrence"
                  : groups.find((g) => g.key === key)!.label;
            const note =
              key === "stockoutEventRate"
                ? "Tolerance-adjusted"
                : key === "stockoutOccurrence" &&
                    keys.includes("stockoutEventRate")
                  ? research
                    ? "Diagnostic count · not the adjusted rate"
                    : "Raw count · not the adjusted rate"
                  : key === "resourceUtilization"
                    ? "Modeled capacity"
                    : unit === "count"
                      ? "Count"
                      : null;
            return (
              <tr key={key} aria-label={label}>
                <th scope="row">
                  {label}
                  {note && <small>{note}</small>}
                </th>
                {scenarios.map((scenario) => {
                  const metric = metricFor(comparison, key, scenario);
                  const ready =
                    metric.status === "READY" && isAvailable(metric.amount);
                  return (
                    <td
                      key={scenario}
                      title={
                        ready
                          ? String(metric.amount)
                          : (metric.status ?? "Not supplied")
                      }
                    >
                      {ready ? (
                        formatted(metric.amount as number, unit)
                      ) : (
                        <span className="simulation-missing-value">
                          {metric.status === "PROVISIONAL"
                            ? "Provisional"
                            : metric.status === "NOT_READY"
                              ? "Not ready"
                              : "Not available"}
                        </span>
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
