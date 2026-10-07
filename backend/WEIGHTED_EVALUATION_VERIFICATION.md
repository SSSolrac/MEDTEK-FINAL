# Manuscript weighted evaluation verification

Implemented and verified for the weighted-evaluation backend phase. `.gitignore`
protects environment files, generated data/databases, workspaces/archives and
backups. New code introduces no hardcoded local-user filesystem paths.

## Exact files

Changed existing files:

- `.gitignore`
- `analytics/simulation/recommendation.py`
- `analytics/simulation/runner.py`
- `database/models.py`
- `database/schema.sql`
- `database/import_simulation_outputs.py`
- `api/routes/simulation.py`
- `services/recalculation_service.py`
- `analytics/simulation/tests/test_recommendation.py`
- `analytics/simulation/tests/test_comparable_cost.py`
- `tests/test_recalculation_service.py`

New files:

- `analytics/simulation/scoring_rules.py`
- `analytics/simulation/weighted_evaluation.py`
- `database/migrate_weighted_evaluation.py`
- `database/weighted_evaluations.py`
- `analytics/simulation/tests/test_weighted_evaluation.py`
- `tests/test_weighted_evaluation_api.py`
- `WEIGHTED_EVALUATION_VERIFICATION.md`

All existing changed files were backed up before editing under
`backups/weighted_evaluation_20261007_191459/`. Backups are ignored, not committed. Protected production,
raw/model-ready/client input, forecast and reference output hashes were recorded
before editing. New files had no previous source version to back up.

## Scoring architecture and authority

`scoring_rules.py` defines fresh independent versioned metadata objects;
`weighted_evaluation.py` is deterministic and owns normalization, benchmark
separation, raw-evidence validation, missing-KPI handling and weighted aggregation.
`recommendation.py` retains the complete original `build_recommendation()`
diagnostic engine and adds `build_manuscript_recommendation()` as the authoritative
weighted gate. Original cost/service winners, relative direction, benchmarks,
service directions and limitations remain supporting evidence.

Current rule: **MANUSCRIPT_WEIGHTED_V1**, overall configuration **NOT_CONFIGURED**.
Weights/directions come from the supplied manuscript instruction; no normalization
configuration/approval is inferred from them.

| Criterion | Weight | Direction | Separate manuscript-proposed benchmark |
|---|---:|---|---|
| TOTAL_LOGISTICS_COST | 30% | LOWER | No invented cost target |
| DELIVERY_SERVICE_LEVEL_OTIF | 20% | HIGHER | >=90% |
| LEAD_TIME | 15% | LOWER | No invented absolute threshold |
| ORDER_FULFILLMENT_RATE | 15% | HIGHER | >=95% |
| PRODUCT_AVAILABILITY | 10% | HIGHER | >=90% |
| STOCKOUT_EVENT_RATE | 5% | LOWER | <=5% |
| RESOURCE_UTILIZATION | 5% | TARGET_RANGE | 75–85% |

Weights total exactly **100%** and cannot be changed by a supplied rule. Benchmark
provenance is `MANUSCRIPT_PROPOSED_BENCHMARK`, not a client-established standard.
Benchmarks produce PASS/FAIL/NOT_EVALUATED/NOT_APPLICABLE separately from scores;
a passing benchmark never provides a normalization scale.

Approved configurations may use only explicitly configured fixed shared rules:

- FIXED_REFERENCE_LINEAR: finite nonnegative lower/upper references, correct
  lower/higher direction and explicit clamping.
- FIXED_TARGET_RANGE: explicit target band, lower/upper exterior references and
  clamping. The 75–85 benchmark is never silently copied into a scoring formula.

Rule-level and per-item APPROVED status plus explicit provenance are required.
Production/default bounds and methods are **null/unconfigured**. No two-scenario
min-max normalization exists. Synthetic fixed bounds used by tests are test-only
fixtures, not approved production scales. Nonfinite configuration references
remain unresolved/null; they do not become scores or zeros.

