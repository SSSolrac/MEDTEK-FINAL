import { Card, NoResults, PageHeader, State } from "../components/ui";
import {
  CostReadinessDetails,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";
import { useAnalysisContext, useResource } from "../services/state";
import { decisionSupportService } from "../services/api";
import type { Comparison, KPI, Scenario } from "../types";
import { better, isAvailable, value } from "../utils/format";

const scenarios: Scenario[] = ["Centralized", "Decentralized"];
const comparableServiceKeys = new Set([
  "leadTime",
  "service",
  "stockoutOccurrence",
  "stockoutEventRate",
  "orderFulfillmentRate",
  "productAvailability",
]);

function MetricResult({ kpi, scenario }: { kpi?: KPI; scenario: Scenario }) {
  const evidence = kpi?.evidence?.[scenario];
  return (
    <>
      <strong>{evidence?.status ?? "NOT_READY"}</strong>
      <div>
        {kpi && evidence?.status === "READY" && isAvailable(evidence.value)
          ? value(evidence.value, kpi.unit, evidence.status)
          : "Not supplied"}
      </div>
    </>
  );
}

function MetricNotes({ kpi }: { kpi: KPI }) {
  return (
    <details>
      <summary>{kpi.label} · stored definitions and notes</summary>
      {scenarios.map((scenario) => {
        const evidence = kpi.evidence?.[scenario];
        return (
          <section key={scenario}>
            <h3>{scenario}</h3>
            <p>Stored status: {evidence?.rawStatus ?? "Not supplied"}</p>
            <p>
              Calculation basis: {evidence?.calculationBasis ?? "Not supplied"}
            </p>
            <p>Stored notes: {evidence?.notes ?? "Not supplied"}</p>
          </section>
        );
      })}
    </details>
  );
}

function Results({ comparison: c }: { comparison: Comparison }) {
  const r = useResource(
    () => decisionSupportService.get(c),
    [c.id, c.recommendation],
  );
  // Recommendation loading/readiness must not hide already stored KPI evidence.
  const rec = c.recommendation ?? r.data;
  const serviceKpis = c.kpis.filter(
    (k) => k.key !== "cost" && k.key !== "resourceUtilization",
  );
  const cost = c.kpis.find((k) => k.key === "cost");
  const resource = c.kpis.find((k) => k.key === "resourceUtilization");
  const finalReady =
    rec?.status === "READY" &&
    rec.costComparisonStatus === "READY" &&
    rec.serviceComparisonStatus === "READY" &&
    cost?.status === "READY" &&
    scenarios.every((scenario) => {
      const evidence = cost.evidence?.[scenario];
      return evidence?.status === "READY" && isAvailable(evidence.value);
    }) &&
    Boolean(rec.scenario);

  return (
    <>
      <Card title="Stored simulation evidence">
        <StoredSimulationDetails run={c.storedRun} />
      </Card>
      <Card title="Service findings">
        <p>
          These are stored service results. Each metric comparison supports
          review; it does not establish the final cost-service decision.
        </p>
        <p>
          Service comparison status:{" "}
          <strong>{rec?.serviceComparisonStatus ?? "NOT_READY"}</strong>
        </p>
        <p>
          Stored service-side scenario: {rec?.serviceWinner ?? "Not supplied"}
        </p>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Centralized</th>
                <th>Decentralized</th>
                <th>Better service result</th>
              </tr>
            </thead>
            <tbody>
              {!serviceKpis.length && (
                <tr>
                  <td colSpan={4}>Service KPI results not supplied.</td>
                </tr>
              )}
              {serviceKpis.map((k) => (
                <tr key={k.key}>
                  <th>{k.label}</th>
                  <td>
                    <MetricResult kpi={k} scenario="Centralized" />
                  </td>
                  <td>
                    <MetricResult kpi={k} scenario="Decentralized" />
                  </td>
                  <td>
                    {k.status !== "READY"
                      ? (k.status ?? "NOT_READY")
                      : comparableServiceKeys.has(k.key)
                        ? better(k)
                        : "Comparison direction not supplied"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {serviceKpis.map((k) => (
          <MetricNotes key={k.key} kpi={k} />
        ))}
      </Card>
      <Card title="Cost readiness">
        <p>
          Cost comparison status:{" "}
          <strong>{rec?.costComparisonStatus ?? "NOT_READY"}</strong>
        </p>
        <p>
          Total Logistics Cost must be complete before a final cost-service
          recommendation can be generated. Incomplete or provisional components
          do not establish a cost winner.
        </p>
        {scenarios.map((scenario) => (
          <section key={scenario}>
            <h3>{scenario} · Total Logistics Cost</h3>
            <MetricResult kpi={cost} scenario={scenario} />
            <p>
              <strong>Stored TLC blockers: </strong>
              {c.costEvidence
                ?.find((s) => s.scenario === scenario)
                ?.costs.find((entry) => entry.code === "TOTAL_LOGISTICS_COST")
                ?.blockerMessage ?? "Not supplied"}
            </p>
          </section>
        ))}
        {cost && <MetricNotes kpi={cost} />}
        <h3>Stored cost component readiness</h3>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Component</th>
                <th>Status</th>
                <th>Stored status</th>
              </tr>
            </thead>
            <tbody>
              {!c.costEvidence?.length && (
                <tr>
                  <td colSpan={4}>Cost readiness evidence not supplied.</td>
                </tr>
              )}
              {c.costEvidence?.flatMap((scenario) =>
                scenario.costs.map((entry) => (
                  <tr key={`${scenario.scenario}:${entry.code}`}>
                    <td>{scenario.scenario}</td>
                    <th>{entry.name}</th>
                    <td>{entry.status}</td>
                    <td>{entry.rawStatus ?? "Not supplied"}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
        <CostReadinessDetails comparison={c} />
      </Card>
      <Card title="Resource Utilization">
        {scenarios.map((scenario) => (
          <section key={scenario}>
            <h3>{scenario}</h3>
            <MetricResult kpi={resource} scenario={scenario} />
            <p>
              {resource?.evidence?.[scenario]?.notes ??
                "Resource-capacity evidence not supplied."}
            </p>
          </section>
        ))}
        <p>
          Resource Utilization is NOT_READY while no defensible
          resource-capacity denominator is available. A denominator has not been
          estimated.
        </p>
        {resource && <MetricNotes kpi={resource} />}
      </Card>
      <Card title="Recommendation readiness">
        {!rec && (
          <State
            loading={r.loading}
            error={r.error}
            retry={r.retry}
            empty="Recommendation evidence not supplied."
          />
        )}
        <dl className="details">
          <div>
            <dt>Recommendation status</dt>
            <dd>{rec?.status ?? "NOT_READY"}</dd>
          </div>
          <div>
            <dt>Stored status</dt>
            <dd>{rec?.rawStatus ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Stored recommended scenario</dt>
            <dd>{rec?.scenario ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Service comparison stored status</dt>
            <dd>{rec?.rawServiceComparisonStatus ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Cost comparison stored status</dt>
            <dd>{rec?.rawCostComparisonStatus ?? "Not supplied"}</dd>
          </div>
        </dl>
        {finalReady ? (
          <p>Stored cost-service recommendation: {rec?.scenario}</p>
        ) : (
          <p>
            No final scenario winner is justified. A final cost-service
            recommendation cannot be generated until the unresolved cost inputs
            are completed and the comparison evidence is ready.
          </p>
        )}
        <p>
          <strong>Stored summary: </strong>
          {rec?.summary ?? "Not supplied"}
        </p>
        <p>
          <strong>Stored rationale: </strong>
          {rec?.rationale ?? "Not supplied"}
        </p>
        <p>
          <strong>Stored trade-off: </strong>
          {rec?.tradeoff ?? "Not supplied"}
        </p>
        <h3>Stored recommendation basis</h3>
        {rec?.basis.length ? (
          <ul className="basis-list">
            {rec.basis.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
        ) : (
          <p>Not supplied</p>
        )}
      </Card>
      <div className="disclaimer">
        <strong>Management judgment remains essential</strong>
        <p>
          The DSS provides evidence for decision support. Final operational
          decisions remain with MedTek management.
        </p>
      </div>
    </>
  );
}

export default function DecisionSupport() {
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  return (
    <>
      <PageHeader eyebrow="DECISION SUPPORT" title="Decision Support" />
      {comparisonLoading || comparisonError ? (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      ) : comparison ? (
        <Results comparison={comparison} />
      ) : (
        <NoResults />
      )}
    </>
  );
}
