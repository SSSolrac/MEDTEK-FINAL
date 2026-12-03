import type {
  DataStatus,
  KPI,
  MetricValue,
} from "../types";

export const whole = (n: number) =>
  new Intl.NumberFormat("en-PH", {
    maximumFractionDigits: 0,
  }).format(n);

export const decimal = (n: number) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });

export const twoDecimalQuantity = (n: number) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

export const peso = (n: number) =>
  new Intl.NumberFormat("en-PH", {
    style: "currency",
    currency: "PHP",
    maximumFractionDigits: 0,
  }).format(n);

export const percent = (n: number) =>
  `${decimal(n)}%`;

export const days = (n: number) =>
  `${decimal(n)} days`;

export const date = (s: string) =>
  new Date(s).toLocaleDateString(
    "en-PH",
    {
      year: "numeric",
      month: "short",
      day: "numeric",
    },
  );

export const isAvailable = (
  n: unknown,
): n is number =>
  typeof n === "number" &&
  Number.isFinite(n);

// Keep small, nonzero sales quantities and errors visible without changing
// the precision of existing KPI, currency, or report formatting.
export const analyticalNumber = (n: number, minimumFractionDigits = 0) =>
  new Intl.NumberFormat("en-PH", {
    minimumFractionDigits,
    maximumFractionDigits: Math.max(minimumFractionDigits, 3),
    maximumSignificantDigits: n !== 0 && Math.abs(n) < 1 ? 3 : undefined,
    notation: n !== 0 && Math.abs(n) < 0.000001 ? "scientific" : "standard",
  }).format(n);

export const unavailable = (
  status?: DataStatus,
) =>
  status === "NOT_READY"
    ? "Unavailable"
    : status === "PROVISIONAL"
      ? "Provisional"
      : status === "LOADING"
        ? "Loading"
        : status === "ERROR"
          ? "Error"
          : "No data available";

export const value = (
  n: MetricValue,
  unit: KPI["unit"],
  status?: DataStatus,
) => {
  if (
    status &&
    status !== "READY"
  ) {
    return unavailable(status);
  }

  if (!isAvailable(n)) {
    return n === "NOT_READY"
      ? "Unavailable"
      : "No data available";
  }

  if (unit === "peso") {
    return peso(n);
  }

  if (unit === "days") {
    return days(n);
  }

  if (unit === "percent") {
    return percent(n);
  }

  return whole(n);
};

export const kpiUnavailable = (
  k: KPI,
) =>
  k.status &&
  k.status !== "READY"
    ? unavailable(k.status)
    : k.centralized ===
          "NOT_READY" ||
        k.decentralized ===
          "NOT_READY"
      ? "Unavailable"
      : !isAvailable(
            k.centralized,
          ) ||
          !isAvailable(
            k.decentralized,
          )
        ? "No data available"
        : "";

export const delta = (
  k: KPI,
) => {
  const missing =
    kpiUnavailable(k);

  if (missing) {
    return missing;
  }

  const n =
    (k.decentralized as number) -
    (k.centralized as number);

  const sign =
    n > 0
      ? "+"
      : n < 0
        ? "−"
        : "";

  const absolute =
    Math.abs(n);

  const formatted =
    k.unit === "peso"
      ? peso(absolute)
      : k.unit === "count"
        ? whole(absolute)
        : decimal(absolute);

  const suffix =
    k.unit === "percent"
      ? " pp"
      : k.unit === "days"
        ? " days"
        : "";

  return `${sign}${formatted}${suffix}`;
};

export const meets = (
  n: MetricValue,
  k: KPI,
) => {
  if (
    !isAvailable(n) ||
    (k.status &&
      k.status !== "READY") ||
    k.benchmark === undefined
  ) {
    return null;
  }

  return k.direction === "lower"
    ? n <= k.benchmark
    : k.direction === "range"
      ? n >= k.benchmark &&
        n <=
          (k.upper ??
            Infinity)
      : n >= k.benchmark;
};

export const benchmarkResult = (
  n: MetricValue,
  k: KPI,
) => {
  const result = meets(n, k);

  return result === null
    ? value(
        n,
        k.unit,
        k.status,
      )
    : result
      ? "meets"
      : "misses";
};

export const better = (
  k: KPI,
) => {
  const missing =
    kpiUnavailable(k);

  if (missing) {
    return missing;
  }

  if (
    k.direction === "range"
  ) {
    return k.benchmark ===
      undefined
      ? "Target not defined"
      : "Target dependent";
  }

  if (
    k.centralized ===
    k.decentralized
  ) {
    return "Equal";
  }

  return (
    k.direction === "lower"
  ) ===
    (k.centralized as number) <
      (k.decentralized as number)
    ? "Centralized"
    : "Decentralized";
};
