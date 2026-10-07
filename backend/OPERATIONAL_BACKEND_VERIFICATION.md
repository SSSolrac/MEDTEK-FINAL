# Operational backend verification

**Final status: COMPLETE WITH JUSTIFIED DATA/GOVERNANCE LIMITATIONS** for the current
DSS prepared-source contract and existing analytical scope. The user-facing
prepared-source validation/recalculation backend is operational and independently
tested. Remaining cost approvals, missing unit/inbound/facility/capacity evidence,
and service benchmark shortcomings are not removed by fabricated inputs.
This does not claim a universal raw-file ingestion system, distributed scheduler,
or passing results for standalone research programs outside declared unittest cases.

## Files changed / created

Existing source/test files changed (backed up before edits):

- `analytics/data_preparation/simulation_input_builder.py`
- `api/main.py`
- `analytics/simulation/tests/test_engine.py`
- `analytics/simulation/tests/test_kpi.py`
- `analytics/simulation/tests/test_validation.py`
- `tests/test_assumptions_api.py`
- `tests/test_append_only_imports.py`

New source/test files:

- `services/__init__.py`
- `services/governed_assumptions.py`
- `services/source_validation.py`
- `services/pipeline_worker.py`
- `services/recalculation_service.py`
- `api/routes/recalculation.py`
- `analytics/simulation/tests/current_fixtures.py`
- `tests/test_governed_assumptions.py`
- `tests/test_recalculation_service.py`
- `tests/backend_suite.py`

New documentation: `OPERATIONAL_BACKEND.md`, `LEGACY_TEST_RECONCILIATION.md`,
`OPERATIONAL_BACKEND_VERIFICATION.md`.

Backup location: `backups/operational_20261007_011945 (local backup; not committed)`. Source copies, all previous simulation inputs/outputs,
protected production/forecast hashes, final logs, final verification JSON and a
complete staged recalculation proof are retained there. New files had no prior
version to back up. Reference output files were refreshed by the authorized runner
but remain byte-identical. No frontend file or analytical formula was edited.

## Governed-assumption preservation

Generic validated merge protects controlled statuses/sources or explicit managed
flags. Complete controlled rows and newly unknown governed parameters survive;
unrelated generated assumptions update. Duplicate/blank keys and malformed files
fail before overwrite. Explicit newer authoritative revision/supersession is
supported, but no regeneration infers approval or false→true application.
Proposed holding 0.20 survives as PROPOSED_PENDING_ADVISER_APPROVAL,
Applied_Flag=False. No 0.20 value is hardcoded into preservation/business logic.

## Operational workflow and APIs

Snapshot known model-ready yearly sales and prepared references → upload identified
replacement years → schema/hash/register validation → existing location preparation
→ fresh portfolio SARIMA/ES selection and final forecasts → existing input builder
with governance merge → existing simulation preflight → BOTH seed-controlled
simulations → existing KPI/cost/comparable-cost/recommendation outputs.

Exact routes added:

| Method | Route |
|---|---|
| POST | `/api/recalculations/workspaces` |
| POST | `/api/recalculations/{run_token}/sources/{dataset_id}` |
| POST | `/api/recalculations/{run_token}/validate` |
| POST | `/api/recalculations/{run_token}/run` |
| GET | `/api/recalculations/{run_token}` |
| GET | `/api/recalculations/{run_token}/artifacts/{artifact_id}` |
| POST | `/api/recalculations/{run_token}/persist` |

Existing read endpoints are preserved. `python-multipart` was already installed
and listed in requirements, so no dependency installation/change was required.

Source IDs are SALES_2021 through SALES_2025, with exact XLSX schema/year/eligibility,
size/archive checks and immutable upload versions. Clients never supply filesystem
paths or guess a source type. Inherited reference/catalog coverage is disclosed;
existing reconciliation/physical eligibility logic remains authoritative.

Calculation is fully usable **without production persistence**. Results include
execution-stage readiness, recommendation readiness, output identifiers/artifacts,
workload/assumption/reference hashes, warnings/blockers and persistence flag.
Completed/queued sources freeze; workspace locks and independent copied runtime
packages prevent shared output/checkpoint collisions. Fixed-path entry functions
are called in a child interpreter instead of globally monkeypatching analytics.
Failures stop downstream stages and leave diagnostic files unactivated.

## Provenance and activation

Each workspace retains hashed baseline snapshots, every upload version/selection,
calculation input and Python code hashes, output artifacts, assumption/reference
hashes, and scenario workload hash. Downloads and persistence verify output hashes.

Persistence is explicit, disabled by default and separate from calculation.
Destination is server configured; production additionally requires server
MEDTEK_ALLOW_PRODUCTION_ACTIVATION=1 and explicit confirm_production=true.
Direct importer production guards are unchanged. No production activation flag
was enabled/invoked during verification.

