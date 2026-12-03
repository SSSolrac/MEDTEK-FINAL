import type { Comparison, KPI } from "../types";
import type { ResearchAdvisoryResponse } from "../services/api";
import { analyticalNumber, isAvailable } from "../utils/format";
import { scenarios } from "../utils/logistics";
import { simulationDisplayRows } from "../utils/simulationPresentation";

const twoDecimals = (n: number) =>
  new Intl.NumberFormat("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n);
const formatted = (amount: number, unit: KPI["unit"]) =>
  unit === "peso"
    ? `₱${twoDecimals(amount)}`
    : `${unit === "percent" || unit === "days" ? twoDecimals(amount) : analyticalNumber(amount)}${unit === "percent" ? "%" : unit === "days" ? " days" : ""}`;

export function SimulationKpis({ comparison }: { comparison: Comparison }) {
  const { primary } = simulationDisplayRows(comparison);
  return (
    <div className="simulation-table-wrap">
      <table className="simulation-results-table">
        <thead>
          <tr>
            <th scope="col">Metric</th>
            {scenarios.map((scenario) => (
              <th scope="col" key={scenario}>
                <i className={scenario.toLowerCase()} aria-hidden="true" />
                {scenario}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {primary.map(({ key, label, unit, basis, values }) => (
            <tr key={key}>
              <th scope="row">
                {label}
                {basis && (
                  <span className="simulation-measurement-basis">
                    . {basis}.
                  </span>
                )}
              </th>
              {values.map(({ amount, status }, index) => {
                const display =
                  amount === null ? null : formatted(amount, unit);
                return (
                  <td key={scenarios[index]} title={display ?? undefined}>
                    {display ?? (
                      <span className="simulation-missing-value">
                        {status === "PROVISIONAL"
                          ? "Provisional"
                          : status === "NOT_READY"
                            ? "Unavailable"
                            : "Not available"}
                      </span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type OrderDiagnostics = NonNullable<
  ResearchAdvisoryResponse["result"]["Decision_Evidence"]
>["Order_Diagnostics"];

export function StockoutRateBreakdown({
  diagnostics,
}: {
  diagnostics?: OrderDiagnostics;
}) {
  const evidence = [
    diagnostics?.CENTRALIZED,
    diagnostics?.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB,
  ];
  if (!evidence.some(Boolean)) return null;

  const rows = [
    {
      label: "Total Orders",
      key: "Logical_Order_Denominator",
      unit: "count",
    },
    {
      label: "Raw Stockout Flags",
      key: "Stockout_Logical_Count",
      unit: "count",
    },
    {
      label: "Raw Stockout Rate",
      key: "Raw_Stockout_Logical_Rate",
      unit: "percent",
    },
    {
      label: "Orders Above Tolerance",
      key: "Tolerance_Adjusted_Stockout_Count",
      unit: "count",
    },
    {
      label: "Adjusted Stockout Rate",
      key: "Stockout_Logical_Rate",
      unit: "percent",
    },
  ] as const;
  const tolerance = evidence.map(
    (entry) => entry?.Stockout_Logical_Rate_Tolerance,
  );
  const sharedTolerance =
    isAvailable(tolerance[0]) && tolerance[0] === tolerance[1]
      ? tolerance[0]
      : null;

  return (
    <details className="simulation-stockout-breakdown">
      <summary>Stockout Rate Breakdown</summary>
      <div className="simulation-table-wrap">
        <table
          className="simulation-results-table"
          aria-label="Stockout Rate Breakdown"
        >
          <thead>
            <tr>
              <th scope="col">Measure</th>
              {scenarios.map((scenario) => (
                <th key={scenario} scope="col">
                  {scenario}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ label, key, unit }) => (
              <tr key={key}>
                <th scope="row">{label}</th>
                {evidence.map((entry, index) => {
                  const value = entry?.[key];
                  return (
                    <td key={scenarios[index]}>
                      {isAvailable(value)
                        ? formatted(value, unit)
                        : "Not available"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sharedTolerance !== null && (
        <p>
          Stockout threshold:{" "}
          {sharedTolerance.toLocaleString("en-PH", {
            useGrouping: false,
            maximumSignificantDigits: 21,
          })}{" "}
          base units per order.
        </p>
      )}
    </details>
  );
}
