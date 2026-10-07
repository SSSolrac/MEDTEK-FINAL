import type { Comparison, Scenario } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { simulationEvidenceText } from "../utils/logistics";
import { manuscriptWeights } from "../utils/recommendation";

export const weightedLabels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Total Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "Delivery Service Level / OTIF",
  LEAD_TIME: "Delivery Lead Time",
  ORDER_FULFILLMENT_RATE: "Order Fulfillment Rate",
  PRODUCT_AVAILABILITY: "Product Availability",
  STOCKOUT_EVENT_RATE: "Stockout Event Rate",
  RESOURCE_UTILIZATION: "Resource Utilization",
};
export function scoreText(value: number | null | undefined) {
  return isAvailable(value) ? analyticalNumber(value) : "Not available";
}
export function backendScenarioScore(
  comparison: Comparison,
  scenario: Scenario,
) {
  const evaluation = comparison.evaluation;
  const row = evaluation?.scenarios.find(
    (entry) => entry.scenario === scenario,
  );
  if (row) return row.evaluationStatus === "READY" ? row.overallScore : null;
  return evaluation?.evaluationStatus === "READY"
    ? scenario === "Centralized"
      ? evaluation.centralizedScore
      : evaluation.decentralizedScore
    : null;
}
export function BackendWeights({ comparison }: { comparison: Comparison }) {
  const items = comparison.evaluation?.scoringRule.items;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>KPI</th>
            <th className="numeric">Weight</th>
          </tr>
        </thead>
        <tbody>
          {items?.length
            ? items.map((item) => (
                <tr key={item.code}>
                  <th>{weightedLabels[item.code] ?? item.code}</th>
                  <td className="numeric">
                    {isAvailable(item.weight)
                      ? `${item.weight}%`
                      : "Not available"}
                  </td>
                </tr>
              ))
            : manuscriptWeights.map((item) => (
                <tr key={item.key}>
                  <th>{item.label}</th>
                  <td className="numeric">{item.weight}%</td>
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  );
}
export function WeightedEvaluationDetails({
  comparison,
}: {
  comparison: Comparison;
}) {
  const evaluation = comparison.evaluation;
  if (!evaluation)
    return <p>Not available — weighted scoring evidence is not supplied.</p>;
  return (
    <>
      <dl className="details" style={{ overflowWrap: "anywhere", minWidth: 0 }}>
        <div>
          <dt>Weighted evaluation status</dt>
          <dd>{evaluation.evaluationStatus ?? "NOT_READY"}</dd>
        </div>
        <div>
          <dt>Scoring rule version</dt>
          <dd>{evaluation.scoringRuleVersion ?? "Not available"}</dd>
        </div>
        <div>
          <dt>Normalization rule status</dt>
          <dd>{evaluation.scoringRule.status ?? "Not available"}</dd>
        </div>
        <div>
          <dt>Scoring provenance</dt>
          <dd>{evaluation.scoringRule.provenance ?? "Not available"}</dd>
        </div>
        <div>
          <dt>Missing KPI policy</dt>
          <dd>{evaluation.missingKPIPolicy ?? "Not available"}</dd>
        </div>
      </dl>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Scenario / KPI</th>
              <th>Weight</th>
              <th>Raw value / status</th>
              <th>Direction</th>
              <th>Normalization status</th>
              <th>Normalized score</th>
              <th>Weighted contribution</th>
              <th>Benchmark</th>
            </tr>
          </thead>
          <tbody>
            {evaluation.scenarios.flatMap((row) =>
              row.items.map((item) => (
                <tr key={`${row.scenario}:${item.code}`}>
                  <th>
                    {row.scenario} · {weightedLabels[item.code] ?? item.code}
                  </th>
                  <td>
                    {isAvailable(item.weight)
                      ? `${item.weight}%`
                      : "Not available"}
                  </td>
                  <td>
                    {item.rawStatus === "READY"
                      ? scoreText(item.rawValue)
                      : "Not available"}
                    {item.rawStatus === "READY" &&
                    isAvailable(item.rawValue) &&
                    item.unit
                      ? ` ${item.unit}`
                      : ""}
                    <div>{item.rawStatus ?? "NOT_READY"}</div>
                  </td>
                  <td>{item.direction ?? "Not available"}</td>
                  <td>{item.normalizationStatus ?? "NOT_CONFIGURED"}</td>
                  <td>{scoreText(item.normalizedScore)}</td>
                  <td>{scoreText(item.weightedContribution)}</td>
                  <td>{item.benchmarkStatus ?? "NOT_EVALUATED"}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Weighted rule provenance and blockers</summary>
        <p>Rule hash: {evaluation.scoringRuleHash ?? "Not available"}</p>
        <p>Evidence origin: {evaluation.evidenceOrigin ?? "Not available"}</p>
        {evaluation.scenarios.flatMap((row) =>
          row.items.map((item) => (
            <section key={`${row.scenario}:${item.code}`}>
              <h3>
                {row.scenario} · {weightedLabels[item.code] ?? item.code}
              </h3>
              <p>Method: {item.normalizationMethod ?? "Not configured"}</p>
              <p>Parameters: {JSON.stringify(item.normalizationParameters)}</p>
              <p>
                Normalization provenance:{" "}
                {item.normalizationProvenance ?? "Not available"}
              </p>
              <p>
                Benchmark provenance:{" "}
                {item.benchmarkProvenance ?? "Not applicable"}
              </p>
              <p>
                {simulationEvidenceText(
                  item.blocker ?? item.notes ?? "No blocker supplied",
                )}
              </p>
            </section>
          )),
        )}
      </details>
    </>
  );
}
