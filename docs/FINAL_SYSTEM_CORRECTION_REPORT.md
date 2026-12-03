# MedTek system correction and acceptance — 2026-12-03

## Decisions

| Decision | Result | Basis |
|---|---|---|
| Local functional acceptance | **NO-GO for complete acceptance** | Real signed-in Overview and Sales Forecast verified; full live navigation, filters, exports, logout and six authenticated HTTP parity checks remain incomplete because Windows input automation repeatedly rejected actions. |
| Research acceptance | **GO within the approved saved research scope** | Exact original forecast and selection evidence verified, owner explicitly approved research selection, matched COSTED476 evaluation recovered and unchanged. This is not validation of future accuracy or all-product simulation. |
| Public deployment | **NO-GO** | No public deployment authorization; complete local acceptance, rebuilt container checks, hosting/TLS/secret configuration and operational evidence remain outstanding. |

Current company implementation approval is **GRANTED**, following the user's explicit self-identified owner confirmation. This is recorded separately in `authenticated-release/ops/owner_acceptance.json`. Original PENDING catalog records and the archived advisory's NOT_GRANTED field are preserved. Approval does not change incomplete technical evidence into READY.

## Actual system and rollback

Repository: `C:\Users\Carlo\Documents\ChatGPT\New project\MedTek-FE`, origin `https://github.com/tiukrstnctln/MedTek-FE`. Requested `Main(FINAL)` was pulled fast-forward-only and was already current at `e34f6de`. Rollback branch: `codex/rollback-before-final-consolidation-e34f6de`. Work branch: `codex/final-system-consolidation`.

The active app is `authenticated-release/member-frontend-test`, Vite on `http://127.0.0.1:5174`, `/api` proxied to the WSL authenticated backend at `127.0.0.1:8033`. It is not the separate root frontend. Both servers had stopped when this continuation began; both were restarted. The read-only database preflight passed again. Exactly one backend runs against the shared role, with pool size 1 and no overflow.

Supabase uses the existing `medtek_dss_readonly` role, PostgreSQL session pooler, `verify-full` TLS and the existing CA. Preflight verified the expected identity, 15 allowed SELECT relations, RLS on all 15, 15 role-specific SELECT policies, no elevated role flags and no effective table-write privileges. Public database TEMP and some large-object functions remain existing platform capabilities; no permissions were broadened. No migrations, database writes, model training or research reruns were performed.

The final local Git checkpoint is the commit containing this report (`git log -1` on the work branch); the adjacent release manifest records its exact hash. To inspect rollback safely, create a separate worktree from the rollback branch. Stop the current frontend/backend before starting an alternate application against the shared role. Do not use destructive reset to discard this work. No push or merge was performed.

## Corrections

- One checksum-verified server reader now supplies the normal Sales Forecast. The older database forecast remains behind protected `/api/archive/forecast-options` and `/api/archive/forecasts`, outside normal selectors.
- Overview and dataset inventory use the full portfolio independently of product-detail filters. Quantities display three decimal places. Actual values, dates and coverage are derived from evidence, not reconciliation constants.
- Restored Data & Assumptions and scope notices across the research views. Current owner approval and archived approval are distinguished. COSTED476 is not mislabeled as a 758-product simulation.
- Added authorized Sales Data Mart weekly context with Sunday-start weeks, calendar-boundary partial weeks and null gaps. Chart uses solid navy history, dashed gold forecast, forecast shading and boundary, linear interpolation and data-driven axes.
- Historical Analytics now has an observed-data year filter used consistently by monthly/regional/category views and their table. Modeled 2021–2024 history remains separate.
- Fixed a real database pool deadlock: weighted-evaluation reflection now uses the session's existing connection rather than checking out a second connection while holding the first. A single-connection regression test reproduces the constraint.
- Database failures return explicit safe 503 responses; no fake zeros or silent forecast substitution. Partial available model metrics remain visible even if another metric is missing.
- Added protected original-CSV export, per-product final-model/fallback/training provenance, and saved backtest disclosures.
- Updated React Router to 7.18.5 with lockfile; audit is clean. API image includes owner acceptance; deployment examples include the additional private selection mount and bounded pool.

## Active forecast and methodology

| Field | Verified result |
|---|---|
| Original artifact | SCENARIO_A_FORECAST.csv, 7,919,391 bytes |
| SHA-256 | `985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9` |
| Package | `a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982` |
| Model-selection SHA-256 | `54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba` |
| Coverage | 758 products × 52 weeks = 39,416 unique product-week records |
| Period | 2026-01-04 through 2026-12-27 |
| Exact Decimal sum | 425717.5031884783069630962831 |
| Display | 425,717.503 mixed base units, not revenue |
| Selected families | 661 SARIMA; 97 Exponential Smoothing |
| Final families | 651 SARIMA; 107 Exponential Smoothing |
| Final fit status | 748 READY; 10 FALLBACK_ES after failed SARIMA refits |

