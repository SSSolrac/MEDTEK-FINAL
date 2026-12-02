import type { Comparison } from "../../types";
import type {
  ResearchAdvisoryResponse,
  ResearchKpiItem,
} from "../../services/api";
import { isAvailable } from "../../utils/format";
import { finalRecommendationReadiness } from "../../utils/recommendation";
import {
  backendScenarioScore,
  weightedLabels,
} from "../../utils/weightedPresentation";
import {
  scenarios,
  scenarioMetric,
  totalLogisticsCost,
} from "../../utils/logistics";

type ResearchItem = ResearchKpiItem & {
  normalized_score?: number;
  direction?: string;
  evaluation_item_status?: string;
  blocker?: string;
};
type ResearchRule = {
  scoring_rule_version?: string;
  missing_kpi_policy?: string;
  scoring_rule: {
    items: Array<{ kpi_code: string; weight: number; direction?: string }>;
  };
};
export type CriterionValue = {
  raw: number | null;
  normalized: number | null;
  contribution: number | null;
  unit: string | null;
  status: string;
  blocker: string | null;
};
export type ComparisonCriterion = {
  code: string;
  label: string;
  direction: string | null;
  weight: number | null;
  values: CriterionValue[];
};
const finite = (n: unknown) => (isAvailable(n) ? n : null);

/** Read-only field projection. Scores and contributions are never recomputed here. */
export function evaluationPresentation(
  comparison: Comparison,
  research?: ResearchAdvisoryResponse | null,
) {
  const evaluation = comparison.evaluation;
  const researchRule = research?.result.Conditional_Weighted_Evaluation as
    ResearchRule | undefined;
  const definitions = research
    ? research.scenario_evidence.CENTRALIZED.items.map((item) => {
        const definition = researchRule?.scoring_rule.items.find(
          (d) => d.kpi_code === item.kpi_code,
        );
        return {
          code: item.kpi_code,
          weight: item.weight,
          direction:
            definition?.direction ?? (item as ResearchItem).direction ?? null,
        };
      })
    : evaluation?.scoringRule.items.length
      ? evaluation.scoringRule.items
      : comparison.kpis
          .filter((k) => k.code && weightedLabels[k.code])
          .map((k) => ({
            code: k.code!,
            weight: null,
            direction:
              k.direction === "range"
                ? "TARGET_RANGE"
                : k.direction.toUpperCase(),
          }));
  const rows: ComparisonCriterion[] = definitions.map((definition) => ({
    code: definition.code,
    label: weightedLabels[definition.code] ?? definition.code,
    direction: definition.direction ?? null,
    weight: finite(definition.weight),
    values: scenarios.map((scenario, index) => {
      if (research) {
        const item = research.scenario_evidence[
          index === 0 ? "CENTRALIZED" : "DECENTRALIZED"
        ].items.find((i) => i.kpi_code === definition.code) as
          ResearchItem | undefined;
        return {
          raw: finite(item?.raw_value),
          normalized: finite(item?.normalized_score),
          contribution: finite(item?.weighted_contribution),
          unit: item?.unit ?? null,
          status:
            item?.evaluation_item_status ?? (item ? "READY" : "NOT_READY"),
          blocker: item?.blocker ?? null,
        };
      }
      const item = evaluation?.scenarios
        .find((s) => s.scenario === scenario)
        ?.items.find((i) => i.code === definition.code);
      if (!evaluation) {
        const kpi = comparison.kpis.find((k) => k.code === definition.code);
        const metric =
          definition.code === "TOTAL_LOGISTICS_COST"
            ? totalLogisticsCost(comparison, scenario)
            : scenarioMetric(kpi, scenario);
        return {
          raw: metric.status === "READY" ? finite(metric.amount) : null,
          normalized: null,
          contribution: null,
          unit:
            kpi?.unit === "peso"
              ? "PHP"
              : kpi?.unit === "percent"
                ? "%"
                : (kpi?.unit ?? null),
          status: metric.status ?? "NOT_READY",
          blocker: null,
        };
      }
      return {
        raw: finite(item?.rawValue),
        normalized: finite(item?.normalizedScore),
        contribution: finite(item?.weightedContribution),
        unit: item?.unit ?? null,
        status: item?.itemStatus ?? item?.rawStatus ?? "NOT_READY",
        blocker: item?.blocker ?? null,
      };
    }),
  }));
  const status =
    research?.evaluation_status ?? evaluation?.evaluationStatus ?? "NOT_READY";
  const scores = research
    ? [
        research.weighted_scores.centralized,
        research.weighted_scores.decentralized,
      ]
    : scenarios.map((s) =>
        status === "READY" ? finite(backendScenarioScore(comparison, s)) : null,
      );
  const pairedReady =
    rows.length > 0 &&
    rows.every((row) =>
      row.values.every(
        (value) =>
          value.status === "READY" &&
          value.raw !== null &&
          value.contribution !== null,
      ),
    );
  const ranked =
    (research
      ? research.evaluation_status === "READY"
      : finalRecommendationReadiness(comparison).ready) &&
    scores.every(isAvailable) &&
    pairedReady;
  const gap = ranked ? scores[1]! - scores[0]! : null;
  const contributionsReady =
    status === "READY" &&
    rows.length > 0 &&
    rows.every((row) =>
      row.values.every(
        (value) => value.status === "READY" && value.contribution !== null,
      ),
    );
  const researchRun = research?.result.Scenario_Costs.CENTRALIZED[0];
  const suppliedHorizon = (
    researchRun as typeof researchRun & { Simulation_Horizon_Days?: unknown }
  )?.Simulation_Horizon_Days;
  return {
    horizonDays: research
      ? finite(suppliedHorizon)
      : finite(comparison.storedRun?.horizonDays),
    rows,
    status,
    scores,
    ranked,
    gap,
    contributionsReady,
    profile:
      researchRule?.scoring_rule_version ??
      evaluation?.scoringRuleVersion ??
      null,
    missingPolicy:
      researchRule?.missing_kpi_policy ?? evaluation?.missingKPIPolicy ?? null,
  };
}
export const criterionDirection = (value: string | null) =>
  value === "LOWER"
    ? "Lower is better"
    : value === "HIGHER"
      ? "Higher is better"
      : value === "TARGET_RANGE" || value === "RANGE"
        ? "Target range"
        : "Direction unavailable";
