"""Synthetic isolated engines; numerical regressions copy values, not data files."""
from dataclasses import replace
import math
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_engine import (
    DirectSupplierHubReplenishment, DirectHubInputError,
    _checked_balance_change, _equal,
)
from analytics.simulation.direct_supplier_hub_fulfillment import DirectSupplierHubFulfillment
from analytics.simulation.direct_supplier_hub_terminal import capture_opening, adapt_terminal
from analytics.simulation.direct_supplier_hub_comparison import comparison_input_fingerprints, validate_engine_pair
from analytics.simulation.direct_supplier_hub_readiness import quantity_matches, compare_terminal_scope
from analytics.simulation.engine import MedTekSimulation, QTY_EPS
from analytics.simulation import kpi
from analytics.simulation.tests import test_direct_supplier_hub_fulfillment as fixture_module
from analytics.simulation.tests import test_direct_supplier_hub_methodology as method_module
from analytics.simulation.tests.current_fixtures import policy_df, mapping_df, lead_rules

# Nine original numerical patterns -> eighteen allocations at the unchanged
# shares. Product labels document their origin; P1 below is a SYNTHETIC product.
PRECISION_CASES = (
    ('803-MIN-VXC-012', '2026-03-15', 1.4978328229720452e-9),
    ('703-CHE-MC1-001', '2026-03-22', 1.4750679158455495e-9),
    ('701-MDX-HE3-001', '2026-05-31', 1.424244766086811e-9),
    ('703-MIN-VS3-001', '2026-06-07', 1.68801165406629e-9),
    ('703-MIN-VS3-002', '2026-06-07', 1.68801165406629e-9),
    ('801-MDX-HPL-002', '2026-07-12', 1.3339439349930414e-9),
    ('803-MIN-VXI-013', '2026-08-09', 1.2265545778798507e-9),
    ('801-DGN-COA-010', '2026-09-06', 1.520351974744786e-9),
    ('803-IDE-CAT-015', '2026-11-15', 1.308765165686232e-9),
)
SHARES = (.5143567783603802, .4856432216396198)


