import { useState } from "react";
import { request } from "../services/http";
import { useResource } from "../services/state";
import { downloadCsv } from "../utils/csv";

type Stats = { count: number; mean: number; sample_sd: number; standard_error: number; minimum: number; maximum: number };
type Metric = { unavailable_pairs: number; centralized: Stats | null; decentralized: Stats | null;
  paired_central_minus_decentral: Stats | null };
type Evidence = { available: boolean; pairs?: number; sha256?: string; metrics?: Record<string, Metric> };

const labels: Record<string, string> = {
  DELIVERY_SERVICE_LEVEL_OTIF: "On-time delivery (%)", LEAD_TIME: "Lead time (days)",
  ORDER_FULFILLMENT_RATE: "Order fulfillment (%)", PRODUCT_AVAILABILITY: "Product availability (%)",
  RESOURCE_UTILIZATION: "Resource utilization (%)", STOCKOUT_OCCURRENCE: "Stockout occurrence",
  TOTAL_LOGISTICS_COST: "Total logistics cost",
};
const format = (value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 3 });

export function ExploratoryReplicationEvidence() {
  const { data, loading, error, retry } = useResource(
    () => request<Evidence>("/simulation/exploratory-replications"), [],
  );
  const [metric, setMetric] = useState("DELIVERY_SERVICE_LEVEL_OTIF");
  if (loading || (!data?.available && !error)) return null;
  if (error || !data?.metrics) return <details className="card simulation-readiness-details">
    <summary>Exploratory simulation evidence</summary><p role="alert">Evidence unavailable. <button type="button" onClick={retry}>Retry</button></p>
  </details>;
  const current = data.metrics[metric];
  const rows = current ? [["Centralized", current.centralized], ["Decentralized", current.decentralized],
    ["Centralized minus decentralized", current.paired_central_minus_decentral]] as const : [];
  function exportCsv() {
    if (!data?.metrics) return;
    downloadCsv("medtek-exploratory-replications.csv",
      ["Scope", "Metric", "Scenario", "Pairs", "Mean", "Sample SD", "Standard error", "Minimum", "Maximum", "Evidence SHA256", "Status"],
      Object.entries(data.metrics).flatMap(([key, value]) =>
        ([["Centralized", value.centralized], ["Decentralized", value.decentralized],
          ["Centralized minus decentralized", value.paired_central_minus_decentral]] as const)
          .map(([name, stats]) => ["COSTED476", key, name, stats?.count, stats?.mean, stats?.sample_sd,
            stats?.standard_error, stats?.minimum, stats?.maximum, data.sha256, "Exploratory modeled"])),
    );
  }
  return <details className="card simulation-readiness-details">
    <summary>Exploratory simulation evidence</summary>
    <p>{data.pairs} paired modeled runs for 476 costed SKUs. These results do not replace the saved baseline or establish operational approval.</p>
    <label>Metric <select value={metric} onChange={event => setMetric(event.target.value)}>
      {Object.keys(data.metrics).map(key => <option key={key} value={key}>{labels[key] ?? key}</option>)}
    </select></label>
    {current?.centralized ? <table><thead><tr><th>Scenario</th><th>Mean</th><th>Sample SD</th><th>Standard error</th><th>Range</th></tr></thead>
      <tbody>{rows.map(([name, stats]) => stats && <tr key={name}><th>{name}</th><td>{format(stats.mean)}</td>
        <td>{format(stats.sample_sd)}</td><td>{format(stats.standard_error)}</td><td>{format(stats.minimum)} – {format(stats.maximum)}</td></tr>)}</tbody>
    </table> : <p>No paired values are available for this metric.</p>}
    <p>Transit draws are uniform and coupled for releases with the same SKU, region and demand day. Capacity is report-only. Costs and operating assumptions remain unapproved.</p>
    <button type="button" className="secondary" onClick={exportCsv}>Download exploratory CSV</button>
  </details>;
}
