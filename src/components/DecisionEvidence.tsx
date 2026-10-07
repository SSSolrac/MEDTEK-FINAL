import { Link } from "react-router-dom";
import type { Comparison } from "../types";
import { assumptionsService } from "../services/api";
import { useResource } from "../services/state";
import { simulationEvidenceText } from "../utils/logistics";
import { analyticalNumber, isAvailable } from "../utils/format";
import { Card, State } from "./ui";

export function DecisionEvidence({ comparison }: { comparison: Comparison }) {
  const runId = comparison.storedRun?.simulationRunId;
  const resource = useResource(
    () =>
      runId != null ? assumptionsService.get(runId) : Promise.resolve(null),
    [runId],
  );
  const data =
    resource.data &&
    "context" in resource.data &&
    resource.data.context.simulationRunId === runId
      ? resource.data
      : null;
  const sources = data?.sources ?? [];
  const references = sources.filter(
    (source) =>
      source.evidenceScope === "CURRENT_CONFIGURATION" ||
      source.evidenceScope === "SUPPORTING_REFERENCE",
  );
  const inputs =
    data?.assumptions.filter(
      (item) =>
        item.id === "register:Central_Replenishment_Lead_Time_Days" ||
        (item.id.startsWith("config:") &&
          item.parameter === "Inventory/replenishment policy"),
    ) ?? [];
  return (
    <Card title="Evidence and assumptions">
      <p className="muted">
        Recorded inputs, simulated outputs, and configuration references are
        distinct evidence types.
      </p>
      <div className="grid">
        <section>
          <h3>Recorded / measured inputs</h3>
          <p>
            Forecast source:{" "}
            {comparison.storedRun?.forecastRunId == null
              ? "Not available"
              : `linked forecast run ${comparison.storedRun.forecastRunId}`}
            .
          </p>
          <p>
            Per-input measurement provenance is not supplied by the run
            metadata. Simulated KPIs are not historical measurements.
          </p>
        </section>
        <section>
          <h3>Assumed / configured inputs</h3>
          {resource.loading || resource.error ? (
            <State
              loading={resource.loading}
              error={resource.error}
              retry={resource.retry}
            />
          ) : (
            <>
              <p>
                {references.length
                  ? `${references.length} configuration/supporting source references listed.`
                  : "Assumption provenance is not available."}
              </p>
              <p>
                Current configuration references apply to this stored run only
                when run binding is explicitly confirmed.
              </p>
              {inputs.length > 0 && (
                <ul className="readiness-blockers">
                  {inputs.map((item) => (
                    <li key={item.id}>
                      {item.scenario ? `${item.scenario} · ` : ""}
                      {item.parameter}:{" "}
                      {typeof item.value === "string"
                        ? item.value.replace(/_/g, " ")
                        : isAvailable(item.value)
                          ? analyticalNumber(item.value)
                          : "Not available"}
                      {item.unit ? ` ${item.unit.toLowerCase()}` : ""} ·{" "}
                      {item.readiness}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>
      {sources.length > 0 && (
        <details>
          <summary>Source provenance and readiness</summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Evidence scope</th>
                  <th>Availability</th>
                  <th>Bound to stored run</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((source) => (
                  <tr key={source.id}>
                    <th>{source.name}</th>
                    <td>
                      {source.evidenceScope === "STORED_RUN"
                        ? "Stored-run evidence"
                        : source.evidenceScope === "CURRENT_CONFIGURATION"
                          ? "Current configuration reference"
                          : source.evidenceScope === "SUPPORTING_REFERENCE"
                            ? "Supporting reference"
                            : "Not available"}
                    </td>
                    <td>{source.availability || "Not available"}</td>
                    <td>
                      {source.runBinding == null
                        ? "Not supplied"
                        : source.runBinding
                          ? "Yes"
                          : "No"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <h3>Unavailable evidence</h3>
      {data?.assumptions.some((item) => item.readiness === "NOT_READY") ? (
        <ul className="readiness-blockers">
          {data.assumptions
            .filter((item) => item.readiness === "NOT_READY")
            .slice(0, 4)
            .map((item) => (
              <li key={item.id}>
                {simulationEvidenceText(item.parameter)}:{" "}
                {simulationEvidenceText(item.notes || "Not ready")}
              </li>
            ))}
        </ul>
      ) : (
        <p className="muted">
          Weighted evaluation status:{" "}
          {comparison.evaluation?.evaluationStatus ?? "Not available"}.
          Additional per-input readiness is shown only when supplied.
        </p>
      )}
      <h3>Important limitations</h3>
      <p className="muted">
        Results apply to the defined simulation inputs and assumptions.
        Historical sales are recorded sales, not total market demand. Missing
        evidence and unapplied targets are not substituted or reweighted.
      </p>
      <div className="card-bottom">
        <Link className="text-link" to="/assumptions">
          Review input values, assumptions, and unresolved evidence
        </Link>
      </div>
    </Card>
  );
}
