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
import { ServiceKpiCharts } from "../components/ServiceKpiCharts";
import {
  CostReadinessDetails,
  StoredSelectionWarning,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";

import {
  LogisticsKpiComparison,
  ScenarioIdentity,
  TotalCostComparison,
  CostComponentTable,
} from "../components/LogisticsResults";
import { useAnalysisContext } from "../services/state";
import { exportReport } from "../utils/report";
import {
  scenarioMetric,
  scenarios,
  totalLogisticsCost,
} from "../utils/logistics";

export default function ScenarioComparison() {
  const {
    comparison: c,
    forecast,
    comparisonLoading,
    comparisonError,
    retryComparison,
  } = useAnalysisContext();

  return (
    <>
      <PageHeader
        eyebrow="DECISION SUPPORT"
        title="Scenario Comparison"
        action={
          c && (
            <button className="secondary" onClick={() => exportReport(c)}>
              <Download size={16} />
              Export Report
            </button>
          )
        }
      />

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
          <PartialEvidenceNotice comparison={c} retry={retryComparison} />
          <Card title="Comparison context">
            <ScenarioIdentity />
            <StoredSelectionWarning
              forecast={forecast.data}
              run={c.storedRun}
            />
            <details>
              <summary>Stored simulation metadata</summary>
              <StoredSimulationDetails run={c.storedRun} />
            </details>
          </Card>
          <TotalCostComparison comparison={c} />
          <ServiceKpiCharts comparison={c} />

          <Card title="KPI comparison" resultType="Simulated">
            <div className="context-line">
              {scenarios.map((scenario) => (
                <span className="evidence-status" key={scenario}>
                  {scenario} · TLC:{" "}
                  {totalLogisticsCost(c, scenario).status ?? "NOT_READY"}
                  {" · "}Resource Utilization:{" "}
                  {scenarioMetric(
                    c.kpis.find((kpi) => kpi.key === "resourceUtilization"),
                    scenario,
                  ).status ?? "NOT_READY"}
                </span>
              ))}
            </div>
            <LogisticsKpiComparison comparison={c} />
          </Card>

          <div className="grid">
            <Card
              title="Logistics cost breakdown"
              subtitle="Approved components by configuration · PHP"
            >
              <CostChart comparison={c} />
              <CostComponentTable comparison={c} />
              <p className="table-note">
                Only ready, non-provisional components are shown. Missing
                components are omitted; these bars do not establish a complete
                Total Logistics Cost.
              </p>
            </Card>

            <Card title="Cost–Service Trade-off">
              <TradeoffChart comparison={c} />
            </Card>
          </div>

          <Card title="Regional comparison">
            <State empty="Regional simulation aggregates are not available." />
            <p className="muted">
              Regional forecast allocations do not establish regional delivery
              service or fulfillment results.
            </p>
          </Card>
          <CostReadinessDetails comparison={c} />

          <div className="demand-banner">
            <div>
              <strong>Interpret the trade-off</strong>

              <p>
                {c.recommendation?.tradeoff ??
                  "Review cost alongside service performance."}
              </p>
            </div>

            <Link className="primary" to="/decision">
              Review recommendation
              <ArrowRight size={16} />
            </Link>
          </div>
        </>
      )}
    </>
  );
}
