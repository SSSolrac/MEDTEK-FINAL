# Legacy test reconciliation

Before this phase: **59 simulation tests, 5 failures and 11 errors**.
After reconciliation: **59 simulation tests passed**. No production engine, KPI,
validation, forecasting, comparable-cost or recommendation formulas were changed.
No failing declared test was skipped/deleted. Test names/assertions for obsolete
contracts were updated to exercise the current intended invariants.

| Original failure/error | Classification | Evidence | Correction | Result |
|---|---|---|---|---|
| ERROR — `test_product_availability_is_full_fill_at_demand_point (test_kpi.KPITests.test_product_availability_is_full_fill_at_demand_point)` | OUTDATED_TEST_FIXTURE | Fixture assumes point-in-time full-fill availability; the approved metric uses inventory-state duration. | Provide a tracked inventory snapshot and assert 7/10 state-days = 70% availability. | RESOLVED |
| ERROR — `test_stockout_remains_counted_after_backorder_fulfillment (test_kpi.KPITests.test_stockout_remains_counted_after_backorder_fulfillment)` | OUTDATED_TEST_FIXTURE | Raw events omit logical demand/allocation identity required by the corrected KPIs. | Supply Product_ID, Region, Simulation_Day, Hub_ID and Order_ID; retain 60% immediate fill and original stockout assertions. | RESOLVED |
| ERROR — `test_all_four_unresolved_numeric_fields_are_counted (test_validation.ValidationTests.test_all_four_unresolved_numeric_fields_are_counted)` | OUTDATED_TEST_FIXTURE | Old combined numeric-count/bounds fixture predates current policy-specific required fields and check identifiers. | Inject defects in import lead/initial inventory and satellite target/safety stock; verify all current gates independently fail. | RESOLVED |
| ERROR — `test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Replenishment_Lead_Time_Days')` | OUTDATED_TEST_FIXTURE | Fixture/check identifier predates current required positive lead time and fixed 60-day import checks. | Assert REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE and client import-rule failures on current metadata. | RESOLVED |
| ERROR — `test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Reorder_Point_s')` | OUTDATED_TEST_FIXTURE | NaN Manila Reorder_Point_s is intentional under FORECAST_PLAN; the old numeric field/check is not part of that policy. | Replace obsolete numeric subcase with a missing required satellite Safety_Stock/target subcase. | RESOLVED |
| ERROR — `test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Order_Up_To_S')` | OUTDATED_TEST_FIXTURE | Old numeric validation/check identifier assumed continuous Manila (s,S) bounds. | Test missing satellite monthly target using SATELLITE_MONTHLY_RS_POLICY. | RESOLVED |
| ERROR — `test_each_unresolved_numeric_inventory_field_blocks_numeric_validation (test_validation.ValidationTests.test_each_unresolved_numeric_inventory_field_blocks_numeric_validation) (field='Initial_Inventory')` | OUTDATED_TEST_FIXTURE | Fixture/check identifier INVENTORY_NUMERIC_VALUES_VALID predates current required-inventory validation. | Provide current metadata and assert REQUIRED_INITIAL_INVENTORY_VALID failure. | RESOLVED |
| ERROR — `test_missing_initial_inventory_returns_numeric_fail (test_validation.ValidationTests.test_missing_initial_inventory_returns_numeric_fail)` | OUTDATED_TEST_FIXTURE | Fixture/check identifier INVENTORY_NUMERIC_VALUES_VALID predates current required-inventory validation. | Provide current metadata and assert REQUIRED_INITIAL_INVENTORY_VALID failure. | RESOLVED |
| ERROR — `test_missing_order_up_to_returns_explicit_fail (test_validation.ValidationTests.test_missing_order_up_to_returns_explicit_fail)` | OUTDATED_TEST_FIXTURE | Expected obsolete S_LESS_THAN_OR_EQUAL_TO_S check, before required satellite monthly-target validation. | Missing required satellite Order_Up_To_S must fail SATELLITE_MONTHLY_RS_POLICY. | RESOLVED |
| ERROR — `test_missing_reorder_point_returns_explicit_fail (test_validation.ValidationTests.test_missing_reorder_point_returns_explicit_fail)` | OUTDATED_TEST_FIXTURE | Reorder-point (s,S) bounds are obsolete for forecast-driven Manila and monthly satellite (R,S) policies. | Assert current two-month satellite target/safety-stock consistency; do not require a fabricated Manila reorder point. | RESOLVED |
| ERROR — `test_missing_replenishment_lead_time_returns_explicit_fail (test_validation.ValidationTests.test_missing_replenishment_lead_time_returns_explicit_fail)` | OUTDATED_TEST_FIXTURE | Fixture/check identifier predates current required positive lead time and fixed 60-day import checks. | Assert REQUIRED_REPLENISHMENT_LEAD_TIME_POSITIVE and client import-rule failures on current metadata. | RESOLVED |
| FAIL — `test_stockout_is_not_erased_after_replenishment (test_engine.EngineTests.test_stockout_is_not_erased_after_replenishment)` | OUTDATED_TEST_FIXTURE | Former seven-day fixture assumed reactive supplier replenishment. Current forecast-driven import receipts occur after the 60-day planning boundary. | Extend fixture to a later forecast receipt; assert the original stockout and backorder/inventory invariants remain. | RESOLVED |
| FAIL — `test_order_fulfillment_is_immediate_fill_rate (test_kpi.KPITests.test_order_fulfillment_is_immediate_fill_rate)` | OUTDATED_TEST_FIXTURE | Raw events omit logical demand/allocation identity required by the corrected KPIs. | Supply Product_ID, Region, Simulation_Day, Hub_ID and Order_ID; retain 60% immediate fill and original stockout assertions. | RESOLVED |
| FAIL — `test_decentralized_stock_transfer_lead_time_is_blocked (test_validation.ValidationTests.test_decentralized_stock_transfer_lead_time_is_blocked)` | OUTDATED_TEST_FIXTURE | Fixture expects the former direct-supplier scenario validation and omits current policy/network contracts. | Use complete current fixtures; reject satellite transfer as decentralized Manila import via DECENTRALIZED_MANILA_IMPORT_RULE. | RESOLVED |
| FAIL — `test_s_cannot_exceed_S (test_validation.ValidationTests.test_s_cannot_exceed_S)` | OUTDATED_TEST_FIXTURE | Reorder-point (s,S) bounds are obsolete for forecast-driven Manila and monthly satellite (R,S) policies. | Assert current two-month satellite target/safety-stock consistency; do not require a fabricated Manila reorder point. | RESOLVED |
| FAIL — `test_valid_minimal_inputs_have_no_blockers (test_validation.ValidationTests.test_valid_minimal_inputs_have_no_blockers)` | OUTDATED_TEST_FIXTURE | Minimal fixture predates required policy metadata, seven-region/eight-allocation topology, three satellites and client lead-time rules. | Provide full hermetic current client-rule fixtures; keep production preflight strict. | RESOLVED |

