import {
  Pie,
  PieChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Rectangle,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Comparison, Scenario } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../utils/logistics";
import {
  backendScenarioScore,
  weightedLabels,
} from "../utils/weightedPresentation";
import { Card } from "./ui";

const approved = (status: string | null | undefined) =>
  status === "READY" || status === "APPROVED";
export function decisionScore(comparison: Comparison, scenario: Scenario) {
  if (
    comparison.evaluation?.evaluationStatus !== "READY" ||
    !approved(comparison.evaluation.scoringRule.status)
  )
    return null;
  const score = backendScenarioScore(comparison, scenario);
  return isAvailable(score) ? score : null;
}
function ChartLabel({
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
    const index = lines.length - 1;
    if (index >= 0 && `${lines[index]} ${word}`.length <= 20)
      lines[index] += ` ${word}`;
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
          dy={index === 0 ? -(lines.length - 1) * 6 + 3 : 12}
        >
          {line}
        </tspan>
      ))}
    </text>
  );
}
export function ReferenceWeightChart({ comparison }: { comparison: Comparison }) {
  const referenceWeights = (comparison.evaluation?.scoringRule.items ?? [])
    .filter((item) => isAvailable(item.weight))
    .map((item) => ({
      key: item.code,
      label: weightedLabels[item.code] ?? item.code,
      weight: item.weight as number,
    }));
  return (
    <Card
      title="KPI Weight Distribution"
      className="decision-reference-weights"
    >
      {referenceWeights.length ? <div
        className="chart"
        role="img"
        aria-label="Backend scoring rule KPI weights"
        style={{ height: 280 }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={referenceWeights}
              dataKey="weight"
              nameKey="label"
              innerRadius="58%"
              outerRadius="85%"
              paddingAngle={2}
              isAnimationActive={false}
            >
              {referenceWeights.map((item, index) => (
                <Cell
                  key={item.key}
                  fill={
                    [
                      "var(--scenario-centralized)",
                      "var(--scenario-decentralized)",
                      "#52bfa5",
                      "#8270c7",
                      "#5286bc",
                      "#efa92e",
                      "#e79893",
                    ][index % 7]
                  }
                />
              ))}
            </Pie>
            <Tooltip formatter={(n) => `${n}%`} />
          </PieChart>
        </ResponsiveContainer>
      </div> : <p className="decision-unavailable">Backend scoring weights are unavailable.</p>}
      <p className="weight-reference-caption">
        {comparison.evaluation?.scoringRule.provenance ?? "Backend scoring rule"}
      </p>
      <ul className="decision-accessible-values weight-reference-legend">
        {referenceWeights.map((item) => (
          <li key={item.key}>
            {item.label}: {item.weight}%
          </li>
        ))}
      </ul>
    </Card>
  );
}
export function CostServiceEvaluation({
  comparison,
  finalReady,
}: {
  comparison: Comparison;
  finalReady: boolean;
}) {
  const evaluation = comparison.evaluation;
  const codes = evaluation?.scoringRule.items.map((item) => item.code) ?? [];
  const rows = scenarios.map((scenario) =>
    evaluation?.scenarios.find((row) => row.scenario === scenario),
  );
  const service = comparison.kpis.find((kpi) => kpi.key === "service");
  const completeCostService = scenarios.every((scenario) => {
    const cost = totalLogisticsCost(comparison, scenario);
    const performance = scenarioMetric(service, scenario);
    return (
      cost.status === "READY" &&
      isAvailable(cost.amount) &&
      performance.status === "READY" &&
      isAvailable(performance.amount)
    );
  });
  const valid =
    finalReady &&
    completeCostService &&
    evaluation?.evaluationStatus === "READY" &&
    approved(evaluation.scoringRule.status) &&
    rows.every(
      (row) =>
        row?.evaluationStatus === "READY" &&
        codes.every((code) => {
          const item = row.items.find((entry) => entry.code === code);
          return (
            item?.itemStatus === "READY" &&
            item.rawStatus === "READY" &&
            approved(item.normalizationStatus) &&
            isAvailable(item.normalizedScore) &&
            isAvailable(item.weightedContribution)
          );
        }),
    );
  if (!valid)
    return (
      <p className="decision-unavailable">
        Final cost–service evaluation unavailable.
      </p>
    );
  const data = codes.map((code) => ({
    label: weightedLabels[code] ?? code,
    Centralized: rows[0]!.items.find((item) => item.code === code)!
      .weightedContribution,
    Decentralized: rows[1]!.items.find((item) => item.code === code)!
      .weightedContribution,
  }));
  return (
    <>
      <div
        className="chart"
        role="img"
        aria-label="Backend weighted KPI contributions by scenario"
        style={{ height: 390 }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 24, bottom: 4, left: 0 }}
          >
            <CartesianGrid horizontal={false} strokeDasharray="3 3" />
            <XAxis type="number" domain={[0, "auto"]} minTickGap={16} />
            <YAxis
              dataKey="label"
              type="category"
              width={120}
              tick={<ChartLabel />}
              interval={0}
            />
            <Tooltip
              formatter={(n) =>
                isAvailable(n) ? analyticalNumber(n) : "Not Available"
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
                barSize={12}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="decision-accessible-values">
        {data.flatMap((row) =>
          scenarios.map((scenario) => (
            <li key={`${row.label}:${scenario}`}>
              {scenario} · {row.label}: {row[scenario]}
            </li>
          )),
        )}
      </ul>
    </>
  );
}
const serviceDefinitions = [
  {
    key: "service",
    label: "Delivery Service Level / OTIF",
    unit: "%",
    direction: "Higher is better",
  },
  {
    key: "leadTime",
    label: "Delivery Lead Time",
    unit: "days",
    direction: "Lower is better",
  },
] as const;
const serviceNumber = (amount: number) =>
  amount.toLocaleString("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

function ServiceMetricChart({
  comparison,
  definition,
}: {
  comparison: Comparison;
  definition: (typeof serviceDefinitions)[number];
}) {
  const kpi = comparison.kpis.find((item) => item.key === definition.key);
  const rows = scenarios.map((scenario) => {
    const metric = scenarioMetric(kpi, scenario);
    const amount =
      metric.status === "READY" &&
      isAvailable(metric.amount) &&
      metric.amount >= 0 &&
      (definition.unit !== "%" || metric.amount <= 100)
        ? metric.amount
        : null;
    return {
      scenario,
      amount,
      display:
        amount === null
          ? "Not Available"
          : `${serviceNumber(amount)}${definition.unit === "%" ? "%" : " days"}`,
    };
  });
  const comparable = rows.every((row) => row.amount !== null);
  const difference = comparable ? rows[1].amount! - rows[0].amount! : null;
  const rightMargin = Math.max(
    64,
    ...rows
      .filter((row) => row.amount !== null)
      .map((row) => row.display.length * 5.8 + 8),
  );
  return (
    <article className="decision-service-metric" aria-label={definition.label}>
      <h3>
        {definition.label}
        <small>{definition.direction}</small>
      </h3>
      {rows.some((row) => row.amount !== null) && (
        <div
          className="chart decision-service-chart"
          role="img"
          aria-label={`${definition.label} by scenario · ${definition.unit}`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              layout="vertical"
              margin={{ top: 4, right: rightMargin, bottom: 4, left: 0 }}
            >
              <CartesianGrid horizontal={false} strokeDasharray="3 3" />
              <XAxis
                type="number"
                domain={definition.unit === "%" ? [0, 100] : [0, "auto"]}
                allowDataOverflow={definition.unit === "%"}
                tickFormatter={(amount) =>
                  `${analyticalNumber(amount)}${definition.unit === "%" ? "%" : ""}`
                }
                interval="preserveStartEnd"
                minTickGap={16}
              />
              <YAxis
                dataKey="scenario"
                type="category"
                width={80}
                tick={{ fontSize: 10.5 }}
                interval={0}
              />
              <Tooltip
                formatter={(amount) =>
                  isAvailable(amount)
                    ? `${serviceNumber(amount)} ${definition.unit}`
                    : "Not Available"
                }
              />
              <Bar
                dataKey="amount"
                name={definition.label}
                shape={<Rectangle />}
                barSize={14}
                isAnimationActive={false}
              >
                {rows.map((row) => (
                  <Cell
                    key={row.scenario}
                    fill={
                      row.scenario === "Centralized"
                        ? "var(--scenario-centralized)"
                        : "var(--scenario-decentralized)"
                    }
                  />
                ))}
                <LabelList
                  dataKey="amount"
                  position="right"
                  fontSize={10}
                  formatter={(amount) =>
                    isAvailable(amount)
                      ? `${serviceNumber(amount)}${definition.unit === "%" ? "%" : " days"}`
                      : ""
                  }
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      {rows.some((row) => row.amount === null) && (
        <ul className="decision-service-missing">
          {rows
            .filter((row) => row.amount === null)
            .map((row) => (
              <li key={row.scenario}>{row.scenario}: Not Available</li>
            ))}
        </ul>
      )}
      {difference !== null && (
        <p className="decision-caption">
          {difference === 0
            ? "Same value"
            : definition.unit === "%"
              ? `Decentralized: ${difference > 0 ? "+" : "−"}${serviceNumber(Math.abs(difference))} percentage points`
              : `Decentralized: ${serviceNumber(Math.abs(difference))} days ${difference < 0 ? "shorter" : "longer"}`}
        </p>
      )}
      <ul className="decision-accessible-values">
        {rows.map((row) => (
          <li key={row.scenario}>
            {row.scenario}: {row.display}
          </li>
        ))}
      </ul>
    </article>
  );
}
export function ServiceSnapshot({ comparison }: { comparison: Comparison }) {
  return (
    <Card title="Service Performance Summary">
      <div className="decision-service-grid">
        {serviceDefinitions.map((definition) => (
          <ServiceMetricChart
            key={definition.key}
            comparison={comparison}
            definition={definition}
          />
        ))}
      </div>
    </Card>
  );
}
