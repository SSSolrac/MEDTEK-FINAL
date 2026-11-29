import { ResearchDecision } from "./decision/ResearchDecision";
import type {
  ResearchAdvisoryResponse,
  ResearchKpiItem,
} from "../services/api";

const labels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Total Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "Delivery Service Level (OTIF)",
  LEAD_TIME: "Delivery Lead Time",
  ORDER_FULFILLMENT_RATE: "Order Fulfillment Rate",
  PRODUCT_AVAILABILITY: "Product Availability",
  STOCKOUT_EVENT_RATE: "Stockout Event Rate",
  RESOURCE_UTILIZATION: "Resource Utilization",
};

const components: Record<string, string> = {
  SUPPLIER_INBOUND: "Supplier inbound freight",
  CUSTOMER_DELIVERY: "Customer delivery freight",
  STOCK_TRANSFER: "Stock transfer",
  INVENTORY_HOLDING: "Inventory holding",
  FACILITY_WAREHOUSE: "Facility and warehouse",
  LOGISTICS_LABOUR: "Logistics payroll",
  OTHER_LOGISTICS: "Other facility allowance",
};

const php = (value: number | null | undefined) =>
  typeof value !== "number" || !Number.isFinite(value)
    ? "Unavailable"
    : new Intl.NumberFormat("en-PH", {
        style: "currency",
        currency: "PHP",
        maximumFractionDigits: 2,
      }).format(value);

function display(item: ResearchKpiItem) {
  if (item.unit === "PHP") return php(item.raw_value);
  return `${item.raw_value.toFixed(3)}${item.unit === "%" ? "%" : ` ${item.unit}`}`;
}