Contribution = normalized score × original weight /100. Overall scenario scores
are sums only when all seven required contributions are ready. A comparison
requires both complete scenarios; score_difference is Decentralized minus
Centralized score. No weights are dropped or redistributed. The sole supported
missing-KPI policy is REQUIRE_ALL_SEVEN_NO_REWEIGHTING; an unsupported policy is
rejected rather than inferred to be approved.

## Evidence boundaries and current result

The 30% TLC input comes exclusively from strict `Total_Logistics_Cost` with
`TLC_Status=READY`, or the corresponding stored TOTAL_LOGISTICS_COST record on API
reads. Currency must be PHP. Scenario-comparable cost and known/provisional
subtotals cannot fill that criterion, even when numerically available.

RU is unavailable without capacity evidence. Its raw/contribution values stay
null, its benchmark is NOT_EVALUATED, and its **5% weight stays present**.
Product Availability consumes the unchanged inventory-state-days percentage:
available Product × Hub state-days / tracked Product × Hub state-days ×100.
No inventory/required-demand replacement was introduced.

Current reference-derived weighted result:

- evaluation_status = **NOT_READY**
- scoring_rule_version = MANUSCRIPT_WEIGHTED_V1
- normalized scores legitimately available = **0 of 14 scenario/KPI items**
- weighted contributions available = **0**
- centralized_score = **null**
- decentralized_score = **null**
- score_difference = **null**
- missing evidence = strict TLC and RU for both scenarios
- normalization blockers = all seven criteria for both scenarios (**14**)

The original diagnostic engine still yields cost_winner=DECENTRALIZED,
service_winner=DECENTRALIZED, relative_evidence_direction=DECENTRALIZED and
PROVISIONAL diagnostic status. The new final manuscript recommendation yields
**NOT_READY**, recommended_scenario=null. No authoritative winner is manufactured.
When a future approved weighted evaluation is READY, a non-tied score leader
must also satisfy applicable manuscript-proposed benchmarks to receive READY
recommendation wording. Ties/benchmark failures remain PROVISIONAL with no final
scenario. Decisions remain management decision support under modeled conditions.

Saved reference recommendation JSON remains the old diagnostic PROVISIONAL
artifact, unchanged by this task. Newly calculated/imported runs use the weighted
final gate; this distinction does not rewrite historical records.

## Persistence and provenance

Additive tables:

- weighted_evaluations: run FK, version/hash/status, both scores/difference,
  complete canonical rule/result JSON and creation timestamp.
- weighted_scenario_evaluations: scenario FK/status/overall score/timestamp.
- weighted_kpi_evaluations: code, raw amount/status, original weight/direction,
  normalization status/method/parameters, score/contribution, benchmark result,
  blocker/provenance and timestamp.

Unique keys prevent duplicate run/version, scenario and criterion entries.
Existing evaluations are append-only. Reusing a version with different rule
content/hash is rejected; governance changes require a new version. Full JSON
plus normalized items permits reconstruction without losing null evidence or
configuration provenance.

`migrate_weighted_evaluation.py` adds only these tables, verifies pre-existing
row digests and integrity/FKs, is idempotent, and rejects production paths/aliases.
No production migration was applied. The importer creates missing evaluation
tables within its already guarded copy/test import transaction, persists the
weighted evaluation and gated recommendation together, and retains exact scoring
configuration as a content-addressed import artifact. Interpretation version is
SIMULATION_V3_WEIGHTED_EVALUATION. Changed scoring rules cannot silently reuse an
old artifact-only interpretation.

The isolated BOTH runner writes SIM_WEIGHTED_EVALUATION.json and the gated
recommendation; recalculation exposes evaluation artifact/version/readiness.
Calculation still does not automatically persist. All migration/import tests use
in-memory, temporary or copy databases. No production run was added or rewritten.

## API contract and legacy compatibility

