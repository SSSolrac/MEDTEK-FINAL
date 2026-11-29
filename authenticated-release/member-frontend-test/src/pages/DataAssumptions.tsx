import { useState } from "react";
import { Link } from "react-router-dom";
import "../styles/data-assumptions.css";
import {
  Card,
  NoResults,
  PageHeader,
  State,
  salesQuantity,
} from "../components/ui";
import { storedPeriod } from "../utils/storedRun";
import { assumptionsService } from "../services/api";
import { useAnalysisContext, useResource } from "../services/state";
import { simulationEvidenceText } from "../utils/logistics";
import type {
  Assumption,
  AssumptionsData,
  Comparison,
  Forecast,
} from "../types";

function displayValue(value: Assumption["value"]): string {
  if (value === null || value === undefined) return "Unavailable";
  if (typeof value === "number")
    return Number.isFinite(value)
      ? value.toLocaleString("en-PH", { maximumFractionDigits: 8 })
      : "Not supplied";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object")
    return `${value.min ?? "Not supplied"}–${value.max ?? "Not supplied"}`;
  return simulationEvidenceText(String(value));
}
function Dashboard({
  comparison,
  forecast,
  data,
}: {
  comparison: Comparison | null;
  forecast?: Forecast | null;
  data: AssumptionsData | null;
}) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const run = comparison?.storedRun,
    method = forecast?.methodology;
  const sourceIsStored = (sourceId: string) =>
    data?.sources.some(
      (source) =>
        source.id === sourceId &&
        source.evidenceScope === "STORED_RUN" &&
        source.runBinding === true &&
        source.availability === "AVAILABLE",
    );
  const allocation = data?.assumptions.find(
    (item) =>
      item.id === "regional-allocation" &&
      item.group === "METHODOLOGY" &&
      item.readiness === "READY" &&
      typeof item.value === "string" &&
      /historical.*share.*allocation/i.test(item.value) &&
      sourceIsStored(item.sourceId),
  );
  const verifiedForecastInput = Boolean(
    run?.workloadHash &&
    run.forecastRunId != null &&
    data?.context.forecastRunId === run.forecastRunId &&
    run.linkedForecast?.forecastRunId === run.forecastRunId &&
    allocation,
  );
  const verifiedPolicy = data?.assumptions.find(
    (item) =>
      item.scenario === "Decentralized" &&
      item.group === "NETWORK_CONFIGURATION" &&
      (item.id === "config:Decentralized:Inventory_Policy" ||
        item.parameter.toLowerCase() === "inventory/replenishment policy") &&
      item.readiness === "READY" &&
      item.applied === true &&
      typeof item.value === "string" &&
      item.value.trim().length > 0 &&
      sourceIsStored(item.sourceId),
  );
  const policyNames: Record<string, string> = {
    WEEKLY: "Weekly",
    FORECAST_DRIVEN_IMPORT_COVERAGE: "Forecast-driven import coverage",
    MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE:
      "Monthly review, two-month target coverage",
  };
  const replications = comparison?.settings?.replications;
  const hasReplications =
    typeof replications === "number" && Number.isFinite(replications);
  const sourceNames: Record<string, string> = {
    "stored-run": "Stored simulation metadata",
    "linked-forecast": "Linked sales forecast & allocations",
    "assumption-register": "Assumption register",
    "lead-times": "Lead-time rules",
    "scenario-config": "Scenario configuration",
    "hub-map": "Regional hub assignments",
    "inventory-policy": "Inventory policy",
    "stored-costs": "Stored logistics cost evidence",
    "stored-resource": "Modeled capacity evidence",
    "assumption-register-supporting": "Assumption register",
    "lead-times-supporting": "Lead-time rules",
  };
  const sourceName = (id: string) =>
    sourceNames[id] ??
    data?.sources.find((source) => source.id === id)?.name ??
    id;
  const basis = (id: string) => {
    const source = data?.sources.find((source) => source.id === id);
    return sourceIsStored(id)
      ? "Verified for this run"
      : source?.evidenceScope === "CURRENT_CONFIGURATION"
        ? "Current configuration"
        : source?.evidenceScope === "SUPPORTING_REFERENCE"
          ? "Supporting reference"
          : "Run verification not supplied";
  };
  const technical = (item: Assumption) =>
    /hash|fingerprint|timestamp|seed/i.test(item.parameter) ||
    (typeof item.value === "string" && /^[a-f0-9]{40,}$/i.test(item.value));
  const groups = [
    ["STORED_RUN_PARAMETERS", "Stored run parameters"],
    ["METHODOLOGY", "Forecasting & allocation"],
    ["NETWORK_CONFIGURATION", "Network configuration"],
    ["COST_READINESS", "Cost inputs & readiness"],
    ["UNRESOLVED_INPUTS", "Inputs requiring review"],
  ];
  const status = (item: Assumption) =>
    item.rawStatus?.includes("NOT_APPLICABLE")
      ? "Not applicable"
      : item.applied === false
        ? "Not applied"
        : item.readiness === "PROVISIONAL"
          ? "Provisional"
          : item.readiness === "READY"
            ? "Available"
            : "Unavailable";
  const storedMethod = data?.assumptions.find(
    (item) =>
      item.group === "METHODOLOGY" &&
      /forecast methodology/i.test(item.parameter) &&
      item.value != null &&
      ["READY", "PROVISIONAL"].includes(item.readiness) &&
      sourceIsStored(item.sourceId),
  );
  const storedFrequency = data?.assumptions.find(
    (item) =>
      item.group === "METHODOLOGY" &&
      /forecast frequency/i.test(item.parameter) &&
      item.value != null &&
      ["READY", "PROVISIONAL"].includes(item.readiness) &&
      sourceIsStored(item.sourceId),
  );
  const summaryValue = (item?: Assumption) =>
    item
      ? `${policyNames[String(item.value)] ?? displayValue(item.value)}${item.unit ? ` ${item.unit}` : ""}${item.readiness === "PROVISIONAL" ? " · Provisional" : ""}`
      : "Unavailable";
  const canDownload = Boolean(
    data && run && data.context.simulationRunId === run.simulationRunId,
  );
  const downloadEvidence = () => {
    if (!data || !run || !canDownload) return;
    // Export this page's loaded stored-run evidence, never the separate research advisory.
    const evidence = {
      evidenceType: "STORED_SIMULATION_INPUTS",
      storedRun: run,
      assumptions: data,
      simulationSettings: comparison?.settings ?? null,
      currentForecastSettings: {
        scope: "CURRENT_FORECAST_NOT_VERIFIED_AS_STORED_RUN_INPUTS",
        methodology: method ?? null,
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
  return (
    <div className="assumptions-dashboard">
      <Card className="assumptions-context">
        <h2 className="assumptions-context-title">Stored simulation</h2>
        <dl>
          <div>
            <dt>Forecast period</dt>
            <dd>{storedPeriod(run)}</dd>
          </div>
          <div>
            <dt>Simulation horizon</dt>
            <dd>{salesQuantity(run?.horizonDays, " days")}</dd>
          </div>
          <div>
            <dt>Workload scope</dt>
            <dd>
              {verifiedForecastInput
                ? "Forecasted Sales Allocation"
                : "Recorded workload · scope not verified"}
            </dd>
          </div>
          {hasReplications && (
            <div>
              <dt>Replications</dt>
              <dd>{replications}</dd>
            </div>
          )}
        </dl>
        <dl className="assumptions-summary-rows">
          <div>
            <dt>Forecast method</dt>
            <dd>{summaryValue(storedMethod)}</dd>
          </div>
          <div>
            <dt>Forecast frequency</dt>
            <dd>{summaryValue(storedFrequency)}</dd>
          </div>
          <div>
            <dt>Regional allocation basis</dt>
            <dd>
              {verifiedForecastInput
                ? summaryValue(allocation)
                : "Unavailable · stored workload linkage not verified"}
            </dd>
          </div>
        </dl>
        <p className="assumptions-cost-status">
          {!data?.costEvidence
            ? "Final logistics cost evidence unavailable."
            : data.costEvidence.status === "READY"
              ? "Stored logistics cost evidence is available. Source verification does not establish company approval."
              : data.costEvidence.status === "PROVISIONAL"
                ? "Final logistics cost is provisional for this stored run; cost inputs still need review."
                : "Final logistics cost unavailable for this stored run. Some cost inputs still need review."}
        </p>
        <button
          className="secondary assumptions-download"
          disabled={!canDownload}
          onClick={downloadEvidence}
        >
          Download run evidence
        </button>
        <p className="assumptions-note">
          Inputs for the stored simulation, separate from the research
          evaluation shown on Simulation.
        </p>
      </Card>
      <details className="card assumptions-register">
        <summary>All assumptions &amp; sources</summary>
        <div className="assumptions-section-links">
          <Link to="/models">View Distribution Models</Link>
          <Link to="/simulation">View Simulation</Link>
        </div>
        <Card title="Assumptions & inputs" className="assumptions-main-table">
          <div className="assumptions-lookup">
            <label>
              Find an input
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search assumptions, scenarios or sources"
              />
            </label>
            <label>
              Category
              <select
                aria-label="Category"
                value={category}
                onChange={(event) => setCategory(event.target.value)}
              >
                <option value="all">All categories</option>
                {groups.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <p className="assumptions-note">
            Verified for this run identifies the source, not approval.
            Provisional cost components are not a final total. Capacity inputs
            describe modeled capacity. Exact identifiers and full review notes
            are in the evidence download.
          </p>
          <p className="assumptions-note">
            Current forecast settings · not verified as stored-run inputs
          </p>
          <div className="assumptions-training">
            <span>
              Initial training window{" "}
              <strong>
                {salesQuantity(method?.initialTrainingWeeks, " weeks")}
              </strong>
            </span>
            <span>
              Validation horizon{" "}
              <strong>
                {salesQuantity(method?.validationHorizonWeeks, " weeks")}
              </strong>
            </span>
          </div>
          {verifiedPolicy && typeof verifiedPolicy.value === "string" && (
            <p>
              Inventory Replenishment:{" "}
              {policyNames[verifiedPolicy.value] ??
                verifiedPolicy.value.replaceAll("_", " ")}
            </p>
          )}
          {groups
            .filter(([group]) => category === "all" || category === group)
            .map(([group, label]) => {
              const items =
                data?.assumptions.filter(
                  (item) =>
                    item.group === group &&
                    !technical(item) &&
                    (!query.trim() ||
                      [
                        item.parameter,
                        displayValue(item.value),
                        item.scenario,
                        sourceName(item.sourceId),
                        item.notes,
                      ]
                        .join(" ")
                        .toLowerCase()
                        .includes(query.trim().toLowerCase())),
                ) ?? [];
              const commonSource =
                items.length &&
                items.every((item) => item.sourceId === items[0].sourceId)
                  ? items[0].sourceId
                  : null;
              return (
                <section className="assumptions-group" key={group}>
                  <h3>{label}</h3>
                  {commonSource && (
                    <p className="assumptions-note">
                      {sourceName(commonSource)} · {basis(commonSource)}
                    </p>
                  )}
                  <table>
                    <thead>
                      <tr>
                        <th>Assumption</th>
                        <th className="assumptions-value">Value</th>
                        <th>Unit or basis</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item) => (
                        <tr key={item.id}>
                          <th scope="row">
                            {sourceNames[item.sourceId] &&
                            item.parameter.endsWith(".csv")
                              ? sourceName(item.sourceId)
                              : item.parameter}
                            <small>
                              {item.scenario
                                ? `${item.scenario}${status(item) !== "Available" ? " · " : ""}`
                                : ""}
                              {status(item) !== "Available" ? status(item) : ""}
                            </small>
                            {/proxy/i.test(item.notes ?? "") && (
                              <small>
                                Modeled proxy · not an observed company input
                              </small>
                            )}
                          </th>
                          <td
                            className={`assumptions-value${typeof item.value === "number" || (item.value !== null && typeof item.value === "object") ? " is-numeric" : " is-text"}`}
                            title={JSON.stringify(item.value)}
                          >
                            {typeof item.value === "string"
                              ? (policyNames[item.value] ??
                                displayValue(item.value))
                              : displayValue(item.value)}
                          </td>
                          <td>
                            {item.unit && <strong>{item.unit}</strong>}
                            {!commonSource && (
                              <span>
                                {sourceName(item.sourceId)} ·{" "}
                                {basis(item.sourceId)}
                              </span>
                            )}
                            {item.notes && !/fallback/i.test(item.notes) && (
                              <details className="assumptions-row-note">
                                <summary>Details</summary>
                                <p>{simulationEvidenceText(item.notes)}</p>
                              </details>
                            )}
                          </td>
                        </tr>
                      ))}
                      {!items.length && (
                        <tr>
                          <td colSpan={3}>
                            {query.trim()
                              ? "No matching inputs in this category"
                              : "No inputs supplied for this category"}
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </section>
              );
            })}
        </Card>
        <Card title="Data sources" className="assumptions-sources">
          <p className="assumptions-note">
            Current configuration and supporting references are not verified
            inputs for this run. These sources do not establish inputs for a
            separate research evaluation.
          </p>
          <table>
            <thead>
              <tr>
                <th>Source</th>
                <th>Availability</th>
                <th>Verification</th>
              </tr>
            </thead>
            <tbody>
              {data?.sources.map((source) => (
                <tr key={source.id}>
                  <th scope="row">{sourceName(source.id)}</th>
                  <td>
                    {source.availability === "AVAILABLE"
                      ? "Available"
                      : source.availability === "UNAVAILABLE"
                        ? "Unavailable"
                        : (source.availability ?? "Not supplied")}
                  </td>
                  <td>{basis(source.id)}</td>
                </tr>
              ))}
              {!data?.sources.length && (
                <tr>
                  <td colSpan={3}>Source evidence not supplied</td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>
        <Card title="Network input scope">
          {(["Centralized", "Decentralized"] as const).map((scenario) => {
            const network = data?.networks.find(
              (item) => item.scenario === scenario,
            );
            return (
              <div className="assumptions-network" key={scenario}>
                <strong>{scenario}</strong>
                <span>
                  {network?.hubs.length
                    ? network.hubs.join(", ")
                    : "Hubs not supplied"}
                </span>
                <span>
                  {network
                    ? network.runBinding === true &&
                      network.evidenceScope === "STORED_RUN"
                      ? "Verified for this run"
                      : network.evidenceScope === "CURRENT_CONFIGURATION"
                        ? "Current configuration"
                        : "Supporting reference"
                    : "Network evidence not supplied"}
                </span>
              </div>
            );
          })}
          <p className="assumptions-note">
            Regional allocations and fallback hubs are available in Distribution
            Models.
          </p>
        </Card>
      </details>
    </div>
  );
}
export default function DataAssumptions() {
  const {
    comparison,
    comparisonLoading,
    comparisonError,
    retryComparison,
    forecast,
  } = useAnalysisContext();
  const runId = comparison?.storedRun?.simulationRunId;
  const resource = useResource(
    () =>
      runId != null ? assumptionsService.get(runId) : Promise.resolve(null),
    [runId],
  );
  const data =
    resource.data?.context.simulationRunId === runId
      ? (resource.data ?? null)
      : null;
  const referenceState =
    comparisonLoading || comparisonError ? (
      <State
        loading={comparisonLoading}
        error={comparisonError}
        retry={retryComparison}
      />
    ) : runId == null ? (
      <NoResults />
    ) : resource.loading || resource.error || !data ? (
      <State
        loading={resource.loading}
        error={resource.error}
        retry={resource.retry}
        empty="No assumption evidence supplied"
      />
    ) : null;
  return (
    <div className="assumptions-page data-assumptions-page">
      <PageHeader eyebrow="" title="Data & Assumptions" />
      <Dashboard
        comparison={comparison}
        forecast={forecast?.data}
        data={data}
      />
      {referenceState}
    </div>
  );
}
