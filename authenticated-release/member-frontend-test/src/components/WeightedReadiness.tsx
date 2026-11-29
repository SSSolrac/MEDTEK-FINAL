import type { Comparison, Scenario } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarios } from "../utils/logistics";
import { weightedLabels } from "../utils/weightedPresentation";
import { Card } from "./ui";

function criterionValue(
  comparison: Comparison,
  scenario: Scenario,
  code: string,
) {
  const item = comparison.evaluation?.scenarios
    .find((row) => row.scenario === scenario)
    ?.items.find((row) => row.code === code);
  const value = isAvailable(item?.rawValue)
    ? `${analyticalNumber(item.rawValue)}${item.unit ? ` ${item.unit}` : ""}`
    : "Not available";
  return {
    value,
    status: item?.itemStatus ?? item?.rawStatus ?? "NOT_READY",
    normalization: item?.normalizationStatus ?? "NOT_CONFIGURED",
    blocker: item?.blocker ??
      comparison.evaluation?.blockers.find((entry) =>
        entry.startsWith(`${scenario}/${code}:`),
      )?.split(": ").slice(1).join(": ") ??
      (item ? "No criterion-specific blocker reported." : "Evidence record not returned."),
  };
}

export function WeightedReadiness({ comparison }: { comparison: Comparison }) {
  const evaluation = comparison.evaluation;
  return (
    <Card title="Seven-KPI Weighted Evaluation Status">
      <p className="weighted-readiness-note">
        Criteria, weights, and missing-evidence policy below come from the backend scoring rule.
        Scores remain unavailable until the backend reports complete evidence and approved normalization scales.
      </p>
      <div className="weighted-readiness-scroll">
        <table className="weighted-readiness-table">
          <thead>
            <tr>
              <th scope="col">Criterion</th>
              <th scope="col">Weight</th>
              {scenarios.map((scenario) => (
                <th scope="col" key={scenario}>{scenario}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(evaluation?.scoringRule.items ?? []).length === 0 ? (
              <tr><td colSpan={4}>The backend has not returned a scoring rule.</td></tr>
            ) : (evaluation?.scoringRule.items ?? []).map((definition) => {
              const code = definition.code;
              return (
                <tr key={code}>
                  <th scope="row">
                    {weightedLabels[code] ?? code}
                    <small>{definition.direction ?? "Direction unavailable"}</small>
                  </th>
                  <td>{isAvailable(definition.weight) ? `${analyticalNumber(definition.weight)}%` : "Not available"}</td>
                  {scenarios.map((scenario) => {
                    const result = criterionValue(comparison, scenario, code);
                    return (
                      <td key={scenario}>
                        <strong>{result.value}</strong>
                        <small>{result.status} · normalization {result.normalization}</small>
                        <small className="weighted-readiness-blocker">{result.blocker}</small>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="weighted-readiness-total">
        Evaluation status: <strong>{evaluation?.evaluationStatus ?? "NOT_READY"}</strong>
        {" · "}Scoring rule: <strong>{evaluation?.scoringRule.status ?? "NOT_CONFIGURED"}</strong>
        {" · "}Missing-evidence policy: <strong>{evaluation?.missingKPIPolicy ?? "Not returned"}</strong>
        {" · "}Weight total: <strong>{evaluation?.scoringRule.items.length
          ? `${analyticalNumber(evaluation.scoringRule.items.reduce((sum, item) => sum + (item.weight ?? 0), 0))}%`
          : "Not available"}</strong>
      </p>
    </Card>
  );
}
