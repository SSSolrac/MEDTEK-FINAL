import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, LoaderCircle, Play } from "lucide-react";
import { Card, PageHeader, ScenarioBadge, State } from "../components/ui";
import { useAnalysisContext } from "../services/state";
import { simulationService } from "../services/api";
import { whole } from "../utils/format";
export default function Simulation() {
  const { forecast: f, comparison, setComparison } = useAnalysisContext();
  const [replications, setReplications] = useState("");
  const [seed, setSeed] = useState("");
  const [runStatus, setStatus] = useState<
    "Ready" | "Running" | "Completed" | "Failed"
  >("Ready");
  const status = runStatus === "Ready" && comparison ? "Completed" : runStatus;
  const [error, setError] = useState("");
  async function run() {
    if (!f.data) return;
    setStatus("Running");
    setError("");
    try {
      const result = await simulationService.run(f.data, {
        ...(replications ? { replications: Number(replications) } : {}),
        ...(seed ? { seed: Number(seed) } : {}),
      });
      setComparison(result);
      setStatus("Completed");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Comparison failed. Please try again.",
      );
      setStatus("Failed");
    }
  }
  return (
    <>
      <PageHeader eyebrow="SIMULATION" title="Simulation" />
      {f.loading || f.error || !f.data ? (
        <State
          loading={f.loading}
          error={f.error}
          retry={f.retry}
          empty="Select a forecast to begin"
        />
      ) : (
        <>
          <div className="grid simulation-grid">
            <div>
              <Card title="Demand input">
                <dl className="details">
                  <div>
                    <dt>Forecast period</dt>
                    <dd>{f.data.filters.period}</dd>
                  </div>
                  <div>
                    <dt>Forecasted demand</dt>
                    <dd>{whole(f.data.demand)} units</dd>
                  </div>
                  <div>
                    <dt>Forecasting model</dt>
                    <dd>{f.data.selectedModel}</dd>
                  </div>
                  <div>
                    <dt>Scope</dt>
                    <dd>
                      {f.data.filters.product} · {f.data.filters.region}
                    </dd>
                  </div>
                </dl>
                <Link className="text-link" to="/forecast">
                  Review forecast <ArrowRight size={16} />
                </Link>
              </Card>
              <Card
                title="Scenarios included"
                subtitle="Both configurations are automatically included."
              >
                {(["Centralized", "Decentralized"] as const).map((s) => (
                  <div className="included" key={s}>
                    <ScenarioBadge scenario={s} />
                    <span>
                      <CheckCircle2 size={16} />
                      Included
                    </span>
                  </div>
                ))}
              </Card>
            </div>
            <Card
              title="Comparison settings"
              subtitle="Define a repeatable evaluation."
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void run();
                }}
              >
                <label>
                  Simulation period
                  <input readOnly value={f.data.filters.period} />
                </label>
                <label>
                  Demand source
                  <input readOnly value="Selected sales forecast" />
                </label>
                <details>
                  <summary>Advanced settings</summary>
                  <label>
                    Replications
                    <input
                      type="number"
                      min="1"
                      max="1000"
                      placeholder="Server default"
                      value={replications}
                      disabled={status === "Running"}
                      onChange={(e) => setReplications(e.target.value)}
                    />
                  </label>
                  <label>
                    Random seed
                    <input
                      type="number"
                      min="0"
                      max="2147483647"
                      placeholder="Server default"
                      value={seed}
                      disabled={status === "Running"}
                      onChange={(e) => setSeed(e.target.value)}
                    />
                  </label>
                </details>
                <p className="muted">
                  <Link to="/assumptions">Review assumptions</Link>.
                </p>
                <button
                  className="primary full"
                  disabled={status === "Running"}
                >
                  {status === "Running" ? (
                    <LoaderCircle size={16} className="spin" />
                  ) : (
                    <Play size={16} />
                  )}
                  Run Comparison
                </button>
              </form>
            </Card>
          </div>
          <Card>
            <div className="run-status" role="status" aria-live="polite">
              <div>
                <span className={`status-label ${status.toLowerCase()}`}>
                  {status}
                </span>
                <h2>
                  {status === "Running"
                    ? "Preparing both scenario results…"
                    : status === "Completed"
                      ? "Both scenarios completed"
                      : status === "Failed"
                        ? "Comparison could not be completed"
                        : "Ready to compare distribution configurations"}
                </h2>
                <p>
                  {status === "Completed"
                    ? `${comparison?.forecast.filters.period} · ${comparison?.forecast.selectedModel} · ${whole(comparison?.forecast.demand ?? 0)} units`
                    : status === "Failed"
                      ? error
                      : "The same demand conditions are applied to centralized and decentralized distribution."}
                </p>
              </div>
              {status === "Running" && <LoaderCircle className="spin" />}
              {status === "Completed" && (
                <Link className="primary" to="/comparison">
                  View Scenario Comparison <ArrowRight size={16} />
                </Link>
              )}
              {status === "Failed" && (
                <button className="secondary" onClick={run}>
                  Try again
                </button>
              )}
            </div>
            {comparison && comparison.forecast.id !== f.data.id && (
              <p className="warning">
                The completed comparison uses an earlier forecast selection. Run
                Comparison to update the results.
              </p>
            )}
          </Card>
        </>
      )}
    </>
  );
}
