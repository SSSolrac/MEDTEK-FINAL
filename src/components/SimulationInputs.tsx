import { Link } from "react-router-dom";
import { assumptionsService } from "../services/api";
import { useResource } from "../services/state";
import type { Assumption } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarios, simulationEvidenceText } from "../utils/logistics";
import { Card, State } from "./ui";

function suppliedValue(value: Assumption["value"]): string {
  if (value == null) return "Not available";
  if (typeof value === "number")
    return isAvailable(value) ? analyticalNumber(value) : "Not available";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object")
    return `${suppliedValue(value.min)}–${suppliedValue(value.max)}`;
  return value || "Not available";
}
function parameterLabel(text: string) {
  return simulationEvidenceText(text.replace(/_/g, " "));
}

export function SimulationInputs({ runId }: { runId?: number }) {
  const resource = useResource(
    () =>
      runId != null ? assumptionsService.get(runId) : Promise.resolve(null),
    [runId],
  );
  const data =
    resource.data?.context.simulationRunId === runId ? resource.data : null;
  const references =
    data?.assumptions.filter(
      (item) => item.group === "NETWORK_CONFIGURATION",
    ) ?? [];
  const leadTime = references.find(
    (item) => item.id === "register:Central_Replenishment_Lead_Time_Days",
  );
  return (
    <Card title="Configuration / Inputs" resultType="Assumption">
      {resource.loading || resource.error ? (
        <State
          loading={resource.loading}
          error={resource.error}
          retry={resource.retry}
        />
      ) : (
        <>
          <p className="muted">
            Configuration references describe the supplied settings. They are
            inputs to the stored run only when their source explicitly confirms
            run binding.
          </p>
          <div className="grid">
            {scenarios.map((scenario) => {
              const policy = references.find(
                (item) =>
                  item.scenario === scenario &&
                  item.id === `config:${scenario}:Inventory_Policy`,
              );
              const source = data?.sources.find(
                (s) => s.id === policy?.sourceId,
              );
              return (
                <section className="input-summary" key={scenario}>
                  <h3>{scenario}</h3>
                  <dl className="details">
                    <div>
                      <dt>Inventory policy reference</dt>
                      <dd>{suppliedValue(policy?.value ?? null)}</dd>
                    </div>
                    <div>
                      <dt>Initial stock</dt>
                      <dd>Not available</dd>
                    </div>
                    <div>
                      <dt>Reorder point</dt>
                      <dd>Not available</dd>
                    </div>
                    <div>
                      <dt>Order-up-to level</dt>
                      <dd>Not available</dd>
                    </div>
                  </dl>
                  {policy && (
                    <p className="muted">
                      {source?.name || "Source not available"} ·{" "}
                      {source?.runBinding === true
                        ? "Bound to stored run"
                        : "Historical run binding not established"}{" "}
                      · {policy.readiness}
                    </p>
                  )}
                </section>
              );
            })}
          </div>
          <p className="muted">
            Product-level stock and replenishment quantities are not supplied by
            the current stored-run API.
          </p>
          <dl className="details">
            <div>
              <dt>Central replenishment lead-time reference</dt>
              <dd>
                {suppliedValue(leadTime?.value ?? null)}
                {leadTime?.unit
                  ? ` ${parameterLabel(leadTime.unit).toLowerCase()}`
                  : ""}
              </dd>
            </div>
          </dl>
          {references.length ? (
            <details>
              <summary>
                Replenishment lead times and relevant assumptions
              </summary>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Parameter / notes</th>
                      <th>Value / unit</th>
                      <th>Scenario</th>
                      <th>Readiness / applied</th>
                      <th>Source / run binding</th>
                    </tr>
                  </thead>
                  <tbody>
                    {references.map((item) => {
                      const source = data!.sources.find(
                        (s) => s.id === item.sourceId,
                      );
                      return (
                        <tr key={item.id}>
                          <th>
                            {parameterLabel(item.parameter)}
                            <p>
                              {item.notes
                                ? parameterLabel(item.notes)
                                : "Notes not available"}
                            </p>
                          </th>
                          <td>
                            {suppliedValue(item.value)}
                            <small>
                              {item.unit
                                ? parameterLabel(item.unit)
                                : "Unit not available"}
                            </small>
                          </td>
                          <td>{item.scenario ?? "Shared reference"}</td>
                          <td>
                            {item.readiness}
                            <small>
                              Applied:{" "}
                              {item.applied == null
                                ? "Not supplied"
                                : item.applied
                                  ? "Yes"
                                  : "No"}
                            </small>
                          </td>
                          <td>
                            {source?.name || "Source not available"}
                            <small>
                              {source?.evidenceScope === "STORED_RUN"
                                ? "Stored-run evidence"
                                : source?.evidenceScope ===
                                    "CURRENT_CONFIGURATION"
                                  ? "Current configuration reference"
                                  : source?.evidenceScope ===
                                      "SUPPORTING_REFERENCE"
                                    ? "Supporting reference"
                                    : "Evidence scope not available"}
                            </small>
                            <small>
                              Run binding:{" "}
                              {source?.runBinding == null
                                ? "Not supplied"
                                : source.runBinding
                                  ? "Yes"
                                  : "No"}
                            </small>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </details>
          ) : (
            <p className="warning">
              Input and replenishment lead-time evidence is not available.
            </p>
          )}
        </>
      )}
      <div className="card-bottom">
        <Link className="text-link" to="/assumptions">
          Review Data &amp; Assumptions
        </Link>
      </div>
    </Card>
  );
}
