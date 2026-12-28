import { displayLabel } from "../utils/displayLabels";
import type { ResearchAdvisoryResponse } from "../services/api";
import { request } from "../services/http";
import { useResource } from "../services/state";
import { downloadCsv } from "../utils/csv";

type Reference = {
  table: string; kind: string; item: string; value: number | string; unit: string;
};
type Inputs = { advisory: string; artifact: string; inputs: string; rows: Reference[] };

export function ResearchInputs({ data, network = false, inventory = false }: {
  data: ResearchAdvisoryResponse; network?: boolean; inventory?: boolean;
}) {
  const resource = useResource(async () => {
    const result = await request<Inputs>("/simulation/capstone/references");
    if (result.advisory !== data.advisory_id || result.inputs !== data.input_tables_sha256 ||
        result.artifact !== data.input_tables_artifact || !Array.isArray(result.rows))
      throw new Error("Unverified research inputs");
    return result;
  }, [data.advisory_id]);
  const rows = resource.data?.rows.filter(row => !network ||
    ["hub_region_map", "serving_policy", "lanes"].includes(row.table));
  return <details className="card simulation-readiness-details">
    <summary>{network ? "Saved regional assignments and routes" : "Research logistics inputs and sources"}</summary>
    {!rows ? <p>{resource.loading ? "Checking input archive..." : "Verified input archive unavailable."}</p> : <>
      <p>Inputs for the saved 476-product comparison. The primary shares divide each region's workload among hubs.
        Manila serves a regional hub’s products only when the inventory policy marks them as unstocked.
        Allocations to the same hub are combined. Policy counts refer to product and hub combinations.</p>
      <p>Manila uses forecast-driven import coverage. Stocked satellites use monthly review and
        two months of target coverage. Direct supplier lanes use the inclusive modeled inbound time.
        The separate Manila transfer ranges do not determine these lanes.</p>
      {!network && <p>Shipment charges use estimated quantities based on assumed product weights and dimensions.
        Tariffs, holding rates and rotating roster hours are research inputs. Actual vehicle payload
        limits, staffing capacity and operating expenses are unverified.</p>}
      <div className="table-scroll"><table>
        <thead><tr><th>Source</th><th>Basis</th><th>Input</th><th>Value</th><th>Unit</th></tr></thead>
        <tbody>{rows.map((row, index) => <tr key={index}>
          <td>{displayLabel(row.table)}</td><td>{row.kind}</td><td>{displayLabel(row.item)}</td>
          <td>{row.value}</td><td>{displayLabel(row.unit)}</td>
        </tr>)}</tbody>
      </table></div>
      {inventory && <button className="secondary" onClick={() => downloadCsv(
        "medtek-research-inputs.csv",
        ["Source", "Basis", "Input", "Value", "Unit", "Scope", "Advisory ID", "Input checksum", "Source SHA-256"],
        rows.map(row => [displayLabel(row.table), row.kind, displayLabel(row.item), row.value, displayLabel(row.unit), displayLabel(data.evaluation_scope),
          data.advisory_id, data.input_tables_sha256, data.input_tables_artifact]),
      )}>Export research inputs (CSV)</button>}
    </>}
  </details>;
}

export function ResearchScope({ data }: { data: ResearchAdvisoryResponse }) {
  const strict = data.result.Strict_Weighted_Evaluation;
  return <p className="comparison-result-context">
    Conditional research comparison only. Operating recommendation: {displayLabel(data.result.Final_Operating_Recommendation_Status ?? "Unverified")}.
    {" "}Operational cost assessment: {displayLabel(data.result.Strict_Operational_TLC_Status ?? "Unverified")}.
    {" "}Operational evaluation: {displayLabel(strict?.evaluation_status ?? "Unverified")}.
    {" "}Operational use requires complete costs, verified capacity and approved normalization rules.
  </p>;
}
