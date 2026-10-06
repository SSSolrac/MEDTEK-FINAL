# Operational backend contract

Run the active API with `uvicorn api.main:app` from `backend/`.
Existing analytics, forecast, simulation KPI/cost/recommendation and assumptions
GET routes are preserved. No frontend changes are included.

## Supported sources

The upload contract is **prepared MedTek annual sales**, not arbitrary raw Excel:
`SALES_2021`, `SALES_2022`, `SALES_2023`, `SALES_2024`, `SALES_2025`.
Each replaces the entire identified yearly workbook in that workspace only.
Forecasting's existing 2021–2025 training window and 52-week horizon remain fixed.

Supported extension: `.xlsx`, up to 100 MiB per file and 512 MiB expanded archive
content. Macro/external-link workbooks and client filesystem paths are rejected.
The first worksheet must have unique column headers including:

- `invoice_date`, `invoice_item_id`, `invoice_item_quantity_uom_item_base`
- `Forecast_Eligible_Flag` (Excel boolean or numeric 0/1; textual flags are rejected)
- `region_(sales)`, `territory_(sales_new)`, `subcategory`, `Data_Origin`
- `customer_id`, `finalCustID`, `customer_name`, `Location_Code`

Eligible rows require a date within their identified year, nonnegative finite
quantity and a product identifier. Existing production preparation decides
physical eligibility, regional exclusions and satellite stocking; historical
catalog-unmatched products are disclosed and retain reconciliation/exclusion
traceability rather than acquiring invented physical eligibility/unit costs.
Use the active category values (for example `CONSUMABLE`, singular) consistent
with the existing preparation rules. Data provenance/authenticity is not inferred
from a filename or a client-provided category.

A new workspace inherits immutable snapshots of all five annual workbooks and
prepared product, route, rate, operating, mapping and governed-assumption
references. Upload any replacement years explicitly; unchanged years remain
traceable inherited snapshots. New catalog/cost/reference preparation is an
operator-owned upstream action; this API does not guess source types or invent
values for new products. Raw invoice cleaning is not a universal upload feature.

## API sequence

| Method | Route | Action |
|---|---|---|
| POST | `/api/recalculations/workspaces` | Snapshot sources/references; return server-generated `run_token` and accepted dataset identifiers |
| POST | `/api/recalculations/{run_token}/sources/{dataset_id}` | Multipart `file` upload; validate schema/safety and retain a new immutable upload version |
| POST | `/api/recalculations/{run_token}/validate` | Check complete source bundle, reference schemas/checksums and governed-register validity |
| POST | `/api/recalculations/{run_token}/run` | Body `{"seed":42}`; reserve validated sources and schedule calculation; return HTTP 202 |
| GET | `/api/recalculations/{run_token}` | Durable stage/status/result, warnings/blockers, artifacts/hashes and recommendation |
| GET | `/api/recalculations/{run_token}/artifacts/{artifact_id}` | Download a verified completed artifact by allowlisted identifier |
| POST | `/api/recalculations/{run_token}/persist` | Explicit activation, separate from calculation; server configuration and confirmation rules below |

A validation response may use HTTP 200 with `validation_status=NOT_READY` and
structured blockers; no run can be reserved until successful validation.
Unsupported sources/invalid uploads return 422, missing workspaces/artifacts 404,
and conflicting/frozen workspace operations 409. Raw stack traces are not API
responses; private stage logs remain in the workspace.

Example requests after creating a workspace (replace TOKEN with its returned ID):

```sh
curl -X POST http://localhost:8000/api/recalculations/workspaces
curl -X POST http://localhost:8000/api/recalculations/TOKEN/sources/SALES_2025 \
  -F 'file=@Sales_MODEL_READY_2025.xlsx'
curl -X POST http://localhost:8000/api/recalculations/TOKEN/validate
curl -X POST http://localhost:8000/api/recalculations/TOKEN/run \
  -H 'Content-Type: application/json' -d '{"seed":42}'
curl http://localhost:8000/api/recalculations/TOKEN
```

Workflow status describes execution: STAGED → VALIDATED → RUNNING → READY, or
FAILED. Analytical readiness is separate: a successfully calculated workspace
can retain PROVISIONAL recommendation or NOT_READY costs/KPIs. Status/result
includes validation, forecast, simulation and recommendation statuses; forecast
output hash; simulation artifacts; workload hash; assumptions/reference hashes;
warnings/blockers; and `persistence_occurred`. No fake DB run identifier is
assigned during calculation.

Artifact identifiers: `forecast_selection`, `forecast`, `demand`, `assumptions`,
`preflight`, `run_summary`, `kpis`, `costs`, `recommendation`.

## Existing pipeline reuse and isolation

Stages are executed in this order:

1. Source/reference/register validation (before any analytic stage).
2. Existing customer/location preparation regenerates regional shares/history.
3. Existing portfolio SARIMA/ES selection starts fresh; existing final forecast
   generator produces the forecast using the same formulas/rules.
4. Existing simulation input builder regenerates demand/policies/references and
   merges governed assumptions.
