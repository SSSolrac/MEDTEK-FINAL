import { Fragment } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Building2, Package, Users } from "lucide-react";
import { Card, PageHeader, ScenarioBadge, State } from "../components/ui";
import { assumptionsService } from "../services/api";
import { useAnalysisContext, useResource } from "../services/state";
import { simulationEvidenceText } from "../utils/logistics";
import type {
  Assumption,
  AssumptionsData,
  EvidenceScope,
  Scenario,
} from "../types";

type NetworkEvidence = AssumptionsData["networks"][number];
const scenarios: Scenario[] = ["Centralized", "Decentralized"];
const unavailable = "Network configuration evidence is unavailable.";
const scopeLabels: Record<EvidenceScope, string> = {
  STORED_RUN: "Stored-run evidence",
  CURRENT_CONFIGURATION: "Current configuration reference",
  SUPPORTING_REFERENCE: "Supporting reference",
};

function Scope({
  data,
  sourceId,
  evidenceScope,
  runBinding,
}: {
  data: AssumptionsData;
  sourceId: string;
  evidenceScope?: EvidenceScope | null;
  runBinding?: boolean | null;
}) {
  const source = data.sources.find((source) => source.id === sourceId);
  const scope = evidenceScope ?? source?.evidenceScope;
  const binding = runBinding ?? source?.runBinding;
  return (
    <div>
      <div>Source: {source?.name ?? "Not supplied"}</div>
      <strong>
        {scope
          ? `${scope} · ${scopeLabels[scope]}`
          : "Evidence scope not supplied"}
      </strong>
      <div>
        Run binding:{" "}
        {binding === true
          ? "Yes — bound to stored run"
          : binding === false
            ? "No — not proven historical run input"
            : "Not supplied"}
      </div>
      <div>Source availability: {source?.availability ?? "Not supplied"}</div>
    </div>
  );
}

function displayValue(value: Assumption["value"]): string {
  if (value == null) return "Not supplied";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object")
    return `${value.min ?? "Not supplied"}–${value.max ?? "Not supplied"}`;
  return simulationEvidenceText(String(value));
}

