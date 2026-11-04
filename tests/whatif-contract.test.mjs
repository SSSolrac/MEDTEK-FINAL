import test from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { createRequire } from "node:module";
const bundle = await build({
  entryPoints: ["src/integration/whatif-api.ts"],
  bundle: true,
  write: false,
  platform: "node",
  format: "cjs",
  define: { "import.meta.env": "{}" },
});
const mod = { exports: {} };
new Function("module", "exports", "require", bundle.outputFiles[0].text)(
  mod,
  mod.exports,
  createRequire(import.meta.url),
);
const { assertEngineeringRun, engineeringValue, parseSensitivityValues } =
  mod.exports;
const run = {
  run_id: "r",
  evidence_origin: "ENGINEERING_FIXTURE_NOT_MEDTEK_RESULTS",
  package_id: null,
  official: false,
  operationally_validated: false,
  workload_hash: "h",
  networks: [
    { network: "CENTRALIZED", demand_hash: "h" },
    { network: "DECENTRALIZED", demand_hash: "h" },
  ],
};
test("engineering records cannot become business or legacy results", () => {
  assert.equal(assertEngineeringRun(run, "r"), run);
  for (const change of [
    { package_id: "A" },
    { evidence_origin: "ISOLATED_STAGING_EXECUTION" },
    { official: true },
    { operationally_validated: true },
    { networks: [run.networks[0]] },
  ])
    assert.throws(() => assertEngineeringRun({ ...run, ...change }, "r"));
  assert.throws(() => assertEngineeringRun(run, "wrong"));
});
test("modeled values retain zero, overload and null readiness correctly", () => {
  assert.equal(engineeringValue({ status: "READY_MODELED", value: 0 }), 0);
  assert.equal(engineeringValue({ status: "READY_MODELED", value: 130 }), 130);
  for (const value of [null, -1, Infinity, NaN, "0"])
    assert.equal(engineeringValue({ status: "READY_MODELED", value }), null);
  for (const status of ["UNAVAILABLE", "PARTIAL_COST_ONLY", "READY"])
    assert.equal(engineeringValue({ status, value: 3 }), null);
});
test("sensitivity parser never interprets blank as zero", () => {
  const rule = { choices: null, minimum: 0, maximum: 100 };
  assert.deepEqual(parseSensitivityValues("0, 10, unavailable", rule), [
    0,
    10,
    null,
  ]);
  for (const t of ["", ",", "1,", "-1", "Infinity", "101", "1,2,3,4,5,6,7"])
    assert.throws(() => parseSensitivityValues(t, rule));
  assert.deepEqual(
    parseSensitivityValues("true, false", { choices: [true, false] }),
    [true, false],
  );
  assert.throws(() => parseSensitivityValues("1", { choices: [true, false] }));
});
