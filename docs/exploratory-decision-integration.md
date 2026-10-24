# Exploratory TLC and Decision Support integration

The isolated development worktree exposes `GET /api/simulation/exploratory-decision` through the existing simulation router. It reads the private local proposal and frozen Stage 2 evidence, recomputes all seven cost components and seven weighted KPIs, and writes neither database results nor acceptance records. The React Decision Support page consumes this endpoint independently of the stored simulation comparison. Existing stored-comparison components remain available as fallback.

## Inputs and revisions

The installed private bundle is `backend/data/exploratory_decision/versions/proposed-v1`. This directory is deliberately ignored by Git under the existing client-data policy. The calculations adapt the supplied package's pure arithmetic in `backend/services/exploratory_tlc.py`; neither its regeneration script nor offline preview is executed by the server.

The runtime sources of truth are:

| File | Editable assumption |
|---|---|
| `proposed_inputs/component_costs.csv` | Twelve proposed full-component amounts: transport, explicit N/A transfer, facility, labour and other logistics for both scenarios, with source/method/overlap boundary |
| `proposed_inputs/holding_assumption.json` | Annual residual holding rate, source and exclusions |
| `proposed_inputs/missing_valuation_overrides.csv` | Product/base-UOM value proxies, consistently applied across scenarios |
| `sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv` | Existing proposed unit values and references; frozen quantity-day fields must not change |
| `proposed_inputs/resource_assumptions.csv` | Proposed busy/available hours, hub/resource identities and method |
| `proposed_inputs/normalization_proposal.json` | Shared fixed reference bounds and utilization target range |
| `manifest.json` | Human-readable proposal version, unapproved status and frozen evidence fingerprints |

`PROPOSAL_ASSUMPTIONS.json`, component derivations and peer-price worksheets document how the initial bundle was prepared; **they are not a second live configuration**. To revise a transportation/facility/labour/resource assumption, edit its effective row in the files above and update its explanation. Do not change only a narrative derivation and expect the stored component amount to change. This retains the package's explicit full-component projection boundary rather than claiming verified shipment pricing or new causal simulation behavior.

Copy the version directory before editing, assign a new `manifest.json` version and point `MEDTEK_EXPLORATORY_INPUT_DIR` at the new absolute directory. Make file edits atomically while keeping the frozen evidence unchanged. Every GET reloads the effective input files and returns their hashes, a content revision hash and the calculator hash. The UI's **Reload assumptions** button requests a fresh calculation; no frontend source change is needed. Edits invalidate the content fingerprint even if the human-readable version was not incremented. No generated output is mistaken for an input or saved over owner edits.

Missing costs/rates/prices/capacity/bounds remain missing. Incomplete calculations have no paired preference; malformed inputs or changed frozen fingerprints return HTTP 422. Missing files return HTTP 503. The read-only endpoint uses the same access pattern as existing read-only simulation-result routes; protected execution endpoints and their token gates are unchanged. Responses use `Cache-Control: no-store`.

The frozen copy contains only `paired_summary.json`, `paired_result.json` and the independent `valuation_exposure_readiness.csv`. Both results are copied byte-for-byte from the validated cache. All 1,217 scenario/product/UOM exposure rows must match the independent quantity-day export using the existing 1e-12 relative/zero absolute tolerance. No physical simulation is executed by installation, loading or recalculation.

## Run locally

From the isolated worktree's `backend` directory, use the existing medtek-dss environment:

```sh
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

From the worktree root, `npm run dev` serves the React app. Its existing simulation API base defaults to `http://127.0.0.1:8000/api`; use `VITE_SIMULATION_API_URL` if the isolated backend runs on another port. Do not substitute an unrelated already-running backend. No database migration is needed for the exploratory endpoint.

To install the private bundle in another isolated checkout, run `backend/tools/install_exploratory_proposal.py` with `--archive`, `--cache`, `--exposure`, `--destination` and `--version`. It installs only explicitly named inert input files, verifies the complete calculation against cached evidence, refuses an existing destination and never executes archive scripts. Supply the original validated `paired_2026_base` directory and Stage 2 `valuation_exposure_readiness.csv`; these private files are not committed with application code.

## Calculation and status boundaries

Holding is `sum(quantity-days × proposed PHP/base-UOM value) × annual rate /365`, retaining the actual 364-day exposure. The remaining six components come from documented proposed full-component inputs. Stock transfer zero is explicitly N/A in this proposal; missing values are never substituted with zero. All seven manuscript weights stay 30/20/15/15/10/5/5. Fixed common scales clamp to 0–100; utilization uses the proposed target-range rule. The preference is calculated from the unrounded weighted scores, including a genuine tie case.

Baseline regression, calculated from files rather than embedded in application code:

| Scenario | Proposed TLC | Weighted score |
|---|---:|---:|
| Centralized | PHP 111,225,796.67 | 75.6910 |
| Decentralized | PHP 175,078,562.66 | 75.2989 |

Centralized's provisional score advantage is 0.3921 points; its proposed TLC is PHP 63,852,766.00 lower. Decentralized improves OTIF by 11.39 percentage points and completion-conditioned lead time by 5.47 days. The API returns every raw value, normalized score, weighted contribution, component and source boundary. Invalid normalization retains available raw values but withholds the score and preference.

