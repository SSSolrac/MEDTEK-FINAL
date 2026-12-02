import { useResource } from "../../services/state";
import { decisionSupportService } from "../../services/api";
import type { Comparison } from "../../types";
import { finalRecommendationReadiness } from "../../utils/recommendation";
import { scenarios } from "../../utils/logistics";
import { evaluationPresentation } from "../comparison/evaluationPresentation";
import { State } from "../ui";
import { DecisionDashboard } from "./DecisionDashboard";
import { isAvailable } from "../../utils/format";

export function StoredDecision({ comparison }: { comparison: Comparison }) {
  const resource = useResource(
    () => decisionSupportService.get(comparison),
    [comparison.id, comparison.recommendation],
  );
  const recommendation = comparison.recommendation ?? resource.data;
  const final = finalRecommendationReadiness(comparison, recommendation);
  const view = evaluationPresentation(comparison);
  const provisional =
    recommendation?.status === "PROVISIONAL" || view.status === "PROVISIONAL";
  const evidence = comparison.costEvidence?.flatMap(({ costs }) => costs) ?? [];
  const totals = new Set(
    evidence
      .filter(({ code }) => code === "TOTAL_LOGISTICS_COST")
      .map(({ name }) => name),
  );
  const components = comparison.costs
    .filter(({ name }) => !totals.has(name))
    .map((cost) => ({
      label: cost.name,
      values: scenarios.map((scenario) => {
        const source = comparison.costEvidence
          ?.find((item) => item.scenario === scenario)
          ?.costs.find(({ name }) => name === cost.name);
        return source?.rawStatus?.toUpperCase() === "NOT_APPLICABLE"
          ? ("Not applicable" as const)
          : isAvailable(cost[scenario])
            ? cost[scenario]
            : null;
      }),
    }));
  return (
    <>
      <DecisionDashboard
        comparison={comparison}
        recommendation={final.scenario}
        pending={
          provisional ? "Provisional evaluation" : "Incomplete evaluation"
        }
        horizon={view.horizonDays}
        scores={view.scores}
        cases={[]}
        components={components}
      />
      {resource.error && (
        <State error={resource.error} retry={resource.retry} />
      )}
    </>
  );
}
