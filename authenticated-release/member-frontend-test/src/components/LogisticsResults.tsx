import type { Comparison, KPI, Scenario } from "../types";
import { Card, ScenarioBadge, Stat } from "./ui";
import { analyticalNumber, isAvailable, peso, value } from "../utils/format";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
  simulationEvidenceText,
} from "../utils/logistics";

export function TotalCostComparison({
  comparison,
  compact = false,
}: {
  comparison: Comparison;
  compact?: boolean;
}) {
  const central = totalLogisticsCost(comparison, "Centralized");
  const decentralized = totalLogisticsCost(comparison, "Decentralized");
  const ready =
    central.status === "READY" &&
    decentralized.status === "READY" &&
    isAvailable(central.amount) &&
    isAvailable(decentralized.amount);
  const difference = ready
    ? Math.abs((decentralized.amount as number) - (central.amount as number))
    : null;
  const percentage =
    ready && central.amount !== 0
      ? (((decentralized.amount as number) - (central.amount as number)) /
          (central.amount as number)) *
        100
      : null;
  if (compact)
    return (
      <Card
        title="Total Logistics Cost"
        subtitle="↓ Lower is better"
        className="comparison-total-cost"
      >
        <div className="comparison-cost-values">
          {scenarios.map((scenario, index) => {
            const metric = index === 0 ? central : decentralized;
            const available =
              metric.status === "READY" && isAvailable(metric.amount);
            return (
              <div className={`stat ${scenario.toLowerCase()}`} key={scenario}>
                <span>{scenario} · PHP</span>
                <strong
                  className={available ? undefined : "comparison-unavailable"}
                >
                  {available ? peso(metric.amount as number) : "Not Ready"}
                </strong>
              </div>
            );
          })}
        </div>
        {ready && (
          <dl className="comparison-cost-differences">
            <div>
              <dt>Absolute difference</dt>
              <dd>{peso(difference as number)}</dd>
            </div>
            {isAvailable(percentage) && (
              <div>
                <dt>Percentage difference · Decentralized vs. Centralized</dt>
                <dd>
                  {percentage > 0 ? "+" : ""}
                  {percentage.toLocaleString("en-PH", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                  %
                </dd>
              </div>
            )}
          </dl>
        )}
      </Card>
    );
  return (
    <Card
      title="Total Logistics Cost"
      className="tlc-comparison"
      resultType="Simulated"
    >
      <div className="stats">
        <Stat
          label="Centralized TLC"
          value={value(central.amount, "peso", central.status)}
          note="Authoritative stored total · PHP"
        />
        <Stat
          label="Decentralized TLC"
          value={value(decentralized.amount, "peso", decentralized.status)}
          note="Authoritative stored total · PHP"
        />
        <Stat
          label="Absolute difference"
          value={isAvailable(difference) ? peso(difference) : "Not ready"}
          note="Difference between the two complete totals"
        />
        <Stat
          label="Percentage difference"
          value={
            isAvailable(percentage)
              ? `${percentage > 0 ? "+" : ""}${analyticalNumber(percentage, 1)}%`
              : ready
                ? "Not available"
                : "Not ready"
          }
          note="Decentralized versus centralized · centralized base"
        />
      </div>
      {!ready && (
        <div className="grid tlc-blockers">
          {scenarios.map((scenario, i) => {
            const metric = i === 0 ? central : decentralized;
            return metric.status !== "READY" || !isAvailable(metric.amount) ? (
              <p key={scenario}>
                <strong>{scenario}: </strong>
                {metric.reason}
              </p>
            ) : null;
          })}
        </div>
      )}
      {ready && central.amount === 0 && (
        <p className="muted">
          Percentage difference is not available because the centralized total
          is zero.
        </p>
      )}
      <p className="muted">
        Incomplete or provisional components are not summed into a final total.
      </p>
    </Card>
  );
}

const groups = [
  { label: "Total Logistics Cost", keys: ["cost"], unit: "PHP" },
  { label: "Delivery Service Level / OTIF", keys: ["service"], unit: "%" },
  { label: "Delivery Lead Time", keys: ["leadTime"], unit: "days" },
  {
    label: "Stockout Occurrence / Rate",
    keys: ["stockoutOccurrence", "stockoutEventRate"],
    unit: "count / %",
  },
  {
    label: "Order Fulfillment Rate",
    keys: ["orderFulfillmentRate"],
    unit: "%",
  },
  { label: "Product Availability", keys: ["productAvailability"], unit: "%" },
  { label: "Resource Utilization", keys: ["resourceUtilization"], unit: "%" },
];
const unitLabels = { peso: "PHP", percent: "%", days: "days", count: "count" };
const direction = (kpi: KPI) =>
  kpi.direction === "higher"
    ? "Higher is better"
    : kpi.direction === "lower"
      ? "Lower is better"
      : "Approved target range required";

function Metric({
  kpi,
  scenario,
  comparison,
}: {
  kpi?: KPI;
  scenario: Scenario;
  comparison: Comparison;
}) {
  if (!kpi) return <span className="muted">Not ready</span>;
  const metric =
    kpi.key === "cost"
      ? totalLogisticsCost(comparison, scenario)
      : scenarioMetric(kpi, scenario);
  const amount = metric.amount;
  return (
    <div className="kpi-measure">
      <strong>{value(amount, kpi.unit, metric.status)}</strong>
      <small>
        {kpi.label} · {unitLabels[kpi.unit]}
      </small>
      {metric.status === "PROVISIONAL" && (
        <small>Provisional evidence · awaiting approval</small>
      )}
    </div>
  );
}

export function LogisticsKpiComparison({
  comparison,
}: {
  comparison: Comparison;
}) {
  return (
    <div
      className="table-scroll"
      role="region"
      aria-label="Logistics KPI comparison"
      tabIndex={0}
    >
      <table className="logistics-kpis">
        <thead>
          <tr>
            <th>KPI / direction</th>
            <th className="numeric">
              <ScenarioBadge scenario="Centralized" />
            </th>
            <th className="numeric">
              <ScenarioBadge scenario="Decentralized" />
            </th>
            <th>Approved target</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((group) => {
            const metrics = comparison.kpis.filter((kpi) =>
              group.keys.includes(kpi.key),
            );
            return (
              <tr key={group.label}>
                <th>
                  {group.label}
                  {!metrics.length && (
                    <small>{group.unit} · Awaiting required data</small>
                  )}
                  {metrics.map((kpi) => (
                    <small key={kpi.key}>
                      {metrics.length > 1 ? `${kpi.label}: ` : ""}
                      {direction(kpi)}
                    </small>
                  ))}
                  {metrics.some(
                    (kpi) =>
                      kpi.evidence?.Centralized?.notes ||
                      kpi.evidence?.Decentralized?.notes ||
                      kpi.evidence?.Centralized?.calculationBasis ||
                      kpi.evidence?.Decentralized?.calculationBasis,
                  ) && (
                    <details>
                      <summary>Stored definitions and notes</summary>
                      {metrics.map((kpi) => (
                        <div key={kpi.key}>
                          {scenarios.map((scenario) => (
                            <p key={scenario}>
                              <strong>
                                {scenario} · {kpi.label}:{" "}
                              </strong>
                              {simulationEvidenceText(
                                kpi.evidence?.[scenario]?.calculationBasis ||
                                  "Definition not available",
                              )}
                              <br />
                              {simulationEvidenceText(
                                kpi.evidence?.[scenario]?.notes ||
                                  "Notes not available",
                              )}
                            </p>
                          ))}
                        </div>
                      ))}
                    </details>
                  )}
                </th>
                {scenarios.map((scenario) => (
                  <td key={scenario} className="numeric">
                    {metrics.length ? (
                      metrics.map((kpi) => (
                        <Metric
                          key={kpi.key}
                          kpi={kpi}
                          scenario={scenario}
                          comparison={comparison}
                        />
                      ))
                    ) : (
                      <span className="muted">Not ready</span>
                    )}
                  </td>
                ))}
                <td>
                  {metrics.some((kpi) => isAvailable(kpi.benchmark)) ? (
                    metrics
                      .filter((kpi) => isAvailable(kpi.benchmark))
                      .map((kpi) => (
                        <div key={kpi.key}>
                          {kpi.direction === "lower"
                            ? "≤ "
                            : kpi.direction === "higher"
                              ? "≥ "
                              : ""}
                          {value(kpi.benchmark!, kpi.unit)}
                          {isAvailable(kpi.upper)
                            ? ` – ${value(kpi.upper, kpi.unit)}`
                            : ""}
                        </div>
                      ))
                  ) : (
                    <span className="muted">No approved target</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="table-note">
        Stored simulation results only. Stockout occurrence and event rate are
        distinct measures; missing evidence is not zero. Metric direction does
        not establish a final recommendation.
      </p>
    </div>
  );
}
