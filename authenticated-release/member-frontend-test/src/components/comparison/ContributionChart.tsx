import { useId, type CSSProperties } from "react";
import { Info } from "lucide-react";
import {
  contributionDifference,
  scoreNumber,
  scoreMagnitude,
} from "./evaluationPresentation";
import type { ComparisonCriterion } from "./evaluationPresentation";
import { Card } from "../ui";

const shortLabels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "OTIF",
  LEAD_TIME: "Lead Time",
  ORDER_FULFILLMENT_RATE: "Fulfillment",
  PRODUCT_AVAILABILITY: "Availability",
  STOCKOUT_EVENT_RATE: "Stockout Rate",
  RESOURCE_UTILIZATION: "Utilization",
};

const otifDefinition = "On-Time In-Full (Delivery Service Level)";

export function ContributionChart({
  rows,
  caption,
}: {
  rows: ComparisonCriterion[];
  caption?: string | null;
}) {
  const titleId = useId();
  const helpId = useId();
  const differences = rows.map((row) => ({
    row,
    delta: contributionDifference(row),
  }));
  const maximum = Math.max(
    ...differences.map(({ delta }) => Math.abs(delta)),
    0,
  );
  const bound = Math.max(10, Math.ceil(maximum / 10) * 10);
  const ticks = [-bound, -bound / 2, 0, bound / 2, bound];

  return (
    <Card className="comparison-contribution-panel">
      <div className="comparison-chart-heading">
        <h2 id={titleId}>Weighted Score Difference by Criterion</h2>
        <span className="comparison-chart-help">
          <button
            type="button"
            aria-label="About weighted score differences"
            aria-describedby={helpId}
          >
            <Info size={16} aria-hidden="true" />
          </button>
          <span id={helpId} className="comparison-chart-tooltip" role="tooltip">
            Decentralized weighted contribution minus Centralized for each
            criterion. Negative values favor Centralized. Positive values favor
            Decentralized. Tie indicates equal supplied contributions.
          </span>
        </span>
      </div>
      <p className="comparison-chart-subtitle">Decentralized − Centralized</p>
      <div
        className="comparison-chart"
        role="group"
        aria-labelledby={titleId}
        style={{ "--comparison-criterion-count": rows.length } as CSSProperties}
      >
        <div className="comparison-chart-directions">
          <span>Favors Centralized</span>
          <span>Favors Decentralized</span>
        </div>
        {differences.map(({ row, delta }) => {
          const isOtif = row.code === "DELIVERY_SERVICE_LEVEL_OTIF";
          const label = shortLabels[row.code] ?? row.label;
          const signed =
            delta === 0
              ? "Tie"
              : `${delta > 0 ? "+" : "−"}${scoreMagnitude(delta)}`;
          const barEnd = 50 + (delta / bound) * 50;
          return (
            <div
              key={row.code}
              className="comparison-chart-row"
              tabIndex={0}
              aria-label={`${isOtif ? otifDefinition : label}, ${signed}. Centralized ${row.values[0].contribution}, Decentralized ${row.values[1].contribution}. Exact difference ${delta} weighted score points.`}
              role="img"
            >
              <span className="comparison-chart-label">{label}</span>
              <div className="comparison-chart-track" aria-hidden="true">
                <span
                  className="comparison-chart-value"
                  data-direction={
                    delta === 0 ? "tie" : delta < 0 ? "negative" : "positive"
                  }
                  style={{ "--bar-end": `${barEnd}%` } as CSSProperties}
                >
                  {signed}
                </span>
                <svg
                  className="comparison-chart-plot"
                  viewBox="0 0 100 18"
                  preserveAspectRatio="none"
                >
                  <path
                    d="M0 0V18 M25 0V18 M75 0V18 M100 0V18"
                    className="comparison-chart-grid"
                  />
                  <path
                    d={delta === 0 ? "M50 0V18" : "M50 -16V18"}
                    className="comparison-chart-zero"
                  />
                  {delta !== 0 && (
                    <rect
                      x={Math.min(50, barEnd)}
                      y={4}
                      width={(Math.abs(delta) / bound) * 50}
                      height={10}
                      fill={
                        delta < 0
                          ? "var(--scenario-centralized)"
                          : "var(--scenario-decentralized)"
                      }
                    />
                  )}
                </svg>
              </div>
              <span className="comparison-chart-tooltip" role="tooltip">
                {isOtif && (
                  <strong>
                    {otifDefinition}
                    <br />
                  </strong>
                )}
                Centralized {scoreNumber(row.values[0].contribution!)} ·
                Decentralized {scoreNumber(row.values[1].contribution!)}
              </span>
            </div>
          );
        })}
        <div className="comparison-chart-axis" aria-hidden="true">
          {ticks.map((tick, index) => (
            <span key={tick} style={{ left: `${index * 25}%` }}>
              {tick < 0 ? "−" : tick > 0 ? "+" : ""}
              {scoreNumber(Math.abs(tick), 0)}
            </span>
          ))}
        </div>
        <div className="comparison-chart-axis-label">Weighted Score (pts)</div>
      </div>
      {caption && <p className="comparison-chart-caption">{caption}</p>}
    </Card>
  );
}