class PrecisionTests(unittest.TestCase):
    def tiny_inputs(self, quantity):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        inputs = fixture.inputs
        inputs['config']['Receiving_Hubs_JSON'] = '["MANILA","CEBU","CDO","DAVAO"]'
        lanes = inputs['lanes']
        inputs['lanes'] = pd.concat([lanes, *[lanes.iloc[[1]].assign(
            Lane_ID=f'L_TEST_{hub}', Receiving_Hub=hub) for hub in ['CDO', 'DAVAO']]], ignore_index=True)
        inputs['demand'] = inputs['demand'].iloc[:1].assign(Region='MINDANAO', Regional_Forecast_Qty=quantity)
        for hub, share in zip(['CDO', 'DAVAO'], SHARES):
            inputs['hub_region_map'].loc[inputs['hub_region_map'].Primary_Hub.eq(hub), 'Allocation_Share'] = share
        inputs['opening_inventory'] = pd.concat([inputs['opening_inventory'], pd.DataFrame([
            dict(Product_ID='P1', Hub_ID=hub, Initial_Inventory=0., Initial_On_Order=0., Initial_Backorder=0.)
            for hub in ['CDO', 'DAVAO']])], ignore_index=True)
        fixture.replan()
        return fixture, {key: value for key, value in fixture.inputs.items() if key not in ['fulfillment_policy', 'customer_routes']}

    def test_all_eighteen_actual_patterns_preserved_in_supplier_receipts(self):
        for product, week, quantity in PRECISION_CASES:
            with self.subTest(product=product, week=week):
                fixture, inputs = self.tiny_inputs(quantity)
                before = inputs['demand'].copy(deep=True)
                result = DirectSupplierHubReplenishment(**inputs).run_isolated()
                required = result.requirements.Required_Qty.tolist()
                self.assertEqual(required, [quantity * share for share in SHARES])
                self.assertTrue(all(0 < value <= QTY_EPS for value in required))
                receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
                self.assertEqual(receipts.Quantity.tolist(), required)
                self.assertTrue(quantity_matches(math.fsum(receipts.Quantity), quantity))
                regional = result.inventory[result.inventory.Hub_ID.isin(['CDO', 'DAVAO'])]
                self.assertTrue(regional.Final_On_Hand.gt(0).all())
                self.assertTrue(regional.Final_On_Order.eq(0).all())
                assert_frame_equal(before, inputs['demand'])
                # No unsafe partial customer enablement or KPI formula change.
                with self.assertRaisesRegex(DirectHubInputError, 'DEMAND_PRECISION_UNSUPPORTED'):
                    DirectSupplierHubFulfillment(**fixture.inputs)

    def test_receipt_does_not_erase_another_tiny_outstanding_order(self):
        _, inputs = self.tiny_inputs(PRECISION_CASES[0][2])
        original = inputs['supplier_orders'].iloc[0]
        split = inputs['supplier_orders'].iloc[[0]].copy()
        split['Quantity'] = original.Quantity / 2.; split['Order_Day'] = 0.
        second = split.assign(Supplier_Order_ID='SECOND_TINY', Order_Day=1.)
        inputs['supplier_orders'] = pd.concat([split, second, inputs['supplier_orders'].iloc[[1]]], ignore_index=True)
        lane = inputs['lanes'].set_index('Lane_ID').loc[original.Lane_ID]
        lead = sum(float(lane[field]) for field in ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days'])
        result = DirectSupplierHubReplenishment(**inputs).run_isolated(until_day=lead + .5)
        state = result.inventory.set_index('Hub_ID').loc['CDO']
        self.assertEqual(state.Final_On_Order, original.Quantity / 2.)
        self.assertGreater(state.Final_On_Hand, 0.)

    def test_missing_tiny_supply_and_negative_balances_are_not_forgiven(self):
        self.assertFalse(_equal(0., 5e-10))
        _, inputs = self.tiny_inputs(PRECISION_CASES[0][2])
        inputs['supplier_orders'].loc[0, 'Quantity'] /= 2.
        with self.assertRaisesRegex(DirectHubInputError, 'REQUIREMENT_CONSERVATION'):
            DirectSupplierHubReplenishment(**inputs)
        with self.assertRaisesRegex(DirectHubInputError, 'NEGATIVE_PHYSICAL_BALANCE'):
            _checked_balance_change(0., -5e-10)

    def test_mixed_magnitudes_block_unrepresentable_movements(self):
        with self.assertRaisesRegex(DirectHubInputError, 'QUANTITY_CHANGE_UNREPRESENTABLE'):
            _checked_balance_change(1e20, 5e-10)
        self.assertEqual(_checked_balance_change(0., 5e-10), 5e-10)

    def test_tiny_partial_release_cannot_bypass_customer_precision_guard(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        fixture.inputs['opening_inventory'].loc[fixture.inputs['opening_inventory'].Hub_ID.eq('MANILA'), 'Initial_Inventory'] = 5e-10
        with self.assertRaisesRegex(DirectHubInputError, 'CUSTOMER_PRECISION_COORDINATION_REQUIRED') as caught:
            fixture.make().run_isolated()
        self.assertIn('CUSTOMER_PRECISION_COORDINATION_REQUIRED', set(caught.exception.report.Check_ID))

    def test_tiny_shortage_is_not_manufactured_as_a_physical_release(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        fixture.inputs['opening_inventory'].loc[fixture.inputs['opening_inventory'].Hub_ID.eq('MANILA'), 'Initial_Inventory'] = 4. - 5e-10
        with self.assertRaisesRegex(DirectHubInputError, 'CUSTOMER_PRECISION_COORDINATION_REQUIRED'):
            fixture.make().run_isolated()

    def test_tiny_fifo_remainder_is_blocked_before_recovery_clamps_it(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        orders = fixture.inputs['supplier_orders'].copy()
        regional = orders[orders.Lane_ID.eq('L_TEST_CEBU')].iloc[[0]].copy()
        identifier = regional.iloc[0].Supplier_Order_ID
        orders.loc[orders.Supplier_Order_ID.eq(identifier), 'Quantity'] = 5. - 5e-10
        extra = regional.assign(Supplier_Order_ID='TEST_ONLY_RECOVERY_FRAGMENT', Quantity=1. + 5e-10, Order_Day=30.)
        fixture.inputs['supplier_orders'] = pd.concat([orders, extra], ignore_index=True)
        with self.assertRaisesRegex(DirectHubInputError, 'CUSTOMER_PRECISION_COORDINATION_REQUIRED'):
            fixture.make().run_isolated()

    def test_fixed_route_cannot_schedule_a_tiny_delivery_outside_the_guard(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        model = fixture.make(); kernel = model._kernel
        state = kernel.inventory[('P1', 'MANILA')]
        before = state.on_hand
        with self.assertRaisesRegex(DirectHubInputError, 'CUSTOMER_PRECISION_COORDINATION_REQUIRED'):
            kernel._schedule_customer_delivery(state=state, order_id='TEST_ONLY', region='NCR', quantity=5e-10,
                demand_day=0., primary_hub='MANILA', allocation_share=1., fallback_flag=False, source='TEST_ONLY')
        self.assertEqual(state.on_hand, before)
        self.assertEqual(kernel.logger.rows, [])

    def test_existing_in_full_allowance_is_explicitly_not_redefined(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        events = fixture.make().run_isolated().events
        # A controlled event ledger demonstrates why changing only scheduling
        # cannot certify exact tiny-order fulfillment under the existing KPI.
        arrivals = events[events.Event_Type.eq('DEMAND_ARRIVAL')].iloc[[0]].copy()
        arrival = arrivals.iloc[0]
        arrivals[['Quantity', 'Requested_Qty']] = 1.5e-9
        deliveries = events[events.Event_Type.eq('DELIVERY_COMPLETED') & events.Order_ID.eq(arrival.Order_ID)].iloc[[0]].copy()
        deliveries[['Quantity', 'Fulfilled_Qty']] = .75e-9
        logical = kpi._logical_customer_orders(pd.concat([arrivals, deliveries], ignore_index=True))
        self.assertTrue(logical.iloc[0].In_Full_Flag)
        self.assertLess(logical.iloc[0].Delivered_Qty, logical.iloc[0].Requested_Qty)


class ActualTerminalTests(unittest.TestCase):
    def pair(self, *, direct_seed=73, split=False):
        fixture = method_module.DirectHubMethodologyTests(); fixture.setUp()
        if split:
            fixture.inputs['config']['Receiving_Hubs_JSON'] = '["MANILA","CEBU","CDO","DAVAO"]'
            lanes = fixture.inputs['lanes']
            fixture.inputs['lanes'] = pd.concat([lanes, *[lanes.iloc[[1]].assign(
                Lane_ID=f'L_TEST_{hub}', Receiving_Hub=hub) for hub in ['CDO', 'DAVAO']]], ignore_index=True)
            fixture.inputs['demand'].loc[fixture.inputs['demand'].Region.eq('NORTH VISAYAS'), 'Region'] = 'MINDANAO'
            for hub, share in zip(['CDO', 'DAVAO'], SHARES):
                fixture.inputs['hub_region_map'].loc[fixture.inputs['hub_region_map'].Primary_Hub.eq(hub), 'Allocation_Share'] = share
            fixture.inputs['opening_inventory'] = pd.concat([fixture.inputs['opening_inventory'], pd.DataFrame([
                dict(Product_ID='P1', Hub_ID=hub, Initial_Inventory=0., Initial_On_Order=0., Initial_Backorder=0.)
                for hub in ['CDO', 'DAVAO']])], ignore_index=True)
            # Rebuild only SYNTHETIC explicit orders and routes for this fixture.
            f = fixture_module.DirectHubFulfillmentTests(); f.inputs = fixture.inputs; f.replan()
            fixture.inputs = f.inputs
            fixture.inputs['customer_routes'] = fixture.inputs['customer_routes'].drop(columns=['Transit_Days', 'On_Time_Threshold_Days'])
        central = MedTekSimulation(scenario='CENTRALIZED', demand=fixture.inputs['demand'], inventory_policy=policy_df(),
            hub_region_map=mapping_df(), client_lead_time_rules=lead_rules(), random_seed=42)
        direct = fixture.make(random_seed=direct_seed)
        left, right = capture_opening(central), capture_opening(direct)
        policy = fixture.comparison.copy()
        for name, value in comparison_input_fingerprints(central, direct, left, right).items():
            policy[name] = value
        policy['Opening_Methodology'] = 'EXPLICIT_TOPOLOGY_SPECIFIC_OPENINGS'
        policy['Supply_Opportunity_Policy'] = 'TOPOLOGY_SPECIFIC_EXPLICIT_PLANS'
        policy['Reporting_Boundary_Approval_Reference'] = 'TEST_ONLY_BOUNDARY'
        policy['Terminal_Scope_Policy'] = 'EVENT_DRAIN_WITH_DECLARED_OBSERVATION'
        policy['Observation_Day'] = 14.
        policy['Observation_Boundary'] = 'EXCLUSIVE'
        central.run(); result = direct.run_isolated()
        return central, direct, result, left, right, policy

    def validate_pair(self, parts, **changes):
        central, direct, result, left, right, policy = parts
        return validate_engine_pair(central, direct, result, **(dict(central_opening=left, direct_opening=right,
            comparison_policy=policy, observed_day=14., boundary='EXCLUSIVE') | changes))

    def test_actual_engine_adapters_reconcile_one_frozen_workload(self):
        parts = self.pair()
        central, direct, result, left, right, _ = parts
        a = adapt_terminal(central, left, observed_day=14., boundary='EXCLUSIVE')
        b = adapt_terminal(direct, right, observed_day=14., boundary='EXCLUSIVE')
        self.assertEqual(a.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertEqual(b.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertTrue(compare_terminal_scope(a.accounting, b.accounting))
        self.assertEqual(a.accounting.summary['Logical_Order_Count'], 3)
        self.assertEqual(self.validate_pair(parts).status, 'ALIGNED_FOR_ISOLATED_EVALUATION')
        self.assertEqual(b.production_status, 'NOT_READY')
        self.assertEqual(result.readiness['TLC_Status'], 'NOT_READY')
        self.assertEqual(result.readiness['Resource_Utilization_Status'], 'NOT_READY')

    def test_split_demand_keeps_three_logical_orders_and_five_allocations(self):
        parts = self.pair(split=True)
        central, direct, result, left, right, _ = parts
        arrivals = result.events[result.events.Event_Type.eq('DEMAND_ARRIVAL')]
        self.assertEqual(len(arrivals), 5)
        self.assertEqual(arrivals.Order_ID.nunique(), 3)
        self.assertTrue(quantity_matches(math.fsum(arrivals.Quantity), 12.))
        a = adapt_terminal(central, left, observed_day=14., boundary='EXCLUSIVE')
        b = adapt_terminal(direct, right, observed_day=14., boundary='EXCLUSIVE')
        self.assertEqual(b.accounting.summary['Logical_Order_Count'], 3)
        self.assertTrue(compare_terminal_scope(a.accounting, b.accounting))
        self.assertEqual(self.validate_pair(parts).status, 'ALIGNED_FOR_ISOLATED_EVALUATION')
        self.assertEqual(kpi.calculate_stockout_occurrence(result.events)[0].value, 2.)

    def test_cutoff_contains_backorders_and_supplier_orders_without_forcing_fill(self):
        central, direct, _, left, right, _ = self.pair()
        a = adapt_terminal(central, left, observed_day=8., boundary='EXCLUSIVE')
        b = adapt_terminal(direct, right, observed_day=8., boundary='EXCLUSIVE')
        self.assertTrue(compare_terminal_scope(a.accounting, b.accounting))
        self.assertGreater(b.accounting.summary['Backorder_Qty'], 0.)
        self.assertGreater(b.accounting.summary['Outstanding_Supply_Qty'], 0.)
        self.assertLess(b.accounting.summary['Fully_Delivered_Order_Count'], 3)

    def test_direct_recovery_and_customer_intransit_at_exact_boundary(self):
        central, direct, _, left, right, _ = self.pair()
        deliveries = direct._kernel.logger.to_frame()
        deliveries = deliveries[deliveries.Event_Type.eq('DELIVERY_COMPLETED')]
        day = float(deliveries.Release_Day.max())
        exclusive = adapt_terminal(direct, right, observed_day=day, boundary='EXCLUSIVE')
        inclusive = adapt_terminal(direct, right, observed_day=day, boundary='INCLUSIVE')
        self.assertGreater(inclusive.accounting.summary['In_Transit_Qty'], 0.)
        self.assertFalse(compare_terminal_scope(exclusive.accounting, inclusive.accounting))
        final = adapt_terminal(direct, right, observed_day=float(direct._kernel.env.now), boundary='INCLUSIVE')
        self.assertEqual(final.accounting.summary['Backorder_Qty'], 0.)
        self.assertEqual(final.accounting.summary['In_Transit_Qty'], 0.)
        self.assertTrue(final.deliveries.Reporting_Position.eq('AFTER_HORIZON').any())

    def test_legacy_unfinished_orders_and_pending_suppliers_are_retained(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        demand = fixture.inputs['demand']
        later = demand.copy(); later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        policy = policy_df(); policy.loc[policy.Scenario.eq('CENTRALIZED'), 'Initial_Inventory'] = 0.
        central = MedTekSimulation(scenario='CENTRALIZED', demand=pd.concat([demand, later]), inventory_policy=policy,
            hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        opening = capture_opening(central); events, _ = central.run()
        cutoff = adapt_terminal(central, opening, observed_day=20., boundary='EXCLUSIVE')
        self.assertEqual(cutoff.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertGreater(cutoff.accounting.summary['Backorder_Qty'], 0.)
        self.assertGreater(cutoff.accounting.summary['Outstanding_Supply_Qty'], 0.)
        final = adapt_terminal(central, opening, observed_day=float(central.env.now), boundary='INCLUSIVE')
        self.assertGreater(final.accounting.summary['Backorder_Qty'], 0.)
        self.assertLess(final.accounting.summary['Fully_Delivered_Order_Count'], final.accounting.summary['Logical_Order_Count'])

    def test_legacy_stock_transfer_commitments_and_physical_transit_are_separate(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        demand = fixture.inputs['demand']; later = demand.copy()
        later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        legacy = MedTekSimulation(scenario='DECENTRALIZED', demand=pd.concat([demand, later]), inventory_policy=policy_df(),
            hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        opening = capture_opening(legacy); legacy.run()
        result = adapt_terminal(legacy, opening, observed_day=31., boundary='EXCLUSIVE')
        self.assertEqual(result.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertGreater(result.accounting.summary['Transfer_In_Transit_Qty'], 0.)
        self.assertGreater(result.accounting.summary['Transfer_Outstanding_Qty'], 0.)
        final = adapt_terminal(legacy, opening, observed_day=float(legacy.env.now), boundary='INCLUSIVE')
        self.assertEqual(final.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertEqual(final.accounting.summary['Transfer_In_Transit_Qty'], 0.)

    def test_legacy_transfer_waiting_dispatch_is_not_physical_transit(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        demand = fixture.inputs['demand']; later = demand.copy()
        later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        policy = policy_df(); policy['Initial_Inventory'] = 0.
        legacy = MedTekSimulation(scenario='DECENTRALIZED', demand=pd.concat([demand, later]),
            inventory_policy=policy, hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        opening = capture_opening(legacy); legacy.run()
        result = adapt_terminal(legacy, opening, observed_day=31., boundary='EXCLUSIVE')
        self.assertEqual(result.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertGreater(result.accounting.summary['Transfer_Waiting_Dispatch_Qty'], 0.)
        self.assertEqual(result.accounting.summary['Transfer_In_Transit_Qty'], 0.)

    def test_adapters_are_read_only_and_do_not_sort_execution_order(self):
        central, direct, _, left, right, _ = self.pair()
        before = central.logger.to_frame().copy(deep=True)
        raw = [dict(row) for row in central.logger.rows]
        adapt_terminal(central, left, observed_day=14., boundary='EXCLUSIVE')
        assert_frame_equal(before, central.logger.to_frame())
        self.assertEqual(raw, central.logger.rows)
        with self.assertRaisesRegex(DirectHubInputError, 'OPENING_CAPTURE_REQUIRED'):
            capture_opening(central)
        with self.assertRaisesRegex(DirectHubInputError, 'ADAPTER_OWNER'):
            adapt_terminal(direct, left, observed_day=14., boundary='EXCLUSIVE')

    def test_partial_live_legacy_engine_can_be_observed_without_draining(self):
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        demand = fixture.inputs['demand']; later = demand.copy()
        later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        central = MedTekSimulation(scenario='CENTRALIZED', demand=pd.concat([demand, later]),
            inventory_policy=policy_df(), hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        opening = capture_opening(central)
        central.schedule_supplier_import_plan(); central.schedule_all_demand(); central.schedule_inventory_reviews()
        central.env.run(until=20.)
        before = central.env.now
        result = adapt_terminal(central, opening, observed_day=20., boundary='EXCLUSIVE')
        self.assertEqual(result.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertGreater(result.accounting.summary['Outstanding_Supply_Qty'], 0.)
        self.assertEqual(central.env.now, before)
        self.assertTrue(math.isfinite(central.env.peek()))
        with self.assertRaisesRegex(DirectHubInputError, 'ADAPTER_NOT_OBSERVED'):
            adapt_terminal(central, opening, observed_day=21., boundary='EXCLUSIVE')

    def test_adapters_block_duplicate_receipts_and_anonymous_opening_pipeline(self):
        central, direct, _, left, right, _ = self.pair()
        rows = direct._kernel.logger.rows
        index = next(i for i, row in enumerate(rows) if row['Event_Type'] == 'REPLENISHMENT_RECEIPT')
        rows.insert(index + 1, dict(rows[index]))
        with self.assertRaisesRegex(DirectHubInputError, 'ADAPTER_SUPPLIER_RECEIPT'):
            adapt_terminal(direct, right, observed_day=float(direct._kernel.env.now), boundary='INCLUSIVE')
        fixture = fixture_module.DirectHubFulfillmentTests(); fixture.setUp()
        model = MedTekSimulation(scenario='CENTRALIZED', demand=fixture.inputs['demand'],
            inventory_policy=policy_df(), hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        next(iter(model.inventory.values())).on_order = 1.
        with self.assertRaisesRegex(DirectHubInputError, 'ADAPTER_OPENING_PIPELINE'):
            capture_opening(model)

    def test_missing_comparison_evidence_is_a_blocker_not_an_exception(self):
        parts = self.pair()
        self.assertEqual(self.validate_pair(parts, comparison_policy=None).status, 'NOT_READY')
        self.assertEqual(self.validate_pair(parts, comparison_policy=parts[-1].iloc[:0]).status, 'NOT_READY')

    def test_approval_fingerprint_and_policy_mismatches_block(self):
        parts = self.pair()
        for field in ['Central_Inputs_SHA256', 'Direct_Inputs_SHA256', 'Opening_Methodology',
                      'Supply_Opportunity_Policy', 'Reporting_Boundary_Approval_Reference', 'Terminal_Scope_Policy', 'Observation_Day', 'Observation_Boundary', 'Approval_Status']:
            policy = parts[-1].astype(object).copy(); policy[field] = ''
            self.assertEqual(self.validate_pair(parts, comparison_policy=policy).status, 'NOT_READY', field)

    def test_stale_result_inventory_or_changed_supplier_plan_blocks_alignment(self):
        parts = self.pair()
        inventory = parts[2].inventory.copy(); inventory['Final_On_Hand'] += 1.
        changed = replace(parts[2], inventory=inventory)
        modified = (*parts[:2], changed, *parts[3:])
        report = self.validate_pair(modified)
        self.assertEqual(report.report.set_index('Check_ID').loc['DIRECT_INVENTORY_BINDING', 'Status'], 'FAIL')
        parts[1]._supplier._plan[0]['order_day'] += 1.
        report = self.validate_pair(parts)
        self.assertEqual(report.report.set_index('Check_ID').loc['DIRECT_INPUTS_SHA256', 'Status'], 'FAIL')

    def test_equal_seed_does_not_establish_independent_or_paired_streams(self):
        parts = self.pair(direct_seed=42)
        report = self.validate_pair(parts)
        self.assertEqual(report.report.set_index('Check_ID').loc['SEPARATE_RANDOM_STREAMS', 'Status'], 'FAIL')
        central, direct, result, _, _, _ = parts
        a = central.logger.to_frame(); a = a[a.Event_Type.eq('DELIVERY_COMPLETED')]
        b = result.events[result.events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertNotEqual(a.Transit_Time_Days.tolist(), b.Transit_Time_Days.tolist())
        self.assertTrue(b.Transit_Time_Days.between(1., 2.).all())

    def test_repeated_approved_streams_reproduce_each_scenario_independently(self):
        first, second = self.pair(), self.pair()
        assert_frame_equal(first[0].logger.to_frame(), second[0].logger.to_frame())
        assert_frame_equal(first[2].events, second[2].events)
        self.assertNotEqual(first[3].rng_state, first[4].rng_state)

    def test_kpi_formulas_and_denominators_remain_the_shared_helpers(self):
        _, _, result, _, _, _ = self.pair()
        summary = result.kpi_summary.set_index('KPI')
        self.assertEqual(summary.loc['Delivery Service Level / OTIF', 'Value'], kpi.calculate_otif(result.events).value)
        self.assertEqual(summary.loc['Lead Time', 'Value'], kpi.calculate_lead_time(result.events).value)
        self.assertEqual(summary.loc['Order Fulfillment Rate', 'Value'], kpi.calculate_order_fulfillment_rate(result.events).value)
        self.assertEqual(summary.loc['Product Availability', 'Value'], kpi.calculate_product_availability(result.inventory).value)
        self.assertEqual(summary.loc['Stockout Occurrence', 'Value'], kpi.calculate_stockout_occurrence(result.events)[0].value)
        for name in ['Total Logistics Cost', 'Resource Utilization']:
            self.assertEqual(summary.loc[name, 'Status'], 'NOT_READY')


if __name__ == '__main__':
    unittest.main()
