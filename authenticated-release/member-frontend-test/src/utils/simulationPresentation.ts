import type { Comparison, KPI } from "../types";
import { isAvailable } from "./format";
import { scenarioMetric, scenarios, totalLogisticsCost } from "./logistics";

const primaryMetrics = [
  { key: "service", label: "Delivery Service Level / OTIF", unit: "percent" },
  {
    key: "orderFulfillmentRate",
    label: "Order Fulfillment Rate",
    unit: "percent",
  },
  {
    key: "productAvailability",
    label: "Product Availability",
    unit: "percent",
  },
  { key: "stockoutEventRate", label: "Stockout Rate", unit: "percent" },
  { key: "leadTime", label: "Delivery Lead Time", unit: "days" },
  {
    key: "resourceUtilization",
    label: "Resource Utilization",
    unit: "percent",
  },
  { key: "cost", label: "Total Logistics Cost", unit: "peso" },
] as const;

export function simulationDisplayRows(comparison: Comparison) {
  const archived = comparison.id.startsWith("research-advisory:");
  const project = (
    key: string,
    label: string,
    unit: KPI["unit"],
    basis = "",
  ) => {
    const kpi = comparison.kpis.find((item) => item.key === key);
    return {
      key,
      label,
      unit: kpi?.unit ?? unit,
      basis,
      values: scenarios.map((scenario) => {
        const result =
          key === "cost"
            ? totalLogisticsCost(comparison, scenario)
            : scenarioMetric(kpi, scenario);
        return {
          amount:
            result.status === "READY" && isAvailable(result.amount)
              ? result.amount
              : null,
          status: result.status,
        };
      }),
    };
  };
  const primary = primaryMetrics.map(({ key, label, unit }) =>
    project(
      key,
      label,
      unit,
      key === "cost"
        ? "Modeled cost estimate"
        : key === "resourceUtilization"
          ? "Modeled capacity"
          : key === "stockoutEventRate" && archived
            ? "Tolerance-adjusted rate"
            : "",
    ),
  );
  const diagnostic = comparison.kpis.some(
    ({ key }) => key === "stockoutOccurrence",
  )
    ? project(
        "stockoutOccurrence",
        archived ? "Raw Stockout Residuals" : "Stockout Occurrence",
        "count",
        archived
          ? "Diagnostic count · separate from the tolerance-adjusted rate"
          : "Supporting diagnostic count",
      )
    : null;
  return { primary, diagnostic };
}

const csvUnits: Record<KPI["unit"], string> = {
  percent: "%",
  days: "days",
  peso: "PHP",
  count: "count",
};

function csvCell(value: string | number | null) {
  if (value === null) return "";
  const text = String(value);
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

import type { ResearchAdvisoryResponse } from "../services/api";
import { researchColumns, researchValues } from "./researchExport";

export function simulationResultsCsv(comparison: Comparison, evidence?: ResearchAdvisoryResponse) {
  const { primary, diagnostic } = simulationDisplayRows(comparison);
  const rows = diagnostic ? [...primary, diagnostic] : primary;
  const data = rows.map(({ label, values, unit, basis }) => [
    label,
    ...values.map(({ amount }) => amount),
    csvUnits[unit],
    basis,
    ...(evidence ? researchValues(evidence) : [comparison.storedRun?.simulationRunId ?? null]),
  ]);
  return (
    "\uFEFF" +
    [["Metric", ...scenarios, "Unit", "Measurement basis", ...(evidence ? researchColumns : ["Stored run ID"])], ...data]
      .map((row) => row.map(csvCell).join(","))
      .join("\r\n") +
    "\r\n"
  );
}
