import type { CSSProperties, SyntheticEvent } from "react";
import { ArrowRight, Clock3, Download, Wallet } from "lucide-react";
import { Link } from "react-router-dom";
import type { Comparison } from "../../types";
import { isAvailable, whole } from "../../utils/format";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../../utils/logistics";
import { scoreMagnitude } from "../comparison/evaluationPresentation";
import { Card } from "../ui";
import { decisionMoney, decisionNumber, readyMetric } from "./presentation";

export type StabilityCase = {
  label: string;
  scores: readonly (number | null)[];
  preferred: string | null;
};

export type CostComponent = {
  label: string;
  values: (number | "Not applicable" | null)[];
};

export const preferredLabel = (value: string | null) =>
  value?.toUpperCase() === "CENTRALIZED"
    ? "Centralized"
    : value?.toUpperCase() === "DECENTRALIZED"
      ? "Decentralized"
      : value?.toUpperCase() === "TIE"
        ? "Tie"
        : "Not available";

const score = (value: number | null | undefined) =>
  isAvailable(value) ? decisionNumber(value, 3) : "Not available";

function advantage(
  values: (number | null)[],
  format: (value: number) => string,
) {
  const [central, direct] = values;
  if (central === null || direct === null)
    return { value: "Not available", favored: null };
  const delta = direct - central;
  return {
    value: format(Math.abs(delta)),
    favored: delta === 0 ? "Tie" : delta > 0 ? "Centralized" : "Decentralized",
  };
}

function positionCostTooltip(event: SyntheticEvent<HTMLDivElement>) {
  const bar = event.currentTarget;
  const tooltip = bar.querySelector<HTMLElement>(".decision-cost-tooltip");
  const card = bar.closest(".decision-cost-chart")?.getBoundingClientRect();
  if (!tooltip || !card || !tooltip.offsetWidth) return;
  const end = bar.querySelector("i")?.getBoundingClientRect();
  const row = bar.getBoundingClientRect();
  const gap = 6;
  const left = Math.max(card.left + gap, gap);
  const right = Math.min(
    card.right - gap,
    document.documentElement.clientWidth - gap,
  );
  const top = Math.max(card.top + gap, gap);
  const bottom = Math.min(
    card.bottom - gap,
    document.documentElement.clientHeight - gap,
  );
  const below = row.bottom + gap;
  tooltip.style.left = `${Math.max(left, Math.min(end?.right ?? row.left, right - tooltip.offsetWidth))}px`;
  tooltip.style.top = `${Math.max(
    top,
    Math.min(
      below + tooltip.offsetHeight <= bottom
        ? below
        : row.top - gap - tooltip.offsetHeight,
      bottom - tooltip.offsetHeight,
    ),
  )}px`;
}

