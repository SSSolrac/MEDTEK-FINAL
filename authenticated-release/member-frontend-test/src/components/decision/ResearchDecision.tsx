import type { ResearchAdvisoryResponse } from "../../services/api";
import { researchColumns, researchValues } from "../../utils/researchExport";
import { ResearchScope } from "../ResearchInputs";
import { ReplicationEvidence } from "../ReplicationEvidence";
import { researchComparison } from "../../services/researchEvaluation";
import { scoreDifference } from "../../utils/sensitivity";
import { evaluationPresentation } from "../comparison/evaluationPresentation";
import {
  DecisionDashboard,
  preferredLabel,
  type StabilityCase,
} from "./DecisionDashboard";

const labels = {
  SUPPLIER_INBOUND: "Supplier Inbound Freight",
  CUSTOMER_DELIVERY: "Customer Delivery Freight",
  STOCK_TRANSFER: "Stock Transfer",
  INVENTORY_HOLDING: "Inventory Holding",
  FACILITY_WAREHOUSE: "Facility and Warehouse",
  LOGISTICS_LABOUR: "Logistics Payroll",
  OTHER_LOGISTICS: "Other Logistics",
};

export function ResearchDecision({ data }: { data: ResearchAdvisoryResponse }) {
  const comparison = researchComparison(data);
  const view = evaluationPresentation(comparison, data);
  const recommendation = preferredLabel(
    data.final_recommendation.distribution_model,
  );
  const sensitivity = data.research_sensitivity;
  const joint = sensitivity?.joint_assumption_corners ?? [];
  const cases: StabilityCase[] = joint.map(({ score }, index) => ({
    label:
      ["Combined Low", "Combined High"][index] ??
      `Combined Condition ${index + 1}`,
    scores: [score.centralized, score.decentralized],
    preferred: score.winner,
  }));
  const costs = [
    data.result.Scenario_Costs.CENTRALIZED[0],
    data.result.Scenario_Costs.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB[0],
  ];
  const components = Object.entries(labels).map(([key, label]) => ({
    label,
    values: costs.map(
      (cost) =>
        cost?.Conditional_Cost_Components[key] ??
        null,
    ),
  }));
  const individual = sensitivity?.one_at_a_time ?? [];
  const reversals = individual.filter(({ score }) => {
    const model = preferredLabel(score.winner);
    return (
      (model === "Centralized" || model === "Decentralized") &&
      model !== recommendation
    );
  }).length;

  function exportDecision() {
    const rows = [
      [
        "Section",
        "Item",
        "Centralized",
        "Decentralized",
        "Unit",
        "Preferred Model",
      ],
      [
        "Recommendation",
        "Baseline",
        ...view.scores,
        "Score / 100",
        recommendation,
      ],
      ...view.rows.flatMap(row => [
        ["KPI weight", row.label, row.weight, row.weight, "%", null],
        ["Weighted contribution", row.label, ...row.values.map(value => value.contribution), "points", null],
      ]),
      ...components.map(({ label, values }) => [
        "Simulated Cost",
        label,
        ...values,
        "PHP",
        null,
      ]),
      [
        "Simulated Cost",
        "Total Logistics Cost",
        ...costs.map((cost) => cost?.Conditional_Total_Logistics_Cost),
        "PHP",
        null,
      ],
      ...cases.map(({ label, scores, preferred }) => [
        "Combined Sensitivity",
        label,
        ...scores,
        "Score / 100",
        preferredLabel(preferred),
      ]),
      ...joint.map((entry, index) => [
        "Combined Cost",
        cases[index].label,
        entry.centralized_TLC_php,
        entry.decentralized_TLC_php,
        "PHP",
        null,
      ]),
      ...joint.flatMap((entry, index) => Object.entries(entry.assumptions ?? {}).map(([key, amount]) =>
        ["Combined assumptions", cases[index].label + " / " + key, amount, amount,
          key === "minutes" ? "minutes" : key === "p16" ? "PHP" : key === "hold" || key === "overhead" ? "fraction" : "multiplier", null])),
      ...Object.entries(sensitivity?.fixed_1_2_3_team_per_hub_capacity_sensitivity ?? {}).flatMap(([scenario, items]) =>
        Object.values(items).map(item => ["Capacity stress test", item.teams_per_hub + " team(s) per hub",
          scenario === "CENTRALIZED" ? item.network_utilization_percent : null,
          scenario === "DECENTRALIZED" ? item.network_utilization_percent : null,
          "% utilization / " + (item.capacity_valid ? "valid" : "capacity exceeded"), null])),
      ...individual.map(({ name, score }) => [
        "Individual Sensitivity",
        name,
        score.centralized,
        score.decentralized,
        "Score / 100",
        preferredLabel(score.winner),
      ]),
    ];
    const csv = rows
      .map((row, index) =>
        [...row, ...(index ? researchValues(data) : researchColumns)]
          .map((value) => {
            if (value == null) return "";
            const text =
              typeof value === "string" && /^\s*[=+@-]/.test(value)
                ? "'" + value
                : String(value);
            return /[",\r\n]/.test(text)
              ? '"' + text.replaceAll('"', '""') + '"'
              : text;
          })
          .join(","),
      )
      .join("\r\n");
    const url = URL.createObjectURL(
      new Blob(["\uFEFF", csv, "\r\n"], { type: "text/csv;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "medtek-decision-summary.csv";
    try {
      link.click();
    } finally {
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }

  return (
    <>
    <ResearchScope data={data} />
    <ReplicationEvidence />
    <DecisionDashboard
      comparison={comparison}
      recommendation={recommendation}
      products={data.products}
      horizon={view.horizonDays}
      scores={view.scores}
      cases={cases}
      components={components}
      individualReversals={reversals}
      onExport={exportDecision}
    />
    <details className="card">
      <summary>Sensitivity assumptions and limits</summary>
      <p>These estimates use the saved simulation results for both networks. These tests have no assigned probabilities.
        They do not represent independent replications or approved operating settings.</p>
      {joint.map((entry, i) => <p key={i}>{cases[i].label}: {preferredLabel(entry.score.winner)}.
        {entry.assumptions && <> Annual holding {entry.assumptions.hold * 100}%,
          handling {entry.assumptions.minutes} minutes, overhead {entry.assumptions.overhead * 100}%.</>}</p>)}
      <p>One-at-a-time cases: {individual.length}. Preference reversals: {reversals}.</p>
      {individual.length > 0 && <div className="exploratory-table-wrap">
        <table className="exploratory-kpis">
          <caption>Individual assumption tests. Scores are out of 100.</caption>
          <thead><tr><th scope="col">Assumption test</th><th scope="col">Centralized</th>
            <th scope="col">Decentralized</th><th scope="col">Difference</th><th scope="col">Preferred</th></tr></thead>
          <tbody>{individual.map(({ name, score }, index) => {
            const difference = scoreDifference(score.centralized, score.decentralized);
            return <tr key={`${name}-${index}`}><th scope="row">{name}</th>
              <td>{difference === null ? "Not available" : score.centralized.toFixed(4)}</td>
              <td>{difference === null ? "Not available" : score.decentralized.toFixed(4)}</td>
              <td>{difference === null ? "Not available" : `${difference > 0 ? "+" : ""}${difference.toFixed(4)}`}</td>
              <td>{preferredLabel(score.winner)}</td></tr>;
          })}</tbody>
        </table>
        <p>Difference is Decentralized minus Centralized. Positive values favor Decentralized.</p>
      </div>}
      {Object.entries(sensitivity?.fixed_1_2_3_team_per_hub_capacity_sensitivity ?? {}).map(([scenario, entries]) =>
        <p key={scenario}>{preferredLabel(scenario)} capacity stress tests: {Object.values(entries).map(item =>
          `${item.teams_per_hub} team(s) per hub, ${item.network_utilization_percent.toFixed(2)}% utilization (${item.capacity_valid ? "within capacity" : "capacity exceeded"})`
        ).join(" / ")}.</p>)}
      <p>Baseline cost scoring uses the saved normalization limits.
        A cost above the upper limit receives zero cost points. Modeled cost differences are estimates.</p>
    </details>
    </>
  );
}