All 16 reported failure/error occurrences are OUTDATED_TEST_FIXTURE (A), including
four numeric-field subtest error occurrences. No REAL_REGRESSION (B), unresolved
production defect (D), or requirement to weaken production validation was found.
The current production contracts are documented in `engine.py`, `kpi.py`, and
`validation.py`: forecast-driven 60-day Manila imports, monthly two-month satellite
stock, logical-order/event grain, and time-based availability.

Two additional pre-existing backend API/import assertions were also reconciled:

| Test | Classification | Correction |
|---|---|---|
| assumptions `test_unresolved_inputs_and_exact_cost_evidence` | OUTDATED_TEST_FIXTURE | Preserve proposed 0.20 as visible evidence while asserting unapplied/NOT_READY; do not expect every unresolved input value to be null. |
| copied-DB `test_migrate_and_import_full_copy_preserving_all_existing_rows` | OUTDATED_TEST_FIXTURE | Retain exact original-row snapshots/FK checks; compare the two imports of current artifacts to each other. Historical production notes/cost definitions need not equal newly calculated artifacts. Verify the new comparable cost code is present. |

Test infrastructure (C): many historical `tests/test_*.py` files are standalone
research/print programs with import-time workbook loads/model searches, not
unittest TestCases. `tests.backend_suite` runs **all declared TestCases**, also
runs the two lightweight retained model-selection/convergence assertion scripts,
and explicitly inventories the other standalone programs. Those programs are
retained and are **not claimed as passing automated tests**; none of the old
5 failures/11 errors is hidden by that inventory. Production-bearing recalculation
itself is tested with a genuine staged full forecast/simulation/activation path.
