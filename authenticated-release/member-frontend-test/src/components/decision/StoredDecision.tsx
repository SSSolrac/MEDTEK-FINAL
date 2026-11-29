import { Download } from "lucide-react";
import { useResource } from "../../services/state";
import { decisionSupportService } from "../../services/api";
import type { Comparison } from "../../types";
import { finalRecommendationReadiness } from "../../utils/recommendation";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../../utils/logistics";
import { storedPeriod } from "../../utils/storedRun";
import { exportReport } from "../../utils/report";
import { decisionScore } from "../DecisionVisuals";
import { State } from "../ui";
import { WeightedReadiness } from "../WeightedReadiness";
import {
  DecisionSummary,
  DecisionRationale,
  DecisionConditions,
  DecisionEvidence,
} from "./DecisionLayout";
import {
  comparisonRationale,
  readyMetric,
  decisionNumber,
} from "./presentation";
export function StoredDecision({ comparison: c }: { comparison: Comparison }) {
  const resource = useResource(
    () => decisionSupportService.get(c),
    [c.id, c.recommendation],
  );
  const rec = c.recommendation ?? resource.data;
  const final = finalRecommendationReadiness(c, rec);
  const provisional =
    rec?.status === "PROVISIONAL" ||
    c.evaluation?.evaluationStatus === "PROVISIONAL";
  const rationale = comparisonRationale({ ...c, recommendation: rec ?? null });
  const costs = scenarios.map((s) => readyMetric(totalLogisticsCost(c, s)));
  const capacity = scenarios.map((s) =>
    readyMetric(
      scenarioMetric(
        c.kpis.find((k) => k.key === "resourceUtilization"),
        s,
      ),
    ),
  );
  return (
    <div className="decision-results stored-decision-results">
      <DecisionSummary
        recommendation={
          final.ready
            ? `${final.scenario} Recommended`
            : "Recommendation pending"
        }
        status={
          final.ready
            ? "Ready"
            : provisional
              ? "Provisional · not finalized"
              : "Not ready"
        }
        scope={`Stored evaluation · ${storedPeriod(c.storedRun)}`}
      />
      <div className="decision-main-grid">
        <DecisionRationale {...rationale} />
        <DecisionConditions
          items={[
            {
              label: "Weighted evaluation",
              status:
                c.evaluation?.evaluationStatus === "READY"
                  ? "Ready"
                  : c.evaluation?.evaluationStatus === "PROVISIONAL"
                    ? "Provisional"
                    : "Incomplete",
              detail:
                "All required evidence and approved scoring scales must be available.",
            },
            {
              label: "Logistics cost and capacity",
              status:
                costs.every((v) => v !== null) &&
                capacity.every((v) => v !== null)
                  ? "Available"
                  : "Needs evidence",
              detail:
                "Final selection requires complete cost and defensible modeled capacity.",
            },
            {
              label: "Recommendation",
              status: final.ready ? "Ready for review" : "Not finalized",
              detail:
                "The recorded recommendation and evaluation must reference the same scoring rule.",
            },
            { label: "Human review", status: "Required" },
          ]}
        />
      </div>
      <DecisionEvidence>
        <div className="decision-evidence-toolbar">
          <span>
            Strict operating recommendation:{" "}
            {final.ready ? "READY" : "NOT_READY"}
          </span>
          <button className="secondary" onClick={() => exportReport(c)}>
            <Download size={14} />
            Export Report
          </button>
        </div>
        {resource.error && (
          <State error={resource.error} retry={resource.retry} />
        )}
        <dl className="decision-identifiers">
          <div>
            <dt>Simulation run</dt>
            <dd>{c.storedRun?.simulationRunId ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast</dt>
            <dd>{c.storedRun?.forecastRunId ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Scoring rule</dt>
            <dd>{c.evaluation?.scoringRuleVersion ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Scoring rule fingerprint</dt>
            <dd>{c.evaluation?.scoringRuleHash ?? "Not supplied"}</dd>
          </div>
        </dl>
        {final.blockers.length > 0 && (
          <section className="decision-blockers">
            <h3>Readiness blockers</h3>
            <ul>
              {final.blockers.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </section>
        )}
        <p>
          Incomplete or provisional evidence cannot support a final selection.
          Stored results retain their recorded workload.
        </p>
        {rec?.rationale && <p>{rec.rationale}</p>}
        {rec?.tradeoff && <p>{rec.tradeoff}</p>}
        {rec?.basis && rec.basis.length > 0 && (
          <ul>
            {rec.basis.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
        )}
        <dl className="decision-recorded-scores">
          {scenarios.map((s) => {
            const score = decisionScore(c, s);
            return (
              <div key={s}>
                <dt>{s} weighted score / 100</dt>
                <dd title={score === null ? "Not supplied" : String(score)}>
                  {score === null ? "Not available" : decisionNumber(score, 3)}
                </dd>
              </div>
            );
          })}
        </dl>
        <details className="decision-raw-results">
          <summary>Recorded KPI values</summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Metric</th>
                  {scenarios.map((s) => (
                    <th key={s}>{s}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.kpis.map((k) => (
                  <tr key={k.key}>
                    <th>{k.label}</th>
                    {scenarios.map((s) => {
                      const metric =
                        k.key === "cost"
                          ? totalLogisticsCost(c, s)
                          : scenarioMetric(k, s);
                      const n = readyMetric(metric);
                      return (
                        <td
                          key={s}
                          title={
                            n === null
                              ? (metric.status ?? "Not supplied")
                              : String(n)
                          }
                        >
                          {n === null
                            ? metric.status === "PROVISIONAL"
                              ? "Provisional"
                              : "Not available"
                            : `${k.unit === "peso" ? "₱" : ""}${decisionNumber(n)}${k.unit === "percent" ? "%" : k.unit === "days" ? " days" : ""}`}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
        <WeightedReadiness comparison={c} />
      </DecisionEvidence>
    </div>
  );
}