Activation publishes an offline/non-WAL database only after both imports succeed
on an isolated copy, existing registry schema is prepared there when needed, and
FK/integrity checks pass. A failure before publication cannot leave partial
forecast/simulation activation in the destination. Existing import/provenance and
interpretation-version/idempotence rules are reused. No new migration code was
created and no production schema/run was modified. Full contract and maintenance
requirements are in `OPERATIONAL_BACKEND.md`.

The genuine staged proof `19131a6c63e14eb4921b58f2b0691c29` completed all stages
with proposed rate preserved and explicitly persisted to an **empty temporary
SQLite database** (temporary forecast ID 1 and simulation ID 1). This is not
production run 1; production remained unchanged. Its complete copied workspace
proof is `backups/operational_20261007_011945/staged_recalculation_proofs/19131a6c63e14eb4921b58f2b0691c29 (local proof; not committed)`. Import archives are retained under
`runtime_archives/19131a6c63e14eb4921b58f2b0691c29/`.

## Tests and reconciliation

- Syntax/compile checks: passed across new services/API and every changed source/test.
- Assumption preservation: **11 tests passed** (including proposed/unapplied survival,
  independent updates, duplicate/malformed input rejection and revision rules).
- Recalculation: **12 tests passed within the full suite**, covering real staged
  forecasting/input regeneration/preflight/BOTH simulation, artifacts/provenance,
  real temporary-DB activation, validation failure, stage failure, input/output
  tampering, upload versioning/path safety, locks/frozen sources, HTTP workflow,
  explicit activation failure atomicity and production safety.
- Simulation suite: **59 tests passed**, including 19 recommendation and 16
  comparable-cost tests. Previously 5 failures/11 errors are resolved.
- Full backend suite: `.venv/bin/python -m tests.backend_suite` → **152 checks
  passed** (150 declared TestCase tests plus 2 retained lightweight assertion
  scripts). Includes every declared backend/simulation TestCase, API suites,
  import/provenance/registry tests and the staged integration test.
- Standalone diagnostic/research programs are explicitly inventoried by that
  runner, retained and not claimed as passing automated cases. No failing
  declared case was skipped/deleted.
- The old 5 failures/11 errors are all OUTDATED_TEST_FIXTURE (A), individually
  audited in `LEGACY_TEST_RECONCILIATION.md`. Assertions now target current
  policy/network/logical-order/state-time contracts. No REAL_REGRESSION was
  found and no production validation was weakened.
- Two additional stale assumptions/copy-integration assertions were corrected
  without rewriting historical production evidence.

## Production DB and seed-42 regression

SHA256 before:
`097af35528e7af6b496c404c357f588f92a042a4f14f5b40ce2793954b8b19e1`

SHA256 after:
`097af35528e7af6b496c404c357f588f92a042a4f14f5b40ce2793954b8b19e1`

These match exactly. Production still contains **1 forecast run and 1 simulation
run**. Production run 1 was not modified and production run 2 was not created.

Required reference command completed:
`.venv/bin/python -m analytics.simulation.runner --scenario BOTH --seed 42`.
All prior simulation inputs/outputs and forecast artifacts are byte-identical
(including event logs, inventory snapshots, customer delivery, stock transfer,
comparable cost, strict TLC, service KPIs and recommendation JSON).

Workload SHA256 remains:
`cbedc329ec52664623a24b68de0a4e13cca9f89627ba0434905a837e0575b4af`

| Scenario | Lead time days | DSL/OTIF | Logical stockouts | OFR | Availability | Comparable cost | Comparable status | Strict TLC |
|---|---:|---:|---:|---:|---:|---:|---|---|
| CENTRALIZED | 9.821904 | 79.163278% | 14,862 | 64.115014% | 90.565684% | PHP 254,983,248.56 | PROVISIONAL | NOT_READY |
| DECENTRALIZED | 4.411429 | 87.398705% | 8,987 | 82.520337% | 94.835800% | PHP 220,820,207.11 | PROVISIONAL | NOT_READY |

Reference recommendation remains:

- cost_winner = DECENTRALIZED
- service_winner = DECENTRALIZED
- cost_comparison_status = PROVISIONAL
- service_comparison_status = READY
- status = PROVISIONAL
- recommended_scenario = None

These are regression checks only, never hardcoded business logic. The staged
integration deliberately uses different prepared data in a temporary workspace;
its calculations are separate from the unchanged reference run.

## Remaining external and deployment boundaries

Holding application/adviser approval and customer-delivery approval remain pending.
RU remains unavailable without defensible capacity data. Strict TLC retains its
absolute/common cost and missing-cost blockers. Current scenarios still miss
some service benchmarks, so no final recommendation is manufactured.

The operational source contract is prepared 2021–2025 annual sales plus inherited
prepared reference snapshots. New raw source types, new training windows and
upstream catalog/reference preparation require deliberate scope/configuration
work, not guessed input conversion. Production publication requires separate
operator enablement/confirmation and an offline/non-WAL maintenance window.
Background execution is local; operators retain workspace evidence and create a
new workspace after an interrupted process. Workspace/archive retention is
operator managed. No distributed queue/concurrency beyond isolated local jobs
or automatic approval/governance administration is claimed.