function ConfigurationNotes({
  data,
  assumptions,
}: {
  data: AssumptionsData;
  assumptions: Assumption[];
}) {
  if (!assumptions.length) return <p>Not supplied</p>;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Parameter / notes</th>
            <th>Value / unit</th>
            <th>Readiness</th>
            <th>Applied</th>
            <th>Evidence scope</th>
          </tr>
        </thead>
        <tbody>
          {assumptions.map((assumption) => (
            <tr key={assumption.id}>
              <th>
                {simulationEvidenceText(assumption.parameter)}
                <p>
                  {simulationEvidenceText(assumption.notes ?? "Not supplied")}
                </p>
              </th>
              <td>
                {displayValue(assumption.value)}
                <div>
                  {simulationEvidenceText(
                    assumption.unit ?? "Unit not supplied",
                  )}
                </div>
              </td>
              <td>
                {assumption.readiness}
                <div>
                  Stored/reference status:{" "}
                  {assumption.rawStatus ?? "Not supplied"}
                </div>
              </td>
              <td>
                {assumption.applied === true
                  ? "Yes — in referenced configuration"
                  : assumption.applied === false
                    ? "No — unapplied"
                    : "Not supplied"}
              </td>
              <td>
                <Scope data={data} sourceId={assumption.sourceId} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Network({ network }: { network: NetworkEvidence }) {
  const flow =
    network.scenario === "Centralized"
      ? "Supplier → Manila → Customer"
      : "Supplier → Manila → Regional Hub → Customer";
  const nodes = flow
    .split("→")
    .map((node) => node.trim())
    .filter(Boolean);
  const hubs = nodes.slice(1, -1);
  return (
    <>
      <div
        className={`network ${network.scenario.toLowerCase()}`}
        aria-hidden="true"
      >
        {nodes.map((node, index) => (
          <Fragment key={`${index}:${node}`}>
            {index > 0 && <ArrowRight />}
            <div
              className={
                index > 0 && index < nodes.length - 1
                  ? "network-hub"
                  : "network-node"
              }
            >
              {index === 0 ? (
                <Package size={23} />
              ) : index === nodes.length - 1 ? (
                <Users size={23} />
              ) : (
                <Building2 size={15} />
              )}
              <strong>{node}</strong>
            </div>
          </Fragment>
        ))}
      </div>
      {hubs.length > 1 && (
        <p className="network-caption">
          DSS configuration sequence: {hubs.join(" → ")}
        </p>
      )}
      {!network.flow ? (
        <p className="warning">{unavailable}</p>
      ) : network.flow !== flow ? (
        <p className="warning">
          Supplied route evidence does not match this DSS configuration. Route
          validation is not ready.
        </p>
      ) : (
        <p className="muted">
          This diagram describes the DSS configuration; supplied configuration
          evidence and run binding must be reviewed separately.
        </p>
      )}
    </>
  );
}

function Configuration({
  scenario,
  data,
}: {
  scenario: Scenario;
  data?: AssumptionsData | null;
}) {
  const network = data?.networks.find(
    (network) => network.scenario === scenario,
  );
  return (
    <Card>
      <div className={`scenario-card-title ${scenario.toLowerCase()}`}>
        <h2>
          <ScenarioBadge scenario={scenario} />
        </h2>
      </div>
      <p>
        <strong>
          {scenario === "Centralized"
            ? "Supplier → Manila → Customer"
            : "Supplier → Manila → Regional Hub → Customer"}
        </strong>
      </p>
      <p className="muted">DSS configuration path</p>
      {!network || !data ? (
        <p className="warning">{unavailable}</p>
      ) : (
        <>
          <Scope
            data={data}
            sourceId={network.sourceId}
            evidenceScope={network.evidenceScope}
            runBinding={network.runBinding}
          />
          {network.runBinding !== true && (
            <p className="warning">
              This configuration reference is not proven input to the stored
              simulation run.
            </p>
          )}
          {network.evidenceScope === "SUPPORTING_REFERENCE" && (
            <p>
              Supporting reference flow; this evidence does not establish an
              implemented replenishment route.
            </p>
          )}
          <Network network={network} />
          <h3>Configured hubs</h3>
          <p>
            {network.hubs.length ? network.hubs.join(", ") : "Not supplied"}
          </p>
          <h3>Customer-serving mappings</h3>
          {!network.mappings.length ? (
            <p>Not supplied</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Region</th>
                    <th>Hub</th>
                    <th>Allocation share</th>
                    <th>Fallback hub</th>
                    <th>Status / notes</th>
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
                        {mapping.rawStatus ?? "Not supplied"}
                        <p>
                          {simulationEvidenceText(
                            mapping.notes ?? "Not supplied",
                          )}
                        </p>
                      </td>
                      <td>
                        <Scope data={data} sourceId={mapping.sourceId} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h3>Fallback behavior</h3>
          {network.fallbackRules.length ? (
            network.fallbackRules.map((rule, index) => (
              <p key={index}>{simulationEvidenceText(rule)}</p>
            ))
          ) : (
            <p>Not supplied</p>
          )}
          <details open>
            <summary>Replenishment and configuration notes</summary>
            <ConfigurationNotes
              data={data}
              assumptions={data.assumptions.filter(
                (assumption) =>
                  assumption.group === "NETWORK_CONFIGURATION" &&
                  assumption.scenario === scenario,
              )}
            />
          </details>
        </>
      )}
    </Card>
  );
}

export default function DistributionModels() {
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  const runId = comparison?.storedRun?.simulationRunId;
  const resource = useResource(
    () =>
      runId != null ? assumptionsService.get(runId) : Promise.resolve(null),
    [runId],
  );
  const data =
    resource.data?.context.simulationRunId === runId ? resource.data : null;
  const globalNotes =
    data?.assumptions.filter(
      (assumption) =>
        assumption.group === "NETWORK_CONFIGURATION" &&
        assumption.scenario == null,
    ) ?? [];
  const supporting = globalNotes.filter(
    (assumption) =>
      data?.sources.find((source) => source.id === assumption.sourceId)
        ?.evidenceScope === "SUPPORTING_REFERENCE",
  );
  const configuration = globalNotes.filter(
    (assumption) => !supporting.includes(assumption),
  );
  const error = comparisonError || resource.error;
  return (
    <>
      <PageHeader
        eyebrow="SIMULATION"
        title="Distribution Models"
        action={
          <Link className="primary" to="/simulation">
            View Stored Simulation <ArrowRight size={16} />
          </Link>
        }
      />
      {comparisonLoading || (runId != null && resource.loading) ? (
        <State loading />
      ) : (
        <>
          {error && (
            <State
              error={error}
              retry={comparisonError ? retryComparison : resource.retry}
            />
          )}
          {data && (
            <p className="warning">
              Evidence context: stored simulation run{" "}
              {data.context.simulationRunId} · Linked forecast run{" "}
              {data.context.forecastRunId ?? "Not supplied"}. Configuration
              references are attributed to this run only when run binding is
              supplied as Yes.
            </p>
          )}
          <div className="grid">
            {scenarios.map((scenario) => (
              <Configuration
                key={scenario}
                scenario={scenario}
                data={error ? null : data}
              />
            ))}
          </div>
          {data && !error && (
            <>
              <Card title="Lead-time and configuration references">
                <details>
                  <summary>Supplied parameters and notes</summary>
                  <ConfigurationNotes data={data} assumptions={configuration} />
                </details>
              </Card>
              <Card title="Supporting references">
                <p>
                  Supporting references do not establish an implemented
                  replenishment route. Applied flags and run binding are shown
                  separately.
                </p>
                <ConfigurationNotes data={data} assumptions={supporting} />
              </Card>
            </>
          )}
        </>
      )}
      <div className="demand-banner">
        <p>
          Both configurations are evaluated using the same forecast-derived
          fulfillment workload.
        </p>
        <strong>
          Review configuration evidence alongside stored simulation results.
        </strong>
        <Link className="secondary" to="/assumptions">
          View Data &amp; Assumptions <ArrowRight size={16} />
        </Link>
      </div>
    </>
  );
}
