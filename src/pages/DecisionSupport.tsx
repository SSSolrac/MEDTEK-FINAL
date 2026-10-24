import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Card, NoResults, PageHeader, State } from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { decisionSupportService } from "../services/api";
import type { Comparison } from "../types";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarios } from "../utils/logistics";
import { finalRecommendationReadiness } from "../utils/recommendation";
import ExploratoryDecision from "../components/ExploratoryDecision";
import {
  decisionScore,
  ReferenceWeightChart,
  CostServiceEvaluation,
  ServiceSnapshot,
} from "../components/DecisionVisuals";

function Results({ comparison: c }: { comparison: Comparison }) {
  const r = useResource(
    () => decisionSupportService.get(c),
    [c.id, c.recommendation],
  );
  const rec = c.recommendation ?? r.data;
  const final = finalRecommendationReadiness(c, rec);
  const scores = scenarios.map((scenario) => decisionScore(c, scenario));
  return (
    <>
      <Card
        title="Decision Summary"
        className={`decision-summary ${final.ready ? "ready" : "unavailable"}`}
      >
        <h3>
          {final.ready
            ? `${final.scenario} Recommended`
            : "Final recommendation unavailable"}
        </h3>
        {final.ready && <p>Based on the backend weighted evaluation.</p>}
      </Card>
      <Card title="Evidence scope">
        <p>
          Strict operating recommendation: {final.ready ? "READY" : "NOT_READY"}.
          A final decision requires all seven KPIs, complete logistics costs,
          resource capacity evidence, and an approved common scoring rule.
        </p>
        <p>
          Conditional scenario findings: NOT_READY — accepted conditional findings
          are not supplied by this stored comparison. Exploratory physical trials
          use hypothetical assumptions and do not establish an operating recommendation.
        </p>
      </Card>
      <Card title="Overall Weighted Scores">
        <div className="decision-pair decision-score-pair">
          {scenarios.map((scenario, index) => (
            <div key={scenario} className={scenario.toLowerCase()}>
              <span>{scenario} — Overall Score</span>
              <strong
                className={
                  isAvailable(scores[index])
                    ? undefined
                    : "decision-unavailable"
                }
              >
                {isAvailable(scores[index])
                  ? analyticalNumber(scores[index] as number)
                  : "Not Available"}
              </strong>
            </div>
          ))}
        </div>
      </Card>
      <ServiceSnapshot comparison={c} />
      <ReferenceWeightChart />
      <Card title="Cost–Service Evaluation">
        <CostServiceEvaluation comparison={c} finalReady={final.ready} />
      </Card>
      <div className="decision-actions">
        <Link className="text-link" to="/assumptions">
          Data & Assumptions
          <ArrowRight size={14} />
        </Link>
        <Link className="primary" to="/comparison">
          Review Scenario Comparison
          <ArrowRight size={16} />
        </Link>
      </div>
    </>
  );
}
export default function DecisionSupport() {
  const exploratory = useResource(() => decisionSupportService.exploratory());
  const { comparison, comparisonLoading, comparisonError, retryComparison } =
    useAnalysisContext();
  return (
    <div className="decision-support-page">
      <PageHeader eyebrow="DECISION SUPPORT" title="Decision Support" />
      <div className="decision-scenario-legend" aria-label="Scenario legend">
        {scenarios.map((scenario) => (
          <span key={scenario}>
            <i className={scenario.toLowerCase()} aria-hidden="true" />
            {scenario}
          </span>
        ))}
      </div>
      {exploratory.loading ? (
        <State loading />
      ) : exploratory.data ? (
        <ExploratoryDecision data={exploratory.data} refresh={exploratory.retry} />
      ) : <>
      {exploratory.error && <Card title="Exploratory comparison unavailable">
        <State error={exploratory.error} retry={exploratory.retry} />
      </Card>}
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
      </>}
    </div>
  );
}
