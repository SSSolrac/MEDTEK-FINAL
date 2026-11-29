import { useState } from "react";
import type { Comparison } from "../types";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../utils/logistics";
import { isAvailable } from "../utils/format";
import { Card } from "./ui";

const metrics = [
  { key: "service", label: "OTIF" },
  { key: "orderFulfillmentRate", label: "Order fulfillment" },
  { key: "productAvailability", label: "Product availability" },
];
const number = (n: number, digits = 2) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const exact = (n: number) =>
  n.toLocaleString("en-PH", { maximumSignificantDigits: 21 });
const readyValue = (metric: { status?: string; amount: unknown }) =>
  metric.status === "READY" && isAvailable(metric.amount)
    ? metric.amount
    : null;
const difference = (a: number | null, b: number | null) =>
  a !== null && b !== null ? b - a : null;
export function serviceDifferenceAxis(values: Array<number | null>) {
  const maximum = Math.max(
    0,
    ...values.flatMap((v) => (v === null ? [] : [Math.abs(v)])),
  );
  const target = maximum > 0 ? maximum / 2.5 : 0.25;
  const power = 10 ** Math.floor(Math.log10(target));
  const step =
    [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= target) ??
    power * 10;
  const bound = Math.max(step, Math.ceil(maximum / step) * step);
  const count = Math.round(bound / step);
  return {
    bound,
    ticks: Array.from({ length: count * 2 + 1 }, (_, i) =>
      Number(((i - count) * step).toPrecision(12)),
    ),
  };
}

