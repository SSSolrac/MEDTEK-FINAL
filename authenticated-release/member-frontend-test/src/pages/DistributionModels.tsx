import { Fragment, useState } from "react";
import { regionName } from "../components/distribution/display";
import {
  HubAllocationTable,
  RegionalHubAssignment,
} from "../components/distribution/RegionalHubAssignment";
import { DistributionLandscape } from "../components/distribution/DistributionLandscape";
import HubMapReference from "../components/distribution/HubMapReference";
import "../styles/distribution-models.css";
import { ArrowRight, Package, Users, Warehouse } from "lucide-react";
import { Card, PageHeader, State } from "../components/ui";
import { assumptionsService } from "../services/api";
import { useAnalysisContext, useResource } from "../services/state";
import { isAvailable } from "../utils/format";
import type { AssumptionsData, Scenario } from "../types";

type NetworkEvidence = AssumptionsData["networks"][number];
const scenarios: Scenario[] = ["Centralized", "Decentralized"];
const flowFor = (scenario: Scenario) =>
  scenario === "Centralized"
    ? "Supplier → Manila → Customer"
    : "Supplier → Distribution Hubs (Manila and Regional) → Customer";
function Network({ scenario }: { scenario: Scenario }) {
  const nodes =
    scenario === "Centralized"
      ? ["Supplier", "Manila Hub", "Customer"]
      : ["Supplier", "Manila & Regional Hubs", "Customer"];
  return (
    <div
      className={`distribution-diagram ${scenario.toLowerCase()}`}
      role="img"
      aria-label={`Model design: ${flowFor(scenario)}`}
    >
      <div className="distribution-node-chain" aria-hidden="true">
        {nodes.map((node, index) => (
          <Fragment key={node}>
            {index > 0 && (
              <ArrowRight
                className="distribution-connector"
                size={16}
                strokeWidth={1.25}
              />
            )}
            <div className="distribution-node">
              <span>
                {index === 0 ? (
                  <Package size={20} />
                ) : index === nodes.length - 1 ? (
                  <Users size={20} />
                ) : (
                  <Warehouse size={20} />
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

function Configuration({ scenario }: { scenario: Scenario }) {
  return (
    <Card className={`distribution-model ${scenario.toLowerCase()}`}>
      <div className="distribution-model-heading">
        <h2>{scenario}</h2>
        <span>Model Design</span>
      </div>
      <Network scenario={scenario} />
    </Card>
  );
}

function Coverage({
  scenario,
  rows,
}: {
  scenario: Scenario;
  rows: NetworkEvidence["mappings"];
}) {
  const drawable = rows.filter(
    ({ share }) => isAvailable(share) && share >= 0 && share <= 1,
  );
  const total = drawable.reduce((sum, { share }) => sum + (share ?? 0), 0);
  const notice =
    drawable.length !== rows.length
      ? "Some allocation shares are unavailable."
      : rows.length > 0 && Math.abs(total - 1) > 1e-9
        ? "Allocation shares do not reconcile to 100%."
        : undefined;
  return <HubAllocationTable scenario={scenario} rows={rows} notice={notice} />;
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
  const selectedNetworks = scenarios.map((scenario) => {
    const network = networks.find((item) => item.scenario === scenario);
    const rows =
      network?.mappings.filter(
        (mapping) => mapping.region === selectedRegion,
      ) ?? [];
    return { scenario, network, rows };
  });
  const verified = selectedNetworks.every(
    ({ network, rows }) =>
      rows.length > 0 &&
      network?.runBinding === true &&
      network.evidenceScope === "STORED_RUN",
  );
  return (
    <RegionalHubAssignment
      verified={verified}
      selector={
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
                {regionName(region)}
              </option>
            ))}
          </select>
        </label>
      }
    >
      {selectedNetworks.map(({ scenario, rows }) => (
        <Coverage key={scenario} scenario={scenario} rows={rows} />
      ))}
    </RegionalHubAssignment>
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
              <Configuration key={scenario} scenario={scenario} />
            ))}
          </div>
          {data?.networks.length ? (
            <Allocation networks={data.networks} />
          ) : (
            <HubMapReference />
          )}
          <DistributionLandscape />
        </>
      )}
    </div>
  );
}
