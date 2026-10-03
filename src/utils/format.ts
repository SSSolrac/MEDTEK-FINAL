import type { DataStatus, KPI, MetricValue } from "../types";
export const whole = (n: number) =>
  new Intl.NumberFormat("en-PH", { maximumFractionDigits: 0 }).format(n);
export const decimal = (n: number) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
export const peso = (n: number) =>
  new Intl.NumberFormat("en-PH", {
    style: "currency",
    currency: "PHP",
    maximumFractionDigits: 0,
  }).format(n);
export const percent = (n: number) => `${decimal(n)}%`;
export const days = (n: number) => `${decimal(n)} days`;
export const date = (s: string) =>
  new Date(s).toLocaleDateString("en-PH", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
export const isAvailable = (n: unknown): n is number =>
  typeof n === "number" && Number.isFinite(n);
export const unavailable = (status?: DataStatus) =>
  status === "NOT_READY"
    ? "Not ready"
    : status === "LOADING"
      ? "Loading"
      : status === "ERROR"
        ? "Error"
        : "No data available";
export const value = (
  n: MetricValue,
  unit: KPI["unit"],
  status?: DataStatus,
) =>
  status && status !== "READY"
    ? unavailable(status)
    : !isAvailable(n)
      ? n === "NOT_READY"
        ? "Not ready"
        : "No data available"
      : unit === "peso"
        ? peso(n)
        : unit === "days"
          ? days(n)
          : percent(n);
export const kpiUnavailable = (k: KPI) =>
  k.status && k.status !== "READY"
    ? unavailable(k.status)
    : k.centralized === "NOT_READY" || k.decentralized === "NOT_READY"
      ? "Not ready"
      : !isAvailable(k.centralized) || !isAvailable(k.decentralized)
        ? "No data available"
        : "";
export const delta = (k: KPI) => {
  const missing = kpiUnavailable(k);
  if (missing) return missing;
  const n = (k.decentralized as number) - (k.centralized as number);
  return `${n > 0 ? "+" : n < 0 ? "−" : ""}${k.unit === "peso" ? peso(Math.abs(n)) : decimal(Math.abs(n))}${k.unit === "percent" ? " pp" : k.unit === "days" ? " days" : ""}`;
};
export const meets = (n: MetricValue, k: KPI) => {
  if (!isAvailable(n) || (k.status && k.status !== "READY")) return null;
  return k.direction === "lower"
    ? n <= k.benchmark
    : k.direction === "range"
      ? n >= k.benchmark && n <= (k.upper ?? Infinity)
      : n >= k.benchmark;
};
export const benchmarkResult = (n: MetricValue, k: KPI) => {
  const result = meets(n, k);
  return result === null
    ? value(n, k.unit, k.status)
    : result
      ? "meets"
      : "misses";
};
export const better = (k: KPI) => {
  const missing = kpiUnavailable(k);
  if (missing) return missing;
  return k.direction === "range"
    ? "Target dependent"
    : k.centralized === k.decentralized
      ? "Equal"
      : (k.direction === "lower") ===
          (k.centralized as number) < (k.decentralized as number)
        ? "Centralized"
        : "Decentralized";
};
