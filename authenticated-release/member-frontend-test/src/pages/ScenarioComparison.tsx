import { useState } from "react";
import { downloadResearchEvidence } from "../services/researchEvaluation";
import { Link } from "react-router-dom";
import { ArrowRight, Download } from "lucide-react";
import {
  Card,
  NoResults,
  State,
  PageHeader,
  PartialEvidenceNotice,
} from "../components/ui";
import { useAnalysisContext } from "../services/state";
import { exportReport } from "../utils/report";
import { scenarios } from "../utils/logistics";
import { storedPeriod } from "../utils/storedRun";
import { finalRecommendationReadiness } from "../utils/recommendation";
import {
  evaluationPresentation,
  criterionDirection,
  scoreNumber,
  weightingProfileLabel,
  missingEvidenceLabel,
  scoreGapExplanation,
  type CriterionValue,
} from "../components/comparison/evaluationPresentation";
import { ContributionChart } from "../components/comparison/ContributionChart";
import "../styles/scenario-comparison.css";

type Measure = "contribution" | "normalized" | "raw";
const measureLabels = {
  contribution: "Weighted contributions",
  normalized: "Normalized scores · / 100",
  raw: "Raw KPI values · original units",
};
function displayValue(value: CriterionValue, measure: Measure) {
  const n = value[measure];
  if (n === null)
    return value.status.includes("PROVISIONAL")
      ? "Provisional"
      : "Not available";
  if (measure !== "raw" && value.status !== "READY")
    return value.status.includes("PROVISIONAL") ? "Provisional" : "Not ready";
  return measure !== "raw"
    ? scoreNumber(n)
    : `${value.unit === "PHP" ? "₱" : ""}${scoreNumber(n, 2)}${value.unit === "%" ? "%" : value.unit === "days" ? " days" : value.unit && value.unit !== "PHP" ? ` ${value.unit}` : ""}`;
}
export default function ScenarioComparison() {
  const {
    comparison: storedComparison,
    researchComparison,
    researchAdvisory,
    comparisonLoading,
    comparisonError,
    retryComparison,
  } = useAnalysisContext();
  const c = researchComparison ?? storedComparison;
  const research = researchAdvisory?.data;
  const [selectedMeasure, setSelectedMeasure] = useState<Measure | null>(null);
  const view = c ? evaluationPresentation(c, research) : null;
  const measure =
    selectedMeasure ??
    (view?.rows.some((row) => row.values.some((v) => v.contribution !== null))
      ? "contribution"
      : "raw");
  const driver = view ? scoreGapExplanation(view) : null;
  const provisional =
    view?.status.includes("PROVISIONAL") ||
    view?.rows.some((row) =>
      row.values.some((value) => value.status.includes("PROVISIONAL")),
    );
  const result = view?.ranked
    ? view.gap === 0
      ? "Equal overall scores"
      : `${view.gap! < 0 ? "Centralized" : "Decentralized"} scored higher`
    : provisional
      ? "Provisional evaluation · ranking unavailable"
      : "Ranking unavailable";
  return (
    <div
      className="scenario-comparison-page comparison-dashboard"
      data-research={research ? "true" : undefined}
    >
      <PageHeader
        eyebrow=""
        title="Scenario Comparison"
        action={
          c && (
            <button
              className="secondary"
              onClick={() =>
                research ? downloadResearchEvidence(research) : exportReport(c)
              }
            >
              <Download size={16} />
              {research ? "Download research evaluation" : "Export Report"}
            </button>
          )
        }
      />
      {!research && (comparisonLoading || comparisonError) ? (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      ) : !c || !view ? (
        <NoResults />
      ) : (
        <>
          <Card className="comparison-result">
            <div className="comparison-result-heading">
              <h2>{result}</h2>
              <span className="comparison-result-status">
                {research
                  ? "Research only"
                  : provisional
                    ? "Provisional"
                    : view.ranked
                      ? "Stored evaluation"
                      : "Incomplete evidence"}
              </span>
            </div>
            <p className="comparison-result-context">
              {research
                ? `${research.products} modeled products${view.horizonDays === null ? "" : ` · ${view.horizonDays} days`} · Fixed paired workload · ${weightingProfileLabel(view.profile, true)} · Company approval not granted.`
                : `Stored run · ${storedPeriod(c.storedRun)} · ${view.profile ? weightingProfileLabel(view.profile, false) : "Weights not supplied"}${view.ranked ? "" : " · No final ranking."}`}
            </p>
            <div className="comparison-score-grid">
              {scenarios.map((scenario, index) => (
                <div key={scenario}>
                  <span>
                    <i className={scenario.toLowerCase()} />
                    {scenario}
                  </span>
                  <strong
                    title={
                      view.scores[index] === null
                        ? "Not available"
                        : String(view.scores[index])
                    }
                  >
                    {view.scores[index] === null
                      ? "Not available"
                      : `${scoreNumber(view.scores[index]!)} / 100`}
                  </strong>
                </div>
              ))}
              <div>
                <span>Score gap</span>
                <strong
                  title={
                    view.gap === null
                      ? "Ranking unavailable"
                      : String(Math.abs(view.gap))
                  }
                >
                  {view.gap === null
                    ? "—"
                    : `${scoreNumber(Math.abs(view.gap))} points`}
                </strong>
                {(view.gap === null || view.gap === 0) && (
                  <small>
                    {view.gap === null
                      ? "Requires ready ranking evidence"
                      : "Tie"}
                  </small>
                )}
              </div>
            </div>
          </Card>
          {Object.keys(c.loadErrors ?? {}).length > 0 && (
            <details className="comparison-load-evidence">
              <summary>Some stored evidence is unavailable</summary>
              <PartialEvidenceNotice comparison={c} retry={retryComparison} />
            </details>
          )}
          <div
            className={`comparison-analysis${view.contributionsReady ? " has-chart" : ""}`}
          >
            <Card className="comparison-criteria-panel">
              <div className="card-heading comparison-criteria-header">
                <h2>Weighted criteria</h2>
                <select
                  id="comparison-measure"
                  aria-label="Criteria display mode"
                  value={measure}
                  onChange={(e) =>
                    setSelectedMeasure(e.target.value as Measure)
                  }
                >
                  {Object.entries(measureLabels).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="comparison-table-scroll">
                <table className="comparison-criteria-table">
                  <caption>{measureLabels[measure]}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Criterion</th>
                      <th scope="col">Weight</th>
                      {scenarios.map((s) => (
                        <th scope="col" key={s}>
                          <i className={s.toLowerCase()} />
                          {s}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {view.rows.length ? (
                      view.rows.map((row) => (
                        <tr key={row.code}>
                          <th scope="row">
                            {row.label}
                            <small>
                              {criterionDirection(row.direction)}
                              {row.code === "STOCKOUT_EVENT_RATE"
                                ? " · Tolerance-adjusted"
                                : row.code === "RESOURCE_UTILIZATION"
                                  ? " · Modeled capacity"
                                  : ""}
                              {row.values[0][measure] !== null &&
                                row.values[0][measure] ===
                                  row.values[1][measure] &&
                                row.values.every(
                                  (v) =>
                                    measure === "raw" || v.status === "READY",
                                ) && (
                                  <span className="comparison-tie"> · Tie</span>
                                )}
                            </small>
                          </th>
                          <td>
                            {row.weight === null
                              ? "Not supplied"
                              : `${scoreNumber(row.weight, Number.isInteger(row.weight) ? 0 : 3)}%`}
                          </td>
                          {row.values.map((value, index) => (
                            <td
                              key={scenarios[index]}
                              title={
                                value[measure] === null
                                  ? (value.blocker ?? "Not supplied")
                                  : String(value[measure])
                              }
                            >
                              {displayValue(value, measure)}
                              {measure === "raw" &&
                                value.status !== "READY" && (
                                  <small>
                                    {value.status.includes("PROVISIONAL")
                                      ? "Provisional"
                                      : "Not ready"}
                                  </small>
                                )}
                            </td>
                          ))}
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={4}>Weighted criteria not supplied.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {measure !== "contribution" && (
                <p className="comparison-note">
                  {measure === "normalized"
                    ? "Normalized scores are supplied by the evaluation; higher is better."
                    : "Raw KPI values retain their original units and scoring direction."}
                </p>
              )}
              {!view.contributionsReady && (
                <p className="comparison-note">
                  Complete paired weighted contributions are unavailable; no
                  score-gap chart is shown.
                </p>
              )}
            </Card>
            {view.contributionsReady && (
              <ContributionChart rows={view.rows} caption={driver} />
            )}
          </div>
          <details className="card comparison-methodology">
            <summary>Evaluation methodology &amp; evidence</summary>
            <p>
              Scores, weights, normalization and contributions are supplied by
              the evaluation. Raw KPI direction is shown per criterion; no
              scores are recalculated in this page.
            </p>
            <dl>
              <div>
                <dt>Weighting profile</dt>
                <dd>{view.profile ?? "Not supplied"}</dd>
              </div>
              <div>
                <dt>Missing-evidence policy</dt>
                <dd title={view.missingPolicy ?? undefined}>
                  {missingEvidenceLabel(view.missingPolicy)}
                </dd>
              </div>
              <div>
                <dt>Evidence ID</dt>
                <dd>
                  {research?.advisory_id ??
                    c.evaluation?.evaluationId ??
                    c.storedRun?.simulationRunId ??
                    "Not supplied"}
                </dd>
              </div>
            </dl>
            {!research &&
              finalRecommendationReadiness(c).blockers.length > 0 && (
                <ul>
                  {finalRecommendationReadiness(c).blockers.map((blocker) => (
                    <li key={blocker}>{blocker}</li>
                  ))}
                </ul>
              )}
            <div className="comparison-methodology-scroll">
              <table className="comparison-methodology-table">
                <thead>
                  <tr>
                    <th scope="col">Criterion</th>
                    <th scope="col">Scenario</th>
                    <th scope="col">Raw KPI</th>
                    <th scope="col">Normalized / 100</th>
                    <th scope="col">Weighted contribution (points)</th>
                  </tr>
                </thead>
                <tbody>
                  {view.rows.flatMap((row) =>
                    row.values.map((value, index) => (
                      <tr key={`${row.code}:${scenarios[index]}`}>
                        {index === 0 && (
                          <th scope="rowgroup" rowSpan={2}>
                            {row.label}
                            <small>{criterionDirection(row.direction)}</small>
                            {row.values.some((v) => v.blocker) && (
                              <details>
                                <summary>Readiness notes</summary>
                                {row.values.map(
                                  (v, i) =>
                                    v.blocker && (
                                      <p key={scenarios[i]}>
                                        {scenarios[i]}: {v.blocker}
                                      </p>
                                    ),
                                )}
                              </details>
                            )}
                          </th>
                        )}
                        <th scope="row">
                          {scenarios[index]}
                          {value.status !== "READY" && (
                            <small>
                              {value.status.includes("PROVISIONAL")
                                ? "Provisional"
                                : "Not ready"}
                            </small>
                          )}
                        </th>
                        {(["raw", "normalized", "contribution"] as const).map(
                          (key) => (
                            <td
                              key={key}
                              title={
                                value[key] === null
                                  ? "Not supplied"
                                  : String(value[key])
                              }
                            >
                              {value[key] === null
                                ? "Not available"
                                : key === "raw"
                                  ? displayValue(value, "raw")
                                  : scoreNumber(value[key]!)}
                            </td>
                          ),
                        )}
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
            <Link className="text-link" to="/simulation">
              Inspect simulation run evidence <ArrowRight size={14} />
            </Link>
          </details>
          <div className="comparison-actions">
            <Link className="text-link" to="/assumptions">
              Data &amp; Assumptions <ArrowRight size={14} />
            </Link>
            <Link className="primary" to="/decision">
              Review recommendation <ArrowRight size={16} />
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
