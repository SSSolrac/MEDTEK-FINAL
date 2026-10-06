# Recommendation implementation verification

## Change and backup record

Existing changed source files:

- `analytics/simulation/runner.py`: consumes cost/KPI outputs, writes `SIM_RECOMMENDATION.json`, prints the decision summary/rationale.
- `database/import_simulation_outputs.py`: persists all eight recommendation fields from the shared engine; re-exports the cost-only helper for compatibility. Import interpretation version is `SIMULATION_V2_RECOMMENDATION` so an old placeholder interpretation is not silently reused for identical artifacts.
- `api/routes/simulation.py`: preserves the existing endpoint and `summary`; adds the `recommendation_summary` alias.

New source/test files:

- `analytics/simulation/recommendation.py`: pure recommendation engine and structured results.
- `analytics/simulation/kpi_contract.py`: existing exact KPI name-to-code map shared with persistence (mapping unchanged).
- `analytics/simulation/tests/test_recommendation.py`: 19 tests.

New documentation: this report and `BACKEND_COMPLETENESS_AUDIT.md`.
Generated output: `data/outputs/simulation_runs/SIM_RECOMMENDATION.json`.

Timestamped source backups, all previous simulation outputs, input/forecast/production
hashes and verification logs are retained in:

`backups/recommendation_20261007_005543 (local backup; not committed)`

The three previously existing edited source files were backed up before modification.
New files had no prior source version to back up.

## Algorithm and numerical contract

1. Use only Scenario-Comparable Logistics Cost. Both amounts must be finite, nonnegative, supported by READY/PROVISIONAL statuses and contain exactly one row for each scenario. Any missing/unready cost blocks cost comparison. A PHP 0.01 absolute tolerance defines a cost tie; no arbitrary winner is issued.
2. Use existing stable service codes: LEAD_TIME (lower), DELIVERY_SERVICE_LEVEL_OTIF (higher), STOCKOUT_EVENT_RATE (lower), ORDER_FULFILLMENT_RATE (higher), PRODUCT_AVAILABILITY (higher). The current CSV names are interpreted through the shared existing map. No raw stockout count is substituted for the rate benchmark.
3. Require all five service measures READY, finite, nonnegative, correctly unit-labeled and shared by both scenarios before claiming a defensible service winner. Percentage measures must lie in 0–100. Missing, duplicate or one-sided required evidence yields NOT_READY and no service winner. This conservative completeness rule avoids selecting a winner on a reduced subset.
4. A scenario dominates when no worse on every required service measure and strictly better on at least one, using 1e-6 absolute roundoff tolerance in the measure's existing unit. Mixed outcomes/ties have no dominance winner, despite a defensible comparison being READY. No KPI weights, normalization or composite score exists.
5. Evaluate benchmarks independently: DSL >=90%, stockout rate <=5%, OFR >=95%, availability >=90%; RU 75–85% when supported. Lead time has no invented absolute target. PASS/FAIL/NOT_EVALUATED results carry values, bounds and units in the structured result.
6. RU has no approved monotonic service direction and does not enter dominance. When unavailable for both, preserve null, disclose capacity limitation and do not count as pass/fail. One-sided RU availability makes the comparison NOT_READY; if available for both and the winner fails its range benchmark, withhold a final recommendation. With unavailable RU in both, READY can only claim satisfaction of required measurable/applicable benchmarks under modeled conditions, with the limitation disclosed.
7. Readiness precedence: cost/service NOT_READY -> final NOT_READY; provisional cost -> final PROVISIONAL; disagreement, ties or mixed service -> PROVISIONAL; agreed READY cost/dominance winner failing any applicable benchmark -> PROVISIONAL. Only agreed READY cost and defensible service dominance with all required measurable/applicable benchmarks satisfied sets READY and recommended_scenario. Decision-support wording is used throughout.
8. Cost winner, service winner, evidence direction, benchmark acceptability and final readiness are separate fields. Final status never forces a winner. The importer calls the same engine; no duplicated decision calculations or database schema changes.

