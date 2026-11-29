import { Fragment, useState } from "react";
import { hubName } from "../components/distribution/display";
import HubMapReference from "../components/distribution/HubMapReference";
import "../styles/distribution-models.css";
import { Link } from "react-router-dom";
import { ArrowRight, Package, Users, Warehouse } from "lucide-react";
import { Card, PageHeader, State } from "../components/ui";
import { assumptionsService } from "../services/api";
import { useAnalysisContext, useResource } from "../services/state";
import { isAvailable } from "../utils/format";
import type { AssumptionsData, EvidenceScope, Scenario } from "../types";

type NetworkEvidence = AssumptionsData["networks"][number];
const scenarios: Scenario[] = ["Centralized", "Decentralized"];
const unavailable = "Network configuration evidence is unavailable.";
const scopeLabels: Record<EvidenceScope, string> = {
  STORED_RUN: "Stored-run evidence",
  CURRENT_CONFIGURATION: "Current configuration reference",
  SUPPORTING_REFERENCE: "Supporting reference",
};
const flowFor = (scenario: Scenario) =>
  scenario === "Centralized"
    ? "Supplier → Manila → Customer"
    : "Supplier → Distribution Hubs (Manila and Regional) → Customer";
const shareLabel = (share: number | null) =>
  isAvailable(share)
    ? new Intl.NumberFormat("en-PH", {
        style: "percent",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(share)
    : "Share unavailable";

function Network({ scenario }: { scenario: Scenario }) {
  const nodes =
    scenario === "Centralized"
      ? ["Supplier", "Manila", "Customer"]
      : ["Supplier", "Manila + regional hubs", "Customer"];
  return (
    <div
      className={`distribution-diagram ${scenario.toLowerCase()}`}
      role="img"
      aria-label={`DSS configuration: ${flowFor(scenario)}`}
    >
      <div className="distribution-node-chain" aria-hidden="true">
        {nodes.map((node, index) => (
          <Fragment key={node}>
            {index > 0 && (
              <ArrowRight
                className="distribution-connector"
                size={22}
                strokeWidth={1.25}
              />
            )}
            <div className={`distribution-node${index === 1 ? " is-hub" : ""}`}>
              <span>
                {index === 0 ? (
                  <Package size={24} />
                ) : index === nodes.length - 1 ? (
                  <Users size={24} />
                ) : (
                  <Warehouse size={24} />
                )}
              </span>
              <strong>{node}</strong>
            </div>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

function Configuration({
  scenario,
  network,
}: {
  scenario: Scenario;
  network?: NetworkEvidence;
}) {
  const routeUnavailable = !network;
  const mismatch = network?.flow && network.flow !== flowFor(scenario);
  return (
    <Card className={`distribution-model ${scenario.toLowerCase()}`}>
      <div className="distribution-model-heading">
        <h2>{scenario}</h2>
      </div>
      <Network scenario={scenario} />
      {(routeUnavailable || mismatch) && (
        <p className="distribution-availability">
          {routeUnavailable
            ? unavailable
            : "Route evidence needs review in Data & Assumptions."}
        </p>
      )}
    </Card>
  );
}

const segmentColor = (scenario: Scenario, index: number) => {
  const colors =
    scenario === "Centralized"
      ? [
          "var(--scenario-centralized)",
          "var(--chart-muted)",
          "var(--chart-tertiary)",
        ]
      : [
          "var(--scenario-decentralized)",
          "var(--scenario-centralized)",
          "var(--chart-muted)",
          "#b69b42",
          "var(--chart-tertiary)",
          "#858f9f",
        ];
  return colors[index % colors.length];
};
function Coverage({
  scenario,
  network,
  region,
}: {
  scenario: Scenario;
  network?: NetworkEvidence;
  region: string | null | undefined;
}) {
  const mappings =
    network?.mappings.filter((mapping) => mapping.region === region) ?? [];
  const drawable = mappings.filter(
    (mapping) =>
      isAvailable(mapping.share) && mapping.share >= 0 && mapping.share <= 1,
  );
  const total = drawable.reduce(
    (sum, mapping) => sum + (mapping.share as number),
    0,
  );
  const canDraw = drawable.length > 0 && total <= 1 + 1e-9;
  const incomplete = drawable.length !== mappings.length || total < 1 - 1e-9;
  return (
    <section
      className={`distribution-coverage-group ${scenario.toLowerCase()}`}
      aria-label={`${scenario} customer-serving allocation`}
    >
      <h3>
        <span className="distribution-scenario-dot" />
        {scenario}
      </h3>
      {mappings.length ? (
        <>
          {canDraw && (
            <div className="distribution-allocation-bar" aria-hidden="true">
              {mappings.map((mapping, index) =>
                isAvailable(mapping.share) &&
                mapping.share >= 0 &&
                mapping.share <= 1 ? (
                  <span
                    key={index}
                    style={{
                      width: `${mapping.share * 100}%`,
                      backgroundColor: segmentColor(scenario, index),
                    }}
                  />
                ) : null,
              )}
            </div>
          )}
          {(!canDraw || incomplete) && (
            <p className="distribution-allocation-notice">
              {canDraw
                ? "Allocation shares are incomplete."
                : "Allocation bar unavailable; supplied shares shown below."}
            </p>
          )}
          <table
            className="distribution-assignment-table"
            aria-label={`${scenario} regional hub assignments`}
          >
            <colgroup>
              <col className="distribution-primary-column" />
              <col className="distribution-share-column" />
              <col className="distribution-fallback-column" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Primary hub</th>
                <th scope="col">Allocation share</th>
                <th scope="col">Fallback hub</th>
              </tr>
            </thead>
            <tbody>
              {mappings.map((mapping, index) => (
                <tr key={index}>
                  <th scope="row">
                    <span
                      className="distribution-allocation-key"
                      aria-hidden="true"
                      style={{ backgroundColor: segmentColor(scenario, index) }}
                    />
                    <span title={mapping.hub ?? undefined}>
                      {hubName(mapping.hub)}
                    </span>
                  </th>
                  <td
                    className="distribution-share-value"
                    title={
                      isAvailable(mapping.share)
                        ? String(mapping.share * 100) + "%"
                        : undefined
                    }
                  >
                    {shareLabel(mapping.share)}
                  </td>
                  <td
                    className="distribution-fallback-value"
                    title={mapping.fallbackHub ?? undefined}
                  >
                    {hubName(mapping.fallbackHub, "Not supplied")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <p className="muted">
          No allocation supplied for {region ?? "this region"}.
        </p>
      )}
    </section>
  );
}

// Display-only comparison; does not change backend allocations or their shares.
export function regionalAllocationComparison(
  networks: NetworkEvidence[],
  region: string | null | undefined,
) {
  if (region == null) return "Hub assignment comparison unavailable.";
  const allocations = scenarios.map((scenario) => {
    const rows = networks
      .find((network) => network.scenario === scenario)
      ?.mappings.filter((row) => row.region === region);
    if (
      !rows?.length ||
      rows.some(
        (row) =>
          !row.hub?.trim() ||
          !isAvailable(row.share) ||
          row.share < 0 ||
          row.share > 1,
      )
    )
      return null;
    const hubs = new Map<string, number>();
    for (const row of rows)
      hubs.set(row.hub!, (hubs.get(row.hub!) ?? 0) + row.share!);
    const total = [...hubs.values()].reduce((sum, share) => sum + share, 0);
    return Math.abs(total - 1) <= 1e-9 ? hubs : null;
  });
  const [central, decentralized] = allocations;
  if (!central || !decentralized)
    return "Hub assignment comparison unavailable.";
  return central.size === decentralized.size &&
    [...central].every(
      ([hub, share]) =>
        decentralized.has(hub) &&
        Math.abs(decentralized.get(hub)! - share) <= 1e-9,
    )
    ? central.size === 1
      ? `Both models assign this region to ${[...central.keys()][0]}.`
      : "Both models use the same hub allocation."
    : "Hub assignments differ between models.";
}

export function preferredAssignmentRegion(networks: NetworkEvidence[]) {
  const regions = [
    ...new Set(
      networks.flatMap((network) =>
        network.mappings.map((mapping) => mapping.region),
      ),
    ),
  ].filter((region): region is string => Boolean(region?.trim()));
  const different = regions.filter(
    (region) =>
      regionalAllocationComparison(networks, region) ===
      "Hub assignments differ between models.",
  );
  return (
    different.find((region) => region.trim().toLowerCase() === "mindanao") ??
    different[0] ??
    regions[0]
  );
}

function Allocation({ networks }: { networks: NetworkEvidence[] }) {
  const [selection, setSelection] = useState("");
  const regions = [
    ...new Set(
      networks.flatMap((network) =>
        network.mappings.map((mapping) => mapping.region),
      ),
    ),
  ];
  const keys = regions.map((region) => JSON.stringify(region));
  const defaultRegion = preferredAssignmentRegion(networks);
  const selectedKey = keys.includes(selection)
    ? selection
    : defaultRegion !== undefined
      ? JSON.stringify(defaultRegion)
      : (keys[0] ?? "");
  const selectedRegion = regions[keys.indexOf(selectedKey)];
  return (
    <Card className="distribution-coverage">
      <div className="distribution-allocation-heading">
        <h2>Regional Hub Assignment</h2>
        <label className="distribution-region-selector">
          Region
          <select
            aria-label="Region"
            value={selectedKey}
            disabled={!regions.length}
            onChange={(event) => setSelection(event.target.value)}
          >
            {!regions.length && <option value="">No regions available</option>}
            {regions.map((region, index) => (
              <option key={keys[index]} value={keys[index]}>
                {region ?? "Region unavailable"}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="distribution-comparison-label" role="status">
        {regionalAllocationComparison(networks, selectedRegion)}
      </p>
      <div className="grid distribution-coverage-grid">
        {scenarios.map((scenario) => (
          <Coverage
            key={scenario}
            scenario={scenario}
            network={networks.find((network) => network.scenario === scenario)}
            region={selectedRegion}
          />
        ))}
      </div>
    </Card>
  );
}

const availabilityLabel = (status?: string | null) => {
  const labels: Record<string, string> = {
    AVAILABLE: "Available",
    READY: "Available",
    NOT_READY: "Not ready",
    UNAVAILABLE: "Unavailable",
    MISSING: "Missing",
    PROVISIONAL: "Provisional",
  };
  return status ? (labels[status] ?? "See Data & Assumptions") : "Not supplied";
};
function Provenance({ data }: { data: AssumptionsData }) {
  return (
    <details className="card distribution-provenance">
      <summary>Configuration Details</summary>
      <div className="distribution-detail-grid">
        {scenarios.map((scenario) => {
          const network = data.networks.find(
            (item) => item.scenario === scenario,
          );
          const source = data.sources.find(
            (item) => item.id === network?.sourceId,
          );
          const verified =
            network?.runBinding === true &&
            network.evidenceScope === "STORED_RUN";
          return (
            <section key={scenario}>
              <h3>{scenario}</h3>
              <dl>
                <div>
                  <dt>Configured hubs</dt>
                  <dd>
                    {network?.hubs.length
                      ? network.hubs.map((hub) => hubName(hub)).join(", ")
                      : "Not supplied"}
                  </dd>
                </div>
                <div>
                  <dt>Configuration evidence</dt>
                  <dd>
                    {network
                      ? (scopeLabels[network.evidenceScope] ??
                        "Scope not supplied")
                      : "Not supplied"}{" "}
                    · {availabilityLabel(source?.availability)}
                  </dd>
                </div>
                <div>
                  <dt>Flow evidence</dt>
                  <dd>
                    {network?.flow
                      ? network.flow === flowFor(scenario)
                        ? "Supplied reference"
                        : "Reference needs review"
                      : "Not supplied; diagram shows the model design."}
                  </dd>
                </div>
                <div>
                  <dt>Stored simulation inputs</dt>
                  <dd className="distribution-verification">
                    <span aria-hidden="true">{verified ? "✓" : "–"}</span>
                    {verified
                      ? "Verified stored-run input"
                      : network?.runBinding === true
                        ? "Bound reference; scope needs review"
                        : network?.runBinding === false
                          ? "Not verified as stored-run input"
                          : "Verification unavailable"}
                  </dd>
                </div>
              </dl>
            </section>
          );
        })}
      </div>
    </details>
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
  const error = comparisonError || resource.error;
  const data =
    !error && resource.data?.context.simulationRunId === runId
      ? resource.data
      : null;
  return (
    <div className="distribution-models-page distribution-models-dashboard">
      <PageHeader eyebrow="" title="Distribution Models" />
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
          <div className="grid distribution-model-grid">
            {scenarios.map((scenario) => (
              <Configuration
                key={scenario}
                scenario={scenario}
                network={data?.networks.find(
                  (item) => item.scenario === scenario,
                )}
              />
            ))}
          </div>
          {data?.networks.length ? (
              <Allocation networks={data.networks} />
            ) : (
              <HubMapReference />
            )}
          {data && <Provenance data={data} />}
        </>
      )}
      <div className="distribution-actions">
        <div>
          <Link className="text-link" to="/assumptions">
            Data &amp; Assumptions
            <ArrowRight size={15} />
          </Link>
          <Link className="primary" to="/simulation">
            Stored Simulation
            <ArrowRight size={16} />
          </Link>
        </div>
      </div>
    </div>
  );
}
