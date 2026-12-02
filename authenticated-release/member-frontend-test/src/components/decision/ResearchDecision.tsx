import type { ResearchAdvisoryResponse } from "../../services/api";
import { researchComparison } from "../../services/researchEvaluation";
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
  OTHER_LOGISTICS: "Other Facility Allowance",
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
        (key === "STOCK_TRANSFER" && cost ? ("Not applicable" as const) : null),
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
      .map((row) =>
        row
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
  );
}
