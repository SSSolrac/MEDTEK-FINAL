import { useId, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Link } from "react-router-dom";
import { Card } from "../ui";
import { analyticsService, assumptionsService } from "../../services/api";
import { useAnalysisContext, useResource } from "../../services/state";
import {
  downloadHistoricalEvidence,
  historicalCount,
} from "../../utils/historicalPresentation";
import { isAvailable } from "../../utils/format";
import { loadSourceReferences, referenceGroups } from "./sourceReferences";
import {
  stagingFeaturesEnabled,
  stagingUnavailableMessage,
} from "../../services/stagingAvailability";

export function DatasetInventory() {
  const { comparison, portfolioForecast: forecast } = useAnalysisContext();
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
  const downloadRunEvidence = () => {
    if (!run || !data || runEvidence.loading || runEvidence.error) return;
    const evidence = {
      evidenceType: "STORED_SIMULATION_INPUTS",
      storedRun: run,
      assumptions: data,
      simulationSettings: comparison?.settings ?? null,
      currentForecastSettings: {
        scope: "CURRENT_FORECAST_NOT_VERIFIED_AS_STORED_RUN_INPUTS",
        methodology: forecast.data?.methodology ?? null,
      },
    };
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(evidence, null, 2)], {
        type: "application/json",
      }),
    );
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `medtek-stored-simulation-${run.simulationRunId}-evidence.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const historical = useResource(() => analyticsService.get());
  const references = useResource(loadSourceReferences);
  const [expanded, setExpanded] = useState(false);
  const detailsId = useId();
  const sources = historical.data?.sources ?? [];
  const period = (from?: string | null, to?: string | null) =>
    from || to
      ? `${from ?? "Not supplied"} → ${to ?? "Not supplied"}`
      : "Period not supplied";
  const datesFrom = sources
    .flatMap((s) => (s.periodFrom ? [s.periodFrom] : []))
    .sort();
  const datesTo = sources
    .flatMap((s) => (s.periodTo ? [s.periodTo] : []))
    .sort();
  const sourceStatus = (count: number | null) =>
    count === 0
      ? "Empty"
      : isAvailable(count) && count > 0
        ? "Loaded"
        : "Availability not supplied";
  const loaded = sources.filter(
    (s) => sourceStatus(s.sourceRecordCount) === "Loaded",
  ).length;
  const historyStatus = !sources.length
    ? historical.loading
      ? "Loading…"
      : historical.error || !historical.data
        ? "Unavailable"
        : "No sources reported"
    : loaded === sources.length
      ? "Loaded"
      : sources.every((s) => s.sourceRecordCount === 0)
        ? "Empty"
        : loaded
          ? "Partial"
          : "Availability not supplied";
  const groups = referenceGroups
    .map((group) => ({
      ...group,
      entries: (references.data ?? []).flatMap((pkg) =>
        group.roles.flatMap((role) =>
          pkg.references[role]
            ? [{ role, hash: pkg.references[role], packageId: pkg.package_id }]
            : [],
        ),
      ),
    }))
    .filter((group) => group.entries.length);
  const downloadPackageEvidence = () => {
    if (!references.data?.length) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(references.data, null, 2)], {
        type: "application/json;charset=utf-8",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "medtek-package-evidence.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const firstYear = datesFrom[0]?.slice(0, 4);
  const lastYear = datesTo.at(-1)?.slice(0, 4);
  const historyLabel =
    firstYear && lastYear
      ? `Historical sales · ${firstYear === lastYear ? firstYear : `${firstYear}–${lastYear}`}`
      : "Historical sales";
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
          <tr><th scope="row">Active Sales Forecast</th>
            <td>{forecast.data ? `${forecast.data.products} products · ${forecast.data.horizon} weeks · ${forecast.data.filters.period}` : 'Coverage unavailable'}</td>
            <td>{forecast.loading ? 'Loading' : forecast.error ? 'Unavailable' : forecast.data?.provenance?.researchSelection ?? 'Selection unavailable'}</td>
          </tr>
          <tr>
            <th scope="row">
              {sources.length ? (
                <button
                  className="management-history-toggle"
                  aria-expanded={expanded}
                  aria-controls={detailsId}
                  onClick={() => setExpanded(!expanded)}
                >
                  {historyLabel}
                  <ChevronDown size={15} aria-hidden="true" />
                </button>
              ) : (
                "Historical sales"
              )}
            </th>
            <td>
              {sources.length ? (
                <>
                  {period(datesFrom[0], datesTo.at(-1))}
                  <small>
                    {sources.length} source files
                    {sources.some((s) => !s.periodFrom || !s.periodTo)
                      ? " · some periods not supplied"
                      : ""}
                  </small>
                </>
              ) : (
                "Coverage not supplied"
              )}
            </td>
            <td>
              {historyStatus}
              {historical.error && (
                <button className="text-link" onClick={historical.retry}>
                  Retry historical sources
                </button>
              )}
            </td>
          </tr>
          {expanded && sources.length > 0 && (
            <tr id={detailsId} className="management-history-detail">
              <td colSpan={3}>
                <ul
                  className="management-year-list"
                  aria-label="Historical source years"
                >
                  {sources.map((source, index) => {
                    const year =
                      source.periodFrom?.slice(0, 4) ??
                      source.periodTo?.slice(0, 4);
                    const endYear = source.periodTo?.slice(0, 4);
                    const yearLabel = year
                      ? endYear && endYear !== year
                        ? `${year}–${endYear}`
                        : year
                      : "Year not supplied";
                    const fullYear =
                      year &&
                      source.periodFrom === `${year}-01-01` &&
                      source.periodTo === `${year}-12-31`;
                    const missingMonths =
                      historical.data?.quality.missingMonths?.filter(
                        (month) => year && month.startsWith(year + "-"),
                      ) ?? [];
                    return (
                      <li key={`${source.name}-${index}`}>
                        <strong>{yearLabel}</strong>
                        <span>{source.name}</span>
                        <small>
                          {isAvailable(source.sourceRecordCount)
                            ? `${historicalCount(source.sourceRecordCount)} source records`
                            : "Source record count not supplied"}
                          {isAvailable(source.eligibleRecordCount)
                            ? ` · ${historicalCount(source.eligibleRecordCount)} eligible`
                            : ""}
                        </small>
                        {(!fullYear ||
                          missingMonths.length > 0 ||
                          sourceStatus(source.sourceRecordCount) !==
                            "Loaded") && (
                          <span className="management-year-exception">
                            {!fullYear
                              ? `${period(source.periodFrom, source.periodTo)} · full calendar-year coverage not established`
                              : ""}
                            {missingMonths.length
                              ? ` ${missingMonths.length} missing months: ${missingMonths.join(", ")}`
                              : ""}
                            {sourceStatus(source.sourceRecordCount) !== "Loaded"
                              ? ` · ${sourceStatus(source.sourceRecordCount)}`
                              : ""}
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </td>
            </tr>
          )}
          {groups.map((group) => (
            <tr key={group.name}>
              <th scope="row">{group.name}</th>
              <td>{group.scope}</td>
              <td>Saved reference</td>
            </tr>
          ))}
          {!groups.length && (
            <tr>
              <th scope="row">Simulation source references</th>
              <td>Scope not supplied</td>
              <td>
                {references.loading
                  ? "Loading…"
                  : references.error
                    ? stagingFeaturesEnabled
                      ? "Unavailable"
                      : stagingUnavailableMessage
                    : "No source references reported"}
                {references.error && stagingFeaturesEnabled && (
                  <button className="text-link" onClick={references.retry}>
                    Retry source references
                  </button>
                )}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <div className="management-review-actions">
        <Link to="/historical">Review historical sales</Link>
        <Link to="/forecast">Review sales forecast</Link>
        {run &&
          (runEvidence.error ? (
            <button className="secondary" onClick={runEvidence.retry}>
              Retry simulation evidence
            </button>
          ) : (
            <button
              className="secondary"
              onClick={downloadRunEvidence}
              disabled={runEvidence.loading || !data}
            >
              Download stored simulation evidence
            </button>
          ))}
        {historical.data && (
          <button
            className="secondary"
            onClick={() => downloadHistoricalEvidence(historical.data!)}
          >
            Download historical evidence
          </button>
        )}
        {!!references.data?.length && (
          <button className="secondary" onClick={downloadPackageEvidence}>
            Download package evidence
          </button>
        )}
      </div>
      <p className="management-scope-note">
        Reference input periods are not supplied. Saved references identify
        package inputs. Their use in the stored simulation is unverified.
      </p>
    </Card>
  );
}