The original artifact contains 3,220 clipped negative forecast points; these were not newly clipped or modified. Saved selection timestamps span October 28–30, 2026, later than the older October 2 database import. Original package validation is VALIDATED; its original official selection/signoff records remained PENDING until the separate owner instruction recorded here. Package provenance describes a research historical scenario, including modeled history; it must not be presented as a model trained exclusively on observed company sales.

Inspected forecasting source implements weekly seasonal SARIMA and Exponential Smoothing, seasonal period 52, rolling backtests with initial 104 weeks and 13-week validation/step. Saved product records contain 4–12 completed folds and product-specific training ranges ending 2025-12-28. 180 products have 260 training weeks starting 2021-01-10. Source configuration alone does not prove every exact historical execution revision; saved model assignments/configurations and per-product metrics are the stronger execution evidence. The UI retains unavailable execution metadata as unavailable.

SARIMA candidate selection uses converged candidates and pooled RMSE, then MAE, absolute bias and complexity. Cross-family selection votes on MAE, RMSE and absolute bias; MAPE is report-only. Arithmetic means of the saved selected-product metrics are MAE 13.0576015123, RMSE 23.0093989225, MAPE 133.7144355177%, bias -0.1923321756. These are **unweighted means across product metrics**, not pooled portfolio accuracy, not forecast-year realized accuracy, and not final fallback-model metrics. Do not describe MAPE as an accuracy percentage. WAPE is not supplied for this evidence.

The older database forecast has 736 products, 38,272 rows and quantity 425,607.58733440155. Its imported metadata lacks an input hash and execution start/end lineage. The newer artifact adds 22 products contributing 175.674832853846 units; net quantity changes by about 109.915854 because shared-product forecasts also change. 333 shared products change final model family; total absolute weekly portfolio differences are about 249,720.460487. Thus the weekly pattern is not explained by the 22 additions alone. A smoother-looking line is not proof of better accuracy. No research rerun was used to produce the selected curve.

## Historical and cross-tab reconciliation

The authorized 2025 mart was rechecked: 32,534 source rows; 30,094 quantity-eligible rows; 428,439.9232933333 combined base-UOM quantity; 239 observed dates; 3,068 region/category cells; 53 Sunday-start buckets. Boundary buckets begin 2024-12-29 and 2025-12-28 and contain only eligible 2025 dates. Missing buckets are null, not zero. The mart does not establish product-matched coverage. Historical context and forecast are separate series; tooltips say Week beginning.

| View/evidence | Correct scope and values | Verification |
|---|---|---|
| Overview | 425,717.503; 758 products; 52 weeks; research CENTRALIZED/READY; current owner GRANTED | Live authenticated text and screenshot |
| Sales Forecast | Same source and total; Jan 4 7,938.537, Jan 11 7,703.175, Jan 18 7,389.998, Jan 25 9,446.289 | Live authenticated page text; direct export hash verified; live click/export pending |
| Distribution Models | Centralized versus decentralized reference topology; do not equate reference tables with executed inputs | Source inspected; final interactive pass pending |
| Simulation / Comparison / Decision | Archived matched COSTED476; 476 products, demand 287,676.22221877455, 364 days | Saved evidence and direct read-only route parity; complete live interaction pending |
| Historical Analytics | Observed mart separated from modeled 2021–2024; filter/query/table aligned | Source and backend tests; final interactive filter/export pass pending |
| Data & Assumptions / Data Management | Active forecast identity plus separately identified stored inputs/references | Source inspected; final live pass pending |

The archived workload's forecast hash exactly matches the selected 758-product artifact. Source quantity 425,717.5031884783 minus physical cohort quantity 287,676.22221877455 leaves a complement of 138,041.28096970377. This does not mean all forecast products physically entered simulation. Scenario A is only an internal evidence identifier; the two distribution alternatives remain Centralized and Decentralized.

## Recommendation and calculations

The saved research weighted evaluation is READY and prefers CENTRALIZED, scores 73.6295869174573 versus 64.47778025015957. It is shown independently of strict stored run 1, whose recommendation is still NOT_READY. Original archived approval remains NOT_GRANTED; current owner approval is GRANTED. None of these fields is a substitute for the others.

See [FINAL_CALCULATION_REFERENCE.md](FINAL_CALCULATION_REFERENCE.md) for implemented formulas, scope and components. No accepted numerical research calculation or weight was changed. The corrections concern source selection, transport, connection handling, display and provenance.

