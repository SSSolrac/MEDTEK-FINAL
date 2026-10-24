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
  if (value === null || value === undefined) return "Not supplied";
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
  const run = comparison?.storedRun,
    method = forecast?.methodology;
  const fields = (items: [string, React.ReactNode][]) => (
    <dl className="assumptions-fields">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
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
    FORECAST_DRIVEN_IMPORT_COVERAGE: "Forecast-driven import coverage",
    MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE:
      "Monthly review, two-month target coverage",
  };
  const replications = comparison?.settings?.replications;
  const hasReplications =
    typeof replications === "number" && Number.isFinite(replications);
  return (
    <div className="assumptions-dashboard">
      <Card title="Overview" className="assumptions-overview">
        <dl className="assumptions-overview-grid">
          {[
            [
              "Linked Runs",
              `Simulation ${run?.simulationRunId ?? "Not supplied"} · Forecast ${run?.forecastRunId ?? "Not supplied"}`,
            ],
            ["Forecast period", storedPeriod(run)],
            ["Simulation horizon", salesQuantity(run?.horizonDays, " days")],
            ...(verifiedForecastInput
              ? [["Simulation Input", "Forecasted Sales Allocation"]]
              : []),
          ].map(([label, value]) => (
            <div key={String(label)}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card title="Forecasting & Simulation Configuration">
        <div
          className={`assumptions-configuration${hasReplications ? " has-simulation" : ""}`}
        >
          <section className="assumptions-scenario assumptions-forecast-settings">
            <h3>Forecasting</h3>
            {fields([
              ["Models", "SARIMA / Exponential Smoothing"],
              ["Validation", "Rolling-origin"],
              [
                "Initial training window",
                salesQuantity(method?.initialTrainingWeeks, " weeks"),
              ],
              [
                "Validation horizon",
                salesQuantity(method?.validationHorizonWeeks, " weeks"),
              ],
            ])}
          </section>
          {hasReplications && (
            <section className="assumptions-scenario decentralized">
              <h3>Simulation</h3>
              {fields([["Replications", replications]])}
            </section>
          )}
        </div>
      </Card>
      <Card title="Distribution Networks">
        <div className="assumptions-scenarios">
          {(["Centralized", "Decentralized"] as const).map((scenario) => {
            const network = data?.networks.find((n) => n.scenario === scenario);
            const replenishment = data?.assumptions.find(
              (item) =>
                item.group === "NETWORK_CONFIGURATION" &&
                (item.scenario === scenario || item.scenario == null) &&
                item.applied === true &&
                scenario === "Centralized" &&
                /supplier.*manila/i.test(item.parameter) &&
                /lead.?time/i.test(item.parameter),
            );
            return (
              <section
                className={`assumptions-scenario ${scenario.toLowerCase()}`}
                key={scenario}
              >
                <h3>{scenario}</h3>
                <div className="assumptions-flow">
                  {(scenario === "Centralized"
                    ? ["Supplier", "Manila", "Customer"]
                    : ["Supplier", "Distribution Hubs", "Customer"]
                  ).map((node, index) => (
                    <span key={node}>
                      {index > 0 && <b aria-hidden="true">→ </b>}
                      {node}
                    </span>
                  ))}
                </div>
                {scenario === "Decentralized" && (
                  <p className="assumption-note">
                    Manila and designated regional hubs.
                  </p>
                )}
                <p className="assumption-note">
                  Hubs:{" "}
                  {network?.hubs.length
                    ? network.hubs.join(", ")
                    : "Not supplied"}
                </p>
                {scenario === "Decentralized" &&
                  verifiedPolicy &&
                  typeof verifiedPolicy.value === "string" && (
                    <p className="assumption-note">
                      Inventory Replenishment:{" "}
                      {policyNames[verifiedPolicy.value] ??
                        verifiedPolicy.value.replaceAll("_", " ")}
                    </p>
                  )}
                {replenishment && (
                  <p className="assumption-note">
                    Replenishment reference: {displayValue(replenishment.value)}{" "}
                    {replenishment.unit ?? ""}
                  </p>
                )}
              </section>
            );
          })}
        </div>
      </Card>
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
    <div className="assumptions-page">
      <PageHeader
        eyebrow="SUPPORT"
        title="Data & Assumptions"
        description="Every assumption behind the forecast and simulation, with its evidence status."
      />
      <Dashboard
        comparison={comparison}
        forecast={forecast?.data}
        data={data}
      />
      {referenceState}
    </div>
  );
}
