import type { DataStatus, KPI, Scenario } from "../types";
import { isAvailable } from "./format";
import { scenarioMetric } from "./logistics";

/** Capacity validation belongs to the backend; never infer a denominator from workload. */
export function resourceUtilizationMetric(
  kpi: KPI | undefined,
  scenario: Scenario,
) {
  const metric = scenarioMetric(kpi, scenario);
  const basis = kpi?.evidence?.[scenario]?.calculationBasis?.trim();
  const valid =
    metric.status === "READY" &&
    kpi?.unit === "percent" &&
    isAvailable(metric.amount) &&
    metric.amount >= 0 &&
    metric.amount <= 100 &&
    Boolean(basis);
  const status: DataStatus = valid
    ? "READY"
    : metric.status === "READY"
      ? "NOT_READY"
      : (metric.status ?? "NOT_READY");
  return {
    ...metric,
    amount: valid ? metric.amount : null,
    status,
    reason: valid
      ? null
      : metric.status !== "READY"
        ? metric.notes || "Backend Resource Utilization is not ready."
        : !basis
          ? "Backend resource-capacity calculation basis is not supplied."
          : "A valid backend Resource Utilization percentage is not supplied.",
  };
}
