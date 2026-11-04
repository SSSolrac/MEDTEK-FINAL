import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Routes, Route, Link } from "react-router-dom";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import AuthPage from "../pages/Auth";
import { RequireAuth } from "../services/auth";
import AppShell from "../components/AppShell";
import { Card, PageHeader } from "../components/ui";
import {
  api,
  amount,
  type Config,
  type Forecast,
  type History,
  type Simulation,
  type Automation,
  type ResultContract,
  assertResultContext,
  metricDisplay,
} from "./api";
import "./integration.css";
import { Table } from "./Table";
import WhatIfPanel from "./WhatIfPanel";
import GovernedProfilePanel from "./GovernedProfilePanel";
import ResearchPanel from "./ResearchPanel";
function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setData(undefined);
    setError("");
    setLoading(true);
    fn()
      .then((x) => {
        if (active) setData(x);
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [...deps, retry]);
  return { data, error, loading, retry: () => setRetry((x) => x + 1) };
}
function Load({
  r,
  children,
}: {
  r: { loading: boolean; error: string; retry: () => void };
  children: ReactNode;
}) {
  return r.loading ? (
    <p role="status">Loading verified backend response…</p>
  ) : r.error ? (
    <div role="alert">
      {r.error} <button onClick={r.retry}>Retry</button>
    </div>
  ) : (
    <>{children}</>
  );
}
const Ctx = createContext<{
  config: Config;
  key: string;
  setKey: (v: string) => void;
} | null>(null);
function useScenario() {
  const c = useContext(Ctx);
  if (!c) throw Error("Scenario provider missing");
  return c;
}
function Shell() {
  const r = useLoad(() => api<Config>("/ui/config"), []);
  const [key, setKey] = useState("");
  const config = r.data;
  const visible =
    config?.packages.filter(
      (p) =>
        p.package_id === config.primary_package_id ||
        (config.sensitivity_visible &&
          import.meta.env.ENABLE_SENSITIVITY_SCENARIO !== "false"),
    ) || [];
  const selected = visible.some((p) => p.package_id === key)
    ? key
    : config?.primary_package_id || "";
  return (
    <Load r={r}>
      {config && (
        <Ctx.Provider value={{ config, key: selected, setKey }}>
          <AppShell
            integrated
            header={
              <>
                <div className="integration-banner">
                  <strong>Isolated integration preview</strong> · Official
                  selection: {config.official_selection_status} ·
                  Forecast-workload execution disabled · Preview access is not
                  production authentication.
                </div>
                <div className="integration-selector">
                  {visible.length > 1 ? (
                    <label>
                      Forecast scenario{" "}
                      <select
                        aria-label="Forecast scenario"
                        value={selected}
                        onChange={(e) => setKey(e.target.value)}
                      >
                        {visible.map((p) => (
                          <option key={p.package_id} value={p.package_id}>
                            {p.forecast_scenario_id === "A_minus23_018"
                              ? "Primary −23.018%"
                              : "Sensitivity −19%"}
                          </option>
                        ))}
                      </select>
                    </label>
                  ) : (
                    <strong>
                      Primary −23.018% · Sensitivity display disabled
                    </strong>
                  )}
                  <span>
                    Presentation selection only; no official activation.
                  </span>
                </div>
              </>
            }
          />
        </Ctx.Provider>
      )}
    </Load>
  );
}
function Header({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <PageHeader
      eyebrow="MEDTEK · EVIDENCE-BOUND WORKSPACE"
      title={title}
      description={description}
    />
  );
}
function Stats({ items }: { items: [string, string | number][] }) {
  return (
    <div className="integration-stats">
      {items.map(([label, v]) => (
        <Card key={label}>
          <span>{label}</span>
          <strong>{v}</strong>
        </Card>
      ))}
    </div>
  );
}
function Evidence({
  data,
  title = "Evidence and limitations",
}: {
  data: unknown;
  title?: string;
}) {
  return (
    <details className="integration-evidence">
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
function Plot({
  data,
  name,
  bar = false,
}: {
  data: { period: string; quantity: number }[];
  name: string;
  bar?: boolean;
}) {
  if (!data.length) return <p>No records for this filter.</p>;
  const inner = (
    <>
      <CartesianGrid strokeDasharray="3 3" />
      <XAxis dataKey="period" minTickGap={35} />
      <YAxis width={75} />
      <Tooltip formatter={(v) => amount(Number(v))} />
      {bar ? (
        <Bar dataKey="quantity" fill="#183b63" isAnimationActive={false} />
      ) : (
        <Line
          dataKey="quantity"
          stroke="#183b63"
          dot={false}
          isAnimationActive={false}
        />
      )}
    </>
  );
  return (
    <div role="img" aria-label={name} className="integration-chart">
      <ResponsiveContainer width="100%" height="100%">
        {bar ? (
          <BarChart data={data}>{inner}</BarChart>
        ) : (
          <LineChart data={data}>{inner}</LineChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
function Overview() {
  const { config, key } = useScenario();
  const p = config.packages.find((p) => p.package_id === key)!;
  return (
    <>
      <Header
        title="Overview"
        description="Saved forecast evidence and safe, scenario-bound logistics readiness."
      />
      <Stats
        items={[
          ["2026 forecast units", amount(p.statistics.quantity)],
          ["Products", p.statistics.products],
          ["Product-week records", p.statistics.weekly_records],
          ["Official selection", "PENDING"],
        ]}
      />
      <Card title="Your planning workflow">
        <p>
          Review historical evidence, explore frozen forecasts, then inspect
          physical coverage and numerical readiness. No comparison is simulated
          by opening these pages.
        </p>
        <div className="integration-links">
          <Link to="/historical">Historical Analytics</Link>
          <Link to="/forecast">Sales Forecast</Link>
          <Link to="/simulation">Simulation</Link>
          <Link to="/decision">Decision Support</Link>
          <Link to="/automation">Automation</Link>
        </div>
      </Card>
      <Evidence data={p} />
    </>
  );
}
function ForecastPage() {
  const { key } = useScenario();
  const [product, setProduct] = useState("");
  useEffect(() => setProduct(""), [key]);
  const r = useLoad(
    () =>
      api<Forecast>(
        `/ui/forecasts/${key}${product ? `?product=${encodeURIComponent(product)}` : ""}`,
      ),
    [key, product],
  );
  const d = r.data;
  return (
    <>
      <Header
        title="Sales Forecast"
        description="Immutable saved 2026 SARIMA/ES predictions. Quantities are heterogeneous base-UOM sums, not revenue."
      />
      <Load r={r}>
        {d && (
          <>
            <label>
              Product{" "}
              <select
                aria-label="Forecast product"
                value={product}
                onChange={(e) => setProduct(e.target.value)}
              >
                <option value="">All products</option>
                {d.products.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <Stats
              items={[
                ["Forecast units", amount(d.quantity)],
                ["Products", d.product_count],
                ["Weekly records", d.record_count],
                ["October holdout", d.october_holdout],
              ]}
            />
            <Card title="Weekly forecast">
              <Plot data={d.weekly} name="Weekly saved forecast" />
            </Card>
            <Card
              title="Monthly forecast"
              subtitle="Each forecast belongs to the calendar month of its week-ending Sunday. No daily prorating or annual division."
            >
              <Plot data={d.monthly} name="Monthly saved forecast" bar />
              <Table rows={d.monthly} columns={["period", "quantity"]} />
            </Card>
            <Card title="Models and evaluation">
              <p>
                {Object.entries(d.model_counts)
                  .map(([m, n]) => `${m}: ${n}`)
                  .join(" · ")}
              </p>
              {d.product_model ? (
                <Evidence
                  title="Product model and available internal backtest metrics"
                  data={d.product_model}
                />
              ) : (
                <p>
                  Select a product for saved model configuration and available
                  evaluation metrics. Portfolio totals do not imply a single
                  selected model.
                </p>
              )}
              <p>
                October holdout: NOT_VERIFIED. Internal backtests on scenario
                history do not establish realized accuracy.
              </p>
            </Card>
            <Evidence
              data={{
                package_id: d.package_id,
                forecast_artifact: d.forecast_artifact,
                month_rule: d.month_rule,
              }}
            />
          </>
        )}
      </Load>
    </>
  );
}
function Historical() {
  const [year, setYear] = useState("2025");
  const [filters, setFilters] = useState({
    product: "",
    region: "",
    category: "",
  });
  const qs = new URLSearchParams({
    year,
    ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
  });
  const r = useLoad(
    () => api<History>(`/ui/historical?${qs}`),
    [year, filters],
  );
  const d = r.data;
  return (
    <>
      <Header
        title="Historical Analytics"
        description="2025 is the default. Earlier-year portfolio aggregates are constructed scenario evidence, not independently observed history."
      />
      <label>
        Year{" "}
        <select
          aria-label="Historical year"
          value={year}
          onChange={(e) => {
            setYear(e.target.value);
            setFilters({ product: "", region: "", category: "" });
          }}
        >
          {["2025", "2024", "2023", "2022", "2021"].map((y) => (
            <option key={y}>{y}</option>
          ))}
        </select>
      </label>
      <Load r={r}>
        {d && (
          <>
            <p className="integration-note" data-testid="history-evidence">
              {d.evidence}
            </p>
            <Stats
              items={[
                ["Annual / filtered base-UOM quantity", amount(d.quantity)],
                ["Year", d.year],
              ]}
            />
            <div className="integration-filters">
              {(["product", "region", "category"] as const).map((k) => (
                <label key={k}>
                  {k}
                  <select
                    aria-label={`Historical ${k}`}
                    disabled={
                      !d.options[
                        `${k === "category" ? "categories" : k === "product" ? "products" : "regions"}`
                      ].length
                    }
                    value={filters[k]}
                    onChange={(e) =>
                      setFilters({ ...filters, [k]: e.target.value })
                    }
                  >
                    <option value="">All {k}</option>
                    {d.options[
                      k === "category"
                        ? "categories"
                        : k === "product"
                          ? "products"
                          : "regions"
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <Card title="Monthly trend">
              <Plot
                data={d.monthly.map((x) => ({
                  period: x.label,
                  quantity: x.quantity,
                }))}
                name="Historical monthly quantities"
              />
              <Table rows={d.monthly} columns={["label", "quantity"]} />
            </Card>
            <Card title="Regional analysis">
              <p>
                INTERCO and UNKNOWN_REGION remain separate; no redistribution.
              </p>
              {d.regions ? (
                <Table rows={d.regions} columns={["label", "quantity"]} />
              ) : (
                <p>
                  Unavailable: selected-year saved mart contains portfolio
                  aggregates only.
                </p>
              )}
            </Card>
            <Card title="Product-category summary">
              {d.categories ? (
                <Table rows={d.categories} columns={["label", "quantity"]} />
              ) : (
                <p>Unavailable for this historical mart version.</p>
              )}
              <p>
                Consistent top-level category mapping only; conflicts and
                missing IDs remain unclassified. This does not approve physical
                SKU mapping.
              </p>
            </Card>
            <Evidence
              data={{
                mart_version: d.mart_version,
                evidence: d.evidence,
                source_authentication: d.source_authentication,
                breakdown_status: d.breakdown_status,
              }}
            />
          </>
        )}
      </Load>
    </>
  );
}
const labels: Record<string, string> = {
  TOTAL_LOGISTICS_COST: "Total Logistics Cost",
  DELIVERY_SERVICE_LEVEL_OTIF: "Delivery Service Level",
  LEAD_TIME: "Delivery Lead Time",
  PRODUCT_AVAILABILITY: "Product Availability",
  STOCKOUT_OCCURRENCE: "Stockout Occurrence",
  ORDER_FULFILLMENT_RATE: "Order Fulfillment Rate",
  RESOURCE_UTILIZATION: "Resource Utilization",
};
function KPIView({ d }: { d: Simulation }) {
  return (
    <Card title="Seven logistics KPIs">
      <p>
        No executed result is selected. Missing values stay unavailable.
        VERIFIED requires verified result evidence; provisional values must
        retain their qualifications.
      </p>
      <Table
        rows={d.kpis.map((k) => ({
          KPI: labels[k.code] || k.code,
          Centralized: k.value,
          Decentralized: k.value,
          status: k.status,
          unit: k.unit,
        }))}
        columns={["KPI", "Centralized", "Decentralized", "status", "unit"]}
      />
      <Evidence title="KPI evidence requirements" data={d.kpis} />
    </Card>
  );
}
function SimulationPage({
  decision = false,
  models = false,
  comparison = false,
}: {
  decision?: boolean;
  models?: boolean;
  comparison?: boolean;
}) {
  const { key, config } = useScenario();
  const r = useLoad(() => api<Simulation>(`/ui/simulation/${key}`), [key]);
  const routing = useLoad(
    () => api<Record<string, unknown>>("/compliance/routing"),
    [],
  );
  const [result, setResult] = useState("");
  const details = useLoad(async () => {
    if (!result) return null;
    const saved = assertResultContext(
      await api<ResultContract>(`/simulation-runs/${result}?package_id=${key}`),
      key,
      result,
    );
    const [evaluation, recommendation, costs] = await Promise.all(
      ["evaluation", "recommendation", "costs"].map((path) =>
        api<Record<string, unknown>>(`/simulation-runs/${result}/${path}`),
      ),
    );
    for (const v of [evaluation, recommendation, costs])
      if (v.package_id !== key || v.result_id !== result)
        throw Error("Result evidence context mismatch.");
    return { saved, evaluation, recommendation, costs };
  }, [key, result]);
  useEffect(() => setResult(""), [key]);
  const d = r.data;
  return (
    <>
      <Header
        title={
          decision
            ? "Decision Support"
            : models
              ? "Distribution Models"
              : comparison
                ? "Scenario Comparison"
                : "Logistics Simulation"
        }
        description="Package-bound readiness; no legacy latest-result fallback or automatic numerical execution."
      />
      <Card title="Approved network designs">
        <p>Centralized: Supplier → Manila warehouse → Customers.</p>
        <p>
          Decentralized: Supplier → Manila / Cebu / Cagayan de Oro / Davao
          regional hubs → Customers.
        </p>
        <p>
          Manila fallback remains explicit. Missing freight, timing, stock or
          capacity inputs block numerical use.
        </p>
        <Load r={routing}>
          <Evidence data={routing.data} />
        </Load>
      </Card>
      {!models && !comparison && (
        <>
          <WhatIfPanel key={key} contextPackageId={key} decision={decision} />
          <GovernedProfilePanel key={"governed-"+key} contextPackageId={key} />
          <ResearchPanel key={"research-"+key} contextPackageId={key} />
        </>
      )}
      <Load r={r}>
        {d && (
          <>
            <Stats
              items={[
                ["Forecast products", d.source_products],
                ["Weekly records", d.source_records],
                ["Source quantity", amount(d.source_quantity)],
                ["Admitted quantity", amount(d.admitted_quantity)],
              ]}
            />
            <Card title="Readiness and authorization">
              <p data-testid="simulation-status">
                {d.status} · Job: {d.job_status}
              </p>
              <p>{d.authorization}</p>
              <button
                disabled
                title="Execution disabled; valid inputs, exact approvals and permit required"
              >
                Run numerical simulation — disabled
              </button>
              <p>{d.legacy_results}</p>
              <Table
                rows={Object.entries(d.product_eligibility_counts).map(
                  ([status, count]) => ({ status, count }),
                )}
                columns={["status", "count"]}
              />
              <Evidence title="Source blockers" data={d.blockers} />
            </Card>
            <Card title="Complete conditional demand accounting">
              <p>
                Candidate quantities are pending scope decisions; they are not
                admitted executable demand.
              </p>
              <Table
                rows={Object.entries(d.conditional_quantities).map(
                  ([disposition, quantity]) => ({ disposition, quantity }),
                )}
                columns={["disposition", "quantity"]}
              />
              <Table
                rows={d.regional_accounting}
                columns={["region_scope", "disposition", "quantity"]}
              />
              <p>
                Maximum product-week residual:{" "}
                {d.max_weekly_residual.toExponential(3)}.
              </p>
            </Card>
            <KPIView d={d} />
            {details.data && (
              <Card title="Selected executed KPI evidence">
                <Table
                  rows={Object.keys(labels).map((code) => {
                    const row: Record<string, unknown> = { KPI: labels[code] };
                    for (const n of details.data!.saved.networks) {
                      const m = metricDisplay(
                        n.kpis.find((k) => k.code === code),
                      );
                      row[n.network] = m.value;
                      row[n.network + " status"] = m.status;
                    }
                    return row;
                  })}
                  columns={[
                    "KPI",
                    "CENTRALIZED",
                    "CENTRALIZED status",
                    "DECENTRALIZED",
                    "DECENTRALIZED status",
                  ]}
                />
                <Evidence
                  data={details.data.evaluation}
                  title="Selected result weighted evaluation"
                />
                <Evidence
                  data={details.data.recommendation}
                  title="Selected result conditional recommendation"
                />
                <Evidence
                  data={details.data.costs}
                  title="Selected result cost evidence"
                />
              </Card>
            )}
            <Card title="Executed results">
              <label>
                Exact result{" "}
                <select
                  aria-label="Executed result"
                  value={result}
                  onChange={(e) => setResult(e.target.value)}
                >
                  <option value="">No result selected</option>
                  {d.results.map((x) => (
                    <option key={x.result_id}>{x.result_id}</option>
                  ))}
                </select>
              </label>
              {!d.results.length && (
                <p>
                  No executed results exist for this revised forecast package.
                </p>
              )}
              <Load r={details}>
                {details.data && (
                  <Evidence
                    data={details.data}
                    title="Exact package-bound result evidence"
                  />
                )}
              </Load>
            </Card>
            {(decision || comparison) && (
              <Card title="Conditional recommendation">
                <p data-testid="recommendation-status">
                  {d.recommendation.status} · Final network recommendation:{" "}
                  {d.recommendation.recommended_network || "Unavailable"}
                </p>
                <p>{d.recommendation.reason}</p>
                <p>
                  Weighted evaluation is unavailable without comparable executed
                  results, accepted normalization and complete supported
                  criteria. No winner is inferred from absent TLC or Resource
                  Utilization.
                </p>
              </Card>
            )}
            {comparison && <ForecastComparison config={config} />}
          </>
        )}
      </Load>
    </>
  );
}
function ForecastComparison({ config }: { config: Config }) {
  const enabled =
    config.sensitivity_visible &&
    import.meta.env.ENABLE_SENSITIVITY_SCENARIO !== "false";
  const r = useLoad(async () => {
    if (!enabled) return null;
    const other = config.packages.find(
      (p) => p.package_id !== config.primary_package_id,
    )!.package_id;
    const [comparison, primary, sensitivity] = await Promise.all([
      api<Record<string, unknown>>("/comparisons", {
        left_package_id: config.primary_package_id,
        right_package_id: other,
      }),
      api<Forecast>("/ui/forecasts/" + config.primary_package_id),
      api<Forecast>("/ui/forecasts/" + other),
    ]);
    return { comparison, primary, sensitivity };
  }, [enabled]);
  const d = r.data;
  return (
    <Card title="Forecast sensitivity">
      {enabled ? (
        <Load r={r}>
          {d && (
            <>
              <p>
                Saved forecast comparison only; this is not an executed network
                comparison.
              </p>
              <Stats
                items={[
                  ["Primary forecast units", amount(d.primary.quantity)],
                  [
                    "Sensitivity forecast units",
                    amount(d.sensitivity.quantity),
                  ],
                  [
                    "Difference in saved forecast units",
                    amount(d.sensitivity.quantity - d.primary.quantity),
                  ],
                ]}
              />
              <div
                className="integration-chart"
                role="img"
                aria-label="Primary versus sensitivity weekly forecasts"
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={d.primary.weekly.map((x) => ({
                      period: x.period,
                      primary: x.quantity,
                      sensitivity:
                        d.sensitivity.weekly.find((y) => y.period === x.period)
                          ?.quantity ?? null,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="period" minTickGap={40} />
                    <YAxis width={75} />
                    <Tooltip />
                    <Line
                      dataKey="primary"
                      name="Primary −23.018%"
                      stroke="#183b63"
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      dataKey="sensitivity"
                      name="Sensitivity −19%"
                      stroke="#c9932c"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <Evidence
                data={d.comparison}
                title="Scenario comparison evidence"
              />
            </>
          )}
        </Load>
      ) : (
        <p>
          Sensitivity display disabled. The backend artifact remains registered;
          visibility does not grant or revoke API authorization.
        </p>
      )}
    </Card>
  );
}
function AutomationPage() {
  const { key } = useScenario();
  const r = useLoad(() => api<Automation>(`/ui/automation/${key}`), [key]);
  const [validation, setValidation] = useState<unknown>();
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setValidation(undefined);
    setErr("");
  }, [key]);
  async function validate() {
    setBusy(true);
    setErr("");
    try {
      setValidation(
        await api("/compliance/pipelines", {
          package_id: key,
          mode: "validate",
        }),
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Header
        title="Data Marts & Automation"
        description="Incoming records → ingestion → cleaning → transformation → warehouse → five separate marts → gated forecast and simulation preparation → KPI → DSS."
      />
      <Load r={r}>
        {r.data && (
          <>
            <Card title="Output-specific marts">
              <Table
                rows={r.data.marts.map((m) => ({
                  mart: m.name,
                  status: m.status,
                  versions: m.versions.length,
                }))}
                columns={["mart", "status", "versions"]}
              />
              <Evidence data={r.data.marts} title="Immutable mart versions" />
            </Card>
            <Card title="Safe pipeline validation">
              <button onClick={validate} disabled={busy}>
                {busy ? "Validating…" : "Validate pipeline (no execution)"}
              </button>
              {err && <p role="alert">{err}</p>}
              {validation !== undefined && (
                <Evidence
                  title="Real validation result — no numerical run"
                  data={validation}
                />
              )}
              <p>
                Validation only: no ingestion publication, forecast fit,
                numerical simulation or approval bypass. Scheduled run and
                recovery adapters are operator-only.
              </p>
              <p>{r.data.forecast_refresh}</p>
              <p>{r.data.simulation_refresh}</p>
              <p>{r.data.recover}</p>
            </Card>
            <Evidence
              title="Cost, routing and scoring assumptions"
              data={r.data}
            />
          </>
        )}
      </Load>
    </>
  );
}
export default function IntegratedApp() {
  return (
    <Routes>
      <Route path="login" element={<AuthPage mode="login" />} />
      <Route path="signup" element={<AuthPage mode="signup" />} />
      <Route element={<RequireAuth />}>
        <Route element={<Shell />}>
          <Route index element={<Overview />} />
          <Route path="forecast" element={<ForecastPage />} />
          <Route path="historical" element={<Historical />} />
          <Route path="simulation" element={<SimulationPage />} />
          <Route path="models" element={<SimulationPage models />} />
          <Route path="comparison" element={<SimulationPage comparison />} />
          <Route path="decision" element={<SimulationPage decision />} />
          <Route path="assumptions" element={<AutomationPage />} />
          <Route path="automation" element={<AutomationPage />} />
          <Route
            path="*"
            element={
              <>
                <h1>Page not found</h1>
                <Link to="/">Overview</Link>
              </>
            }
          />
        </Route>
      </Route>
    </Routes>
  );
}
