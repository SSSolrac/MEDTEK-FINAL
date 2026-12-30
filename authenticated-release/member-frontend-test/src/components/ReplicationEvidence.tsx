import { request } from "../services/http";
import { useResource } from "../services/state";
import { downloadCsv } from "../utils/csv";
import { ExploratoryReplicationEvidence } from "./ExploratoryReplicationEvidence";

type Description = {
  mean: string;
  sample_sd: string;
  standard_error: string;
  min: string;
  max: string;
};
type Evidence = {
  available: boolean;
  reason?: string;
  scope?: string;
  unit?: string;
  approvalReference?: string;
  sha256?: string;
  summary?: {
    count: number;
    metric: string;
    centralized: Description;
    decentralized: Description;
    paired_central_minus_decentral: Description;
  };
};

export function ReplicationEvidence() {
  const { data, loading, error, retry } = useResource(
    () => request<Evidence>("/simulation/replication-evidence"), [],
  );
  const summary = data?.summary;
  const rows = summary ? [
    ["Centralized", summary.centralized],
    ["Decentralized", summary.decentralized],
    ["Centralized minus decentralized", summary.paired_central_minus_decentral],
  ] as const : [];
  function exportSummary() {
    if (!summary || !data) return;
    downloadCsv("medtek-replication-summary.csv",
      ["Scope", "Metric", "Unit", "Pairs", "Scenario", "Mean", "Sample SD", "Standard error",
        "Minimum", "Maximum", "Evidence SHA256", "Approval reference"],
      rows.map(([label, value]) => [data.scope, summary.metric, data.unit, summary.count,
        label, value.mean, value.sample_sd, value.standard_error, value.min, value.max,
        data.sha256, data.approvalReference]));
  }
  return <><details className="card simulation-readiness-details">
    <summary>Independent-run uncertainty</summary>
    {loading ? <p>Loading independent-run evidence…</p> : error ? <p role="alert">
      Evidence unavailable. <button type="button" className="secondary" onClick={retry}>Retry</button>
    </p> : !data?.available || !summary ? <p>{data?.reason ?? "No independent-run evidence is available."}
      {" "}Saved scenario seeds alone do not establish between-run variability.</p> : <>
      <p>{data.scope} · {summary.metric} ({data.unit}) · {summary.count} paired results.</p>
      <table>
        <thead><tr><th>Scenario</th><th>Mean</th><th>Sample SD</th><th>Standard error</th><th>Range</th></tr></thead>
        <tbody>{rows.map(([label, value]) => <tr key={label}>
          <th>{label}</th><td>{value.mean}</td><td>{value.sample_sd}</td>
          <td>{value.standard_error}</td><td>{value.min} – {value.max}</td>
        </tr>)}</tbody>
      </table>
      <p>Separate evidence. These results do not replace the saved baseline recommendation.
        {" "}Reference {data.approvalReference}.</p>
      <button type="button" className="secondary" onClick={exportSummary}>Download summary CSV</button>
    </>}
  </details><ExploratoryReplicationEvidence /></>;
}
