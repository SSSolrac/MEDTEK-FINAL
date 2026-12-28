import { displayLabel } from "../utils/displayLabels";
import type { Comparison, Forecast, StoredRunMetadata } from "../types";
import { storedPeriod, storedSelectionWarning } from "../utils/storedRun";
import { State } from "./ui";

export function StoredSimulationDetails({
  run,
}: {
  run?: StoredRunMetadata | null;
}) {
  if (!run) return <State empty="Stored-run metadata not supplied." />;
  return (
    <>
      <dl className="details">
        <div>
          <dt>Simulation run ID</dt>
          <dd>{run.simulationRunId}</dd>
        </div>
        <div>
          <dt>Linked forecast run ID</dt>
          <dd>{run.forecastRunId ?? "Not supplied"}</dd>
        </div>
        <div>
          <dt>Simulation status</dt>
          <dd>
            {displayLabel(run.status)}{run.rawStatus && run.rawStatus !== run.status && ` · ${displayLabel(run.rawStatus)}`}
          </dd>
        </div>
        <div>
          <dt>Linked forecast period</dt>
          <dd>{storedPeriod(run)}</dd>
        </div>
        <div>
          <dt>Random seed</dt>
          <dd>{run.seed ?? "Not supplied"}</dd>
        </div>
      </dl>
      <details>
        <summary>Run audit details</summary>
        <dl className="details">
          <div>
            <dt>Simulation horizon</dt>
            <dd>
              {run.horizonDays === null
                ? "Not supplied"
                : `${run.horizonDays} days`}
            </dd>
          </div>
          <div>
            <dt>Workload hash</dt>
            <dd style={{ overflowWrap: "anywhere" }}>
              {run.workloadHash ?? "Not supplied"}
            </dd>
          </div>
          <div>
            <dt>Created timestamp</dt>
            <dd>{run.createdAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Started timestamp</dt>
            <dd>{run.startedAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Completed timestamp</dt>
            <dd>{run.completedAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast status</dt>
            <dd>{run.linkedForecast?.status ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast input hash</dt>
            <dd style={{ overflowWrap: "anywhere" }}>
              {run.linkedForecast?.inputHash ?? "Not supplied"}
            </dd>
          </div>
        </dl>
        <p className="muted">
          Run completion and individual KPI/cost readiness are reported
          separately.
        </p>
      </details>
    </>
  );
}

export function StoredSelectionWarning({
  forecast,
  run,
}: {
  forecast?: Forecast | null;
  run?: StoredRunMetadata | null;
}) {
  const warning = storedSelectionWarning(forecast, run);
  return warning ? <p className="warning">{warning}</p> : null;
}

export function CostReadinessDetails({
  comparison,
  showNotes = true,
}: {
  comparison: Comparison;
  showNotes?: boolean;
}) {
  return (
    <details className="card">
      <summary>Stored cost readiness and blockers</summary>
      {!comparison.costEvidence?.length ? (
        <p className="muted">Cost readiness evidence not supplied.</p>
      ) : (
        comparison.costEvidence.map((scenario) => (
          <section key={scenario.scenario}>
            <h3>{scenario.scenario}</h3>
            {scenario.costs.map((cost) => (
              <details key={cost.code}>
                <summary>
                  {cost.name} · {cost.status}
                </summary>
                <dl className="details">
                  <div>
                    <dt>Stored status</dt>
                    <dd>{displayLabel(cost.rawStatus ?? "Not supplied")}</dd>
                  </div>
                  <div>
                    <dt>Provisional flag</dt>
                    <dd>
                      {cost.provisional === null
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
                {showNotes && (
                  <>
                    <p>
                      <strong>Blockers: </strong>
                      {cost.blockerMessage ?? "Not supplied"}
                    </p>
                    <p>
                      <strong>Stored notes: </strong>
                      {cost.notes ?? "Not supplied"}
                    </p>
                  </>
                )}
              </details>
            ))}
          </section>
        ))
      )}
    </details>
  );
}