## Exact current result

| Field | Value |
|---|---|
| cost_winner | DECENTRALIZED |
| service_winner | DECENTRALIZED |
| relative_evidence_direction | DECENTRALIZED |
| cost_comparison_status | PROVISIONAL |
| service_comparison_status | READY |
| recommendation status | PROVISIONAL |
| recommended_scenario | None |

| Benchmark | Centralized | Decentralized |
|---|---|---|
| DSL >=90% | FAIL (79.163278%) | FAIL (87.398705%) |
| Stockout rate <=5% | FAIL (20.836722%) | FAIL (12.599893%) |
| OFR >=95% | FAIL (64.115014%) | FAIL (82.520337%) |
| Product availability >=90% | PASS (90.565684%) | PASS (94.835800%) |
| RU 75–85% | NOT_EVALUATED | NOT_EVALUATED |

The table is a report of computed outcomes from current records, not hardcoded engine outcomes.
Centralized comparable cost: PHP 254,983,248.56; Decentralized: PHP 220,820,207.11.
Decentralized lower by PHP 34,163,041.44. Both cost amounts remain PROVISIONAL;
strict TLC remains NOT_READY for both scenarios.

Generated summary:

> Decentralized currently shows the stronger relative cost-service profile. A final recommendation is withheld. Scenario-comparable cost still depends on provisional assumptions/models and pending approvals.

Generated rationale:

> Scenario-comparable cost still depends on provisional assumptions/models and pending approvals. Decentralized has lower provisional scenario-comparable cost by PHP 34,163,041.44. The relative winner does not meet all applicable service benchmarks. Decentralized dominates the five required measurable service KPIs. Centralized benchmarks: DSL FAIL, Stockout rate FAIL, OFR FAIL, Availability PASS, RU NOT_EVALUATED. Decentralized benchmarks: DSL FAIL, Stockout rate FAIL, OFR FAIL, Availability PASS, RU NOT_EVALUATED. Resource Utilization is NOT_EVALUATED in both scenarios; valid capacity evidence is unavailable. It is not counted as pass or fail.

## Tests and verification

Commands use the existing `.venv/bin/python`.

- Compile: all six source/test Python files passed.
- `python -m unittest analytics.simulation.tests.test_recommendation analytics.simulation.tests.test_comparable_cost analytics.simulation.tests.test_costing_2go -v`: **38 passed** (19 new recommendation tests, 16 existing comparable tests, 3 2GO tests).
- New tests exercise provisional agreement, final READY with passing benchmarks, benchmark failure, disagreement, mixed dominance, absent/one-sided/ready RU, missing required evidence, NOT_READY/invalid cost, exact/near ties, invalid units/values, duplicates, all-service ties, current seed-42 records, mocked persistence and the actual HTTP recommendation response. No production run is created.
- `python -m unittest tests.test_simulation_api tests.test_append_only_imports -v`: **21 tests; 20 passed, 1 existing copy-integration failure**. All 8 simulation API and 12 append-only importer tests passed. The failing copied-database test was rerun using the backed-up runner, importer and simulation API and reproduced the same historical-vs-current KPI payload mismatch at line 395. No historical data/test expectations were changed.
- `python -m unittest tests.test_assumptions_api tests.test_analytics_api tests.test_forecast_api -v`: **41 tests; 40 passed, 1 existing assumptions assertion failed**. All 21 historical analytics and 8 forecast API tests passed; assumptions has 11 passing tests and 1 stale null-holding-value expectation. The failing test reproduced with the backed-up simulation API. Current proposed 0.20 remains unapplied and NOT_READY in the assumptions evidence; no assumptions API logic was changed.
- Broader simulation suite before edits: **40 tests, 5 failures, 11 errors**. After edits: **59 tests, the same 5 failures, 11 errors**. Failure/error identities match exactly.
- Additional legacy data-loader diagnostic import is blocked by missing `data/model_ready/Sales_MODEL_READY_FINAL.xlsx`; it aborts before test discovery. This is an existing legacy path, not a new recommendation regression.
- Additional multi-year validation/weekly quantity/forecast-metric modules completed their diagnostic prints without exceptions. They are scripts rather than unittest cases: **0 discovered tests (exit 5)**, so they are not counted as passing tests. Their quantity conservation diagnostic reports transaction total 2,033,590.520946003, weekly total 2,033,590.5209460033, difference 2.3283064365386963e-10, Match=True. No forecasting files were regenerated.
- Full required runner: `python -m analytics.simulation.runner --scenario BOTH --seed 42` completed successfully.

