import { Link } from "react-router-dom";
import { ArrowRight, Download } from "lucide-react";
import {
  Card,
  NoResults,
  State,
  PageHeader,
  PartialEvidenceNotice,
} from "../components/ui";
import { CostChart, TradeoffChart } from "../components/charts";
import {
  ServiceKpiCharts,
  LeadTimeChart,
} from "../components/ServiceKpiCharts";
import { TotalCostComparison } from "../components/LogisticsResults";
import { useAnalysisContext } from "../services/state";
import { exportReport } from "../utils/report";
import { scenarios } from "../utils/logistics";
import { ScenarioReadiness } from "../components/ScenarioReadiness";

export default function ScenarioComparison() {
  const {
    comparison: c,
    comparisonLoading,
    comparisonError,
    retryComparison,
  } = useAnalysisContext();
  return (
    <div className="scenario-comparison-page">
      <PageHeader
        eyebrow="DECISION SUPPORT"
        title="Scenario Comparison"
        description="Cost and service for both distribution models, using the same forecast."
        action={
          c && (
            <button className="secondary" onClick={() => exportReport(c)}>
              <Download size={16} />
              Export Report
            </button>
          )
        }
      />
      <div className="comparison-scenario-legend" aria-label="Scenario legend">
        {scenarios.map((scenario) => (
          <span key={scenario}>
            <i className={scenario.toLowerCase()} aria-hidden="true" />
            {scenario}
          </span>
        ))}
      </div>
      {comparisonLoading || comparisonError ? (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      ) : !c ? (
        <NoResults />
      ) : (
        <>
          <ScenarioReadiness comparison={c} />
          {Object.keys(c.loadErrors ?? {}).length > 0 && (
            <details className="comparison-load-evidence">
              <summary>Some stored evidence is unavailable</summary>
              <PartialEvidenceNotice comparison={c} retry={retryComparison} />
            </details>
          )}
          <TotalCostComparison comparison={c} compact />
          <ServiceKpiCharts comparison={c} />
          <div className="grid comparison-cost-charts">
            <LeadTimeChart comparison={c} />
            <Card
              title="Logistics cost breakdown"
              subtitle="Available cost components only · PHP"
            >
              <CostChart comparison={c} />
            </Card>
          </div>
          <Card title="Cost–Service Trade-off">
            <TradeoffChart comparison={c} />
          </Card>
          <div className="comparison-actions">
            <Link className="text-link" to="/assumptions">
              Data & Assumptions
              <ArrowRight size={14} />
            </Link>
            <Link className="primary" to="/decision">
              Review recommendation
              <ArrowRight size={16} />
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
