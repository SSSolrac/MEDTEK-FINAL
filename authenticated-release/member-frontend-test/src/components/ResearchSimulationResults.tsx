import { Card, PageHeader } from "./ui";
import { SimulationKpis, StockoutRateBreakdown } from "./SimulationKpis";
import { SimulationServiceComparison } from "./SimulationServiceComparison";
import { ResearchInputs, ResearchScope } from "./ResearchInputs";
import { ReplicationEvidence } from "./ReplicationEvidence";
import { useAnalysisContext } from "../services/state";
import {
  SimulationResultsActions,
  SimulationSummary,
} from "./SimulationResultsControls";
import type { Comparison } from "../types";
import "../styles/simulation.css";

export function ResearchSimulationResults({
  comparison,
}: {
  comparison: Comparison;
}) {
  const { researchAdvisory } = useAnalysisContext();
  const data = researchAdvisory.data ?? undefined;
  const run = data?.result.Scenario_Costs.CENTRALIZED[0];
  const horizon = (run as typeof run & { Simulation_Horizon_Days?: unknown })
    ?.Simulation_Horizon_Days;
  return (
    <div className="simulation-page simulation-dashboard">
      <PageHeader
        eyebrow="SIMULATION"
        title="Logistics Simulation"
        action={
          <SimulationResultsActions comparison={comparison} evidence={data} />
        }
      />
      <SimulationSummary
        horizon={horizon}
        products={data?.products}
        replications={comparison.settings.replications}
        paired
      />
      {data && <>
        <ResearchScope data={data} />
        <details className="card simulation-readiness-details">
          <summary>Run configuration and uncertainty</summary>
          <p>The saved comparison covers {data.products} products over {horizon as number} days.
            Both networks use the same weekly product and region demand.
            Customer delivery times use separate random streams. Centralized seed {data.central_random_seed ?? "unavailable"},
            decentralized seed {data.random_seed ?? "unavailable"}.</p>
          <p>Client delivery ranges are uniform from 1 to 2 days for land or air and 10 to 15 days
            for sea. The model estimates transport mode from geography. OTIF uses the upper bound. Completion time
            includes backorder waiting. The archived inbound plan uses 60 days.</p>
          <p>The two seeds identify separate network scenarios, not repeated trials. Neither 30
            independent runs nor a normal distribution is documented as an approved requirement.
            Both would require a separately approved simulation design.
          The saved baseline has no between-run variance or confidence interval. Sensitivity cases vary
            assumptions using the saved simulation results.</p>
          {Object.entries(data.research_sensitivity?.independent_transport_reconciliation ?? {}).map(([key, entry]) =>
            <p key={key}>{key === "CENTRALIZED" ? "Centralized" : "Decentralized"}:
              {" "}{entry.counts.inbound_movement_lines} inbound and {entry.counts.delivery_movement_lines} customer movement lines
              ({entry.counts.land_in_period} land, {entry.counts.sea_in_period} sea). Movement lines can split a logical order.</p>)}
        </details>
        <ReplicationEvidence />
        <ResearchInputs data={data} />
      </>}
      <div className="simulation-results-layout">
        <Card title="Simulation KPI Results" className="simulation-kpis-panel">
          <SimulationKpis comparison={comparison} />
          <StockoutRateBreakdown
            diagnostics={data?.result.Decision_Evidence?.Order_Diagnostics}
          />
        </Card>
        <div className="simulation-support-column">
          <SimulationServiceComparison comparison={comparison} />
        </div>
      </div>
    </div>
  );
}
