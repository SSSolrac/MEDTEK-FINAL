import type { ReactNode } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  LoaderCircle,
  AlertCircle,
} from "lucide-react";
import { Link } from "react-router-dom";
import type { Forecast, KPI, Scenario } from "../types";
import {
  better,
  delta,
  benchmarkResult,
  value,
  whole,
} from "../utils/format";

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
  return (
    <header className="page-header">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </header>
  );
}

export function Card({
  title,
  subtitle,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {title && (
        <div className="card-heading">
          <h2>{title}</h2>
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
}: {
  label: string;
  value: ReactNode;
  note: string;
}) {
  return (
    <div className="card stat">
      <div className="stat-label">{label}</div>
      <strong>{content}</strong>
      <span>{note}</span>
    </div>
  );
}

export function ScenarioBadge({
  scenario,
}: {
  scenario: Scenario;
}) {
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
    <div
      className="card state"
      role={error ? "alert" : "status"}
    >
      {loading ? (
        <>
          <LoaderCircle className="spin" />
          <h2>Loading analysis</h2>
        </>
      ) : error ? (
        <>
          <AlertCircle />
          <h2>Unable to load analysis</h2>
          <p>{error}</p>

          {retry && (
            <button
              className="secondary"
              onClick={retry}
            >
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
        <div className="eyebrow">
          COMPARISON REQUIRED
        </div>

        <h2>
          No comparison results available yet
        </h2>

        <p>
          Stored simulation results are required to view a comparison.
          New simulation execution from the frontend is not connected yet.
        </p>

        <Link
          className="primary"
          to="/simulation"
        >
          View Stored Simulation
          <ArrowRight size={16} />
        </Link>
      </div>
    </Card>
  );
}

export function ForecastSummary({
  forecast,
}: {
  forecast: Forecast;
}) {
  return (
    <div className="stats">
      <Stat
        label={
          forecast.filters.region === "All Regions"
            ? "Forecasted demand"
            : "Allocated regional demand"
        }
        value={whole(forecast.demand)}
        note={
          forecast.filters.region === "All Regions"
            ? "Units across the forecast period"
            : "Product forecast × historical regional share"
        }
      />

      <Stat
        label="Products covered"
        value={whole(forecast.products)}
        note={forecast.filters.product}
      />

      <Stat
        label="Regions covered"
        value={whole(forecast.regions)}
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

export function ComparisonTable({
  kpis,
}: {
  kpis: KPI[];
}) {
  if (!kpis.length) {
    return <State />;
  }

  return (
    <div className="table-scroll">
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

            <th className="numeric">
              Delta¹
            </th>

            <th>
              Better performer
            </th>

            <th>
              Benchmark
            </th>
          </tr>
        </thead>

        <tbody>
          {kpis.map((k) => (
            <tr key={k.key}>
              <th>{k.label}</th>

              <td className="numeric">
                {value(
                  k.centralized,
                  k.unit,
                  k.status,
                )}
              </td>

              <td className="numeric">
                {value(
                  k.decentralized,
                  k.unit,
                  k.status,
                )}
              </td>

              <td className="numeric">
                {delta(k)}
              </td>

              <td>
                {better(k)}
              </td>

              <td>
                {k.benchmark !== undefined ? (
                  <>
                    <span>
                      {k.direction === "lower"
                        ? "≤ "
                        : k.direction === "range"
                          ? ""
                          : "≥ "}

                      {value(
                        k.benchmark,
                        k.unit,
                      )}

                      {k.upper !== undefined
                        ? ` – ${value(
                            k.upper,
                            k.unit,
                          )}`
                        : ""}
                    </span>

                    <small>
                      Centralized{" "}
                      {benchmarkResult(
                        k.centralized,
                        k,
                      )}{" "}
                      · Decentralized{" "}
                      {benchmarkResult(
                        k.decentralized,
                        k,
                      )}
                    </small>
                  </>
                ) : (
                  <span className="muted">
                    No approved benchmark
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="table-note">
        ¹ Decentralized minus centralized.
        Percentage differences are percentage
        points (pp). Benchmark results are shown
        only when an approved benchmark is
        available.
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
    <Link
      className="text-link"
      to={to}
    >
      {children}
      <ArrowUpRight size={16} />
    </Link>
  );
}
