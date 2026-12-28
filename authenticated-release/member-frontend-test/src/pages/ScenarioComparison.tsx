import { useState } from "react";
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
import { ResearchScope } from "../components/ResearchInputs";
import { exportEvaluationCsv } from "../components/comparison/evaluationCsv";
import { whole } from "../utils/format";
import { scenarios } from "../utils/logistics";
import { storedPeriod } from "../utils/storedRun";
import {
  evaluationPresentation,
  criterionDirection,
  scoreNumber,
  scoreMagnitude,
  weightingProfileLabel,
  scoreGapExplanation,
  type CriterionValue,
} from "../components/comparison/evaluationPresentation";
import { ContributionChart } from "../components/comparison/ContributionChart";
import "../styles/scenario-comparison.css";

type Measure = "contribution" | "normalized" | "raw";
const measureLabels = {
  contribution: "Weighted Contributions",
  normalized: "Normalized Scores · / 100",
  raw: "Raw KPI Values · Original Units",
};
function displayValue(value: CriterionValue, measure: Measure) {
  const n = value[measure];
  if (n === null)
    return value.status.includes("PROVISIONAL")
      ? "Provisional"
      : "Not available";
  if (measure !== "raw" && value.status !== "READY")
    return value.status.includes("PROVISIONAL") ? "Provisional" : "Unavailable";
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
  const weights =
    view?.rows.flatMap(({ weight }) => (weight === null ? [] : [weight])) ?? [];
  const totalWeight =
    weights.length && weights.length === view?.rows.length
      ? weights.reduce((total, weight) => total + weight, 0)
      : null;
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
          c &&
          view && (
            <button
              className="secondary"
              onClick={() => exportEvaluationCsv(c, view, research)}
            >
              <Download size={16} />
              Export Evaluation (CSV)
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
              {!research && (
                <span className="comparison-result-status">
                  {provisional
                    ? "Provisional"
                    : view.ranked
                      ? "Stored evaluation"
                      : "Incomplete evidence"}
                </span>
              )}
            </div>
            <p className="comparison-result-context">
              {research
                ? `${whole(research.products)} Evaluated Products${view.horizonDays === null ? "" : ` · ${view.horizonDays} Days`} · Matched Workload`
                : `Stored run · ${storedPeriod(c.storedRun)} · ${view.profile ? weightingProfileLabel(view.profile, false) : "Weights not supplied"}${view.ranked ? "" : " · No final ranking."}`}
            </p>
            {research && <ResearchScope data={research} />}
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
                <span>Score Gap</span>
                <strong
                  title={
                    view.gap === null
                      ? "Ranking unavailable"
                      : String(Math.abs(view.gap))
                  }
                >
                  {view.gap === null
                    ? "—"
                    : `${scoreMagnitude(view.gap)} points`}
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
                <h2>Weighted Criteria</h2>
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
                            {row.code === "STOCKOUT_EVENT_RATE"
                              ? "Stockout Rate"
                              : row.label}
                            <small>
                              {criterionDirection(row.direction)}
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
                                      : "Unavailable"}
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
                  {measure === "contribution" && view.rows.length > 0 && (
                    <tfoot>
                      <tr>
                        <th scope="row">Total</th>
                        <td>
                          {totalWeight === null
                            ? "Not supplied"
                            : `${scoreNumber(totalWeight, Number.isInteger(totalWeight) ? 0 : 3)}%`}
                        </td>
                        {view.scores.map((score, index) => (
                          <td key={scenarios[index]}>
                            {score === null
                              ? "Not available"
                              : scoreNumber(score)}
                          </td>
                        ))}
                      </tr>
                    </tfoot>
                  )}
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
          <div className="comparison-actions">
            <Link className="primary" to="/decision">
              Review Recommendation <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
