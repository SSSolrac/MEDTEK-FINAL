import type { ResearchAdvisoryResponse } from "../../services/api";
import type { Comparison } from "../../types";
import { researchColumns, researchValues } from "../../utils/researchExport";
import { scenarios } from "../../utils/logistics";
import { finalRecommendationReadiness } from "../../utils/recommendation";
import {
  criterionDirection,
  evaluationPresentation,
  missingEvidenceLabel,
} from "./evaluationPresentation";

type NormalizationEvidence = {
  normalization_method?: string;
  normalization_parameters?: Record<string, unknown>;
};

function csvCell(value: string | number | null | undefined) {
  if (value == null) return "";
  const text =
    typeof value === "string" && /^\s*[=+@-]/.test(value)
      ? "'" + value
      : String(value);
  return /[",\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
}

export function exportEvaluationCsv(
  comparison: Comparison,
  view: ReturnType<typeof evaluationPresentation>,
  advisory?: ResearchAdvisoryResponse | null,
) {
  const recommendation = advisory
    ? advisory.final_recommendation.distribution_model === "CENTRALIZED"
      ? "Centralized"
      : "Decentralized"
    : finalRecommendationReadiness(comparison).scenario;
  const header = [
    "Record Type",
    "Scenario",
    "Criterion",
    "Weight (%)",
    "Raw KPI Value",
    "Raw Unit",
    "Normalized Score (/100)",
    "Weighted Contribution (points)",
    "Overall Score (/100)",
    "Recommended Distribution Model",
    "Scoring Direction",
    "Measurement Basis",
    "Normalization Method",
    "Normalization Parameters",
    "Evaluation Status",
    "Scoring Profile",
    "Missing-Evidence Policy",
    ...(advisory ? researchColumns : ["Stored run ID"]),
  ];
  const rows = view.rows.flatMap((row) =>
    scenarios.map((scenario, index) => {
      const value = row.values[index];
      const archivedItem = advisory?.scenario_evidence[
        index === 0 ? "CENTRALIZED" : "DECENTRALIZED"
      ].items.find((item) => item.kpi_code === row.code) as
        NormalizationEvidence | undefined;
      const storedItem = comparison.evaluation?.scenarios
        .find((item) => item.scenario === scenario)
        ?.items.find((item) => item.code === row.code);
      const method = advisory
        ? archivedItem?.normalization_method
        : storedItem?.normalizationMethod;
      const parameters = advisory
        ? (archivedItem?.normalization_parameters ??
          advisory.result.Conditional_Weighted_Evaluation?.scoring_rule?.items.find(
            (item) => item.kpi_code === row.code,
          )?.normalization_parameters)
        : storedItem?.normalizationParameters;
      const basis =
        row.code === "STOCKOUT_EVENT_RATE" && advisory
          ? "Tolerance-adjusted immediate stockout rate"
          : row.code === "RESOURCE_UTILIZATION"
            ? "Modeled capacity"
            : row.code === "TOTAL_LOGISTICS_COST"
              ? "Modeled logistics cost estimate"
              : null;
      return [
        "Criterion",
        scenario,
        row.label,
        row.weight,
        value.raw,
        value.unit,
        value.normalized,
        value.contribution,
        null,
        null,
        criterionDirection(row.direction),
        basis,
        method,
        parameters && Object.keys(parameters).length
          ? JSON.stringify(parameters)
          : null,
        value.status,
        view.profile,
      ];
    }),
  );
  for (const [index, scenario] of scenarios.entries()) {
    rows.push([
      "Overall Score",
      scenario,
      null,
      null,
      null,
      null,
      null,
      null,
      view.scores[index],
      null,
      null,
      null,
      null,
      null,
      view.status,
      view.profile,
    ]);
  }
  if (recommendation) {
    rows.push([
      "Recommendation",
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      null,
      recommendation,
      null,
      null,
      null,
      null,
      view.status,
      view.profile,
    ]);
  }
  const csv =
    "\uFEFF" +
    [
      header,
      ...rows.map((row) => [...row, missingEvidenceLabel(view.missingPolicy),
        ...(advisory ? researchValues(advisory) : [comparison.storedRun?.simulationRunId ?? null])]),
    ]
      .map((row) => row.map(csvCell).join(","))
      .join("\r\n") +
    "\r\n";
  const url = URL.createObjectURL(
    new Blob([csv], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "medtek-weighted-kpi-evaluation.csv";
  try {
    link.click();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