Added:
`GET /api/simulation/runs/{simulation_run_id}/evaluation`

Returns evaluation_status, version/config/provenance, scenario objects with seven
KPI items, overall scores, score_difference, evaluation_blockers, missing_evidence,
normalization_blockers, evidence_origin, evaluation_id and created_at. Stored
results are preferred. Legacy runs lacking the new schema/results are reconstructed
**read-only from their stored strict cost/KPI records**; GET never migrates,
backfills, imports, or substitutes live CSV/common-cost data.

The recommendation route retains all existing fields:
`simulation_run_id`, `status`, `recommended_scenario`, `cost_winner`, `service_winner`,
`cost_comparison_status`, `service_comparison_status`, `summary`,
`recommendation_summary`, `rationale`.

It adds evaluation_status, scoring_rule_version, centralized_score,
decentralized_score, score_difference, scoring_blockers and diagnostic fields.
The summary alias is preserved. A legacy diagnostic recommended scenario cannot
remain authoritative when weighted evaluation is NOT_READY: the response withholds
it and exposes the original diagnostic value separately, without altering storage.
Existing legacy null recommendations and supporting field values are preserved.
Unknown additive JSON fields do not require immediate frontend changes.

## Executed validation

- Compile checks: passed for all new/changed implementation/test modules.
- Weighted evaluation + original recommendation/comparable tests: **53 passed**.
- New focused weighted engine/API/database tests: **27 passed** (18 engine,
  9 API/persistence/migration/legacy-read tests).
- New API/database plus existing simulation API tests: **17 passed**.
- Expanded simulation suite: **77 passed**.
- Full declared backend suite: **179 passed** (177 declared TestCase tests + 2 retained assertion scripts; includes real staged recalculation and temporary-DB activation).

The full declared runner includes every declared unittest TestCase plus two
retained lightweight script assertion suites; standalone research/print scripts
are inventoried and are not falsely counted as passing tests. No production
validation was weakened to satisfy tests. Updated existing mocks supply the newly
archived rule/schema dependency and expect the new authoritative recommendation
status; original diagnostic calculation assertions remain intact.

## Production and seed-42 regression

Production SHA256 before:
`097af35528e7af6b496c404c357f588f92a042a4f14f5b40ce2793954b8b19e1`

Production SHA256 after:
`097af35528e7af6b496c404c357f588f92a042a4f14f5b40ce2793954b8b19e1`

Both are identical. Before/after production counts: **1 forecast run,
1 simulation run**. No production run 2 exists and production run 1 was not changed.

All **84 protected files** retain their SHA256, including
raw/model-ready/client sources, prepared input/reference/forecast files, event
logs, inventory snapshots, KPI/cost CSVs and saved recommendation JSON. Seed-42
reference artifacts were **not regenerated** because verification did not require
it. The full integration runs new staged data in private temporary workspaces.

Demand workload hash remains:
`cbedc329ec52664623a24b68de0a4e13cca9f89627ba0434905a837e0575b4af`

Reference lead times, service levels, stockouts, fulfillment, time-based
availability, customer-delivery/transfer costs and comparable costs remain
unchanged. Comparable costs remain PHP 254,983,248.56 / PHP 220,820,207.11,
PROVISIONAL; strict TLC stays NOT_READY. No forecasting, simulation, availability,
logical-shipment correction or cost formula was changed.

## Remaining governance/data requirements

1. Configure and formally approve a common fixed reference scale/method for every
   weighted criterion, with provenance and a new version when configuration changes.
2. Resolve/approve the evidence needed for strict absolute TLC; provisional
   scenario-comparable cost is insufficient for its manuscript weight.
3. Supply a defensible RU capacity denominator. Its missing weight is not waived.
4. Retain manuscript-proposed benchmark provenance and disclose current service
   benchmark failures; no client-standard approval is fabricated.

The current NOT_READY/null score result is intentional and defensible.
