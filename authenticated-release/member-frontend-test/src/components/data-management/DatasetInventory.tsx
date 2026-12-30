import { datasetName, displayLabel, evidenceText } from "../../utils/displayLabels";
import { ResearchInputs } from "../ResearchInputs";
import { getRevisedHistoricalScenario } from "../../services/revisedHistory";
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
  const { comparison, portfolioForecast: forecast, researchAdvisory } = useAnalysisContext();
  const advisory = researchAdvisory.data;
  const modeled = useResource(() => getRevisedHistoricalScenario());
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
        "Source", "Input group", "Source status", "Notes", "Applies to"],
      data.assumptions.map((input) => [
        run.simulationRunId,
        displayLabel(input.parameter),
        input.scenario,
        typeof input.value === "object" && input.value !== null
          ? JSON.stringify(input.value)
          : typeof input.value === "string" ? displayLabel(input.value) : input.value,
        input.unit && displayLabel(input.unit),
        input.applied,
        csvAvailability(input.readiness),
        input.sourceId && displayLabel(input.sourceId),
        displayLabel(input.group),
        input.rawStatus && displayLabel(input.rawStatus),
        input.notes && evidenceText(input.notes),
        "Saved simulation only. The 476-product comparison uses separate inputs.",
      ]),
    );
  };
  const historical = useResource(() => analyticsService.get());
  const references = useResource(() => stagingFeaturesEnabled ? loadSourceReferences() : Promise.resolve([]));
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
      ["Reference", "Coverage", "Package ID", "Role", "SHA256", "Run binding"],
      groups.flatMap(group => (references.data ?? []).flatMap(pkg =>
        group.roles.filter(role => pkg.references[role]).map(role =>
          [group.name, group.scope, pkg.package_id, role, pkg.references[role], "Unverified"]))),
    );
  };
  const provenance = [
    ...(historical.data?.sources ?? []).map(source => [
      datasetName(source.name), source.periodFrom?.startsWith("2025-") ? "Observed sales" : "Historical sales reference", source.periodFrom, source.periodTo,
      source.sourceRecordCount, "source records", "Historical sales records", null,
    ]),
    ...(modeled.data?.years ?? []).map(year => [
      datasetName(modeled.data?.source_file ?? "Modeled Historical Data"), "Modeled from 2025 sales", year.year, year.year, year.record_count,
      "SKU-week records", "Revised historical scenario", null,
    ]),
    ...(advisory ? [
      ["Logistics simulation", "Modeled network comparison", 0,
        advisory.result.Scenario_Costs.CENTRALIZED[0].Simulation_Horizon_Days,
        advisory.products, "products (end day excluded)", advisory.advisory_id, advisory.input_tables_artifact],
      ["Sensitivity", "Estimates based on saved results", null, null,
        advisory.research_sensitivity?.one_at_a_time?.length, "individual cases",
        advisory.advisory_id, advisory.research_sensitivity_sha256],
    ] : []),
    ...(forecast.data?.provenance ? [[datasetName(forecast.data.provenance.artifact), "Forecast estimates",
      firstForecastWeek, lastForecastWeek, forecast.data.products, "products",
      forecast.data.provenance.packageId, forecast.data.provenance.sha256]] : []),
  ];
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
      <section className="management-references">
        <h3>Dataset coverage and sources</h3>
        <p>Read-only. Observed 2025 sales are separate from the revised 2021-2024 modeled scenario.
          Simulation costs are estimates. Input assumptions and stored run references have separate sources.</p>
        <div className="table-scroll"><table>
          <thead><tr><th>Dataset</th><th>Basis</th><th>Period</th><th>Coverage</th></tr></thead>
          <tbody>{provenance.map((row, index) => <tr key={index}>
            <th>{row[0]}</th><td>{row[1]}</td><td>{row[2]}{row[3] !== row[2] && <> to {row[3]}</>}</td>
            <td>{row[4] ?? "Unavailable"} {row[5]}</td>
          </tr>)}</tbody>
        </table></div>
        {(modeled.error || researchAdvisory.error) && <p>Some sources are unavailable. The list includes only available sources.</p>}
        <button className="secondary" disabled={!provenance.length || historical.loading || modeled.loading || researchAdvisory.loading || forecast.loading}
          onClick={() => downloadCsv("medtek-source-manifest.csv",
            ["Dataset", "Basis", "From", "To", "Count", "Unit", "Reference", "SHA256"], provenance)}>
          Export dataset list (CSV)
        </button>
        {stagingFeaturesEnabled && advisory && <ResearchInputs data={advisory} inventory />}
      </section>
      {forecast.data?.provenance && (
        <section className="management-references" aria-label="Forecast source and approval">
          <h3>Forecast source and approval</h3>
          <dl>
            <dt>Dataset</dt><dd>{datasetName(forecast.data.provenance.artifact)}</dd>
            <dt>Source checksum (SHA-256)</dt><dd>{forecast.data.provenance.sha256}</dd>
            <dt>Research selection</dt><dd>{displayLabel(forecast.data.provenance.researchSelection)}</dd>
            <dt>Company implementation approval</dt><dd>{displayLabel(forecast.data.provenance.companyImplementationApproval)}</dd>
            <dt>Scope</dt><dd>{displayLabel(forecast.data.provenance.scope)}</dd>
          </dl>
        </section>
      )}
      <section
        className="management-references"
        aria-labelledby={referencesHeadingId}
      >
        <h3 id={referencesHeadingId}>Additional source references</h3>
        {!stagingFeaturesEnabled ? (
          advisory ? <ResearchInputs data={advisory} inventory /> : (
            <>
              <p className="management-scope-note">{researchAdvisory.loading
                ? "Loading research source references…"
                : "Research source references are unavailable."}</p>
              {researchAdvisory.error && <button className="text-link" onClick={researchAdvisory.retry}>Retry research sources</button>}
            </>
          )
        ) : groups.length > 0 ? (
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
            These sources have not been verified for the saved simulation.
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
              Export simulation sources (CSV)
            </button>
          ))}
        {groups.length > 0 && (
          <button className="secondary" onClick={downloadPackageEvidenceCsv}>
            Export additional sources (CSV)
          </button>
        )}
      </div>
    </Card>
  );
}
