import { ResearchScopeNotice } from "./ResearchScopeNotice";
import { Card, PageHeader } from "./ui";
import { SimulationKpis, StockoutRateBreakdown } from "./SimulationKpis";
import { SimulationServiceComparison } from "./SimulationServiceComparison";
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
  const data = researchAdvisory.data;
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
      <ResearchScopeNotice />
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
