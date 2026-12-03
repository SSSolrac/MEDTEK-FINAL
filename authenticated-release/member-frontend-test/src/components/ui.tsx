import { createContext, useContext, type ReactNode } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  AlertCircle,
  LoaderCircle,
} from "lucide-react";
import { Link } from "react-router-dom";
import type { Comparison, Forecast, KPI, Scenario } from "../types";
import {
  better,
  delta,
  benchmarkResult,
  value,
  whole,
  isAvailable,
  analyticalNumber,
} from "../utils/format";

export type ResultType =
  "Historical" | "Forecasted" | "Simulated" | "Assumption" | "Not Ready";

export function ResultBadge({ type }: { type: ResultType }) {
  return (
    <span className={`result-badge ${type === "Not Ready" ? "not-ready" : ""}`}>
      {type === "Not Ready" ? "Unavailable" : type === "Assumption" ? "Model input" : type}
    </span>
  );
}

export function salesQuantity(n: unknown, suffix = "") {
  return isAvailable(n) ? `${analyticalNumber(n)}${suffix}` : "Not available";
}

export function PartialEvidenceNotice({
  comparison,
  retry,
}: {
  comparison: Comparison;
  retry?: () => void;
}) {
  const errors = Object.entries(comparison.loadErrors ?? {});
  if (!errors.length) return null;
  return (
    <div className="card warning" role="status">
      <strong>Some stored evidence is unavailable</strong>
      <ul>
        {errors.map(([resource, message]) => (
          <li key={resource}>
            {resource === "kpis"
              ? "KPI results"
              : resource === "costs"
                ? "Cost results"
                : resource === "evaluation"
                  ? "Weighted evaluation"
                  : "Recommendation"}
            : {message}
          </li>
        ))}
      </ul>
      <p>
        Successfully loaded results remain available. Missing portions are not
        treated as zero.
      </p>
      {retry && (
        <button type="button" className="secondary" onClick={retry}>
          Retry unavailable evidence
        </button>
      )}
    </div>
  );
}

export const PageHeaderControlsContext = createContext<ReactNode>(null);

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  const controls = useContext(PageHeaderControlsContext);
  return (
    <header className="page-header">
      <div className="page-title">
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {controls ? (
        <div className="page-heading-actions">
          {action}
          {controls}
        </div>
      ) : (
        action
      )}
    </header>
  );
}

export function Card({
  title,
  subtitle,
  children,
  className = "",
  resultType,
}: {
  title?: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
  resultType?: ResultType;
}) {
  return (
    <section className={`card ${className}`}>
      {title && (
        <div className="card-heading">
          <h2>{title}</h2>
          {resultType && <ResultBadge type={resultType} />}
          {subtitle && <p>{subtitle}</p>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({
  label,
  value: content,
  note,
  icon,
}: {
  label: string;
  value: ReactNode;
  note?: string;
  icon?: ReactNode;
}) {
  return (
    <div className={`card stat${icon ? " stat-with-icon" : ""}`}>
      {icon && (
        <span className="stat-icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <div className="stat-label">{label}</div>
      <strong>{content}</strong>
      {note && <span>{note}</span>}
    </div>
  );
}

export function ScenarioBadge({ scenario }: { scenario: Scenario }) {
  return (
    <span className="scenario">
      <i className={scenario.toLowerCase()} />
      {scenario}
    </span>
  );
}

export function State({
  loading,
  error,
  empty,
  retry,
}: {
  loading?: boolean;
  error?: string;
  empty?: string;
  retry?: () => void;
}) {
  return (
    <div className="card state" role={error ? "alert" : "status"}>
      {loading ? (
        <>
          <LoaderCircle size={20} className="spin" aria-hidden="true" />
          <h2>Loading analysis</h2>
        </>
      ) : error ? (
        <>
          <AlertCircle />
          <h2>Unable to load analysis</h2>
          <p>{error}</p>

          {retry && (
            <button className="secondary" onClick={retry}>
              Try again
            </button>
          )}
        </>
      ) : (
        <>
          <h2>{empty || "No data available"}</h2>
        </>
      )}
    </div>
  );
}

export function NoResults() {
  return (
    <Card>
      <div className="state">
        <div className="eyebrow">COMPARISON REQUIRED</div>

        <h2>No comparison results available yet</h2>

        <p>
          Stored simulation results are required to view a comparison. New
          simulation execution from the frontend is not connected yet.
        </p>

        <Link className="primary" to="/simulation">
          View Simulation
          <ArrowRight size={16} />
        </Link>
      </div>
    </Card>
  );
}

export function ForecastSummary({ forecast }: { forecast: Forecast }) {
  return (
    <div className="stats">
      <Stat
        label={
          forecast.filters.region === "All Regions"
            ? "Forecasted Sales"
            : "Allocated Regional Sales"
        }
        value={salesQuantity(forecast.demand)}
        note={
          forecast.filters.region === "All Regions"
            ? "Units across the forecast period"
            : "Product forecast × historical regional share"
        }
      />

      <Stat
        label="Products covered"
        value={salesQuantity(forecast.products)}
        note={forecast.filters.product}
      />

      <Stat
        label="Regions covered"
        value={salesQuantity(forecast.regions)}
        note={forecast.filters.region}
      />

      <Stat
        label="Selected forecast model"
        value={forecast.selectedModel}
        note="Product-level selection"
      />
    </div>
  );
}

export function ComparisonTable({ kpis }: { kpis: KPI[] }) {
  if (!kpis.length) {
    return <State />;
  }

  return (
    <div
      className="table-scroll"
      role="region"
      aria-label="Scenario KPI comparison"
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            <th>KPI</th>

            <th className="numeric">
              <ScenarioBadge scenario="Centralized" />
            </th>

            <th className="numeric">
              <ScenarioBadge scenario="Decentralized" />
            </th>

            <th className="numeric">Delta¹</th>

            <th>Better performer</th>

            <th>Benchmark</th>
          </tr>
        </thead>

        <tbody>
          {kpis.map((k) => (
            <tr key={k.key}>
              <th>{k.label}</th>

              <td className="numeric">
                {value(k.centralized, k.unit, k.status)}
              </td>

              <td className="numeric">
                {value(k.decentralized, k.unit, k.status)}
              </td>

              <td className="numeric">{delta(k)}</td>

              <td>{better(k)}</td>

              <td>
                {k.benchmark !== undefined ? (
                  <>
                    <span>
                      {k.direction === "lower"
                        ? "≤ "
                        : k.direction === "range"
                          ? ""
                          : "≥ "}

                      {value(k.benchmark, k.unit)}

                      {k.upper !== undefined
                        ? ` – ${value(k.upper, k.unit)}`
                        : ""}
                    </span>

                    <small>
                      Centralized {benchmarkResult(k.centralized, k)} ·
                      Decentralized {benchmarkResult(k.decentralized, k)}
                    </small>
                  </>
                ) : (
                  <span className="muted">No approved benchmark</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="table-note">
        ¹ Decentralized minus centralized. Percentage differences are percentage
        points (pp). Benchmark results are shown only when an approved benchmark
        is available.
      </p>
    </div>
  );
}

export function NextLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link className="text-link" to={to}>
      {children}
      <ArrowUpRight size={16} />
    </Link>
  );
}
