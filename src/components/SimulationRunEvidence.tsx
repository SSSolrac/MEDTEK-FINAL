import type { Comparison, Forecast } from "../types";
import { salesQuantity } from "./ui";
import { scenarios, simulationEvidenceText } from "../utils/logistics";
import { storedPeriod, storedSelectionWarning } from "../utils/storedRun";

export function SimulationRunEvidence({
  comparison,
  forecast,
}: {
  comparison: Comparison;
  forecast?: Forecast | null;
}) {
  const run = comparison.storedRun;
  const selectionWarning = storedSelectionWarning(forecast, run);
  return (
    <>
      <details className="card simulation-run-evidence">
        <summary>Simulation Run Evidence</summary>
        <p className="simulation-reference-note">
          Stored-run review only. Forecast filters do not modify or rerun stored
          results; both scenarios retain their recorded workload. Run readiness
          is separate from individual KPI readiness. New simulation execution is
          not connected.
        </p>
        <dl className="simulation-evidence-grid">
          <div>
            <dt>Simulation run ID</dt>
            <dd>{run?.simulationRunId ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast run</dt>
            <dd>{run?.forecastRunId ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Stored forecast period</dt>
            <dd>{storedPeriod(run)}</dd>
          </div>
          <div>
            <dt>Simulation horizon</dt>
            <dd>{salesQuantity(run?.horizonDays, " days")}</dd>
          </div>
          <div>
            <dt>Random seed</dt>
            <dd>{run?.seed ?? "Not supplied"}</dd>
          </div>

          <div>
            <dt>
              Product-level initial stock, reorder point &amp; order-up-to level
            </dt>
            <dd>Not supplied by the current stored-run API</dd>
          </div>
          <div>
            <dt>Replications</dt>
            <dd>{comparison.settings?.replications ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Stored raw run status</dt>
            <dd>{run?.rawStatus ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Workload hash</dt>
            <dd>{run?.workloadHash ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Created timestamp</dt>
            <dd>{run?.createdAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Started timestamp</dt>
            <dd>{run?.startedAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Completed timestamp</dt>
            <dd>{run?.completedAt ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast status</dt>
            <dd>{run?.linkedForecast?.status ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast input hash</dt>
            <dd>{run?.linkedForecast?.inputHash ?? "Not supplied"}</dd>
          </div>
        </dl>
        {selectionWarning && <p>{selectionWarning}</p>}
        {run?.scenarios?.map((scenario) => (
          <p key={scenario.scenarioResultId}>
            {scenario.scenario} · Result {scenario.scenarioResultId} ·{" "}
            {scenario.rawStatus ?? "Not supplied"}
          </p>
        ))}
      </details>
    </>
  );
}

export function KpiEvidenceSummary({ comparison }: { comparison: Comparison }) {
  return (
    <section className="card assumptions-kpi-evidence">
      <div className="card-heading">
        <h2>KPI Definitions &amp; Readiness</h2>
      </div>
      <div className="assumptions-kpi-grid">
        {comparison.kpis?.map((kpi) => (
          <article key={kpi.key}>
            <h3>{kpi.label}</h3>
            <span className="assumptions-caption">
              {kpi.unit} ·{" "}
              {kpi.direction === "lower"
                ? "Lower is better"
                : kpi.direction === "higher"
                  ? "Higher is better"
                  : "Target range required"}
            </span>
            <div className="assumptions-kpi-statuses">
              {scenarios.map((scenario) => (
                <div key={scenario}>
                  <span>{scenario}</span>
                  <span
                    className={`assumptions-status ${kpi.evidence?.[scenario]?.status === "READY" ? "available" : kpi.evidence?.[scenario]?.status === "PROVISIONAL" ? "provisional" : "unavailable"}`}
                  >
                    {kpi.evidence?.[scenario]?.status ?? "Not supplied"}
                  </span>
                </div>
              ))}
            </div>
          </article>
        ))}
      </div>
      {!comparison.kpis?.length && (
        <p className="muted">KPI evidence not supplied.</p>
      )}
      <details>
        <summary>Stored KPI definitions &amp; evidence</summary>
        {comparison.kpis?.map((kpi) => (
          <section key={kpi.key}>
            <h3>{kpi.label}</h3>
            <p>
              {kpi.direction === "lower"
                ? "Lower is better"
                : kpi.direction === "higher"
                  ? "Higher is better"
                  : "Approved target range required"}
            </p>
            {typeof kpi.benchmark === "number" &&
              Number.isFinite(kpi.benchmark) && (
                <p>
                  Approved target: {salesQuantity(kpi.benchmark)}
                  {typeof kpi.upper === "number" && Number.isFinite(kpi.upper)
                    ? `–${salesQuantity(kpi.upper)}`
                    : ""}{" "}
                  · {kpi.unit}
                </p>
              )}
            {scenarios.map((scenario) => {
              const evidence = kpi.evidence?.[scenario];
              return (
                <div key={scenario}>
                  <strong>{scenario}</strong>
                  <p>
                    Raw value:{" "}
                    {salesQuantity(
                      evidence
                        ? evidence.value
                        : scenario === "Centralized"
                          ? kpi.centralized
                          : kpi.decentralized,
                    )}{" "}
                    · {kpi.unit} · Status:{" "}
                    {evidence?.rawStatus ??
                      evidence?.status ??
                      kpi.status ??
                      "Not supplied"}
                  </p>
                  <p>
                    {simulationEvidenceText(
                      evidence?.calculationBasis ?? "Definition not available",
                    )}
                  </p>
                  <p>
                    {simulationEvidenceText(
                      evidence?.notes ?? "Notes not available",
                    )}
                  </p>
                </div>
              );
            })}
          </section>
        ))}
      </details>
    </section>
  );
}
