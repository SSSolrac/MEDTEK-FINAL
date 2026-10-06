import { ArrowRight, Check } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Card,
  ForecastSummary,
  NextLink,
  PageHeader,
  State,
} from "../components/ui";
import { useAnalysisContext } from "../services/state";
import { ForecastChart } from "../components/charts";
const steps = [
  ["01", "Sales Forecast", "/forecast"],
  ["02", "Forecasted Demand", "/forecast"],
  ["03", "Logistics Simulation", "/simulation"],
  ["04", "KPI Comparison", "/comparison"],
  ["05", "Decision Support", "/decision"],
];
export default function Overview() {
  const { forecast: f, comparison } = useAnalysisContext();
  const ready = !f.loading && !f.error && Boolean(f.data);
  return (
    <>
      <PageHeader
        eyebrow="PLANNING WORKSPACE"
        title="Decision Support Overview"
        action={
          <Link className="primary" to={ready ? "/simulation" : "/forecast"}>
            {ready ? "View Stored Simulation" : "View Forecasts"}
            <ArrowRight size={16} />
          </Link>
        }
      />
      {f.loading || f.error || !f.data ? (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="No forecast available"
        />
      ) : (
        <>
          <div className="context-line">
            <span>
              <strong>{f.data.filters.period}</strong>
            </span>
            <span>
              {f.data.filters.product} · {f.data.filters.region}
            </span>
            <Link to="/forecast">Change forecast</Link>
          </div>
          <ForecastSummary forecast={f.data} />
        </>
      )}
      <Card title="Analysis workflow">
        <div className="workflow">
          {steps.map(([number, title, to], i) => (
            <Link className="workflow-step" to={to} key={number}>
              <span className={`step-number ${ready && i < 2 ? "done" : ""}`}>
                {ready && i < 2 ? <Check size={16} /> : number}
              </span>
              <h3>{title}</h3>
              {i < 4 && <ArrowRight className="workflow-arrow" size={17} />}
            </Link>
          ))}
        </div>
      </Card>
      {ready && f.data && (
        <div className="grid overview-grid">
          <Card title="Demand outlook" subtitle="Weekly units">
            <ForecastChart forecast={f.data} />
            <div className="card-bottom">
              <span className="muted">{f.data.selectedModel}</span>
              <NextLink to="/forecast">View forecast</NextLink>
            </div>
          </Card>
          <Card title="Distribution comparison">
            <div className="scenario-summary">
              <span className="scenario-line centralized" />
              <div>
                <h3>Centralized</h3>
                <p>Supplier → Manila → Customers</p>
              </div>
            </div>
            <div className="scenario-summary">
              <span className="scenario-line decentralized" />
              <div>
                <h3>Decentralized</h3>
                <p>Supplier → Manila → Regional hubs → Customers</p>
                <p className="muted">
                  Manila also serves applicable customer demand.
                </p>
              </div>
            </div>
            <div className="run-summary">
              <strong>
                {comparison
                  ? "Stored results available"
                  : "No stored comparison available"}
              </strong>
            </div>
            <Link
              className="secondary full"
              to={comparison ? "/comparison" : "/models"}
            >
              {comparison
                ? "View Scenario Comparison"
                : "View Distribution Models"}
              <ArrowRight size={16} />
            </Link>
          </Card>
        </div>
      )}
    </>
  );
}
