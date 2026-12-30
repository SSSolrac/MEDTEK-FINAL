import { useState } from "react";
import { request } from "../services/http";
import { useResource } from "../services/state";
import { downloadCsv } from "../utils/csv";

type History = {
  region: string;
  scope: string;
  unitBasis: string;
  series: { period: string; historical: number | null }[];
  context: { status: string; source: string; reason: string | null; start: string; end: string };
};

export default function HostedHistoricalContext({ period, region }: { period: string; region: string }) {
  const [open, setOpen] = useState(false);
  const { data, loading, error, retry } = useResource(
    () => open ? request<History>("/forecast-history-context?" + new URLSearchParams({ period, region }))
      : Promise.resolve(null), [open, period, region],
  );
  function exportHistory() {
    if (!data || data.context.status !== "AVAILABLE") return;
    downloadCsv("medtek-historical-sales-context.csv",
      ["Week start", "Observed eligible sales", "Status", "Region", "Scope", "Unit basis", "Source"],
      data.series.map(row => [row.period, row.historical,
        row.historical === null ? "No records" : "Observed", data.region, data.scope,
        data.unitBasis, data.context.source]));
  }
  return <details className="card forecast-scope-label" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Observed sales context from the Data Mart</summary>
    <p>Historical sales are a demand proxy. This context covers all eligible historical products
      in the selected region, including when a single forecast SKU is selected. It cannot be
      matched to that SKU. Modeled 2021–2024 scenarios are separate.</p>
    {loading ? <p>Loading historical context…</p> : error ? <p role="alert">
      Historical context unavailable. <button type="button" className="secondary" onClick={retry}>Retry</button>
    </p> : data?.context.status !== "AVAILABLE" ? <p>{data?.context.reason ?? "Historical context unavailable."}</p> : <>
      <p>{data.context.source} · {data.unitBasis} {data.context.reason}</p>
      <div className="table-scroll" role="region" aria-label="Observed historical sales" tabIndex={0}>
        <table><thead><tr><th>Week beginning</th><th>Eligible sales quantity</th></tr></thead>
          <tbody>{data.series.map(row => <tr key={row.period}><th>{row.period}</th>
            <td>{row.historical === null ? "No records" : row.historical.toLocaleString()}</td></tr>)}</tbody>
        </table>
      </div>
      <button type="button" className="secondary" onClick={exportHistory}>Download historical context CSV</button>
    </>}
  </details>;
}