The statuses remain distinct:

- Exploratory complete calculation: `COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED`.
- Strict operational TLC: `NOT_READY`.
- Accepted conditional TLC: `NOT_READY`.
- Accepted conditional recommendation: `NOT_READY`.

The UI labels the result **Exploratory / Pending Adviser Review** and reserves the final business decision for MedTek stakeholders. No accepted comparison, recommendation, forecast, routing, inventory or simulation state is modified.

## Why OTIF and stockout rates complement each other here

The existing definitions in `analytics/simulation/kpi.py` are different:

- `_logical_demand_events` flags an immediate inventory shortage from fulfillment versus requested quantity, recombining split hub allocations.
- `_logical_customer_orders` determines OTIF from full eventual delivery and all shipment completion flags against the original-order deadline.

They are not defined as `100 − other KPI`. A read-only join of cached demand, fulfillment and completion records using those existing functions found:

| Scenario | No stockout and OTIF | Stockout and non-OTIF | Either other combination |
|---|---:|---:|---:|
| Centralized | 56,464 | 14,862 | 0 |
| Decentralized | 64,589 | 6,737 | 0 |

Both denominators are 71,326 logical orders. Thus immediate shortages and OTIF failures identify exactly the same orders **in this frozen run**. The result is not evidence that the definitions must complement in another experiment. Under the supplied percentage scales, higher-is-better OTIF and lower-is-better stockout yield identical normalized scores. Their weights combine to 25% on the same observed ordering: correlated criterion weighting, not duplicated monetary expenses. Adviser review should address this dependency and score sensitivity; definitions and manuscript weights were not changed.

The audit is recorded in the private `backend/audit_evidence/exploratory_integration/kpi_overlap_audit.json`. It only read cached events; it did not rerun an engine.

## Remaining adviser decisions

Review the shipment-count/consolidation proxies, historical landed/3PL reference applicability and charge overlap; peer-median product valuations, acquisition boundaries and the 20% residual carrying rate; imputed Manila payroll/rent and common-versus-incremental regional costs; resource task-time/FTE allocation assumptions; fixed normalization references and correlated OTIF/stockout weights; and the cold-start design, incomplete orders and uncertainty of a 0.3921-point preference. Complete proposed calculations are not genuine approval or operational evidence. Existing owner/adviser evidence packages remain unchanged and continue to describe the stricter evidence gaps.

## Verification

Targeted tests cover package regression, independent holding arithmetic, component sums, input revisions, preference reversals, missing/invalid values, frozen-file changes, cross-scenario valuation conflicts, API read-only behavior and status separation. Existing prospective-costing, decision-evidence and weighted-evaluation suites also run. Browser integration uses a real local FastAPI endpoint and a disposable proposal copy, including input editing, missing-rate behavior and desktop/mobile rendering. Stored recommendation regression tests distinguish the new exploratory request and retain the existing explicit evidence-scope section.

Private logs and preservation results are under `backend/audit_evidence/exploratory_integration`. The validated simulation and prior evidence are fingerprinted without rerunning the original 34 checks; their stored PASS results remain unchanged. Test outcomes are recorded in `VERIFICATION.json` after execution. No commit, push or merge is performed.

## Final integration checkout

`MedTek-Final-Integration` combines this implementation with main commit `0d4339b` (Data Mart and monthly CSV ingestion). The existing `MEDTEK_DATABASE_PATH` / `DATABASE_URL` selection remains intact; `.env.example` includes the independent `MEDTEK_EXPLORATORY_INPUT_DIR` setting. The exploratory GET does not query or write the sales database.

This local checkout has its own ignored `proposed_inputs` files and manifest at the default version directory. Frozen JSON/quantity-day evidence, the valuation register, and sensitivity provenance are external file links to the existing private Closure worktree. No SQLite database, financial export, simulation cache, secret, or virtual environment was copied. Edit only this checkout's regular proposed-input files; do not edit linked evidence or the source worktree. Removing or moving the external evidence requires reconfiguring those links or supplying an authorized private bundle. Missing evidence remains unavailable rather than a fabricated baseline.

Database deployment remains separate: configure the intended database and use the existing Data Mart initialization/monthly-ingestion workflow. No production database was created or migrated by integration. Synthetic database tests cover ingestion, duplicate prevention, analytics, configuration precedence, and exploratory reads without changing database bytes. Four older tests explicitly require a private legacy database or legacy simulation exports; they skip when those intentionally excluded files are absent. Other numerical regression tests use small synthetic fixtures, never the frozen 2026 workload.

Final integration logs and Git status are in the ignored `backend/audit_evidence/final_integration` directory. This checkout remains uncommitted on `integration/medtek-final`.

The final runtime setup now uses a separate development database and a self-contained `runtime-v1` private installation. The earlier `proposed-v1` external links are retained but are not the configured runtime input. See [local runtime setup](local-runtime-setup.md) for reproducible installation and non-sensitive environment examples.

Sensitivity reproduction now reads explicit archive/evidence references recorded by the installer; regression tests honor the configured revision. See [portable sensitivity commands](local-runtime-setup.md#reproduce-sensitivity-and-revision-aware-regression-tests). Confidential sensitivity exports remain external.
