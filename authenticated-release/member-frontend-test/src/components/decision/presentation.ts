import { isAvailable } from "../../utils/format";
export const decisionNumber = (n: number, digits = 2) =>
  n.toLocaleString("en-PH", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
export const decisionMoney = (n: number) =>
  Math.abs(n) >= 1e6
    ? `₱${decisionNumber(Math.abs(n) / 1e6)}M`
    : `₱${decisionNumber(Math.abs(n))}`;
export const readyMetric = (metric: { status?: string; amount: unknown }) =>
  metric.status === "READY" && isAvailable(metric.amount)
    ? metric.amount
    : null;
export function costRationale(values: Array<number | null>, proposed = false) {
  if (values.some((v) => v === null))
    return "Paired logistics cost is unavailable; a cost advantage cannot be established.";
  const delta = values[1]! - values[0]!;
  return delta === 0
    ? "Both scenarios have equal logistics cost."
    : `${delta > 0 ? "Centralized" : "Decentralized"} has ${decisionMoney(delta)} lower ${proposed ? "proposed" : "modeled"} logistics cost.`;
}
export function leadRationale(values: Array<number | null>) {
  if (values.some((v) => v === null))
    return "Paired delivery lead time is unavailable; the speed trade-off cannot be assessed.";
  const delta = values[1]! - values[0]!;
  return delta === 0
    ? "Both scenarios have equal delivery lead time."
    : `${delta < 0 ? "Decentralized" : "Centralized"} reduces delivery lead time by ${Math.abs(delta) < 0.005 ? "<0.01" : decisionNumber(Math.abs(delta))} days.`;
}