Regression evidence: all previously existing simulation output files are byte-identical
to backups, including event logs, inventory snapshots, per-scenario/combined service KPIs,
customer delivery and stock-transfer costs, comparable costs, strict TLC, and run summary.
Demand workload SHA256 remains
`cbedc329ec52664623a24b68de0a4e13cca9f89627ba0434905a837e0575b4af`.
All 41 captured simulation-input, forecasting-output and production SQLite files retained
their SHA256. The only new simulation artifact is recommendation JSON.

No production database import, run 2 in production, mutation of production run 1,
frontend modification, new migration, forecasting/model change, scenario/demand/seed change,
KPI/cost formula change, applied holding-rate flag change, approval fabrication or RU capacity
fabrication occurred. Temp/copy databases were used by existing importer/API tests; production
bytes remain unchanged. Existing production recommendation records therefore remain historical
until separately authorized activation.

Pre-existing simulation failure/error identities:

- ERROR: test_product_availability_is_full_fill_at_demand_point (test_kpi.KPITests.test_product_availability_is_full_fill_at_demand_point)
- ERROR: test_stockout_remains_counted_after_backorder_fulfillment (test_kpi.KPITests.test_stockout_remains_counted_after_backorder_fulfillment)
- ERROR: test_all_four_unresolved_numeric_fields_are_counted (test_validation.ValidationTests.test_all_four_unresolved_numeric_fields_are_counted)
- ERROR: test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Replenishment_Lead_Time_Days')
- ERROR: test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Reorder_Point_s')
- ERROR: test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Order_Up_To_S')
- ERROR: test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Initial_Inventory')
- ERROR: test_missing_initial_inventory_returns_numeric_fail (test_validation.ValidationTests.test_missing_initial_inventory_returns_numeric_fail)
- ERROR: test_missing_order_up_to_returns_explicit_fail (test_validation.ValidationTests.test_missing_order_up_to_returns_explicit_fail)
- ERROR: test_missing_reorder_point_returns_explicit_fail (test_validation.ValidationTests.test_missing_reorder_point_returns_explicit_fail)
- ERROR: test_missing_replenishment_lead_time_returns_explicit_fail (test_validation.ValidationTests.test_missing_replenishment_lead_time_returns_explicit_fail)
- FAIL: test_stockout_is_not_erased_after_replenishment (test_engine.EngineTests.test_stockout_is_not_erased_after_replenishment)
- FAIL: test_order_fulfillment_is_immediate_fill_rate (test_kpi.KPITests.test_order_fulfillment_is_immediate_fill_rate)
- FAIL: test_decentralized_stock_transfer_lead_time_is_blocked (test_validation.ValidationTests.test_decentralized_stock_transfer_lead_time_is_blocked)
- FAIL: test_s_cannot_exceed_S (test_validation.ValidationTests.test_s_cannot_exceed_S)
- FAIL: test_valid_minimal_inputs_have_no_blockers (test_validation.ValidationTests.test_valid_minimal_inputs_have_no_blockers)

## Backend audit conclusion

**Remaining backend tasks**, detailed in `BACKEND_COMPLETENESS_AUDIT.md`.
The recommendation layer is implemented and verified. Backend-wide completeness is not
claimed: upload/validation/recalculation orchestration is absent; proposed-rate regeneration
is inconsistent with the current register; approvals/cost/capacity/service-benchmark limitations
remain; production activation is separate; legacy tests/loader paths need reconciliation.
Dedicated reports/distribution planning workflows are absent if required by project scope.