function ResearchRecommendationEvidence({
  data,
}: {
  data: ResearchAdvisoryResponse;
}) {
  const central = data.scenario_evidence.CENTRALIZED;
  const decentralized = data.scenario_evidence.DECENTRALIZED;
  const decentralizedItems = new Map(
    decentralized.items.map((item) => [item.kpi_code, item]),
  );
  const centralCost = data.result.Scenario_Costs.CENTRALIZED[0];
  const decentralizedCost =
    data.result.Scenario_Costs.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB[0];
  const sensitivity = data.research_sensitivity;

  return (
    <div className="research-recommendation-evidence">
      <h3>Weighted evaluation</h3>
      <div
        className="table-scroll research-score-table"
        role="region"
        aria-label="Weighted score comparison"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              <th>Measure</th>
              <th>Centralized</th>
              <th>Decentralized</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th>Weighted score / 100</th>
              <td>{data.weighted_scores.centralized.toFixed(3)}</td>
              <td>{data.weighted_scores.decentralized.toFixed(3)}</td>
            </tr>
            <tr>
              <th>Total Logistics Cost</th>
              <td>{php(centralCost.Conditional_Total_Logistics_Cost)}</td>
              <td>{php(decentralizedCost.Conditional_Total_Logistics_Cost)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3>Seven-KPI comparison</h3>
      <div
        className="table-scroll"
        role="region"
        aria-label="Seven-KPI comparison"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              <th>KPI</th>
              <th>Weight</th>
              <th>Centralized</th>
              <th>Decentralized</th>
            </tr>
          </thead>
          <tbody>
            {central.items.map((item) => (
              <tr key={item.kpi_code}>
                <th>{labels[item.kpi_code] ?? item.kpi_code}</th>
                <td>{item.weight}%</td>
                <td>{display(item)}</td>
                <td>
                  {decentralizedItems.has(item.kpi_code)
                    ? display(decentralizedItems.get(item.kpi_code)!)
                    : "Unavailable"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <details className="research-cost-details">
        <summary>TLC component breakdown · PHP</summary>
        <div
          className="table-scroll"
          role="region"
          aria-label="Logistics cost components"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Component</th>
                <th>Centralized</th>
                <th>Decentralized</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(components).map(([key, label]) => (
                <tr key={key}>
                  <th>
                    {label}
                    {key === "STOCK_TRANSFER"
                      ? " (not applicable: no movements)"
                      : ""}
                  </th>
                  <td>{php(centralCost.Conditional_Cost_Components[key])}</td>
                  <td>
                    {php(decentralizedCost.Conditional_Cost_Components[key])}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          Modeled TLC difference (Decentralized minus Centralized):{" "}
          {php(
            data.result.Conditional_Cost_Comparison
              .Incremental_Decentralized_Minus_Centralized_PHP,
          )}{" "}
          under baseline assumptions.
        </p>
        <p>{data.result.Decision_Evidence?.Recommendation_Explanation}</p>
      </details>

      <h3>Sensitivity findings</h3>
      <p>
        Preferences depend on cost and capacity assumptions. Combined changes
        can reverse the baseline preference.
      </p>
      {sensitivity && (
        <div
          className="table-scroll"
          role="region"
          aria-label="Combined sensitivity results"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Centralized score</th>
                <th>Decentralized score</th>
                <th>Preference</th>
              </tr>
            </thead>
            <tbody>
              {sensitivity.joint_assumption_corners.map((caseResult, index) => (
                <tr key={`joint-${index}`}>
                  <th>
                    {index === 0
                      ? "Combined low assumptions"
                      : "Combined high assumptions"}
                    <br />
                    TLC: {php(caseResult.centralized_TLC_php)} /{" "}
                    {php(caseResult.decentralized_TLC_php)}
                  </th>
                  <td>{caseResult.score.centralized.toFixed(3)}</td>
                  <td>{caseResult.score.decentralized.toFixed(3)}</td>
                  <td>{caseResult.score.winner}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {sensitivity && (
        <details className="research-sensitivity-details">
          <summary>
            Individual assumption sensitivity ·{" "}
            {sensitivity.one_at_a_time.length} cases
          </summary>
          <div
            className="table-scroll"
            role="region"
            aria-label="Individual assumption sensitivity"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Centralized score</th>
                  <th>Decentralized score</th>
                  <th>Preference</th>
                </tr>
              </thead>
              <tbody>
                {" "}
                {sensitivity.one_at_a_time.map((caseResult) => (
                  <tr key={caseResult.name}>
                    <th>{caseResult.name}</th>
                    <td>{caseResult.score.centralized.toFixed(3)}</td>
                    <td>{caseResult.score.decentralized.toFixed(3)}</td>
                    <td>{caseResult.score.winner}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <details className="data-methodology">
        <summary>Data and Methodology</summary>
        <p>
          Stockout scoring uses the tolerance-adjusted event rate: 0.000% for
          both. The archived raw diagnostics (
          {data.result.Decision_Evidence?.Order_Diagnostics?.CENTRALIZED
            ?.Stockout_Logical_Count ?? "unavailable"}{" "}
          and{" "}
          {data.result.Decision_Evidence?.Order_Diagnostics
            ?.PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB
            ?.Stockout_Logical_Count ?? "unavailable"}{" "}
          logical events) are sub-1e−9 quantity residuals and are not scored as
          nonzero stockouts.
        </p>
        <p>
          Weights are TLC 30%, OTIF 20%, lead time 15%, order fulfillment 15%,
          availability 10%, stockout rate 5%, and resource utilization 5%. The
          existing fixed-reference normalization configuration is used for this
          research-only evaluation.
        </p>
        <p>
          Freight rates, shipment conversion, staffing minutes and roster,
          payroll, holding rate, facility allowance, and facility costs are
          documented model assumptions or proxies, not observed MedTek
          transactions. This result is a modeled research recommendation, not an
          operational performance claim.
        </p>
        <p>
          Forecast artifact SHA-256: {String(data.forecast_sha256)} · Input
          manifest SHA-256: {String(data.input_tables_sha256)} · Archived result
          record: {data.advisory_id}
        </p>
        <p>
          Official activation status: {data.official_approval_status}. The
          research recommendation does not change company approval records.
        </p>
      </details>
    </div>
  );
}

export default function ScenarioAResearchRecommendation({
  data,
}: {
  data: ResearchAdvisoryResponse;
}) {
  return (
    <ResearchDecision
      data={data}
      evidence={<ResearchRecommendationEvidence data={data} />}
    />
  );
}
