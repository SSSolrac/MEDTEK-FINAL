import {
  Card,
  NoResults,
  PageHeader,
  ScenarioBadge,
  State,
} from "../components/ui";
import { useAnalysisContext, useResource } from "../services/state";
import { decisionSupportService } from "../services/api";
import type { Comparison } from "../types";
import { value, delta, whole, unavailable } from "../utils/format";
function Results({ comparison: c }: { comparison: Comparison }) {
  const r = useResource(() => decisionSupportService.get(c), [c.id]);
  if (r.loading || r.error || !r.data)
    return (
      <State
        loading={r.loading}
        error={r.error}
        retry={r.retry}
        empty="Recommendation unavailable for this comparison"
      />
    );
  const rec = r.data;
  if ((rec.status && rec.status !== "READY") || !rec.scenario)
    return <State empty={unavailable(rec.status)} />;
  const cost = c.kpis.find((k) => k.key === "cost");
  return (
    <>
      <section className={`card recommendation ${rec.scenario.toLowerCase()}`}>
        <div className="eyebrow">RECOMMENDED CONFIGURATION</div>
        <h2>
          <ScenarioBadge scenario={rec.scenario} /> distribution
        </h2>
        <p>{rec.summary}</p>
        <div className="recommendation-meta">
          Demand basis: {whole(c.forecast.demand)} units ·{" "}
          {c.forecast.filters.period} · {c.forecast.selectedModel}
        </div>
      </section>
      <div className="grid">
        <Card title="Cost evidence">
          {!cost && <State />}
          {cost && (
            <dl className="details">
              <div>
                <dt>Centralized logistics cost</dt>
                <dd>{value(cost.centralized, cost.unit, cost.status)}</dd>
              </div>
              <div>
                <dt>Decentralized logistics cost</dt>
                <dd>{value(cost.decentralized, cost.unit, cost.status)}</dd>
              </div>
              <div>
                <dt>Decentralized minus centralized</dt>
                <dd>{delta(cost)}</dd>
              </div>
            </dl>
          )}
        </Card>
        <Card title="Key trade-off">
          <p className="tradeoff-copy">{rec.tradeoff}</p>
        </Card>
      </div>
      <Card title="Service and operational evidence">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th className="numeric">Centralized</th>
                <th className="numeric">Decentralized</th>
                <th className="numeric">Delta</th>
              </tr>
            </thead>
            <tbody>
              {!c.kpis.some((k) => k.key !== "cost") && (
                <tr>
                  <td colSpan={4}>No data available</td>
                </tr>
              )}
              {c.kpis
                .filter((k) => k.key !== "cost")
                .map((k) => (
                  <tr key={k.key}>
                    <th>{k.label}</th>
                    <td className="numeric">
                      {value(k.centralized, k.unit, k.status)}
                    </td>
                    <td className="numeric">
                      {value(k.decentralized, k.unit, k.status)}
                    </td>
                    <td className="numeric">{delta(k)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="Recommendation basis">
        {!rec.basis.length && <State />}
        <ul className="basis-list">
          {rec.basis.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      </Card>
      <div className="disclaimer">
        <strong>Management judgment remains essential</strong>
        <p>
          This recommendation is based on forecasted demand, available
          historical data, and defined simulation assumptions. Final operational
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
