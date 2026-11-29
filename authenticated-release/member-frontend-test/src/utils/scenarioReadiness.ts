import type { Comparison } from "../types";
import { isAvailable } from "./format";
import { weightedLabels } from "./weightedPresentation";

export function scenarioEvidenceReadiness(comparison: Comparison) {
  const criteria = comparison.evaluation?.scoringRule.items ?? [];
  const scenarioRows = comparison.evaluation?.scenarios ?? [];
  const missing = criteria.flatMap((criterion) =>
    scenarioRows
      .filter((scenario) => {
        const item = scenario.items.find((entry) => entry.code === criterion.code);
        return !item || item.rawStatus !== "READY" || !isAvailable(item.rawValue);
      })
      .map((scenario) =>
        `${scenario.scenario} · ${weightedLabels[criterion.code] ?? criterion.code}`,
      ),
  );
  const possibleValues = criteria.length * scenarioRows.length;
  const availableValues = Math.max(0, possibleValues - missing.length);
  return {
    ready: possibleValues > 0 && missing.length === 0,
    incomplete: missing,
    criterionCount: criteria.length,
    scenarioCount: scenarioRows.length,
    possibleValues,
    availableValues,
    scoringRuleAvailable: criteria.length > 0,
  };
}
