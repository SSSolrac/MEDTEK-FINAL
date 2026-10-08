import assert from "node:assert/strict";
import test from "node:test";
import { build } from "esbuild";
async function service(env = { DEV: true }) {
  const bundle = await build({
    entryPoints: ["src/services/recalculation.ts"],
    bundle: true,
    write: false,
    platform: "node",
    format: "esm",
    define: { "import.meta.env": JSON.stringify(env) },
  });
  return import(
    `data:text/javascript;base64,${Buffer.from(bundle.outputFiles[0].text).toString("base64")}`
  );
}
const api = await service();
const token = "a".repeat(32);
globalThis.window = {
  location: { hostname: "localhost", href: "http://localhost:5173" },
};
test("local development gate blocks production and remote hosts", async () => {
  assert.equal(api.localRecalculationAvailable(), true);
  window.location.hostname = "remote.example.test";
  assert.equal(api.localRecalculationAvailable(), false);
  window.location.hostname = "localhost";
  const production = await service({ DEV: false });
  await assert.rejects(
    production.recalculationService.create(),
    /local development/,
  );
  assert.equal(
    (
      await service({
        DEV: true,
        VITE_SIMULATION_API_URL: "https://remote.example.test/api",
      })
    ).localRecalculationAvailable(),
    false,
  );
});
test("processing requires explicit backend validation with empty supplied blockers", () => {
  const state = {
    status: "VALIDATED",
    validation_status: "READY",
    blockers: [],
  };
  assert.equal(api.canRecalculate(state), true);
  for (const other of [
    null,
    { ...state, status: "RUNNING" },
    { ...state, blockers: undefined },
    { ...state, blockers: ["Missing source"] },
    { ...state, validation_status: "NOT_READY" },
  ])
    assert.equal(api.canRecalculate(other), false);
});
test("upload is multipart; unsupported datasets and file formats never reach backend", async () => {
  const original = fetch;
  let calls = 0;
  globalThis.fetch = async (url, options) => {
    calls++;
    assert.ok(url.endsWith(`/recalculations/${token}/sources/SALES_2025`));
    assert.ok(options.body instanceof FormData);
    assert.equal(options.headers, undefined);
    assert.equal(options.body.get("file").name, "annual.xlsx");
    return Response.json({
      dataset_id: "SALES_2025",
      original_filename: "annual.xlsx",
      validation: { dataset_id: "SALES_2025", rows: 12, eligible_rows: 10 },
    });
  };
  try {
    await api.recalculationService.upload(
      token,
      "SALES_2025",
      new File(["fixture"], "annual.xlsx"),
    );
    await assert.rejects(
      api.recalculationService.upload(
        token,
        "SALES_2026",
        new File(["fixture"], "annual.xlsx"),
      ),
      /Unsupported/,
    );
    await assert.rejects(
      api.recalculationService.upload(
        token,
        "SALES_2025",
        new File(["fixture"], "annual.csv"),
      ),
      /xlsx/,
    );
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = original;
  }
});
test("run uses backend defaults; errors, mismatched status and unknown artifacts are rejected", async () => {
  const original = fetch;
  globalThis.fetch = async (url, options) => {
    if (url.endsWith("/run")) assert.equal(options.body, "{}");
    return Response.json({
      run_token: token,
      status: "RUNNING",
      recommendation_status: "NOT_READY",
    });
  };
  try {
    assert.equal((await api.recalculationService.run(token)).status, "RUNNING");
    await assert.rejects(
      api.recalculationService.status("b".repeat(32)),
      /matching/,
    );
    await assert.rejects(
      api.recalculationService.download(token, "manifest"),
      /Unsupported/,
    );
    globalThis.fetch = async () =>
      Response.json({ detail: "Schema invalid" }, { status: 422 });
    await assert.rejects(
      api.recalculationService.validate(token),
      /Schema invalid/,
    );
    globalThis.fetch = async () => {
      throw new Error("Network unavailable");
    };
    await assert.rejects(
      api.recalculationService.run(token),
      (error) => error.outcomeUnknown === true,
    );
  } finally {
    globalThis.fetch = original;
  }
});