export const scoreNumber = (n: number, digits = 3) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });

export function weightingProfileLabel(
  profile: string | null,
  research: boolean,
) {
  if (!profile) return "Not supplied";
  if (
    research &&
    profile === "SCENARIO_A_COSTED476_FIXED_REFERENCE_PROPOSAL_V1_USER_RESEARCH"
  )
    return "Evaluation weights";
  if (profile === "MANUSCRIPT_WEIGHTED_V1") return "Evaluation weights";
  return research ? "Evaluation weights" : "Current evaluation weights";
}
export const missingEvidenceLabel = (policy: string | null) =>
  policy === "REQUIRE_ALL_SEVEN_NO_REWEIGHTING"
    ? "All seven KPIs required; weights are not redistributed."
    : (policy ?? "Not supplied");

// Match the three-decimal display without rounding a nonzero gap to a tie.
export const scoreMagnitude = (difference: number) =>
  Math.abs(difference) < 0.0005 && difference !== 0
    ? "<0.001"
    : scoreNumber(Math.abs(difference));

export const contributionDifference = (row: ComparisonCriterion) =>
  row.values[1].contribution! - row.values[0].contribution!;

export function scoreGapExplanation(
  view: Pick<
    ReturnType<typeof evaluationPresentation>,
    "ranked" | "gap" | "contributionsReady" | "rows"
  >,
) {
  if (!view.ranked || !view.contributionsReady || view.gap === null)
    return null;

  const deltas = view.rows.map((row) => ({
    row,
    delta: contributionDifference(row),
  }));
  const total = deltas.reduce((sum, item) => sum + item.delta, 0);
  // Stored contributions and totals are independently persisted to 10 decimal places.
  if (Math.abs(total - view.gap) > (deltas.length + 1) * 1e-10) return null;

  const maximum = Math.max(...deltas.map(({ delta }) => Math.abs(delta)));
  if (maximum === 0) return null;
  const largest = deltas.filter(({ delta }) => Math.abs(delta) === maximum);
  const label = ({ row }: (typeof largest)[number]) =>
    row.code === "TOTAL_LOGISTICS_COST" ? "Logistics cost" : row.label;
  if (largest.length > 1) {
    return `${largest.map(label).join(", ")} share the largest absolute difference.`;
  }
  const driver = largest[0];
  const criterion = label(driver);
  const lead = view.gap < 0 ? "Centralized" : "Decentralized";
  if (view.gap === 0)
    return `${criterion} has the largest difference in an overall tie.`;
  return `${criterion} ${driver.delta * view.gap > 0 ? "drives" : "offsets"} ${lead}’s ${scoreMagnitude(view.gap)}-point lead.`;
}