5. Existing simulation preflight blocks invalid network/inventory/lead-time inputs.
6. Existing BOTH-scenario runner calculates simulation, KPIs, strict cost,
   comparable cost and recommendation with the requested seed.
7. Collect artifact/checksum/provenance records; no automatic persistence.

The existing modules bind paths through `__file__`, use CLI argv, and initialize
some output/log paths at import time. Calling their mains directly in the web
server while monkeypatching global paths would collide. A small child worker
calls their existing Python entry functions in a copied backend package under
`data/workspaces/<run_token>/runtime/`. No shell command strings or client paths
are executed. New source bundles never reuse forecasting checkpoints.

Each workspace has a process-level `flock`; atomic JSON updates let status reads
continue while a calculation runs. Sources freeze once queued/running/completed.
Different workspaces have distinct data/output/log/checkpoint paths. No global
analytical CSV or production database is a calculation output. Failed stages
retain diagnostic workspace files, stop subsequent stages, and remain unactivated.
Create a new workspace to retry a failed calculation from revised inputs.

Workspaces and upload versions are retained for provenance; operators own
retention/storage management. This is a local background-task service, not a
distributed scheduler. A server termination interrupts its background task;
operators should retain evidence and create a new workspace rather than assuming
an interrupted RUNNING calculation completed.

## Governed assumptions

`merge_governed_assumptions(existing, generated)` validates unique nonblank
Parameter keys, required fields and concrete Applied_Flag values. Unreadable,
blank/malformed or duplicate registers stop regeneration before any overwrite.
A valid header-only register is permitted; missing values remain missing.

Governed rows include statuses PROPOSED_PENDING_ADVISER_APPROVAL, APPROVED,
CLIENT_PROVIDED, ADVISER_APPROVED, APPROVED_OVERRIDE and MEDTEK_APPROVED;
controlled sources CAPSTONE_PROPOSED_ASSUMPTION, ADVISER_APPROVED, USER_PROVIDED
and USER_APPROVED; or an explicit Governance_Managed_Flag. Their complete values,
units, sources, statuses, applied flags, notes and optional metadata survive
regeneration, even if a parameter disappears from generated defaults.
Unrelated generated rows can update normally.

Authoritative supersession requires a newer numeric Governance_Revision, an
explicit Supersedes_Existing_Flag and an approved/client-authoritative incoming
status. A false→true application or proposed→approved promotion is rejected;
approval is a separate intentional governance edit, never inferred from a
regeneration default. Holding rate 0.20 appears only in current governed data and
regression fixtures, not in the builder's preservation/business logic.

## Provenance

`manifest.json` retains hashes of baseline input/reference snapshots, every
uploaded version, the selected version per source, calculation input bytes,
Python code bytes, and completed artifacts. The result retains the assumption
register, generated reference/mapping/rate hashes and demand workload hash.
Checksums are rechecked before execution, downloads and persistence. Old uploaded
versions and old workspaces are not overwritten by later source replacements.
No prior production run is recalculated in place.

## Explicit activation

Default: persistence is disabled; calculation and testing never activate.
An administrator sets `MEDTEK_ACTIVATION_DATABASE` to a server-owned destination.
Clients cannot supply a database path. Posting `{}` can activate an allowed copy
DB after a READY calculation. To publish production, additionally set
`MEDTEK_ALLOW_PRODUCTION_ACTIVATION=1` and explicitly post
`{"confirm_production":true}`. Without both controls the API returns 403 for
production, and direct importer production-path/alias guards remain unchanged.
**Neither enabling nor invoking production activation was done during testing.**

Activation is an offline/non-WAL SQLite publication contract: use a maintenance
window with no independent writers. A destination lock serializes this service's
activations. It backs up the destination to a temporary DB, reuses the existing
import-registry migration on that copy if needed, imports the completed forecast
and simulation/recommendation bundle append-only, checks integrity/FKs, then
atomically publishes the completed copy. Any failure before publication leaves
the destination untouched. Existing run rows remain unchanged; normal importer
idempotence and interpretation versions are preserved. Production read connection
pools are disposed after an explicitly authorized publication.

No new migration implementation was introduced. The existing migration is only
reused on a staging copy during explicit activation; no production migration or
production import occurred in verification. Content-addressed import archives
are kept outside production `data/`, under `runtime_archives/<run_token>/`.

## Test commands

```sh
.venv/bin/python -m unittest tests.test_governed_assumptions -v
.venv/bin/python -m unittest tests.test_recalculation_service -v
.venv/bin/python -m unittest discover -s analytics/simulation/tests -v
.venv/bin/python -m tests.backend_suite
```

`tests.backend_suite` includes every declared TestCase in backend and simulation
folders, plus two retained lightweight script assertion suites. Legacy standalone
research/print programs are inventoried explicitly rather than imported as
zero-test modules that perform long data/model jobs. No declared TestCase is
skipped/deleted, and those research programs are not falsely reported as passing
unittest cases. See `OPERATIONAL_BACKEND_VERIFICATION.md` and
`LEGACY_TEST_RECONCILIATION.md` for actual results and evidence.
