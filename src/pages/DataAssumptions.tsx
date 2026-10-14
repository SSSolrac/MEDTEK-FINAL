import { Card, NoResults, PageHeader, State } from "../components/ui";
import { assumptionsService } from "../services/api";
import { useAnalysisContext, useResource } from "../services/state";
import { simulationEvidenceText } from "../utils/logistics";
import type {
  Assumption,
  AssumptionGroup,
  AssumptionsData,
  DataSource,
} from "../types";

const scopeLabels = {
  STORED_RUN: "Stored-run metadata / evidence",
  CURRENT_CONFIGURATION: "Current configuration reference",
  SUPPORTING_REFERENCE: "Supporting reference",
};
const groups: [AssumptionGroup, string][] = [
  ["STORED_RUN_PARAMETERS", "Stored run parameters"],
  ["NETWORK_CONFIGURATION", "Network/configuration assumptions"],
  ["METHODOLOGY", "Forecast/simulation methodology assumptions"],
  ["COST_READINESS", "Cost assumptions/readiness"],
  ["UNRESOLVED_INPUTS", "Unresolved inputs"],
];

function displayValue(value: Assumption["value"]): string {
  if (value === null || value === undefined) return "Not supplied";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object")
    return `${value.min ?? "Not supplied"}–${value.max ?? "Not supplied"}`;
  return simulationEvidenceText(String(value));
}
function SourceScope({
  source,
  compact = false,
}: {
  source?: DataSource;
  compact?: boolean;
}) {
  if (compact && source) {
    return (
      <div className="source-reference">
        <a href={`#source-${encodeURIComponent(source.id)}`}>{source.name}</a>
        <span className="evidence-status">
          {source.evidenceScope
            ? scopeLabels[source.evidenceScope]
            : "Scope not supplied"}
        </span>
        <span>
          Run binding:{" "}
          {source.runBinding === true
            ? "Yes"
            : source.runBinding === false
              ? "No"
              : "Not supplied"}
        </span>
      </div>
    );
  }
  return (
    <>
      <div>{source?.name ?? "Source not supplied"}</div>
      <strong>
        {source?.evidenceScope
          ? scopeLabels[source.evidenceScope]
          : "Evidence scope not supplied"}
      </strong>
      <div>
        Run binding:{" "}
        {source?.runBinding === true
          ? "Yes — stored database evidence"
          : source?.runBinding === false
            ? "No — not proven historical run input"
            : "Not supplied"}
      </div>
    </>
  );
}
function EvidenceTable({
  assumptions,
  sources,
}: {
  assumptions: Assumption[];
  sources: DataSource[];
}) {
  if (!assumptions.length) return <p>Not supplied</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {[
              "Parameter / notes",
              "Value / unit",
              "Scenario",
              "Evidence scope",
              "Readiness",
              "Applied",
            ].map((heading) => (
              <th key={heading}>{heading}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {assumptions.map((assumption) => (
            <tr key={assumption.id}>
              <th>
                {simulationEvidenceText(assumption.parameter)}
                {assumption.rawStatus?.includes("PROXY") ||
                assumption.id.startsWith("policy:") ||
                sources.find((source) => source.id === assumption.sourceId)
                  ?.evidenceScope === "SUPPORTING_REFERENCE" ? (
                  <p>
                    {simulationEvidenceText(assumption.notes ?? "Not supplied")}
                  </p>
                ) : (
                  <details>
                    <summary>Evidence notes</summary>
                    <p>
                      {simulationEvidenceText(
                        assumption.notes ?? "Not supplied",
                      )}
                    </p>
                  </details>
                )}
              </th>
              <td>
                {displayValue(assumption.value)}
                <div>
                  {simulationEvidenceText(
                    assumption.unit ?? "Unit not supplied",
                  )}
                </div>
              </td>
              <td>{assumption.scenario ?? "Scenario not supplied"}</td>
              <td>
                <SourceScope
                  compact
                  source={sources.find(
                    (source) => source.id === assumption.sourceId,
                  )}
                />
              </td>
              <td>
                <span className="evidence-status">
                  <strong>{assumption.readiness}</strong>
                </span>
                <details>
                  <summary>Stored status</summary>
                  Stored/reference status:{" "}
                  {assumption.rawStatus ?? "Not supplied"}
                </details>
              </td>
              <td>
                {assumption.applied === null
                  ? "Not supplied"
                  : assumption.applied
                    ? "Yes — in referenced configuration"
                    : "No — unapplied"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Evidence({ data }: { data: AssumptionsData }) {
  return (
    <>
      <p className="warning">
        Current configuration and supporting files are not proven historical
        inputs for this stored run. Artifact availability does not equal client
        approval. READY describes supplied evidence/reference readiness; it does
        not approve a business target or finalize costs.
      </p>
      <Card title="Evidence sources">
        <p>
          Simulation run {data.context.simulationRunId} · Linked forecast run{" "}
          {data.context.forecastRunId ?? "Not supplied"}
        </p>
        <div className="sources">
          {data.sources.map((source) => (
            <div key={source.id} id={`source-${encodeURIComponent(source.id)}`}>
              <SourceScope source={source} />
              <p>Availability: {source.availability ?? "Not supplied"}</p>
            </div>
          ))}
        </div>
      </Card>
      {groups.map(([group, title]) => (
        <Card key={group} title={title} resultType="Assumption">
          {group === "NETWORK_CONFIGURATION" &&
            data.networks.map((network) => (
              <section key={network.scenario}>
                <h3>{network.scenario}</h3>
                <SourceScope
                  compact
                  source={data.sources.find(
                    (source) => source.id === network.sourceId,
                  )}
                />
                <p>
                  DSS configuration:{" "}
                  <span>
                    {network.scenario === "Centralized"
                      ? "Supplier → Manila → Customer"
                      : "Supplier → Manila → Regional Hub → Customer"}
                  </span>
                </p>
                {!network.flow && <p>Network flow evidence not available</p>}
                <p>
                  Hubs:{" "}
                  {network.hubs.length
                    ? network.hubs.join(", ")
                    : "Not supplied"}
                </p>
                {network.fallbackRules.map((rule, index) => (
                  <p key={index}>{simulationEvidenceText(rule)}</p>
                ))}
                <details>
                  <summary>Current hub mappings</summary>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Region</th>
                          <th>Hub</th>
                          <th>Share</th>
                          <th>Fallback</th>
                          <th>Evidence scope</th>
                        </tr>
                      </thead>
                      <tbody>
                        {network.mappings.map((mapping, index) => (
                          <tr key={index}>
                            <td>{mapping.region ?? "Not supplied"}</td>
                            <td>{mapping.hub ?? "Not supplied"}</td>
                            <td>{mapping.share ?? "Not supplied"}</td>
                            <td>{mapping.fallbackHub ?? "Not supplied"}</td>
                            <td>
                              <SourceScope
                                compact
                                source={data.sources.find(
                                  (source) => source.id === mapping.sourceId,
                                )}
                              />
                              <div>{mapping.rawStatus ?? "Not supplied"}</div>
                              <p>
                                {simulationEvidenceText(
                                  mapping.notes ?? "Not supplied",
                                )}
                              </p>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              </section>
            ))}
          {group === "COST_READINESS" && (
            <>
              <p>
                Total Logistics Cost readiness:{" "}
                <strong>{data.costEvidence.status}</strong>
              </p>
              {data.costEvidence.blockers.length ? (
                data.costEvidence.blockers.map((blocker, index) => (
                  <p key={index}>
                    <strong>
                      {blocker.scenario ?? "Scenario not supplied"} stored TLC
                      blockers:{" "}
                    </strong>
                    {blocker.text}
                  </p>
                ))
              ) : (
                <p>Stored cost blockers not supplied.</p>
              )}
              <details>
                <summary>Stored cost notes</summary>
                {data.costEvidence.notes.map((note, index) => (
                  <p key={index}>
                    {note.scenario ?? "Scenario not supplied"}: {note.text}
                  </p>
                ))}
              </details>
            </>
          )}
          <EvidenceTable
            assumptions={data.assumptions.filter(
              (assumption) => assumption.group === group,
            )}
            sources={data.sources}
          />
        </Card>
      ))}
    </>
  );
}
export default function DataAssumptions() {
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  const runId = comparison?.storedRun?.simulationRunId;
  const resource = useResource(
    () =>
      runId != null ? assumptionsService.get(runId) : Promise.resolve(null),
    [runId],
  );
  return (
    <>
      <PageHeader eyebrow="SUPPORT" title="Data & Assumptions" />
      {comparisonLoading || comparisonError ? (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      ) : runId == null ? (
        <NoResults />
      ) : resource.loading || resource.error || !resource.data ? (
        <State
          loading={resource.loading}
          error={resource.error}
          retry={resource.retry}
          empty="No assumption evidence supplied"
        />
      ) : (
        <Evidence data={resource.data} />
      )}
    </>
  );
}
