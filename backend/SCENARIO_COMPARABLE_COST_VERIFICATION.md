# Scenario-comparable logistics cost implementation verification

Implemented and verified using `python -m analytics.simulation.runner --scenario BOTH --seed 42`
with the existing `.venv/bin/python`. No production import, database run for testing,
frontend edit, migration, forecast change, simulation change, or assumption-register edit was performed.

## Files

- `analytics/simulation/costing.py`: emits Product x Hub unresolved holding exposure with NaN cost, preserving strict return values and approval gate.
- `analytics/simulation/comparable_cost.py` (new): cross-scenario comparison helper.
- `analytics/simulation/runner.py`: invokes helper after both cost frames, retains live events, writes comparable fields to combined and per-scenario summaries, displays both costs.
- `database/import_simulation_outputs.py`: new generic cost definition, blockers and notes persistence, comparable cost-only winner; final recommendation remains NOT_READY with recommended_scenario=None.
- `analytics/simulation/tests/test_comparable_cost.py` (new): 16 tests, including mocked persistence and API handler checks with no database created.
- `SCENARIO_COMPARABLE_COST_VERIFICATION.md` (this report).

Generated simulation outputs were refreshed by the authorized runner command.

## Boundary and checks

Comparable cost = usable approved delivery cost (or provisional logical-shipment cost)
+ ready stock-transfer cost + known average inventory value × registered annual rate × actual horizon/365
+ explicitly ready other-approved cost. Facility/warehouse/payroll is excluded.

Unknown unit costs remain unknown. Compare unresolved Product_ID sets and summed Average_On_Hand
across hubs within each scenario, tolerance 1e-6 per product. Missing evidence or asymmetry blocks
both amounts. Compare live Supplier->Manila orders and receipts at Product_ID, Simulation_Day,
Event_Date, hub, destination hub, movement, mode, source, and lead-time grain, with matching
quantity totals (tolerance 1e-6) and exact event counts. Missing or differing evidence blocks both amounts.
No historical diagnostic audit CSV or hardcoded current exposure counts/amounts are used.

Only valid positive proportion-per-year rates <= 1 with approved/applied or explicitly
proposed-pending-adviser status are usable. Proposed rate stays PROVISIONAL. Approved/applied
rate plus approved delivery and all valid checks permits READY for this metric alone.
No structural blocker produces a numeric comparable total.

## Results

| Scenario | Delivery PHP | Transfer PHP | Comparable holding PHP | Comparable total PHP | Comparable status | Strict TLC |
|---|---:|---:|---:|---:|---|---|
| CENTRALIZED | 181,086,015.70 | 0.00 | 73,897,232.86 | 254,983,248.56 | PROVISIONAL | NOT_READY |
| DECENTRALIZED | 81,996,109.53 | 52,747,707.34 | 86,076,390.24 | 220,820,207.11 | PROVISIONAL | NOT_READY |

Other-approved cost = explicitly supported 0 in both scenarios. Holding rate = 0.20;
horizon = 364 days. Both live exposure checks passed. Provisional cost winner:
DECENTRALIZED, lower by PHP 34,163,041.44 (unrounded difference 34163041.44273233).

Workload SHA256: `cbedc329ec52664623a24b68de0a4e13cca9f89627ba0434905a837e0575b4af` (unchanged).
Both event logs, inventory snapshots, and per-scenario KPI files are byte-identical to backups.
Combined KPI values and all pre-existing strict cost-comparison fields are exactly unchanged.
The sole changed run-summary column is Assumption_Register_SHA256: the prior output stored
64aee1dc13f789cf5c187a9c68c15e0b65b1d0fc46b7a9f1807339c82cc04cd5,
whereas the current register hashes to
fdfc936c9af4e262dc7861190a362625dd46b771b1af2a5655864937c70c679f.
The assumption register was not edited during this implementation.

## Backups and tests

Timestamped source backups and all prior simulation outputs: `backups/scenario_comparable_20261007_001828 (local backup; not committed)`.
The three existing changed Python source files were backed up before editing.
New source/test files had no prior version to back up. Test and runner logs are retained there.

- Compile checks: passed for all five implementation/test Python files.
- Targeted unittest command: `python -m unittest analytics.simulation.tests.test_comparable_cost analytics.simulation.tests.test_costing_2go -v`: 19 tests passed (16 new; 3 existing).
- Broader simulation suite before edits: 24 tests, 5 failures and 11 errors.
- Broader simulation suite after edits: 40 tests, the identical 5 failures and 11 errors; no new failure identities.
- Generic costs API handler returned the new code/status using mocked query results; no endpoint redesign.
- Importer tested with mocked storage: amount/status/provisional flag/blocker/notes, cost winner, and final recommendation placeholder verified without creating or importing a database run.
- No production SQLite import was executed; the new cost code will appear in stored costs only after a separately authorized import.

Pre-existing failing/error test cases:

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

## Remaining readiness work

Comparable cost remains provisional until holding rate adviser approval/application and
customer-delivery model approval. Strict TLC still requires Supplier->Manila direct transport,
ready unit costs for positive inventory, applied holding rate, approved customer delivery,
and complete Manila facility/payroll baseline. The final cost-service recommendation rule
remains unimplemented; recommended_scenario is None. Resource utilization still lacks a
defensible capacity denominator.
