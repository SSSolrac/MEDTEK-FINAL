import { ExploratoryDecisionSummary } from "./decision/ExploratoryDecisionSummary";
import { Card } from "./ui";
import type { ExploratoryDecision as Evidence } from "../types";

const networks = [
  { id: "CENTRALIZED", name: "Centralized", style: "centralized" },
  {
    id: "PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB",
    name: "Decentralized",
    style: "decentralized",
  },
];
const labels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Total Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "Delivery Service Level (OTIF)",
  LEAD_TIME: "Lead Time",
  ORDER_FULFILLMENT_RATE: "Order Fulfillment Rate",
  PRODUCT_AVAILABILITY: "Product Availability",
  STOCKOUT_EVENT_RATE: "Stockout Event Rate",
  RESOURCE_UTILIZATION: "Resource Utilization",
  SUPPLIER_INBOUND: "Supplier inbound",
  CUSTOMER_DELIVERY: "Customer delivery",
  STOCK_TRANSFER: "Stock transfer",
  FACILITY_WAREHOUSE: "Facility and warehouse",
  LOGISTICS_LABOUR: "Logistics labour",
  OTHER_LOGISTICS: "Other logistics",
  INVENTORY_HOLDING: "Inventory holding",
};
const components = [
  "SUPPLIER_INBOUND",
  "CUSTOMER_DELIVERY",
  "STOCK_TRANSFER",
  "FACILITY_WAREHOUSE",
  "LOGISTICS_LABOUR",
  "OTHER_LOGISTICS",
  "INVENTORY_HOLDING",
];
const numeric = (value: number | null | undefined, places = 2) =>
  value == null || !Number.isFinite(value)
    ? "Not available"
    : value.toLocaleString("en-PH", {
        minimumFractionDigits: places,
        maximumFractionDigits: places,
      });
const php = (value: number | null | undefined) =>
  value == null ? "Not available" : `₱${numeric(value)}`;

function ExploratoryEvidence({
  data,
  refresh,
}: {
  data: Evidence;
  refresh: () => void;
}) {
  const preferred = networks.find(
    (n) => n.id === data.exploratory_scoring.preference,
  )?.name;
  return (
    <div className="exploratory-decision">
      <Card title="Proposed network comparison">
        <div className="exploratory-heading">
          <span className="exploratory-status">
            Exploratory / Pending Adviser Review
          </span>
        </div>
        <p className="decision-caption">
          Frozen 2026 workload · {data.physical.demand_rows.toLocaleString()}{" "}
          demand rows · {data.physical.comparison_checks}/34 comparison checks
        </p>
        <div className="decision-pair decision-score-pair exploratory-pair">
          {networks.map((n) => (
            <div
              key={n.id}
              className={n.style}
              aria-label={`${n.name} proposed results`}
            >
              <h3>{n.name}</h3>
              <span>Proposed total logistics cost</span>
              <strong>{php(data.costs[n.id]?.total_php)}</strong>
              <p>
                Weighted score{" "}
                <b>{numeric(data.exploratory_scoring.scores[n.id], 4)}</b> / 100
              </p>
            </div>
          ))}
        </div>
        <h3>
          {preferred
            ? `Provisional preference: ${preferred}`
            : data.exploratory_scoring.preference === "TIE"
              ? "Provisional comparison: Tie"
              : "Provisional preference unavailable"}
        </h3>
        <p>{data.tradeoff}</p>
        <div className="exploratory-acceptance">
          <b>
            Accepted recommendation: {data.accepted_conditional_recommendation}
          </b>
          <span>
            Strict operational TLC: {data.strict_operational_TLC_status} ·
            Accepted conditional TLC: {data.accepted_conditional_TLC_status}
          </span>
        </div>
        {data.missing_inputs.length > 0 && (
          <div role="alert">
            <b>Calculation incomplete — missing or invalid inputs</b>
            <ul>
              {data.missing_inputs.map((message, i) => (
                <li key={i}>{message}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="decision-caption">
          Assumptions: {data.assumption_version} · Revision{" "}
          {data.input_revision_sha256.slice(0, 12)} · {data.assumption_status}
        </p>
      </Card>
      <Card title="Seven-KPI weighted comparison">
        <div className="exploratory-table-wrap">
          <table className="exploratory-kpis">
            <caption>
              Each network shows raw value, normalized score / 100, and weighted
              contribution in points.
            </caption>
            <thead>
              <tr>
                <th scope="col">KPI / weight</th>
                {networks.map((n) => (
                  <th scope="col" key={n.id}>
                    {n.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.criteria.map((k) => (
                <tr key={k.code}>
                  <th scope="row">
                    {labels[k.code] ?? k.code}
                    <small>{k.weight}%</small>
                  </th>
                  {networks.map((n) => {
                    const v =
                      data.exploratory_scoring.breakdown[n.id]?.[k.code];
                    return (
                      <td key={n.id}>
                        <b>
                          {k.unit === "PHP"
                            ? php(v?.raw_value)
                            : `${numeric(v?.raw_value)}${v ? ` ${k.unit}` : ""}`}
                        </b>
                        <small>
                          Normalized {numeric(v?.normalized_score)} · Weighted{" "}
                          {numeric(v?.weighted_contribution, 4)}
                        </small>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="decision-caption">
          {data.kpi_relationship.interpretation}
        </p>
      </Card>
      <Card title="Proposed cost components">
        <div className="decision-pair exploratory-components">
          {networks.map((n) => (
            <div key={n.id}>
              <h3>{n.name}</h3>
              <dl>
                {components.map((code) => (
                  <div key={code}>
                    <dt>{labels[code]}</dt>
                    <dd>{php(data.costs[n.id]?.components[code])}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
        <p className="decision-caption">
          Transport totals, valuation proxies and resource hours are proposed
          assumptions. They are not verified bills, measured utilization or
          accepted operational costs.
        </p>
      </Card>
    </div>
  );
}

export default function ExploratoryDecision({
  data,
  refresh,
}: {
  data: Evidence;
  refresh: () => void;
}) {
  return (
    <ExploratoryDecisionSummary
      data={data}
      refresh={refresh}
      evidence={<ExploratoryEvidence data={data} refresh={refresh} />}
    />
  );
}
