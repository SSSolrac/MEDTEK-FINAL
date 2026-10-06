import { Link } from "react-router-dom";
import {
  ArrowRight,
  Download,
} from "lucide-react";

import {
  Card,
  ComparisonTable,
  NoResults,
  State,
  PageHeader,
} from "../components/ui";

import {
  CostChart,
  TradeoffChart,
} from "../components/charts";
import {
  CostReadinessDetails,
  StoredSelectionWarning,
  StoredSimulationDetails,
} from "../components/StoredSimulationDetails";

import { useAnalysisContext } from "../services/state";
import { exportReport } from "../utils/report";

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
            <button
              className="secondary"
              onClick={() =>
                exportReport(c)
              }
            >
              <Download size={16} />
              Export Report
            </button>
          )
        }
      />

      {comparisonLoading ||
      comparisonError ? (
        <State
          loading={comparisonLoading}
          error={comparisonError}
          retry={retryComparison}
        />
      ) : !c ? (
        <NoResults />
      ) : (
        <>
          <Card title="Stored simulation">
            <StoredSimulationDetails run={c.storedRun} />
            <StoredSelectionWarning forecast={forecast.data} run={c.storedRun} />
          </Card>

          <Card title="KPI comparison">
            <ComparisonTable
              kpis={c.kpis}
            />
          </Card>

          <div className="grid">
            <Card
              title="Logistics cost breakdown"
              subtitle="Cost breakdown by configuration · PHP"
            >
              <CostChart
                comparison={c}
              />
            </Card>

            <Card title="Cost–service trade-off">
              <TradeoffChart
                comparison={c}
              />
            </Card>
          </div>

          <CostReadinessDetails comparison={c} />

          <div className="demand-banner">
            <div>
              <strong>
                Interpret the trade-off
              </strong>

              <p>
                {c.recommendation
                  ?.tradeoff ??
                  "Review cost alongside service performance."}
              </p>
            </div>

            <Link
              className="primary"
              to="/decision"
            >
              Review recommendation
              <ArrowRight size={16} />
            </Link>
          </div>
        </>
      )}
    </>
  );
}
