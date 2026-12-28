import { displayLabel, evidenceText } from "../utils/displayLabels";
import type { AssumptionsData, Comparison } from "../types";

// Supplements existing assumption rows instead of repeating their values and notes.
export function StoredCostComponentMetadata({
  comparison,
  assumptions,
}: {
  comparison: Comparison;
  assumptions?: AssumptionsData | null;
}) {
  if (!comparison.costEvidence?.length)
    return <p>Stored cost-component evidence is not available.</p>;
  return (
    <details className="stored-cost-component-metadata">
      <summary>Cost component metadata</summary>
      {comparison.costEvidence.map((scenario) => (
        <section key={scenario.scenario}>
          <h3>{scenario.scenario}</h3>
          {scenario.costs.map((cost) => {
            const existing = assumptions?.assumptions.find(
              (item) =>
                item.group === "COST_READINESS" &&
                item.scenario === scenario.scenario &&
                item.parameter === cost.name,
            );
            const knownText = new Set([
              ...(assumptions?.assumptions
                .filter(
                  (item) =>
                    item.scenario === scenario.scenario ||
                    item.scenario == null,
                )
                .map((item) => item.notes) ?? []),
              ...(assumptions?.costEvidence.blockers
                .filter(
                  (item) =>
                    item.scenario === scenario.scenario ||
                    item.scenario == null,
                )
                .map((item) => item.text) ?? []),
              ...(assumptions?.costEvidence.notes
                .filter(
                  (item) =>
                    item.scenario === scenario.scenario ||
                    item.scenario == null,
                )
                .map((item) => item.text) ?? []),
            ]);
            return (
              <details key={cost.code}>
                <summary>{cost.name}</summary>
                <dl className="simulation-evidence-grid">
                  <div>
                    <dt>Component code</dt>
                    <dd>{cost.code}</dd>
                  </div>
                  {(!existing || existing.value !== cost.amount) && (
                    <div>
                      <dt>Stored component value</dt>
                      <dd>
                        {typeof cost.amount === "number" &&
                        Number.isFinite(cost.amount)
                          ? String(cost.amount)
                          : "Not available"}{" "}
                        · {cost.currency ?? "Currency not supplied"}
                      </dd>
                    </div>
                  )}
                  {existing && existing.unit !== cost.currency && (
                    <div>
                      <dt>Currency</dt>
                      <dd>{cost.currency ?? "Not supplied"}</dd>
                    </div>
                  )}
                  {(!existing ||
                    existing.readiness !== cost.status ||
                    existing.rawStatus !== cost.rawStatus) && (
                    <div>
                      <dt>Component readiness / stored status</dt>
                      <dd>
                        {displayLabel(cost.status)}{cost.rawStatus && cost.rawStatus !== cost.status && ` · ${displayLabel(cost.rawStatus)}`}
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>Provisional flag</dt>
                    <dd>
                      {cost.provisional == null
                        ? "Not supplied"
                        : cost.provisional
                          ? "Yes"
                          : "No"}
                    </dd>
                  </div>
                  <div>
                    <dt>Cost basis</dt>
                    <dd>{cost.costBasis ?? "Not supplied"}</dd>
                  </div>
                </dl>
                {cost.blockerMessage && !knownText.has(cost.blockerMessage) && (
                  <p>Missing-input reason: {cost.blockerMessage}</p>
                )}
                {cost.notes && !knownText.has(cost.notes) && (
                  <p>Supporting evidence: {evidenceText(cost.notes)}</p>
                )}
              </details>
            );
          })}
        </section>
      ))}
    </details>
  );
}
