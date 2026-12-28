import { useId } from "react";
import { Card } from "../ui";
import { analyticsService, assumptionsService } from "../../services/api";
import { useAnalysisContext, useResource } from "../../services/state";
import { historicalMonthRange } from "../../utils/historicalPresentation";
import { isAvailable } from "../../utils/format";
import { loadSourceReferences, referenceGroups } from "./sourceReferences";
import { csvAvailability, downloadCsv } from "../../utils/csv";
import { stagingFeaturesEnabled } from "../../services/stagingAvailability";

export function DatasetInventory() {
  const { comparison, portfolioForecast: forecast } = useAnalysisContext();
  const forecastPeriods = forecast.data?.series
    ?.filter((point) => isAvailable(point.forecast))
    .map((point) => point.period)
    .sort();
  const firstForecastWeek = forecastPeriods?.[0];
  const lastForecastWeek = forecastPeriods?.at(-1);
  const forecastCoverage =
    firstForecastWeek && lastForecastWeek
      ? historicalMonthRange(firstForecastWeek, lastForecastWeek)
      : forecast.data?.filters.period;
  const run = comparison?.storedRun;
  const runId = run?.simulationRunId;
  const runEvidence = useResource(
    () =>
      runId == null ? Promise.resolve(null) : assumptionsService.get(runId),
    [runId],
  );
  const data =
    runEvidence.data?.context.simulationRunId === runId
      ? runEvidence.data
      : null;
  const downloadRunEvidenceCsv = () => {
    if (!run || !data || runEvidence.loading || runEvidence.error) return;
    downloadCsv(
      `medtek-stored-simulation-${run.simulationRunId}-evidence.csv`,
      ["Run context", "Input", "Scenario", "Value", "Unit", "Applied", "Readiness",
        "Source ID", "Evidence group", "Source status", "Notes"],
      data.assumptions.map((input) => [
        run.simulationRunId,
        input.parameter,
        input.scenario,
        typeof input.value === "object" && input.value !== null
          ? JSON.stringify(input.value)
          : input.value,
        input.unit,
        input.applied,
        csvAvailability(input.readiness),
        input.sourceId,
        input.group,
        input.rawStatus,
        input.notes,
      ]),
    );
  };
  const historical = useResource(() => analyticsService.get());
  const references = useResource(loadSourceReferences);
  const referencesHeadingId = useId();
  const coverage = historical.data?.quality.coveredPeriod;
  const monthlyAvailability = historical.data?.availability.monthly;
  const historyStatus = historical.loading
    ? "Loading…"
    : monthlyAvailability?.status === "READY"
      ? "Available"
      : monthlyAvailability?.status === "PROVISIONAL"
        ? "Partial coverage"
        : "Unavailable";
  const groups = referenceGroups.filter((group) =>
    references.data?.some((pkg) =>
      group.roles.some((role) => pkg.references[role]),
    ),
  );
  const downloadPackageEvidenceCsv = () => {
    downloadCsv(
      "medtek-package-evidence.csv",
      ["Reference", "Coverage"],
      groups.map((group) => [group.name, group.scope]),
    );
  };
  return (
    <Card title="Source datasets" className="management-datasets">
      <table>
        <thead>
          <tr>
            <th>Dataset</th>
            <th>Coverage</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Active Sales Forecast</th>
            <td>
              {forecast.data
                ? `${forecast.data.products} products · ${forecast.data.horizon} weeks · ${forecastCoverage}`
                : forecast.loading
                  ? "Loading…"
                  : "Coverage unavailable"}
            </td>
            <td>
              {forecast.loading
                ? "Loading"
                : forecast.error
                  ? "Unavailable"
                  : forecast.data
                    ? "Available"
                    : "Unavailable"}
              {forecast.error && (
                <button className="text-link" onClick={forecast.retry}>
                  Retry forecast
                </button>
              )}
            </td>
          </tr>
          <tr>
            <th scope="row">Historical sales</th>
            <td>
              {coverage
                ? historicalMonthRange(coverage.from, coverage.to)
                : historical.loading
                  ? "Loading…"
                  : "Coverage not supplied"}
              {coverage &&
                isAvailable(historical.data?.quality.coveredMonths) && (
                  <small>
                    {historical.data.quality.coveredMonths} /{" "}
                    {historical.data.quality.expectedMonths} months covered
                  </small>
                )}
            </td>
            <td>
              {historyStatus}
              {monthlyAvailability?.reason && (
                <small>{monthlyAvailability.reason}</small>
              )}
              {historical.error && (
                <button className="text-link" onClick={historical.retry}>
                  Retry historical sources
                </button>
              )}
            </td>
          </tr>
        </tbody>
      </table>
      {forecast.data?.provenance && (
        <section className="management-references" aria-label="Forecast source provenance">
          <h3>Forecast source provenance</h3>
          <dl>
            <dt>Artifact</dt><dd>{forecast.data.provenance.artifact}</dd>
            <dt>SHA256</dt><dd>{forecast.data.provenance.sha256}</dd>
            <dt>Research selection</dt><dd>{forecast.data.provenance.researchSelection}</dd>
            <dt>Company implementation approval</dt><dd>{forecast.data.provenance.companyImplementationApproval}</dd>
            <dt>Scope</dt><dd>{forecast.data.provenance.scope}</dd>
          </dl>
        </section>
      )}
      <section
        className="management-references"
        aria-labelledby={referencesHeadingId}
      >
        <h3 id={referencesHeadingId}>Simulation Source References</h3>
        {groups.length > 0 ? (
          <table aria-labelledby={referencesHeadingId}>
            <thead>
              <tr>
                <th>Reference</th>
                <th>Coverage</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((group) => (
                <tr key={group.name}>
                  <th scope="row">{group.name}</th>
                  <td>{group.scope}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="management-scope-note">
            {references.loading
              ? "Loading…"
              : references.error
                ? stagingFeaturesEnabled
                  ? "Source references unavailable"
                  : "Source references are pending review."
                : "No source references reported"}
          </p>
        )}
        {references.error && stagingFeaturesEnabled && (
          <button className="text-link" onClick={references.retry}>
            Retry source references
          </button>
        )}
        {groups.length > 0 && (
          <p className="management-scope-note">
            Use of these references in the stored simulation is unverified.
          </p>
        )}
      </section>
      <div className="management-review-actions">
        {run &&
          (runEvidence.error ? (
            <button className="secondary" onClick={runEvidence.retry}>
              Retry simulation evidence
            </button>
          ) : (
            <button
              className="secondary"
              onClick={downloadRunEvidenceCsv}
              disabled={runEvidence.loading || !data}
            >
              Export simulation evidence references (CSV)
            </button>
          ))}
        {groups.length > 0 && (
          <button className="secondary" onClick={downloadPackageEvidenceCsv}>
            Export package evidence (CSV)
          </button>
        )}
      </div>
    </Card>
  );
}