Strict run 1 reports 18 scoring blockers: for each alternative, invalid/not-READY strict TLC, missing defensible resource-capacity evidence, and seven unapproved normalization configurations (TLC, OTIF, lead time, fulfillment, availability, stockout, resource utilization). The research archive separately records unresolved operational inputs: direct inbound cost; 2GO rates and LAND rate-group mapping; shipping-weight normalization and port-cluster mapping; approved conversion from weekly demand records to billable shipment proxies and suitability of historical delivery references; positive unit costs for 471 centralized and 911 decentralized inventory states; assumption register; and operating-cost fields (component, hub, TLC-use status, weekly cost). Required complete nonprovisional cost layers are not available. Owner approval does not create these records or authorize rewriting them. Research-specific prospective cost assumptions support the conditional comparison only.

## Acceptance evidence and limitations

| Check | Result |
|---|---|
| Backend targeted unittest suite | 85 run; 84 passed; 1 skipped (uninstalled private legacy simulation export fixture) |
| Capstone cost-evidence pytest suite | 36 passed; synthetic regression fixtures, not a research rerun |
| Frontend auth smoke suite | 15 passed after final portfolio fix; explicitly mocked tests, not live acceptance |
| TypeScript / production web build | Passed |
| npm audit (full and production) | 0 vulnerabilities |
| Source diff whitespace | Passed |
| Original private artifact hashes | Forecast, model-selection, advisory and revised history verified |
| Candidate export bytes | Direct route export matches original forecast SHA-256 |
| Six canonical routes | All original hashes matched via direct route calls with real read-only DB; **not a fresh authenticated HTTP parity run** |
| Auth boundary probes | Anonymous protected access 401; invalid session 401; disallowed-origin login 403; readiness 200 |
| Current browser session | Signed-in Overview and Forecast inspected; session persisted; user reported fresh login |
| Fresh login / unauthorized account / logout | Automated regression coverage; complete current real-account sequence pending |
| Container acceptance | Not rerun against rebuilt candidate. Existing container-only test requires security headers absent in Vite; its prior Vite failure is not a production-container result. |

Legacy migration/staging-dependent suites cannot run from this sanitized source because `database.migrate_staging_schema` and some private fixtures are deliberately excluded. They are not counted as passes. No missing migration was restored or executed. Current runtime uses the authenticated read-only wrapper.

Canonical hashes remain the original values listed in [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md); none was changed to make checks pass. The current direct-route results are saved privately in `tmp/medtek-final-audit/candidate-verification.json` outside Git. A fresh authenticated transport-level parity run is still required.

Live Overview screenshot: `output/medtek-acceptance/overview-live.png` beside the repository (local only; not bundled in source). It shows real authenticated values. Earlier before-state captures were observed in the chat; a reproducible before-image file is not available and was not fabricated. Current Windows helper repeatedly returned `user input was detected in this window; call get_window_state before continuing`, including after user confirmation that the browser was idle and after fresh window binding. One capture of an occluded window showed another app and was deliberately not retained as MedTek evidence. Remaining live actions are not certified.

## Release and exact remaining work

The sanitized source candidate contains tracked source, tests, templates, this report and the owner decision. It excludes populated env files, passwords/tokens, private CSVs/blobs, local audit JSON, node_modules, browser sessions and screenshots. Original private evidence must be provisioned separately as read-only mounts matching `deploy/private-evidence-manifest.json`. The new selection artifact is mandatory; missing/corrupt evidence fails closed instead of using the old forecast.

Before complete local acceptance: finish real authenticated all-page/filter/export/light-dark/responsive checks; verify exported CSV hashes and observed-data exports; complete fresh authorized login, unauthorized rejection and logout; rerun all six canonical checks over authenticated HTTP without persisting session credentials; preserve final screenshots. Browser-control failure is the immediate blocker to these actions.

Before public deployment: obtain explicit deployment authorization, provision approved host/domain/HTTPS and secret management, configure exact origins/secure cookies/recovery URL, mount CA and all four evidence files read-only, rebuild both containers and run container security/header/health/auth tests, verify restricted-role TLS again, and document rollback. Operating use additionally requires the missing strict cost/capacity/normalization evidence and its governed validation. The source archive is a reviewable release candidate, not a claim of completed deployment readiness.

Companion handoff: [FINAL_GROUP_HANDOUT.md](FINAL_GROUP_HANDOUT.md), [FINAL_DEFENSE_CHEAT_SHEET.md](FINAL_DEFENSE_CHEAT_SHEET.md), [FINAL_RESEARCH_SELECTION.md](FINAL_RESEARCH_SELECTION.md).
