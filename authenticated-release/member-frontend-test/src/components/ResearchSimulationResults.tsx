import { Link } from "react-router-dom";
import { ArrowRight, Download } from "lucide-react";
import { Card, PageHeader } from "./ui";
import { SimulationKpis } from "./SimulationKpis";
import { SimulationServiceComparison } from "./SimulationServiceComparison";
import { useAnalysisContext } from "../services/state";
import { downloadResearchEvidence } from "../services/researchEvaluation";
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
        title="Simulation"
        action={
          <Link className="primary" to="/comparison">
            Compare scenarios <ArrowRight size={16} />
          </Link>
        }
      />
      <Card className="simulation-overview">
        <div className="simulation-overview-heading">
          <h2>Research simulation</h2>
          <div className="simulation-research-status">
            <span className="run-state completed" role="status">
              Research only
            </span>
            <small>Company approval not granted</small>
          </div>
        </div>
        <dl className="simulation-overview-grid">
          <div>
            <dt>Horizon</dt>
            <dd>
              {typeof horizon === "number" && Number.isFinite(horizon)
                ? `${horizon} days`
                : "Not supplied"}
            </dd>
          </div>
          <div>
            <dt>Workload scope</dt>
            <dd>{data?.products ?? "Not supplied"} products</dd>
            <small>Simulation subset of the full forecast</small>
          </div>
          <div>
            <dt>Replications</dt>
            <dd>{comparison.settings.replications ?? "Not supplied"}</dd>
          </div>
        </dl>
      </Card>
      <div className="simulation-results-layout">
        <Card title="Scenario KPI Results" className="simulation-kpis-panel">
          <SimulationKpis comparison={comparison} />
        </Card>
        <div className="simulation-support-column">
          <SimulationServiceComparison comparison={comparison} />
        </div>
      </div>
      <details className="card simulation-run-evidence">
        <summary>Run evidence</summary>
        <p className="simulation-reference-note">
          Read-only research results. The paired simulation uses a fixed
          workload; forecast filters do not rerun it.
        </p>
        <dl className="simulation-evidence-grid">
          <div>
            <dt>Research evaluation ID</dt>
            <dd>{data?.advisory_id ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Linked forecast package</dt>
            <dd>{data?.forecast_package_id ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Scope</dt>
            <dd>{data?.scope ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Approval</dt>
            <dd>{data?.official_approval_status ?? "Not supplied"}</dd>
          </div>
        </dl>
        <h3>Simulation Inputs &amp; methodology</h3>
        <p>
          Stockout event rate is tolerance-adjusted; raw residual counts are
          diagnostics. Resource utilization uses modeled team-minute capacity,
          not observed staffing. Logistics costs depend on the research
          assumptions.
        </p>
        <div className="simulation-evidence-actions">
          <Link className="text-link" to="/assumptions">
            Data &amp; Assumptions <ArrowRight size={14} />
          </Link>
          {data && (
            <button
              className="secondary"
              type="button"
              onClick={() => downloadResearchEvidence(data)}
            >
              <Download size={14} />
              Download run evidence
            </button>
          )}
        </div>
        <Link className="text-link" to="/decision">
          Review methodology <ArrowRight size={14} />
        </Link>
      </details>
    </div>
  );
}
