import { api } from "./api";
export type Parameter = {
  value: number | string | boolean | null;
  unit: string;
  input_type: string;
  source: string;
  justification: string;
  approval_required: boolean;
  applicability: string;
};
export type Profile = {
  schema_version: number;
  model_version: string;
  name: string;
  parent_profile_id: string | null;
  execution_class: string;
  parameters: Record<string, Parameter>;
};
export type Rule = {
  unit: string;
  minimum: number;
  maximum: number;
  choices: (string | boolean)[] | null;
  required_for_flow: boolean;
};
export type Capabilities = {
  engineering_enabled: boolean;
  forecast_execution_enabled: boolean;
  official_activation: boolean;
  fixture_id: string;
  parameter_contract: Record<string, Rule>;
};
export type Metric = {
  code: string;
  name: string;
  value: number | null;
  unit: string;
  status: string;
  definition: string;
};
export type Network = {
  network: string;
  demand_hash: string;
  horizon_days: number;
  kpis: Metric[];
  partial_cost_subtotal: number | null;
  total_logistics_cost: number | null;
  checks: Record<string, unknown>;
  cost_components: { code: string; value: number | null; status: string }[];
  resource: {
    basis: string;
    utilization_pct: number | null;
    over_capacity: boolean | null;
    capacity_behavior: string;
  };
};
export type EngineeringRun = {
  run_id: string;
  profile_id: string;
  package_id: null;
  evidence_origin: string;
  official: false;
  operationally_validated: false;
  workload_hash: string;
  seed: number;
  networks: Network[];
  accounting: {
    source_quantity: number;
    admitted_quantity: number;
    excluded_quantity: number;
  };
  insights: { message: string; recommended_network: null };
  limitations: string[];
  assumption_profile?: Profile;
};
export type Sensitivity = {
  sensitivity_id: string;
  baseline_run_id: string;
  parameter: string;
  workload_hash: string;
  variants: {
    parameter_value: Parameter["value"];
    profile_id: string;
    run_id: string;
    networks: Network[];
  }[];
  interpretation: string;
};
export function assertEngineeringRun(r: EngineeringRun, expected?: string) {
  if (
    r.evidence_origin !== "ENGINEERING_FIXTURE_NOT_MEDTEK_RESULTS" ||
    r.package_id !== null ||
    r.official !== false ||
    r.operationally_validated !== false ||
    (expected && r.run_id !== expected) ||
    r.networks.length !== 2 ||
    new Set(r.networks.map((n) => n.network)).size !== 2 ||
    !r.networks.every(
      (n) =>
        ["CENTRALIZED", "DECENTRALIZED"].includes(n.network) &&
        n.demand_hash === r.workload_hash,
    )
  )
    throw Error(
      "Engineering result identity invalid; forecast or legacy results cannot enter fixture views.",
    );
  return r;
}
export function engineeringValue(k: Metric | undefined) {
  return k?.status === "READY_MODELED" &&
    typeof k.value === "number" &&
    Number.isFinite(k.value) &&
    k.value >= 0
    ? k.value
    : null;
}
export function parseSensitivityValues(
  text: string,
  rule: Rule,
): Parameter["value"][] {
  const tokens = text.split(",").map((t) => t.trim());
  if (!tokens.length || tokens.length > 6 || tokens.some((t) => !t))
    throw Error("Enter one to six explicit comma-separated values.");
  return tokens.map((t) => {
    if (t === "unavailable") return null;
    if (rule.choices) {
      const v = rule.choices.find((v) => String(v) === t);
      if (v === undefined) throw Error("Use a declared parameter choice.");
      return v;
    }
    const v = Number(t);
    if (!Number.isFinite(v) || v < rule.minimum || v > rule.maximum)
      throw Error("Sensitivity values must fall within the declared range.");
    return v;
  });
}
export const whatif = {
  capabilities: () => api<Capabilities>("/whatif/capabilities"),
  template: () => api<Profile>("/whatif/profile-template"),
  save: (p: Profile) =>
    api<{ profile_id: string; profile: Profile }>("/whatif/profiles", p),
  run: async (profile_id: string, fixture_id: string) =>
    assertEngineeringRun(
      await api<EngineeringRun>("/whatif/runs", {
        execution_class: "ENGINEERING_FIXTURE",
        acknowledge_fixture: true,
        seed: 42,
        profile_id,
        fixture_id,
      }),
    ),
  load: async (id: string) =>
    assertEngineeringRun(await api<EngineeringRun>("/whatif/runs/" + id), id),
  sensitivity: (
    profile_id: string,
    fixture_id: string,
    parameter: string,
    values: Parameter["value"][],
  ) =>
    api<Sensitivity>("/whatif/sensitivity", {
      execution_class: "ENGINEERING_FIXTURE",
      acknowledge_fixture: true,
      seed: 42,
      profile_id,
      fixture_id,
      parameter,
      values,
    }),
};
