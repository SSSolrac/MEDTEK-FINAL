import type { Comparison } from "../types";
import { delta, value } from "./format";
export function exportReport(c: Comparison) {
  const rows = [
    ["MedTek DSS — Scenario comparison"],
    ["Run", c.id],
    ["Period", c.forecast.filters.period],
    ["Product", c.forecast.filters.product],
    ["Location", c.forecast.filters.region],
    ["Model", c.forecast.selectedModel],
    ...c.forecast.productModels.map((p) => [
      "Product model",
      p.product,
      p.model,
    ]),
    ["Forecast frequency", c.forecast.methodology.frequency],
    ["Forecast horizon (weeks)", String(c.forecast.horizon)],
    ["Validation", "Rolling-origin"],
    [
      "Initial training window (weeks)",
      String(c.forecast.methodology.initialTrainingWeeks),
    ],
    [
      "Validation horizon (weeks)",
      String(c.forecast.methodology.validationHorizonWeeks),
    ],
    ["Demand (units)", String(c.forecast.demand)],
    [
      "Replications",
      c.settings.replications === undefined
        ? "Not supplied"
        : String(c.settings.replications),
    ],
    [
      "Seed",
      c.settings.seed === undefined ? "Not supplied" : String(c.settings.seed),
    ],
    [],
    ["KPI", "Centralized", "Decentralized", "Delta"],
    ...c.kpis.map((k) => [
      k.label,
      value(k.centralized, k.unit, k.status),
      value(k.decentralized, k.unit, k.status),
      delta(k),
    ]),
    [],
    [
      "Recommended configuration",
      c.recommendation?.scenario ?? "Not available",
    ],
    ["Basis", c.recommendation?.summary ?? "Not available"],
    ["Trade-off", c.recommendation?.tradeoff ?? "Not available"],
    ["Final operational decisions remain with MedTek management."],
  ];
  const csv = rows
    .map((r) => r.map((v) => `"${v.replaceAll('"', '""')}"`).join(","))
    .join("\r\n");
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = `medtek-${c.id}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