function CostChart({ components }: { components: CostComponent[] }) {
  const maximum = Math.max(
    0,
    ...components.flatMap(({ values }) => values.filter(isAvailable)),
  );
  const idealStep = maximum / 7;
  const magnitude = maximum > 0 ? 10 ** Math.floor(Math.log10(idealStep)) : 1;
  const step =
    magnitude *
    ([1, 2, 2.5, 5, 10].find((value) => value * magnitude >= idealStep) ?? 10);
  const intervals = Math.ceil(maximum / step);
  const scale = step * intervals;
  const ticks = Array.from(
    { length: intervals + 1 },
    (_, index) => step * index,
  );
  const axisNumber = new Intl.NumberFormat("en-PH", {
    maximumSignificantDigits: 6,
  });
  const currency = new Intl.NumberFormat("en-PH", {
    style: "currency",
    currency: "PHP",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  return (
    <Card title="Logistics Cost Breakdown" className="decision-cost-chart">
      <div className="decision-chart-meta">
        <span>Simulated cost estimates · ₱ millions</span>
        <span className="decision-legend">
          {scenarios.map((scenario, index) => (
            <span key={scenario} data-scenario={index}>
              {scenario}
            </span>
          ))}
        </span>
      </div>
      {components.length === 0 ? (
        <p className="decision-muted">Cost components unavailable.</p>
      ) : (
        <div
          className="decision-cost-plot"
          role="group"
          aria-label="Simulated logistics costs by component"
        >
          <div className="decision-cost-grid" aria-hidden="true">
            {ticks.map((tick) => (
              <i
                key={tick}
                style={{ left: scale ? `${(tick / scale) * 100}%` : 0 }}
              />
            ))}
          </div>
          {components.map(({ label, values }) => (
            <div className="decision-cost-row" key={label}>
              <strong>{label}</strong>
              <div className="decision-cost-bars">
                {values.map((value, index) => {
                  const numeric = isAvailable(value);
                  const amount = numeric
                    ? currency.format(value)
                    : (value ?? "Unavailable");
                  const width = numeric && scale ? (value / scale) * 100 : 0;
                  return (
                    <div
                      className="decision-cost-bar"
                      key={scenarios[index]}
                      data-scenario={index}
                      tabIndex={0}
                      role="img"
                      aria-label={`${label}, ${scenarios[index]}: ${amount}`}
                      onMouseEnter={positionCostTooltip}
                      onFocus={positionCostTooltip}
                      style={{ "--bar-end": `${width}%` } as CSSProperties}
                    >
                      {numeric ? (
                        <i
                          className={
                            value === 0 ? "decision-cost-zero" : undefined
                          }
                          aria-hidden="true"
                        />
                      ) : (
                        <small
                          className="decision-cost-status"
                          aria-hidden="true"
                        >
                          {amount}
                        </small>
                      )}
                      <span className="decision-cost-tooltip" role="tooltip">
                        <strong>{label}</strong>
                        <span>{scenarios[index]}</span>
                        <span>{amount}</span>
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
          <div className="decision-cost-axis" aria-hidden="true">
            {ticks.map((tick) => (
              <span
                key={tick}
                style={{ left: scale ? `${(tick / scale) * 100}%` : 0 }}
              >
                {axisNumber.format(tick / 1e6)}
              </span>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

export function DecisionDashboard({
  comparison,
  recommendation,
  pending,
  products,
  horizon,
  scores,
  cases,
  components,
  individualReversals = 0,
  onExport,
}: {
  comparison: Comparison;
  recommendation: string | null;
  pending?: string;
  products?: number;
  horizon: number | null;
  scores: readonly (number | null)[];
  cases: StabilityCase[];
  components: CostComponent[];
  individualReversals?: number;
  onExport?: () => void;
}) {
  const [central, direct] = scores;
  const gap =
    isAvailable(central) && isAvailable(direct) ? direct - central : null;
  const cost = advantage(
    scenarios.map((s) => readyMetric(totalLogisticsCost(comparison, s))),
    decisionMoney,
  );
  const time = advantage(
    scenarios.map((s) =>
      readyMetric(
        scenarioMetric(
          comparison.kpis.find((k) => k.key === "leadTime"),
          s,
        ),
      ),
    ),
    (n) => `${n > 0 && n < 0.005 ? "<0.01" : decisionNumber(n)} days`,
  );
  const scope = [
    isAvailable(products) ? `${whole(products)} Evaluated Products` : null,
    isAvailable(horizon) ? `${horizon} Days` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="decision-results decision-final">
      <Card className="decision-hero">
        <div>
          <h2>Recommended Distribution Model</h2>
          <strong className="decision-model">
            {recommendation ?? "Recommendation Pending"}
          </strong>
          {scope && <p>{scope}</p>}
          {!recommendation && pending && <p role="status">{pending}</p>}
        </div>
        <dl className="decision-hero-scores">
          {scenarios.map((name, index) => (
            <div key={name}>
              <dt>{name} Weighted Score</dt>
              <dd>
                {score(scores[index])}
                {isAvailable(scores[index]) && <small> / 100</small>}
              </dd>
            </div>
          ))}
          <div>
            <dt>Score Advantage</dt>
            <dd>
              {gap === null
                ? "Not available"
                : gap === 0
                  ? "Tie"
                  : `${scoreMagnitude(gap)} pts`}
            </dd>
            {gap !== null && gap !== 0 && (
              <small>{gap < 0 ? "Centralized" : "Decentralized"}</small>
            )}
          </div>
        </dl>
      </Card>
      <div className="decision-main-grid">
        <Card title="Decision Rationale" className="decision-metrics">
          <p className="decision-muted">Evaluated simulation scenarios</p>
          <dl>
            {[
              { label: "Cost Advantage", icon: Wallet, ...cost },
              { label: "Delivery Speed Advantage", icon: Clock3, ...time },
            ].map(({ label, icon: Icon, value, favored }) => (
              <div key={label}>
                <dt>
                  <Icon size={16} aria-hidden="true" />
                  {label}
                </dt>
                <dd>{value}</dd>
                {favored && (
                  <small>
                    {favored === "Tie" ? "Tie" : `Favors ${favored}`}
                  </small>
                )}
              </div>
            ))}
          </dl>
        </Card>
        <Card title="Recommendation Stability">
          <div className="decision-stability-table">
            <table>
              <thead>
                <tr>
                  <th scope="col">Cost &amp; Capacity Condition</th>
                  <th scope="col">Centralized</th>
                  <th scope="col">Decentralized</th>
                  <th scope="col">Preferred Model</th>
                </tr>
              </thead>
              <tbody>
                {[
                  { label: "Baseline", scores, preferred: recommendation },
                  ...cases,
                ].map((entry) => (
                  <tr key={entry.label}>
                    <th scope="row">{entry.label}</th>
                    <td>{score(entry.scores[0])}</td>
                    <td>{score(entry.scores[1])}</td>
                    <td>{preferredLabel(entry.preferred)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!cases.length && (
            <p className="decision-muted">Sensitivity results unavailable.</p>
          )}
          {individualReversals > 0 && (
            <p className="decision-muted">
              Individual cases that change the preference: {individualReversals}
              . See CSV for details.
            </p>
          )}
        </Card>
      </div>
      <CostChart components={components} />
      <div className="decision-final-actions">
        {onExport && (
          <button className="secondary" onClick={onExport}>
            <Download size={16} aria-hidden="true" />
            Export Decision (CSV)
          </button>
        )}
        <Link className="primary" to="/comparison">
          View Scenario Comparison <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </div>
    </div>
  );
}
