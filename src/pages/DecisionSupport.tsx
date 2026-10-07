import {
  Card,
  NoResults,
  PageHeader,
  State,
  Stat,
  ScenarioBadge,
  PartialEvidenceNotice,
} from "../components/ui";
import {
  CostReadinessDetails,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";
import { useAnalysisContext, useResource } from "../services/state";
import { decisionSupportService } from "../services/api";
import type { Comparison, KPI, Scenario } from "../types";
import { better, delta, isAvailable, value } from "../utils/format";

import {
  scenarioMetric,
  scenarios,
  simulationEvidenceText,
  totalLogisticsCost,
} from "../utils/logistics";
import {
  backendRecommendationState,
  finalRecommendationReadiness,
} from "../utils/recommendation";
import { TotalCostComparison } from "../components/LogisticsResults";
import {
  BackendWeights,
  WeightedEvaluationDetails,
  backendScenarioScore,
  scoreText,
} from "../components/WeightedEvaluationDetails";
import { DecisionEvidence } from "../components/DecisionEvidence";
const comparableServiceKeys = new Set([
  "leadTime",
  "service",
  "stockoutOccurrence",
  "stockoutEventRate",
  "orderFulfillmentRate",
  "productAvailability",
]);

function MetricResult({
  kpi,
  scenario,
  comparison,
  isCost = false,
}: {
  isCost?: boolean;
  kpi?: KPI;
  scenario: Scenario;
  comparison: Comparison;
}) {
  const evidence =
    isCost || kpi?.key === "cost"
      ? totalLogisticsCost(comparison, scenario)
      : scenarioMetric(kpi, scenario);
  return (
    <>
      <strong>{evidence?.status ?? "NOT_READY"}</strong>
      <div>
        {(kpi || isCost) &&
        evidence?.status === "READY" &&
        isAvailable(evidence.amount)
          ? value(evidence.amount, kpi?.unit ?? "peso", evidence.status)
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
              Calculation basis:{" "}
              {simulationEvidenceText(
                evidence?.calculationBasis ?? "Not supplied",
              )}
            </p>
            <p>
              Stored notes:{" "}
              {simulationEvidenceText(evidence?.notes ?? "Not supplied")}
            </p>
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
  const {
    blockers,
    ready: finalReady,
    scenario: finalScenario,
  } = finalRecommendationReadiness(c, rec);
  const backendState = backendRecommendationState(rec);
  const withholdSelectedNarrative = Boolean(rec?.scenario) && !finalReady;
  const service = c.kpis.find((k) => k.key === "service");

  return (
    <>
      <PartialEvidenceNotice comparison={c} />
      <Card
        title="Recommendation readiness"
        className="recommendation-explanation"
      >
        <h3 className="recommendation-title">
          {finalReady
            ? "Best-Performing Evaluated Configuration"
            : "Recommendation not ready"}
        </h3>
        {finalReady && finalScenario && (
          <ScenarioBadge scenario={finalScenario!} />
        )}
        <p className="muted">
          The result applies under the defined simulation inputs, assumptions,
          and evaluation criteria.
        </p>
        <p>
          {finalReady
            ? `${finalScenario} Recommended`
            : backendState === "Comparable / Inconclusive"
              ? "Backend cost–service result: Comparable / Inconclusive. Weighted recommendation: Not Ready / Insufficient Evidence."
              : "Not Ready / Insufficient Evidence"}
        </p>
        {blockers.length > 0 && (
          <ul className="readiness-blockers">
            {blockers.map((reason) => (
              <li key={reason}>{simulationEvidenceText(reason)}</li>
            ))}
          </ul>
        )}
        <p className="muted">
          The backend owns normalization, weights, contributions, and overall
          scores. Diagnostic cost–service direction is supporting evidence and
          does not establish a final manuscript-weighted recommendation.
        </p>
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
            <dt>Backend recommendation status</dt>
            <dd>{rec?.status ?? "NOT_READY"}</dd>
          </div>
          <div>
            <dt>Stored status</dt>
            <dd>{rec?.rawStatus ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Stored recommended scenario</dt>
            <dd>
              {finalReady
                ? finalScenario
                : rec?.scenario
                  ? "Withheld — insufficient evidence"
                  : "Not supplied"}
            </dd>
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
          <p>Final weighted recommendation: {finalScenario}</p>
        ) : (
          <p>
            No final scenario winner is justified. A final recommendation
            requires READY backend weighted evaluation and an explicitly
            supplied READY recommended scenario.
          </p>
        )}
        <p>
          <strong>Stored summary: </strong>
          {withholdSelectedNarrative
            ? "A backend-selected configuration is withheld because essential KPI/scoring evidence is incomplete."
            : (rec?.summary ?? "Not supplied")}
        </p>
        <p>
          <strong>Stored rationale: </strong>
          {withholdSelectedNarrative
            ? "Review the missing evidence above before interpreting a final recommendation."
            : simulationEvidenceText(rec?.rationale ?? "Not supplied")}
        </p>
        <p>
          <strong>Stored trade-off: </strong>
          {withholdSelectedNarrative
            ? "Not available for a complete weighted decision"
            : (rec?.tradeoff ?? "Not supplied")}
        </p>
        <h3>Supporting diagnostic direction</h3>
        <p>Diagnostic cost winner: {rec?.costWinner ?? "Not available"}</p>
        <p>
          Diagnostic service winner: {rec?.serviceWinner ?? "Not available"}
        </p>
        <p className="muted">
          These diagnostics are not the final weighted recommendation.
        </p>
        <h3>Stored recommendation basis</h3>
        {!withholdSelectedNarrative && rec?.basis.length ? (
          <ul className="basis-list">
            {rec.basis.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
        ) : (
          <p>Not supplied</p>
        )}
      </Card>
      <Card title="Stored simulation evidence">
        <StoredSimulationDetails run={c.storedRun} />
      </Card>
      <TotalCostComparison comparison={c} />
      <Card title="Cost–Service Summary">
        <p>
          Delivery Service Level difference (Decentralized minus Centralized):{" "}
          <strong>{service ? delta(service) : "Not available"}</strong>.
        </p>
        <p className="muted">
          Cost differences above use complete stored TLC totals. Service
          findings below show metric-specific advantages and disadvantages; they
          do not establish an overall weighted winner.
        </p>
        <div className="stats decision-scores">
          <Stat
            label="Centralized overall score"
            value={scoreText(backendScenarioScore(c, "Centralized"))}
            note="Backend-supplied weighted score"
          />
          <Stat
            label="Decentralized overall score"
            value={scoreText(backendScenarioScore(c, "Decentralized"))}
            note="Backend-supplied weighted score"
          />
        </div>
        <p>
          Weighted score difference: {scoreText(c.evaluation?.scoreDifference)}
        </p>
      </Card>
      <Card title="KPI weights · manuscript reference">
        <p className="muted">
          These manuscript weights are displayed as reference criteria. They are
          not silently applied or reweighted by the frontend.
        </p>
        <BackendWeights comparison={c} />
      </Card>
      <Card title="Weighted KPI contributions">
        <WeightedEvaluationDetails comparison={c} />
        <p className="muted">
          A contribution chart requires backend normalized scores, weighted
          contributions for both configurations, total scores, and the applied
          normalization and weighting criteria. No scores are calculated here.
        </p>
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
          Stored service-side scenario:{" "}
          {rec?.serviceComparisonStatus === "READY"
            ? (rec.serviceWinner ?? "Not supplied")
            : "Not supplied"}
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
                    <MetricResult
                      kpi={k}
                      scenario="Centralized"
                      comparison={c}
                    />
                  </td>
                  <td>
                    <MetricResult
                      kpi={k}
                      scenario="Decentralized"
                      comparison={c}
                    />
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
          weighted recommendation can be generated. Scenario-comparable cost
          remains supporting diagnostic evidence and cannot substitute for
          strict TLC.
        </p>
        {scenarios.map((scenario) => (
          <section key={scenario}>
            <h3>{scenario} · Total Logistics Cost</h3>
            <MetricResult
              kpi={cost}
              scenario={scenario}
              comparison={c}
              isCost
            />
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
            <MetricResult kpi={resource} scenario={scenario} comparison={c} />
            <p>
              {resource?.evidence?.[scenario]?.notes ??
                "Resource-capacity evidence not supplied."}
            </p>
          </section>
        ))}
        <p>
          Resource Utilization uses stored backend evidence. Missing capacity
          evidence is not replaced with an estimated denominator or 0%.
        </p>
        {resource && <MetricNotes kpi={resource} />}
      </Card>
      <DecisionEvidence comparison={c} />
      <div className="disclaimer">
        <strong>Management judgment remains essential</strong>
        <p>
          The recommendation is intended to support logistics planning and does
          not replace MedTek's managerial judgment or final operational
          decision.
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
