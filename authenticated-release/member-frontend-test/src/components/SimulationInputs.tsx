import { Link } from "react-router-dom";
import { assumptionsService } from "../services/api";
import { useResource } from "../services/state";
import type { Assumption } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarios, simulationEvidenceText } from "../utils/logistics";
import { State } from "./ui";

function suppliedValue(value: Assumption["value"]): string {
  if (value == null) return "Not available";
  if (typeof value === "number")
    return isAvailable(value) ? analyticalNumber(value) : "Not available";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object")
    return `${suppliedValue(value.min)}–${suppliedValue(value.max)}`;
  const policyLabels: Record<string, string> = {
    FORECAST_DRIVEN_IMPORT_COVERAGE: "Forecast-driven import coverage",
    MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE:
      "Monthly review, two-month target coverage",
  };
  return policyLabels[value] ?? (value || "Not available");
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
  return (
    <details className="card simulation-inputs">
      <summary>Simulation Inputs</summary>
      {resource.loading || resource.error ? (
        <State
          loading={resource.loading}
          error={resource.error}
          retry={resource.retry}
        />
      ) : (
        <>
          <div className="grid">
            {scenarios.map((scenario) => {
              const policy = references.find(
                (item) =>
                  item.scenario === scenario &&
                  item.id === `config:${scenario}:Inventory_Policy`,
              );
              // Only the existing explicitly named centralized setting is projected here.
              const replenishment =
                scenario === "Centralized"
                  ? references.find(
                      (item) =>
                        item.id ===
                        "register:Central_Replenishment_Lead_Time_Days",
                    )
                  : undefined;
              return (
                <section className="simulation-input-card" key={scenario}>
                  <h3>{scenario}</h3>
                  <dl>
                    <div>
                      <dt>Inventory policy reference</dt>
                      <dd>{suppliedValue(policy?.value ?? null)}</dd>
                    </div>
                    <div>
                      <dt>Replenishment lead-time reference</dt>
                      <dd>
                        {suppliedValue(replenishment?.value ?? null)}
                        {replenishment?.unit
                          ? ` ${simulationEvidenceText(replenishment.unit.replace(/_/g, " ")).toLowerCase()}`
                          : ""}
                      </dd>
                    </div>
                  </dl>
                </section>
              );
            })}
          </div>
        </>
      )}
      {runId != null && (
        <div className="card-bottom">
          <Link className="text-link" to="/data-management">
            Evidence Downloads
          </Link>
        </div>
      )}
    </details>
  );
}