/** Simulation-only graphics; all differences use unrounded, ready KPI values. */
export function SimulationServiceComparison({
  comparison,
}: {
  comparison: Comparison;
}) {
  const [tooltip, setTooltip] = useState<{
    chart: string;
    text: string;
  } | null>(null);
  const rows = metrics.map(({ key, label }) => {
    const kpi = comparison.kpis.find((k) => k.key === key);
    const values = scenarios.map((s) => readyValue(scenarioMetric(kpi, s)));
    return { label, values, delta: difference(values[0], values[1]) };
  });
  const axis = serviceDifferenceAxis(rows.map((r) => r.delta));
  const dx = (n: number) => 230 + (n / axis.bound) * 104;
  const points = scenarios.map((s) => ({
    scenario: s,
    lead: readyValue(
      scenarioMetric(
        comparison.kpis.find((k) => k.key === "leadTime"),
        s,
      ),
    ),
    cost: readyValue(totalLogisticsCost(comparison, s)),
  }));
  const leadDelta = difference(points[0].lead, points[1].lead);
  const costDelta = difference(points[0].cost, points[1].cost);
  const barGroups = [
    {
      label: "Delivery lead time",
      unit: "days",
      values: points.map((p) => p.lead),
      divisor: 1,
    },
    {
      label: "Total logistics cost",
      unit: "₱ millions",
      values: points.map((p) => p.cost),
      divisor: 1e6,
    },
  ];
  const caption = [
    leadDelta === null
      ? null
      : leadDelta === 0
        ? "Delivery lead time was equal."
        : `${leadDelta < 0 ? "Decentralized" : "Centralized"} reduced lead time by ${Math.abs(leadDelta) < 0.005 ? "<0.01" : number(Math.abs(leadDelta))} days.`,
    costDelta === null
      ? null
      : costDelta === 0
        ? "Total logistics cost was equal."
        : `${costDelta > 0 ? "Centralized" : "Decentralized"} cost ₱${number(Math.abs(costDelta) / 1e6)}M less.`,
  ]
    .filter(Boolean)
    .join(" ");
  const events = (chart: string, text: string) => ({
    onMouseEnter: () => setTooltip({ chart, text }),
    onMouseLeave: () => setTooltip(null),
    onFocus: () => setTooltip({ chart, text }),
    onBlur: () => setTooltip(null),
  });
  return (
    <>
      <Card
        title="Service comparison"
        className="simulation-service-differences"
      >
        <p className="simulation-delta-label">OTIF (on time, in full)</p>
        <div className="simulation-service-direction">
          <span>Centralized higher</span>
          <span>Decentralized higher</span>
        </div>
        <div className="simulation-chart-frame">
          <svg
            viewBox="0 0 360 190"
            role="group"
            aria-label="Service differences in percentage points"
          >
            {axis.ticks.map((t) => (
              <g key={t}>
                <line
                  x1={dx(t)}
                  x2={dx(t)}
                  y1={15}
                  y2={140}
                  stroke={t === 0 ? "#8190a3" : "#e4e8ee"}
                  strokeDasharray={t === 0 ? undefined : "3 4"}
                />
                <text
                  x={dx(t)}
                  y={157}
                  textAnchor="middle"
                  className="simulation-axis-tick"
                >
                  {t > 0 ? "+" : ""}
                  {Number(t.toPrecision(4))}
                </text>
              </g>
            ))}
            {rows.map(({ label, values, delta }, i) => {
              const cy = 38 + i * 43;
              const description =
                delta === null
                  ? `${label}: difference unavailable; both scenario values are required.`
                  : `${label}: ${exact(values[0]!)}% Centralized; ${exact(values[1]!)}% Decentralized; difference ${exact(delta)} percentage points.`;
              return (
                <g
                  key={label}
                  tabIndex={0}
                  role="img"
                  aria-label={description}
                  {...events("service", description)}
                >
                  <rect
                    x={0}
                    y={cy - 19}
                    width={360}
                    height={38}
                    fill="transparent"
                  />
                  <text x={0} y={cy + 4} className="simulation-metric-label">
                    {label === "Product availability" ? (
                      <>
                        <tspan x={0} dy={-5}>
                          Product
                        </tspan>
                        <tspan x={0} dy={14}>
                          availability
                        </tspan>
                      </>
                    ) : label === "Order fulfillment" ? (
                      <>
                        <tspan x={0} dy={-5}>
                          Order
                        </tspan>
                        <tspan x={0} dy={14}>
                          fulfillment
                        </tspan>
                      </>
                    ) : (
                      label
                    )}
                  </text>
                  {delta === null ? (
                    <text
                      x={230}
                      y={cy + 4}
                      textAnchor="middle"
                      className="simulation-missing-mark"
                    >
                      Not available
                    </text>
                  ) : (
                    <>
                      {delta === 0 ? (
                        <circle cx={dx(0)} cy={cy} r={4} fill="#7c8796" />
                      ) : (
                        <rect
                          x={Math.min(dx(0), dx(delta))}
                          y={cy - 6}
                          width={Math.abs(dx(delta) - dx(0))}
                          height={12}
                          rx={2}
                          fill={
                            delta > 0
                              ? "var(--scenario-decentralized)"
                              : "var(--scenario-centralized)"
                          }
                        />
                      )}
                      <text
                        x={
                          delta === 0
                            ? dx(0) + 10
                            : delta > 0
                              ? dx(delta) - 4
                              : dx(delta) + 4
                        }
                        y={cy - 11}
                        textAnchor={delta > 0 ? "end" : "start"}
                        className="simulation-delta-value"
                      >
                        {delta === 0
                          ? "Tie"
                          : `${delta > 0 ? "+" : "−"}${Math.abs(delta) < 0.005 ? "<0.01" : number(Math.abs(delta))} pp`}
                      </text>
                    </>
                  )}
                </g>
              );
            })}
            <text
              x={230}
              y={181}
              textAnchor="middle"
              className="simulation-axis-title"
            >
              Difference (percentage points)
            </text>
          </svg>
          {tooltip?.chart === "service" && (
            <div className="simulation-plot-tooltip" role="tooltip">
              {tooltip.text}
            </div>
          )}
        </div>
      </Card>
      <Card title="Cost and delivery speed" className="simulation-cost-lead">
        <div className="simulation-chart-frame">
          <svg
            viewBox="0 0 360 194"
            role="group"
            aria-label="Scenario cost and delivery lead time on separate zero-based scales"
          >
            {barGroups.map(({ label, unit, values, divisor }, groupIndex) => {
              const maximum = Math.max(
                0,
                ...values.flatMap((v) => (v === null ? [] : [v / divisor])),
              );
              const magnitude = 10 ** Math.floor(Math.log10(maximum || 1));
              const bound =
                ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
                  .map((n) => n * magnitude)
                  .find((n) => n >= maximum) ??
                  magnitude * 10) ||
                1;
              const bx = (v: number) => 94 + (v / bound) * 170;
              const top = groupIndex * 98;
              return (
                <g key={label}>
                  <text x={0} y={top + 12} className="simulation-bar-heading">
                    {label} · {unit}
                  </text>
                  {[0, 0.5, 1].map((t) => (
                    <g key={t}>
                      <line
                        x1={bx(t * bound)}
                        x2={bx(t * bound)}
                        y1={top + 23}
                        y2={top + 65}
                        stroke={t === 0 ? "#8190a3" : "#e4e8ee"}
                        strokeDasharray={t === 0 ? undefined : "3 4"}
                      />
                      <text
                        x={bx(t * bound)}
                        y={top + 79}
                        textAnchor="middle"
                        className="simulation-axis-tick"
                      >
                        {Number((t * bound).toPrecision(4))}
                      </text>
                    </g>
                  ))}
                  {values.map((value, index) => {
                    const scenario = scenarios[index];
                    const cy = top + 33 + index * 23;
                    const description =
                      value === null
                        ? `${scenario}: ${label} unavailable.`
                        : `${scenario}: ${label} ${unit === "days" ? exact(value) + " days" : "₱" + exact(value)}.`;
                    return (
                      <g
                        key={scenario}
                        tabIndex={0}
                        role="img"
                        aria-label={description}
                        {...events("cost", description)}
                      >
                        <rect
                          x={0}
                          y={cy - 10}
                          width={360}
                          height={20}
                          fill="transparent"
                        />
                        <text
                          x={0}
                          y={cy + 4}
                          className="simulation-bar-scenario"
                        >
                          {scenario}
                        </text>
                        {value === null ? (
                          <text
                            x={94}
                            y={cy + 4}
                            className="simulation-missing-mark"
                          >
                            Not available
                          </text>
                        ) : (
                          <>
                            <rect
                              x={94}
                              y={cy - 6}
                              width={Math.max(
                                0,
                                (value / divisor / bound) * 170,
                              )}
                              height={12}
                              rx={2}
                              fill={
                                index === 0
                                  ? "var(--scenario-centralized)"
                                  : "var(--scenario-decentralized)"
                              }
                            />
                            {value === 0 && (
                              <circle
                                cx={94}
                                cy={cy}
                                r={3}
                                fill={
                                  index === 0
                                    ? "var(--scenario-centralized)"
                                    : "var(--scenario-decentralized)"
                                }
                              />
                            )}
                            <text
                              x={bx(value / divisor) + 6}
                              y={cy + 4}
                              className="simulation-bar-value"
                            >
                              {number(value / divisor)}
                              {unit === "days" ? " d" : "M"}
                            </text>
                          </>
                        )}
                      </g>
                    );
                  })}
                </g>
              );
            })}
          </svg>
          {tooltip?.chart === "cost" && (
            <div className="simulation-plot-tooltip" role="tooltip">
              {tooltip.text}
            </div>
          )}
        </div>
        {caption && <p className="simulation-tradeoff-caption">{caption}</p>}
      </Card>
    </>
  );
}
