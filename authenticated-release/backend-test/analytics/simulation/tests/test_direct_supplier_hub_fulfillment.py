"""Controlled synthetic end-to-end fixtures; no production data or file writes."""
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.direct_supplier_hub_engine import (
    DirectHubInputError, ORDER_COLUMNS, build_direct_hub_requirements,
)
from analytics.simulation.direct_supplier_hub_fulfillment import (
    DirectSupplierHubFulfillment, POLICY_COLUMNS, CUSTOMER_ROUTE_COLUMNS,
)
from analytics.simulation.engine import MedTekSimulation, SimulationInputError
from analytics.simulation import kpi, costing
from analytics.simulation.recommendation import build_manuscript_recommendation
from analytics.simulation.tests import test_direct_supplier_hub_engine as supplier_fixtures
from analytics.simulation.tests.current_fixtures import policy_df, mapping_df, lead_rules


class DirectHubFulfillmentTests(unittest.TestCase):
    def setUp(self):
        fixture = supplier_fixtures.DirectSupplierHubEngineTests()
        fixture.setUp()
        self.inputs = fixture.inputs
        self.inputs['fulfillment_policy'] = pd.DataFrame([dict(
            Allow_Partial_Fulfillment=True, Backorder_Policy='FIFO',
            Inventory_Allocation_Policy='SHARED_PRODUCT_HUB_FIFO', Opening_Coverage_Policy='PLANNING_ONLY',
            Missing_Eligibility_Policy='BLOCK', Emergency_Transfer_Policy='DISABLED',
            Same_Day_Event_Priority='RECEIPTS_BEFORE_DEMAND', Evidence_Source='TEST_ONLY_FULFILLMENT_POLICY',
            Approval_Status='APPROVED', Approval_Reference='TEST_ONLY_POLICY_APPROVAL', Approved_By='TEST_ONLY_APPROVER')])
        self.replan()

    def replan(self):
        """Explicit synthetic orders/coverage/routes, never a production policy."""
        requirements = build_direct_hub_requirements(self.inputs['demand'], self.inputs['hub_region_map'])
        self.inputs['supplier_orders'] = pd.DataFrame([
            dict(Supplier_Order_ID=f'TEST_PO_{index}', Requirement_ID=row.Requirement_ID,
                 Lane_ID=f'L_TEST_{row.Receiving_Hub}', Quantity=row.Required_Qty, Order_Day=float(index))
            for index, row in enumerate(requirements.itertuples())], columns=ORDER_COLUMNS)
        self.inputs['opening_coverage'] = pd.DataFrame([
            dict(Requirement_ID=row.Requirement_ID, Opening_Coverage_Qty=0.) for row in requirements.itertuples()])
        self.inputs['customer_routes'] = requirements[['Product_ID', 'Region', 'Receiving_Hub']].drop_duplicates().rename(
            columns={'Receiving_Hub': 'Hub_ID'}).assign(Transport_Mode='LAND', Transit_Days=1.,
                On_Time_Threshold_Days=2., Evidence_Source='TEST_ONLY_CUSTOMER_ROUTE',
                Approval_Status='APPROVED', Approval_Reference='TEST_ONLY_ROUTE_APPROVAL', Approved_By='TEST_ONLY_APPROVER')

    def make(self, **changes):
        return DirectSupplierHubFulfillment(**(self.inputs | changes))

    def failed(self, code, **changes):
        with self.assertRaises(DirectHubInputError) as caught:
            self.make(**changes)
        self.assertIn(code, set(caught.exception.report.Check_ID))

    def test_demand_allocations_and_inventory_are_conserved_end_to_end(self):
        result = self.make().run_isolated()
        events, states = result.events, result.inventory
        self.assertEqual(events.loc[events.Event_Type.eq('DEMAND_ARRIVAL'), 'Quantity'].sum(), 12.)
        self.assertEqual(events.loc[events.Event_Type.eq('DELIVERY_COMPLETED'), 'Quantity'].sum(), 12.)
        self.assertEqual(states.Supplier_Received_Qty.sum(), 12.)
        self.assertEqual(states.Customer_Released_Qty.sum(), 12.)
        self.assertEqual(states.Final_On_Hand.sum(), 6.)
        self.assertTrue(states.Final_On_Order.eq(0).all())
        self.assertTrue(states.Final_Backorders.eq(0).all())
        self.assertEqual(set(events.Scenario), {SCENARIO_ID})
        for _, state in states.iterrows():
            self.assertAlmostEqual(state.Initial_Inventory + state.Supplier_Received_Qty,
                                   state.Final_On_Hand + state.Customer_Released_Qty)

    def test_regional_demand_consumes_only_its_destination_stock(self):
        result = self.make().run_isolated()
        immediate = result.events[result.events.Event_Type.eq('FULFILLMENT')]
        first = immediate[(immediate.Hub_ID.eq('CEBU')) & immediate.Simulation_Day.eq(0)].iloc[0]
        self.assertEqual(first.Inventory_Before, 1.)
        self.assertEqual(first.Inventory_After, 0.)
        self.assertEqual(first.Fulfilled_Qty, 1.)
        self.assertEqual(first.Unfulfilled_Qty, 5.)
        receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.assertEqual(receipts.loc[receipts.Hub_ID.eq('CEBU'), 'Quantity'].sum(), 8.)
        self.assertTrue(receipts.Source.eq('SUPPLIER').all())
        self.assertFalse(result.events.Event_Type.str.contains('STOCK_TRANSFER|FALLBACK').any())
        self.assertEqual(result.inventory.set_index('Hub_ID').loc['MANILA', 'Final_On_Hand'], 5.)

    def test_regional_receipts_do_not_deduct_idle_manila_inventory(self):
        self.inputs['demand'] = self.inputs['demand'][self.inputs['demand'].Region.ne('NCR')].copy()
        self.replan()
        result = self.make().run_isolated()
        self.assertEqual(result.inventory.set_index('Hub_ID').loc['MANILA', 'Final_On_Hand'], 5.)
        self.assertFalse(result.events.Hub_ID.eq('MANILA').any())

    def test_stockouts_persist_after_fifo_backorder_recovery(self):
        result = self.make().run_isolated()
        stockouts = result.events[result.events.Event_Type.eq('STOCKOUT')]
        self.assertEqual(list(stockouts.Unfulfilled_Qty), [5., 2.])
        recovered = result.events[result.events.Event_Type.eq('BACKORDER_FULFILLMENT')]
        self.assertEqual(list(recovered.Quantity), [6., 1.])
        deliveries = result.events[(result.events.Event_Type.eq('DELIVERY_COMPLETED')) & result.events.Hub_ID.eq('CEBU')]
        self.assertEqual(sorted(deliveries.Backorder_Wait_Days.tolist()), [0., 6., 7., 13.])
        self.assertEqual(kpi.calculate_stockout_occurrence(result.events)[0].value, 2.)
        self.assertAlmostEqual(kpi.calculate_order_fulfillment_rate(result.events).value, 100. * 5. / 12.)

    def test_customer_timing_includes_waiting_and_uses_supplied_deadline(self):
        result = self.make().run_isolated()
        deliveries = result.events[result.events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertTrue(deliveries.Transit_Time_Days.eq(1.).all())
        self.assertTrue(deliveries.On_Time_Threshold_Days.eq(2.).all())
        self.assertTrue(deliveries.Mode_Selection_Basis.eq('EXPLICIT_APPROVED_CUSTOMER_ROUTE').all())
        self.assertAlmostEqual(kpi.calculate_lead_time(result.events).value, (1. + 14. + 8.) / 3.)
        self.assertAlmostEqual(kpi.calculate_otif(result.events).value, 100. / 3.)
        self.assertFalse(deliveries.Notes.str.contains('explicit model-design geography').any())

    def test_service_deadline_is_not_relaxed_to_make_a_route_pass(self):
        routes = self.inputs['customer_routes'].copy(); routes['On_Time_Threshold_Days'] = .5
        result = self.make(customer_routes=routes).run_isolated()
        self.assertEqual(kpi.calculate_otif(result.events).value, 0.)
        self.assertTrue(result.events.loc[result.events.Event_Type.eq('DELIVERY_COMPLETED'), 'On_Time_Threshold_Days'].eq(.5).all())

    def test_split_mindanao_demand_remains_one_logical_order(self):
        self.inputs['config']['Receiving_Hubs_JSON'] = '["MANILA","CEBU","CDO","DAVAO"]'
        lanes = self.inputs['lanes']
        self.inputs['lanes'] = pd.concat([lanes, *[
            lanes.iloc[[1]].assign(Lane_ID=f'L_TEST_{hub}', Receiving_Hub=hub) for hub in ['CDO', 'DAVAO']]], ignore_index=True)
        self.inputs['demand'] = self.inputs['demand'].iloc[:1].copy()
        self.inputs['demand']['Region'] = 'MINDANAO'; self.inputs['demand']['Regional_Forecast_Qty'] = 10.
        mapping = self.inputs['hub_region_map']
        mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .3
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .7
        self.inputs['opening_inventory'] = pd.concat([self.inputs['opening_inventory'], pd.DataFrame([
            dict(Product_ID='P1', Hub_ID=hub, Initial_Inventory=0., Initial_On_Order=0., Initial_Backorder=0.)
            for hub in ['CDO', 'DAVAO']])], ignore_index=True)
        self.replan()
        result = self.make().run_isolated()
        arrivals = result.events[result.events.Event_Type.eq('DEMAND_ARRIVAL')]
        self.assertEqual(arrivals.set_index('Hub_ID').Quantity.to_dict(), {'CDO': 3., 'DAVAO': 7.})
        self.assertEqual(arrivals.set_index('Hub_ID').Allocation_Share.to_dict(), {'CDO': .3, 'DAVAO': .7})
        self.assertEqual(arrivals.Order_ID.nunique(), 1)
        self.assertEqual(arrivals.Requirement_ID.nunique(), 2)
        self.assertEqual(kpi.calculate_stockout_occurrence(result.events)[0].value, 1.)
        deliveries = result.events[result.events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertEqual(deliveries.Quantity.sum(), 10.)
        self.assertEqual(deliveries.Order_ID.nunique(), 1)
        self.assertEqual(result.inventory.set_index('Hub_ID').loc['MANILA', 'Final_On_Hand'], 5.)

    def test_order_identity_is_shared_across_delivery_fragments(self):
        events = self.make().run_isolated().events
        arrivals = events[events.Event_Type.eq('DEMAND_ARRIVAL')]
        deliveries = events[events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertEqual(arrivals.Order_ID.nunique(), 3)
        self.assertEqual(len(deliveries), 5)
        self.assertTrue(deliveries.Delivery_Fragment_ID.is_unique)
        for row in arrivals.itertuples():
            self.assertEqual(deliveries.loc[deliveries.Order_ID.eq(row.Order_ID), 'Quantity'].sum(), row.Quantity)

    def test_availability_clock_tracks_consumption_not_supplier_only_stock(self):
        result = self.make().run_isolated()
        states = result.inventory.set_index('Hub_ID')
        self.assertTrue(states.Availability_Tracked_Days.eq(14.).all())
        self.assertEqual(states.loc['MANILA', 'Available_Duration_Days'], 14.)
        self.assertEqual(states.loc['CEBU', 'Available_Duration_Days'], 0.)
        self.assertAlmostEqual(states.loc['MANILA', 'Average_On_Hand'], 22. / 14.)
        self.assertEqual(kpi.calculate_product_availability(result.inventory).value, 50.)

    def test_same_day_priority_is_explicit_and_changes_immediate_fill_without_time_shift(self):
        self.inputs['demand'] = self.inputs['demand'].iloc[[0, 2]].copy()
        self.inputs['demand']['Regional_Forecast_Qty'] = [1., 6.]
        self.inputs['opening_inventory']['Initial_Inventory'] = [1., 0.]
        self.inputs['lanes'][['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']] = [1., 5., 1.]
        self.replan()
        self.inputs['opening_coverage'].loc[0, 'Opening_Coverage_Qty'] = 1.
        self.inputs['supplier_orders'] = self.inputs['supplier_orders'].iloc[[1]].copy()
        self.inputs['supplier_orders']['Order_Day'] = 0.
        results = {}
        for priority in ['RECEIPTS_BEFORE_DEMAND', 'DEMAND_BEFORE_RECEIPTS']:
            policy = self.inputs['fulfillment_policy'].copy(); policy['Same_Day_Event_Priority'] = priority
            results[priority] = self.make(fulfillment_policy=policy).run_isolated()
        for priority, expected in [('RECEIPTS_BEFORE_DEMAND', 6.), ('DEMAND_BEFORE_RECEIPTS', 0.)]:
            events = results[priority].events
            row = events[events.Event_Type.eq('FULFILLMENT') & events.Hub_ID.eq('CEBU')].iloc[0]
            self.assertEqual(row.Fulfilled_Qty, expected)
            self.assertEqual(row.Simulation_Day, 7.)
            receipt = events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].iloc[0]
            self.assertEqual(receipt.Simulation_Day, 7.)
            self.assertEqual(events.loc[events.Event_Type.eq('DELIVERY_COMPLETED') & events.Hub_ID.eq('CEBU'), 'Simulation_Day'].iloc[0], 8.)

    def test_initial_full_only_policy_preserves_legacy_partial_fifo_recovery_semantics(self):
        policy = self.inputs['fulfillment_policy'].copy(); policy['Allow_Partial_Fulfillment'] = False
        result = self.make(fulfillment_policy=policy).run_isolated()
        fulfillment = result.events[result.events.Event_Type.eq('FULFILLMENT') & result.events.Hub_ID.eq('CEBU')]
        self.assertTrue(fulfillment.Fulfilled_Qty.eq(0).all())
        self.assertEqual(result.inventory.Customer_Released_Qty.sum(), 12.)
        self.assertTrue(any('partial quantities' in note for note in result.methodology_notes))

    def test_all_opening_coverage_creates_no_supplier_orders_or_receipts(self):
        self.inputs['opening_inventory']['Initial_Inventory'] = [4., 8.]
        requirements = build_direct_hub_requirements(self.inputs['demand'], self.inputs['hub_region_map'])
        self.inputs['opening_coverage']['Opening_Coverage_Qty'] = requirements.Required_Qty.to_numpy()
        result = self.make(supplier_orders=pd.DataFrame(columns=ORDER_COLUMNS)).run_isolated()
        self.assertFalse(result.events.Event_Type.str.startswith('REPLENISHMENT').any())
        self.assertTrue(result.inventory.Final_On_Hand.eq(0).all())
        self.assertEqual(result.inventory.Customer_Released_Qty.sum(), 12.)

    def test_duplicate_supply_and_demand_are_rejected_before_execution(self):
        orders = self.inputs['supplier_orders']
        self.failed('ORDERS_KEYS', supplier_orders=pd.concat([orders, orders.iloc[:1]], ignore_index=True))
        extra = orders.iloc[:1].assign(Supplier_Order_ID='NEW_ID_DUPLICATES_DEMAND')
        self.failed('REQUIREMENT_CONSERVATION', supplier_orders=pd.concat([orders, extra], ignore_index=True))
        demand = self.inputs['demand']
        self.failed('DEMAND_KEYS', demand=pd.concat([demand, demand.iloc[:1]], ignore_index=True))

    def test_incompatible_zero_demand_window_is_reported_without_filtering(self):
        demand = self.inputs['demand']
        zero = demand.iloc[:1].assign(Forecast_Week='2026-02-02', Regional_Forecast_Qty=0.)
        self.failed('DEMAND_WINDOW_ALIGNMENT', demand=pd.concat([demand, zero], ignore_index=True))

    def test_supplier_orders_and_receipts_are_not_created_by_customer_shortages(self):
        result = self.make().run_isolated()
        events = result.events
        supply = events[events.Event_Type.isin(['REPLENISHMENT_ORDER', 'REPLENISHMENT_RECEIPT'])]
        self.assertEqual(len(supply), 6)
        for identifier, rows in supply.groupby('Supplier_Order_ID'):
            self.assertEqual(len(rows), 2)
            self.assertEqual(set(rows.Event_Type), {'REPLENISHMENT_ORDER', 'REPLENISHMENT_RECEIPT'})
            expected = self.inputs['supplier_orders'].set_index('Supplier_Order_ID').loc[identifier, 'Quantity']
            self.assertTrue(rows.Quantity.eq(expected).all())

    def test_repeat_run_and_supplier_only_execution_are_blocked(self):
        simulation = self.make(); simulation.run_isolated()
        with self.assertRaisesRegex(DirectHubInputError, 'ALREADY_SCHEDULED'):
            simulation.run_isolated()
        with self.assertRaisesRegex(DirectHubInputError, 'SUPPLIER_ONLY_RUN_FORBIDDEN'):
            simulation._supplier.run_isolated()
        with self.assertRaisesRegex(DirectHubInputError, 'LEGACY_RUN_FORBIDDEN'):
            simulation._kernel.run()

    def test_every_policy_and_route_column_is_required(self):
        self.failed('FULFILLMENT_POLICY_REQUIRED', fulfillment_policy=None)
        self.failed('CUSTOMER_ROUTES_REQUIRED', customer_routes=None)
        for column in POLICY_COLUMNS:
            self.failed('FULFILLMENT_POLICY_COLUMNS', fulfillment_policy=self.inputs['fulfillment_policy'].drop(columns=column))
        for column in CUSTOMER_ROUTE_COLUMNS:
            self.failed('CUSTOMER_ROUTES_COLUMNS', customer_routes=self.inputs['customer_routes'].drop(columns=column))

    def test_unsupported_or_missing_operating_policies_block(self):
        for field, code in [('Allow_Partial_Fulfillment', 'PARTIAL_FULFILLMENT_POLICY'),
                            ('Same_Day_Event_Priority', 'SAME_DAY_EVENT_POLICY'),
                            ('Backorder_Policy', 'POLICY:Backorder_Policy'),
                            ('Inventory_Allocation_Policy', 'POLICY:Inventory_Allocation_Policy'),
                            ('Opening_Coverage_Policy', 'POLICY:Opening_Coverage_Policy'),
                            ('Missing_Eligibility_Policy', 'POLICY:Missing_Eligibility_Policy'),
                            ('Emergency_Transfer_Policy', 'POLICY:Emergency_Transfer_Policy')]:
            policy = self.inputs['fulfillment_policy'].astype(object).copy(); policy.loc[0, field] = None
            self.failed(code, fulfillment_policy=policy)

    def test_policy_and_route_approvals_are_not_inferred(self):
        for field in ['Approval_Status', 'Approval_Reference', 'Evidence_Source', 'Approved_By']:
            for argument, code in [('fulfillment_policy', 'FULFILLMENT_POLICY_APPROVAL'),
                                   ('customer_routes', 'CUSTOMER_ROUTE_APPROVAL')]:
                frame = self.inputs[argument].copy(); frame.loc[0, field] = ''
                self.failed(code, **{argument: frame})
        config = self.inputs['config'].copy(); config['Client_Approval_Status'] = 'PENDING'
        self.failed('CLIENT_TOPOLOGY_APPROVAL', config=config)
        config = self.inputs['config'].copy(); config['Adviser_Approval_Status'] = 'PENDING'
        self.failed('ADVISER_TOPOLOGY_APPROVAL', config=config)

    def test_missing_or_invalid_customer_transit_and_deadlines_block(self):
        for field, code in [('Transit_Days', 'CUSTOMER_TRANSIT'), ('On_Time_Threshold_Days', 'CUSTOMER_DEADLINE')]:
            for value in [None, 0., -1., float('inf'), True]:
                routes = self.inputs['customer_routes'].astype(object).copy(); routes.loc[0, field] = value
                self.failed(code, customer_routes=routes)
        self.failed('CUSTOMER_ROUTE_COVERAGE', customer_routes=self.inputs['customer_routes'].iloc[:1])
        routes = self.inputs['customer_routes']; self.failed('CUSTOMER_ROUTES_KEYS', customer_routes=pd.concat([routes, routes.iloc[:1]], ignore_index=True))

    def test_missing_eligibility_never_falls_back_to_manila(self):
        demand = self.inputs['demand'].copy(); demand.loc[1, 'Region'] = 'MINDANAO'
        self.failed('OPENING_STATES_REQUIRED', demand=demand)
        orders = self.inputs['supplier_orders'].copy(); orders.loc[1, 'Lane_ID'] = 'L_TEST_MANILA'
        self.failed('ORDER_LANE_ELIGIBILITY', supplier_orders=orders)

    def test_unquantified_inbound_or_opening_inputs_still_block(self):
        lanes = self.inputs['lanes'].astype(object).copy(); lanes.loc[0, 'Freight_Rate'] = None
        self.failed('LANE:L_TEST_MANILA:FREIGHT_RATE', lanes=lanes)
        opening = self.inputs['opening_inventory'].astype(object).copy(); opening.loc[0, 'Initial_Inventory'] = None
        self.failed('OPENING_INVENTORY', opening_inventory=opening)
        opening = self.inputs['opening_inventory'].copy(); opening['Initial_On_Order'] = 1.
        self.failed('OPENING_PIPELINE_UNSUPPORTED', opening_inventory=opening)
        config = self.inputs['config'].copy(); config['Active_Flag'] = True
        self.failed('ACTIVATION_FORBIDDEN_PHASE_2A', config=config)

    def test_inputs_and_copied_plans_remain_isolated(self):
        original = {name: frame.copy(deep=True) for name, frame in self.inputs.items()}
        simulation = self.make()
        for name, frame in self.inputs.items():
            assert_frame_equal(frame, original[name])
        self.inputs['demand']['Regional_Forecast_Qty'] = 999.
        self.inputs['customer_routes']['Transit_Days'] = 999.
        self.inputs['supplier_orders']['Quantity'] = 999.
        result = simulation.run_isolated()
        self.assertEqual(result.events.loc[result.events.Event_Type.eq('DELIVERY_COMPLETED'), 'Quantity'].sum(), 12.)
        self.assertTrue(result.events.loc[result.events.Event_Type.eq('DELIVERY_COMPLETED'), 'Transit_Time_Days'].eq(1.).all())

    def test_strict_cost_resource_and_final_recommendation_remain_not_ready(self):
        result = self.make().run_isolated()
        self.assertEqual(result.readiness['Topology_Status'], 'INACTIVE')
        self.assertEqual(result.readiness['TLC_Status'], 'NOT_READY')
        self.assertTrue(result.cost_summary.Total_Logistics_Cost.isna().all())
        summary = result.kpi_summary.set_index('KPI')
        for name in ['Total Logistics Cost', 'Resource Utilization']:
            self.assertEqual(summary.loc[name, 'Status'], 'NOT_READY')
        self.assertEqual(build_manuscript_recommendation(result.cost_summary, result.kpi_summary).status, 'NOT_READY')
        self.assertIn('not the legacy geography', summary.loc['Delivery Service Level / OTIF', 'Notes'])

    def test_customer_costing_provenance_stays_provisional_with_integrated_events(self):
        result = self.make().run_isolated()
        routes = pd.DataFrame([dict(Movement_Type='DELIVERY_FREIGHT', Origin=hub, Destination='CEBU',
            Transport_Mode='LAND', Typical_Cost=100., Historical_Shipment_Count=1, Cost_Ready_Flag=True,
            Route_ID=f'TEST_{hub}', Logistics_Provider='TEST_ONLY_PROVIDER',
            Sales_Only_Record_Count=0, Transfer_Only_Record_Count=1, Mixed_Document_Record_Count=0,
            Other_Unclassified_Record_Count=0, Sales_Only_Median_Billing_Amount=float('nan'),
            Customer_Delivery_Evidence_Review_Status='REVIEW_REQUIRED_TRANSFER_OR_MIXED_DOCUMENTS')
            for hub in ['MANILA', 'CEBU']])
        final, proxy, status, detail, blockers = costing._customer_delivery_cost_proxy(
            events=result.events, route_master=routes, scenario=SCENARIO_ID,
            allow_provisional_proxy=True, two_go_rates=pd.DataFrame(), two_go_land_map=pd.DataFrame(),
            shipping_weights=pd.DataFrame(), two_go_port_cluster_map=pd.DataFrame())
        self.assertIsNone(final)
        self.assertEqual(proxy, 300.)
        self.assertEqual(status, 'PROVISIONAL_CUSTOMER_COST_MODEL_NEEDS_APPROVAL')
        self.assertTrue(blockers)
        self.assertEqual(sum(item['Logical_Shipment_Count'] for item in detail), 3)
        self.assertTrue(all('Historical_Document_Provenance_JSON' in item for item in detail))

    def test_legacy_centralized_and_manila_first_outputs_are_unchanged(self):
        demand = self.inputs['demand'].copy()
        later = demand.copy(); later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        demand = pd.concat([demand, later], ignore_index=True)
        arguments = dict(demand=demand, inventory_policy=policy_df(), hub_region_map=mapping_df(), client_lead_time_rules=lead_rules())
        before = {scenario: MedTekSimulation(scenario=scenario, **arguments).run() for scenario in ['CENTRALIZED', 'DECENTRALIZED']}
        self.make().run_isolated()
        for scenario, baseline in before.items():
            after = MedTekSimulation(scenario=scenario, **arguments).run()
            for expected, actual in zip(baseline, after):
                assert_frame_equal(expected, actual)
        legacy = before['DECENTRALIZED'][0]
        transfers = legacy[legacy.Event_Type.eq('STOCK_TRANSFER_DISPATCH')]
        self.assertFalse(transfers.empty)
        self.assertTrue(transfers.Hub_ID.eq('MANILA').all())
        with self.assertRaises(SimulationInputError):
            MedTekSimulation(scenario=SCENARIO_ID, **arguments)


if __name__ == '__main__':
    unittest.main()
