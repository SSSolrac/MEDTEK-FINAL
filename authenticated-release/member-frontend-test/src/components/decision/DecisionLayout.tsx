import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Card } from "../ui";
export function DecisionSummary({
  recommendation,
  status,
  scope,
  approval,
}: {
  recommendation: string;
  status: string;
  scope: string;
  approval?: string;
}) {
  return (
    <Card className="decision-summary">
      <div className="decision-summary-heading">
        <h2>{recommendation}</h2>
        <span className="decision-status" role="status">
          {status}
        </span>
      </div>
      <div className="decision-summary-context">
        <p>{scope}</p>
        {approval && (
          <div className="decision-approval">
            <span>Company approval</span>
            <strong>{approval}</strong>
          </div>
        )}
      </div>
    </Card>
  );
}
export function DecisionRationale({
  support,
  tradeoff,
  strongest = false,
}: {
  support: string;
  tradeoff: string;
  strongest?: boolean;
}) {
  return (
    <Card title="Decision rationale" className="decision-rationale">
      <dl>
        <div>
          <dt>
            {strongest ? "Strongest supporting factor" : "Available evidence"}
          </dt>
          <dd>{support}</dd>
        </div>
        <div>
          <dt>Main trade-off</dt>
          <dd>{tradeoff}</dd>
        </div>
      </dl>
      <Link className="text-link" to="/comparison">
        View scenario comparison <ArrowRight size={14} />
      </Link>
    </Card>
  );
}
export type DecisionCondition = {
  label: string;
  status: string;
  detail?: string;
};
export function DecisionConditions({ items }: { items: DecisionCondition[] }) {
  return (
    <Card title="Decision conditions" className="decision-conditions">
      <ul>
        {items.map((item) => (
          <li key={item.label}>
            <div>
              <strong>{item.label}</strong>
              <span>{item.status}</span>
            </div>
            {item.detail && <p>{item.detail}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}
export function DecisionEvidence({ children }: { children: ReactNode }) {
  return (
    <details className="card decision-methodology">
      <summary>Methodology &amp; evidence</summary>
      {children}
      <div className="decision-evidence-links">
        <Link className="text-link" to="/assumptions">
          Data &amp; Assumptions <ArrowRight size={14} />
        </Link>
        <Link className="text-link" to="/simulation">
          Inspect simulation evidence <ArrowRight size={14} />
        </Link>
      </div>
    </details>
  );
}
