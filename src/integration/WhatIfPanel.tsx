import { useEffect, useState } from "react";
import { Card } from "../components/ui";
import { amount } from "./api";
import { Table } from "./Table";
import {
  whatif,
  engineeringValue,
  parseSensitivityValues,
  type Profile,
  type Capabilities,
  type EngineeringRun,
  type Sensitivity,
  type Parameter,
} from "./whatif-api";
const title = (key: string) =>
  key.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
const lastKey = "medtek-engineering-whatif-last";
export default function WhatIfPanel({
  contextPackageId,
  decision = false,
}: {
  contextPackageId: string;
  decision?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [cap, setCap] = useState<Capabilities>();
  const [profile, setProfile] = useState<Profile>();
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [run, setRun] = useState<EngineeringRun>();
  const [sensitivity, setSensitivity] = useState<Sensitivity>();
  const [parameter, setParameter] = useState("opening_inventory_units");
  const [sweep, setSweep] = useState("0, 10, 30");
  const [loadAttempt, setLoadAttempt] = useState(0);
  useEffect(() => {
    if (!open) return;
    let active = true;
    setError("");
    Promise.all([whatif.capabilities(), whatif.template()])
      .then(([c, p]) => {
        if (active) {
          setCap(c);
          setProfile(p);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [open, loadAttempt]);
  function change(k: string, value: Parameter["value"]) {
    if (!profile) return;
    setProfile({
      ...profile,
      parameters: {
        ...profile.parameters,
        [k]: {
          ...profile.parameters[k],
          value,
          input_type: value === null ? "UNAVAILABLE" : "MODELED_ASSUMPTION",
          source: "EXPLICIT_ENGINEERING_UI_INPUT",
          justification:
            "User-declared disposable fixture assumption; not a company fact.",
        },
      },
    });
    setRun(undefined);
    setSensitivity(undefined);
    setError("");
  }
  async function execute(kind: "run" | "sensitivity" | "load") {
    if (!ack || busy || !cap || !profile) return;
    setBusy(true);
    setError("");
    setRun(undefined);
    setSensitivity(undefined);
    try {
      if (kind === "load") {
        const id = sessionStorage.getItem(lastKey);
        if (!id)
          throw Error(
            "No engineering run has been saved in this browser session.",
          );
        const loaded = await whatif.load(id);
        setRun(loaded);
        if (loaded.assumption_profile) setProfile(loaded.assumption_profile);
      } else {
        const saved = await whatif.save(profile);
        if (kind === "run") {
          const result = await whatif.run(saved.profile_id, cap.fixture_id);
          setRun(result);
          sessionStorage.setItem(lastKey, result.run_id);
        } else {
          const values = parseSensitivityValues(
            sweep,
            cap.parameter_contract[parameter],
          );
          const study = await whatif.sensitivity(
            saved.profile_id,
            cap.fixture_id,
            parameter,
            values,
          );
          const baseline = await whatif.load(study.baseline_run_id);
          setRun(baseline);
          setSensitivity(study);
          sessionStorage.setItem(lastKey, baseline.run_id);
        }
      }
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Engineering operation failed.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      title={
        decision
          ? "What-If conditional insights"
          : "What-If logistics simulation"
      }
      subtitle="Engineering fixtures are separate from forecast-workload results."
    >
      <p>
        The selected forecast remains evidence-only. This sandbox uses two
        disposable PC-unit products, not the 549 MedTek candidates. No official
        activation or operational recommendation occurs.
      </p>
      <button
        className="secondary"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "Close engineering sandbox" : "Open engineering sandbox"}
      </button>
      {open && (
        <div className="whatif-panel" data-testid="whatif-panel">
          <p className="integration-banner">
            <strong>
              ENGINEERING FIXTURE — NOT MEDTEK OPERATIONAL RESULTS
            </strong>
            . Capacity is report-only; changing it changes utilization, not
            queue delays. All stocks, routes, costs and promises below are
            declared assumptions.
          </p>
          {error && (
            <div role="alert">
              {error}{" "}
              {!profile && (
                <button onClick={() => setLoadAttempt((v) => v + 1)}>
                  Retry sandbox connection
                </button>
              )}
            </div>
          )}
          {(!cap || !profile) && !error && (
            <p role="status">Loading assumption contract…</p>
          )}
          {cap && profile && (
            <>
              <p>
                Engineering execution:{" "}
                {cap.engineering_enabled
                  ? "explicit opt-in available"
                  : "DISABLED"}
                . Forecast execution:{" "}
                {cap.forecast_execution_enabled
                  ? "requires its separate authorization"
                  : "DISABLED"}
                . Official deployment: unavailable.
              </p>
              <fieldset disabled={busy} className="whatif-fieldset">
                <legend>Versioned assumption profile</legend>
                <label>
                  Profile name{" "}
                  <input
                    value={profile.name}
                    maxLength={120}
                    onChange={(e) => {
                      setProfile({ ...profile, name: e.target.value });
                      setRun(undefined);
                      setSensitivity(undefined);
                    }}
                  />
                </label>
                <details>
                  <summary>
                    Configure all {Object.keys(profile.parameters).length}{" "}
                    declared parameters
                  </summary>
                  <div className="whatif-grid">
                    {Object.entries(profile.parameters).map(([k, item]) => {
                      const rule = cap.parameter_contract[k];
                      return (
                        <label key={k}>
                          {title(k)} <small>({item.unit})</small>
                          {rule.choices ? (
                            <select
                              aria-label={title(k)}
                              value={
                                item.value === null
                                  ? "unavailable"
                                  : String(item.value)
                              }
                              onChange={(e) =>
                                change(
                                  k,
                                  e.target.value === "unavailable"
                                    ? null
                                    : rule.choices!.find(
                                        (x) => String(x) === e.target.value,
                                      )!,
                                )
                              }
                            >
                              <option value="unavailable">Unavailable</option>
                              {rule.choices.map((c) => (
                                <option key={String(c)} value={String(c)}>
                                  {String(c)}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              aria-label={title(k)}
                              type="number"
                              step="any"
                              min={rule.minimum}
                              max={rule.maximum}
                              value={
                                item.value === null ? "" : String(item.value)
                              }
                              placeholder="Unavailable"
                              onChange={(e) =>
                                change(
                                  k,
                                  e.target.value === ""
                                    ? null
                                    : Number(e.target.value),
                                )
                              }
                            />
                          )}
                          <small>
                            {item.input_type} ·{" "}
                            {rule.required_for_flow
                              ? "Required for flow"
                              : "Unavailable values keep dependent results unavailable"}{" "}
                            ·{" "}
                            {rule.choices
                              ? "Declared choices only"
                              : `Range ${rule.minimum}–${rule.maximum}`}
                          </small>
                        </label>
                      );
                    })}
                  </div>
                </details>
                <details>
                  <summary>
                    Parameter sources, units and approval requirements
                  </summary>
                  <p>
                    These profile inputs do not approve capstone execution.
                    VERIFIED/REFERENCE_BASED source-byte checks do not
                    authenticate operational meaning.
                  </p>
                  <pre>{JSON.stringify(profile, null, 2)}</pre>
                </details>
                <label className="whatif-ack">
                  <input
                    type="checkbox"
                    checked={ack}
                    onChange={(e) => setAck(e.target.checked)}
                  />{" "}
                  I acknowledge this executes engineering fixtures only, not the
                  selected forecast workload.
                </label>
                <div className="whatif-actions">
                  <button
                    className="primary"
                    disabled={!ack || !cap.engineering_enabled}
                    onClick={() => execute("run")}
                  >
                    Run engineering network pair
                  </button>
                  <button
                    className="secondary"
                    disabled={!ack}
                    onClick={() => execute("load")}
                  >
                    Load last engineering run
                  </button>
                </div>
                <details>
                  <summary>Matched sensitivity analysis</summary>
                  <label>
                    Sensitivity parameter{" "}
                    <select
                      aria-label="Sensitivity parameter"
                      value={parameter}
                      onChange={(e) => {
                        setParameter(e.target.value);
                        setSweep("");
                        setSensitivity(undefined);
                      }}
                    >
                      {Object.keys(profile.parameters)
                        .filter((k) => k !== "evaluation_horizon_days")
                        .map((k) => (
                          <option key={k} value={k}>
                            {title(k)}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Explicit sensitivity values{" "}
                    <input
                      aria-label="Explicit sensitivity values"
                      value={sweep}
                      onChange={(e) => setSweep(e.target.value)}
                      placeholder="Comma-separated values, up to six"
                    />
                  </label>
                  <p>
                    Use declared choice text for modes/booleans, or
                    “unavailable”. Demand and evaluation horizon are held
                    constant.
                  </p>
                  <button
                    className="primary"
                    disabled={!ack || !cap.engineering_enabled}
                    onClick={() => execute("sensitivity")}
                  >
                    Run engineering sensitivity
                  </button>
                </details>
              </fieldset>
              {busy && (
                <p role="status">
                  Executing disposable numerical engineering cases…
                </p>
              )}
            </>
          )}
          {run && (
            <div data-testid="whatif-results">
              <h3>Engineering fixture results</h3>
              <p>
                {run.evidence_origin} · Seed {run.seed} · Run{" "}
                <code>{run.run_id}</code>
              </p>
              <p>
                Fixture source: {amount(run.accounting.source_quantity)} PC;
                admitted: {amount(run.accounting.admitted_quantity)} PC;
                separately retained exclusions:{" "}
                {amount(run.accounting.excluded_quantity)} PC.
              </p>
              <p>
                Not a result for selected forecast package{" "}
                <code>{contextPackageId}</code>. {run.insights.message}
              </p>
              <Table
                rows={run.networks[0].kpis.map((k) => {
                  const b = run.networks[1].kpis.find((x) => x.code === k.code);
                  return {
                    KPI: k.name,
                    CENTRALIZED: engineeringValue(k),
                    DECENTRALIZED: engineeringValue(b),
                    Centralized_status: k.status,
                    Decentralized_status: b?.status,
                    Unit: k.unit,
                  };
                })}
                columns={[
                  "KPI",
                  "CENTRALIZED",
                  "DECENTRALIZED",
                  "Centralized_status",
                  "Decentralized_status",
                  "Unit",
                ]}
              />
              <Table
                rows={run.networks.flatMap((n) =>
                  n.cost_components.map((c) => ({
                    Network: n.network,
                    Component: c.code,
                    Modeled_cost: c.value,
                    Status: c.status,
                  })),
                )}
                columns={["Network", "Component", "Modeled_cost", "Status"]}
              />
              <p>
                Partial known costs are not complete TLC:{" "}
                {run.networks
                  .map(
                    (n) =>
                      `${n.network} ${amount(n.partial_cost_subtotal)} PHP`,
                  )
                  .join("; ")}
                .
              </p>
              <details>
                <summary>Inventory, shipment and capacity checks</summary>
                <pre>
                  {JSON.stringify(
                    run.networks.map((n) => ({
                      network: n.network,
                      checks: n.checks,
                      resource: n.resource,
                    })),
                    null,
                    2,
                  )}
                </pre>
              </details>
              <ul>
                {run.limitations.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              <a
                href={`/api/staging/v1/whatif/runs/${run.run_id}/export`}
                download
              >
                Export engineering run details (JSON)
              </a>
            </div>
          )}
          {run && sensitivity && (
            <div data-testid="whatif-sensitivity">
              <h3>Matched engineering sensitivity</h3>
              <p>{sensitivity.interpretation}</p>
              <Table
                rows={sensitivity.variants.flatMap((v) =>
                  v.networks.flatMap((n) =>
                    n.kpis.map((k) => {
                      const base = engineeringValue(
                        run.networks
                          .find((b) => b.network === n.network)
                          ?.kpis.find((b) => b.code === k.code),
                      );
                      const value = engineeringValue(k);
                      return {
                        Parameter: sensitivity.parameter,
                        Value: String(v.parameter_value),
                        Network: n.network,
                        KPI: k.name,
                        Modeled_value: value,
                        Change_from_baseline:
                          value === null || base === null ? null : value - base,
                        Status: k.status,
                      };
                    }),
                  ),
                )}
                columns={[
                  "Parameter",
                  "Value",
                  "Network",
                  "KPI",
                  "Modeled_value",
                  "Change_from_baseline",
                  "Status",
                ]}
              />
              <details>
                <summary>Sensitivity lineage and profile versions</summary>
                <pre>{JSON.stringify(sensitivity, null, 2)}</pre>
              </details>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
