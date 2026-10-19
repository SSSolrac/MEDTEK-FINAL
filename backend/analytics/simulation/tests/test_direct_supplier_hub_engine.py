"""Synthetic supplier event tests; no production pipeline or persisted output."""
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.direct_supplier_hub_engine import (
    COVERAGE_COLUMNS, ORDER_COLUMNS, DirectHubInputError,
    DirectSupplierHubReplenishment, build_direct_hub_requirements,
)
from analytics.simulation import costing, kpi
from analytics.simulation.engine import MedTekSimulation, SimulationInputError
from analytics.simulation.recommendation import build_manuscript_recommendation
from analytics.simulation.tests import test_direct_supplier_hub_contract as contract_fixtures
from analytics.simulation.tests.current_fixtures import policy_df, mapping_df, lead_rules


class DirectSupplierHubEngineTests(unittest.TestCase):
    def setUp(self):
        fixture = contract_fixtures.DirectSupplierHubContractTests()
        fixture.setUp()  # Existing explicitly synthetic evidence, not MedTek data.
        self.inputs = dict(config=fixture.config, lanes=fixture.lanes, supplier_origins=fixture.suppliers,
            product_master=fixture.products, product_groups=fixture.groups, assumption_register=fixture.assumptions)
        self.inputs['demand'] = pd.DataFrame([
            dict(Product_ID='P1', Region=region, Forecast_Week=week, Regional_Forecast_Qty=quantity,
                 Simulation_Eligible_Flag=True)
            for region, week, quantity in [('NCR', '2026-01-05', 4.), ('NORTH VISAYAS', '2026-01-05', 6.),
                                           ('NORTH VISAYAS', '2026-01-12', 2.)]])
        self.inputs['hub_region_map'] = mapping_df()
        requirements = build_direct_hub_requirements(self.inputs['demand'], self.inputs['hub_region_map'])
        self.inputs['supplier_orders'] = pd.DataFrame([
            dict(Supplier_Order_ID=f'TEST_PO_{index}', Requirement_ID=row.Requirement_ID,
                 Lane_ID=f'L_TEST_{row.Receiving_Hub}', Quantity=row.Required_Qty, Order_Day=float(index))
            for index, row in enumerate(requirements.itertuples())], columns=ORDER_COLUMNS)
        self.inputs['opening_inventory'] = pd.DataFrame([
            dict(Product_ID='P1', Hub_ID=hub, Initial_Inventory=initial, Initial_On_Order=0., Initial_Backorder=0.)
            for hub, initial in [('MANILA', 5.), ('CEBU', 1.)]])
        self.inputs['opening_coverage'] = pd.DataFrame([
            dict(Requirement_ID=row.Requirement_ID, Opening_Coverage_Qty=0.)
            for row in requirements.itertuples()], columns=COVERAGE_COLUMNS)
        self.inputs['execution_evidence'] = pd.DataFrame([dict(
            Plan_Evidence_Source='TEST_ONLY_PLAN', Opening_Evidence_Source='TEST_ONLY_OPENING',
            Coverage_Evidence_Source='TEST_ONLY_COVERAGE', Approval_Status='APPROVED',
            Approval_Reference='TEST_ONLY_EXECUTION_APPROVAL', Approved_By='TEST_ONLY_APPROVER',
            Approval_Scope_Reference='TEST_ONLY_SCOPE_SIGNED_BY_CLIENT_AND_ADVISER')])

    def make(self, **changes):
        return DirectSupplierHubReplenishment(**(self.inputs | changes))

    def assert_blocked(self, code, **changes):
        with self.assertRaises(DirectHubInputError) as caught:
            self.make(**changes)
        self.assertIn(code, set(caught.exception.report.loc[caught.exception.report.Status.eq('FAIL'), 'Check_ID']))

    def test_supplier_receipts_go_to_regional_destination_without_manila_depletion(self):
        result = self.make().run_isolated()
        receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        regional = receipts[receipts.Hub_ID.eq('CEBU')]
        self.assertEqual(regional.Quantity.sum(), 8.)
        self.assertTrue(regional.Source.eq('SUPPLIER').all())
        self.assertTrue(regional.Movement_Class.eq('SUPPLIER_TO_SATELLITE').all())
        states = result.inventory.set_index('Hub_ID')
        self.assertEqual(states.loc['CEBU', 'Final_On_Hand'], 9.)
        self.assertEqual(states.loc['MANILA', 'Final_On_Hand'], 9.)  # opening 5 + own receipt 4
        self.assertTrue((result.events.Inventory_After >= result.events.Inventory_Before).all())
        self.assertFalse(result.events.Event_Type.str.contains('STOCK_TRANSFER').any())
        self.assertEqual(set(result.events.Scenario), {SCENARIO_ID})

    def test_processing_transport_and_customs_are_summed_by_selected_lane(self):
        lanes = self.inputs['lanes'].copy()
        lanes.loc[lanes.Receiving_Hub.eq('CEBU'), ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']] = [2, 3, 1]
        result = self.make(lanes=lanes).run_isolated()
        events = result.events
        for _, group in events.groupby('Supplier_Order_ID'):
            order = group[group.Event_Type.eq('REPLENISHMENT_ORDER')].iloc[0]
            receipt = group[group.Event_Type.eq('REPLENISHMENT_RECEIPT')].iloc[0]
            expected = 6. if receipt.Hub_ID == 'CEBU' else 12.
            self.assertEqual(receipt.Lead_Time_Days, expected)
            self.assertEqual(receipt.Simulation_Day - order.Simulation_Day, expected)
            self.assertEqual(receipt.Supplier_Processing_Days + receipt.Transport_Days + receipt.Customs_Days, expected)

    def test_cdo_and_davao_receive_only_with_designated_product_lanes(self):
        config = self.inputs['config'].copy()
        config['Receiving_Hubs_JSON'] = '["MANILA","CEBU","CDO","DAVAO"]'
        lanes = self.inputs['lanes']
        additions = [lanes.iloc[[1]].assign(Lane_ID=f'L_TEST_{hub}', Receiving_Hub=hub) for hub in ('CDO', 'DAVAO')]
        lanes = pd.concat([lanes, *additions], ignore_index=True)
        demand = self.inputs['demand'].iloc[:1].copy()
        demand['Region'] = 'MINDANAO'; demand['Regional_Forecast_Qty'] = 10.
        requirements = build_direct_hub_requirements(demand, self.inputs['hub_region_map'])
        orders = pd.DataFrame([dict(Supplier_Order_ID=f'TEST_{row.Receiving_Hub}', Requirement_ID=row.Requirement_ID,
            Lane_ID=f'L_TEST_{row.Receiving_Hub}', Quantity=row.Required_Qty, Order_Day=0.) for row in requirements.itertuples()])
        coverage = pd.DataFrame([dict(Requirement_ID=row.Requirement_ID, Opening_Coverage_Qty=0.) for row in requirements.itertuples()])
        opening = pd.concat([self.inputs['opening_inventory'], pd.DataFrame([
            dict(Product_ID='P1', Hub_ID=hub, Initial_Inventory=0., Initial_On_Order=0., Initial_Backorder=0.)
            for hub in ('CDO', 'DAVAO')])], ignore_index=True)
        result = self.make(config=config, lanes=lanes, demand=demand, supplier_orders=orders,
                           opening_inventory=opening, opening_coverage=coverage).run_isolated()
        inventory = result.inventory.set_index('Hub_ID')
        self.assertEqual(inventory.loc['CDO', 'Final_On_Hand'], 5.)
        self.assertEqual(inventory.loc['DAVAO', 'Final_On_Hand'], 5.)
        self.assertEqual(inventory.loc['MANILA', 'Final_On_Hand'], 5.)
        self.assertEqual(inventory.loc['CEBU', 'Final_On_Hand'], 1.)

    def test_supplier_lane_product_groups_are_resolved_without_inference(self):
        lanes = self.inputs['lanes'].copy()
        lanes['Eligible_Product_IDs_JSON'] = '[]'; lanes['Eligible_Product_Groups_JSON'] = '["G_TEST"]'
        result = self.make(lanes=lanes).run_isolated()
        self.assertEqual(result.inventory.Supplier_Received_Qty.sum(), 12.)

    def test_inventory_remains_on_order_before_receipt_and_cutoff_excludes_endpoint(self):
        # All synthetic lanes have twelve-day total lead time, earliest order is day zero.
        result = self.make().run_isolated(until_day=12.)
        self.assertFalse(result.events.Event_Type.eq('REPLENISHMENT_RECEIPT').any())
        self.assertEqual(result.inventory.Final_On_Hand.sum(), 6.)
        self.assertEqual(result.inventory.Final_On_Order.sum(), 12.)

    def test_orders_receipts_opening_and_demand_quantities_are_conserved(self):
        result = self.make().run_isolated()
        events = result.events
        self.assertEqual(events[events.Event_Type.eq('REPLENISHMENT_ORDER')].Quantity.sum(), 12.)
        self.assertEqual(events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].Quantity.sum(), 12.)
        self.assertEqual(result.requirements.Required_Qty.sum(), self.inputs['demand'].Regional_Forecast_Qty.sum())
        self.assertEqual(result.inventory.Final_On_Hand.sum(), result.inventory.Initial_Inventory.sum() + 12.)
        self.assertEqual(result.inventory.Final_On_Order.sum(), 0.)
        self.assertEqual(len(events), 2 * len(self.inputs['supplier_orders']))

    def test_split_orders_do_not_duplicate_their_requirement(self):
        orders = self.inputs['supplier_orders'].copy()
        split = orders.iloc[[0]].copy(); split['Supplier_Order_ID'] = 'TEST_SPLIT'
        split['Quantity'] = 1.; orders.loc[0, 'Quantity'] -= 1.
        result = self.make(supplier_orders=pd.concat([orders, split], ignore_index=True)).run_isolated()
        self.assertEqual(result.inventory.Supplier_Received_Qty.sum(), 12.)

    def test_duplicate_orders_and_extra_replenishment_are_rejected(self):
        orders = self.inputs['supplier_orders']
        self.assert_blocked('ORDERS_KEYS', supplier_orders=pd.concat([orders, orders.iloc[:1]], ignore_index=True))
        extra = orders.iloc[:1].assign(Supplier_Order_ID='DIFFERENT_ID_SAME_WORKLOAD')
        self.assert_blocked('REQUIREMENT_CONSERVATION', supplier_orders=pd.concat([orders, extra], ignore_index=True))
        self.assert_blocked('REQUIREMENT_CONSERVATION', supplier_orders=orders.iloc[1:])

    def test_one_shot_evaluation_cannot_schedule_again(self):
        simulation = self.make(); simulation.run_isolated()
        with self.assertRaisesRegex(DirectHubInputError, 'ALREADY_SCHEDULED'):
            simulation.run_isolated()

    def test_opening_coverage_reduces_orders_without_inventing_supply(self):
        orders = self.inputs['supplier_orders'].copy(); orders.loc[0, 'Quantity'] -= 2.
        coverage = self.inputs['opening_coverage'].copy(); coverage.loc[0, 'Opening_Coverage_Qty'] = 2.
        result = self.make(supplier_orders=orders, opening_coverage=coverage).run_isolated()
        self.assertEqual(result.inventory.Supplier_Received_Qty.sum(), 10.)
        self.assertEqual(result.inventory.Final_On_Hand.sum(), 16.)
        self.assertEqual(result.inventory.Supplier_Received_Qty.sum() + coverage.Opening_Coverage_Qty.sum(), 12.)

    def test_all_demand_can_be_explicitly_covered_by_opening_inventory(self):
        opening = self.inputs['opening_inventory'].copy(); opening['Initial_Inventory'] = 20.
        coverage = self.inputs['opening_coverage'].copy()
        coverage['Opening_Coverage_Qty'] = self.make()._requirements.Required_Qty.to_numpy()
        result = self.make(opening_inventory=opening, opening_coverage=coverage,
                           supplier_orders=pd.DataFrame(columns=ORDER_COLUMNS)).run_isolated()
        self.assertTrue(result.events.empty)
        self.assertEqual(result.inventory.Final_On_Hand.sum(), 40.)

    def test_opening_stock_cannot_cover_multiple_requirements_beyond_balance(self):
        coverage = self.inputs['opening_coverage'].copy(); coverage['Opening_Coverage_Qty'] = 100.
        self.assert_blocked('OPENING_COVERAGE_CONSERVATION', opening_coverage=coverage)
        self.assert_blocked('COVERAGE_REQUIREMENTS', opening_coverage=coverage.iloc[1:])
        duplicate = pd.concat([coverage, coverage.iloc[:1]], ignore_index=True)
        self.assert_blocked('COVERAGE_KEYS', opening_coverage=duplicate)

    def test_no_opening_inventory_or_pipeline_defaults(self):
        opening = self.inputs['opening_inventory']
        self.assert_blocked('OPENING_STATES_REQUIRED', opening_inventory=opening.iloc[:1])
        for field, value, code in [('Initial_Inventory', None, 'OPENING_INVENTORY'),
                                 ('Initial_Inventory', float('inf'), 'OPENING_INVENTORY'),
                                 ('Initial_On_Order', None, 'OPENING_ON_ORDER'),
                                 ('Initial_On_Order', 1., 'OPENING_PIPELINE_UNSUPPORTED'),
                                 ('Initial_Backorder', 1., 'OPENING_PIPELINE_UNSUPPORTED')]:
            frame = opening.astype(object).copy(); frame.loc[0, field] = value
            self.assert_blocked(code, opening_inventory=frame)

    def test_wrong_lane_unknown_requirement_or_ineligible_product_block(self):
        for field, value, code in [('Lane_ID', 'UNKNOWN', 'ORDER_LANE'),
                                 ('Lane_ID', 'L_TEST_CEBU', 'ORDER_LANE_ELIGIBILITY'),
                                 ('Requirement_ID', 'UNKNOWN', 'ORDER_REQUIREMENT')]:
            orders = self.inputs['supplier_orders'].copy(); orders.loc[0, field] = value
            self.assert_blocked(code, supplier_orders=orders)
        demand = self.inputs['demand'].copy(); demand['Product_ID'] = 'UNKNOWN'
        self.assert_blocked('OPENING_STATES_REQUIRED', demand=demand)

    def test_missing_rates_lead_times_approvals_and_activation_still_use_phase2a_blockers(self):
        for field, value, code in [('Freight_Rate', None, 'FREIGHT_RATE'),
                                 ('Transport_Days', None, 'Transport_Days'),
                                 ('Approval_Status', 'PENDING', 'APPROVAL'),
                                 ('Cost_Reference_Class', 'TRANSFER_REPLENISHMENT', 'SUPPLIER_FREIGHT_EVIDENCE')]:
            lanes = self.inputs['lanes'].astype(object).copy(); lanes.loc[0, field] = value
            self.assert_blocked(f'LANE:L_TEST_MANILA:{code}', lanes=lanes)
        for role in ('Client', 'Adviser'):
            config = self.inputs['config'].copy(); config.loc[0, f'{role}_Approval_Status'] = 'PENDING'
            self.assert_blocked(f'{role.upper()}_TOPOLOGY_APPROVAL', config=config)
        config = self.inputs['config'].copy(); config['Active_Flag'] = True
        self.assert_blocked('ACTIVATION_FORBIDDEN_PHASE_2A', config=config)
        assumptions = self.inputs['assumption_register'].copy(); assumptions['Status'] = 'PROPOSED'
        self.assert_blocked('LANE:L_TEST_MANILA:ASSUMPTION:TEST_PACKING_RULE', assumption_register=assumptions)

    def test_execution_plan_and_opening_evidence_are_required(self):
        for column in self.inputs['execution_evidence'].columns:
            frame = self.inputs['execution_evidence'].copy(); frame.loc[0, column] = ''
            self.assert_blocked('EXECUTION_EVIDENCE_APPROVAL', execution_evidence=frame)

    def test_numeric_and_schema_defects_block_before_events(self):
        for column, value, code in [('Quantity', None, 'ORDER_QUANTITY'), ('Quantity', True, 'ORDER_QUANTITY'),
                                    ('Quantity', 0., 'ORDER_QUANTITY'), ('Order_Day', -1., 'ORDER_DAY'),
                                    ('Order_Day', float('inf'), 'ORDER_DAY')]:
            orders = self.inputs['supplier_orders'].astype(object).copy(); orders.loc[0, column] = value
            self.assert_blocked(code, supplier_orders=orders)
        self.assert_blocked('ORDERS_COLUMNS', supplier_orders=self.inputs['supplier_orders'].drop(columns='Lane_ID'))

    def test_split_geography_preserves_original_shares_and_requirement_ids(self):
        demand = self.inputs['demand'].iloc[:1].copy()
        demand['Region'] = 'MINDANAO'; demand['Regional_Forecast_Qty'] = 10.
        mapping = mapping_df(); mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .3
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .7
        requirements = build_direct_hub_requirements(demand, mapping)
        self.assertEqual(requirements.set_index('Receiving_Hub').Required_Qty.to_dict(), {'CDO': 3., 'DAVAO': 7.})
        reordered = build_direct_hub_requirements(demand, mapping.iloc[::-1])
        assert_frame_equal(requirements, reordered)
        self.assertEqual(len(set(requirements.Requirement_ID)), 2)

    def test_undesigned_locations_and_missing_direct_lanes_are_not_enabled(self):
        demand = self.inputs['demand'].copy(); demand.loc[1, 'Region'] = 'MINDANAO'
        self.assert_blocked('OPENING_STATES_REQUIRED', demand=demand)
        opening = self.inputs['opening_inventory'].copy(); opening.loc[0, 'Hub_ID'] = 'ILOILO'
        self.assert_blocked('OPENING_REFERENCE', opening_inventory=opening)

    def test_bad_allocation_or_unapproved_mapping_does_not_reallocate_demand(self):
        for column, value, code in [('Allocation_Share', .7, 'MAPPING_CONSERVATION'),
                                    ('Mapping_Status', 'PENDING', 'MAPPING_APPROVAL'),
                                    ('Active_Flag', 'UNKNOWN', 'MAPPING_FLAGS')]:
            mapping = self.inputs['hub_region_map'].astype(object).copy(); mapping.loc[0, column] = value
            self.assert_blocked(code, hub_region_map=mapping)
        demand = self.inputs['demand']; duplicate = pd.concat([demand, demand.iloc[:1]], ignore_index=True)
        self.assert_blocked('DEMAND_KEYS', demand=duplicate)
        invalid = demand.copy(); invalid['Simulation_Eligible_Flag'] = False
        self.assert_blocked('DEMAND_ELIGIBILITY', demand=invalid)

    def test_inputs_are_copied_before_scheduling(self):
        originals = {name: frame.copy(deep=True) for name, frame in self.inputs.items()}
        simulation = self.make()
        for name, frame in self.inputs.items():
            assert_frame_equal(frame, originals[name])
        self.inputs['supplier_orders']['Quantity'] = 999.
        self.inputs['lanes']['Transport_Days'] = 999.
        result = simulation.run_isolated()
        self.assertEqual(result.inventory.Supplier_Received_Qty.sum(), 12.)
        self.assertEqual(set(result.events.Lead_Time_Days), {12.})

    def test_costing_and_recommendation_cannot_promote_incomplete_evidence(self):
        result = self.make().run_isolated()
        self.assertTrue(all(value == 'NOT_READY' for key, value in result.readiness.items()
                            if key.endswith('Status') and key != 'Topology_Status'))
        self.assertEqual(result.readiness['Topology_Status'], 'INACTIVE')
        self.assertTrue(result.cost_summary.Total_Logistics_Cost.isna().all())
        self.assertEqual(kpi.calculate_tlc(result.cost_summary).status, 'NOT_READY')
        self.assertEqual(kpi.calculate_resource_utilization(None).status, 'NOT_READY')
        no_kpis = pd.DataFrame(columns=['Scenario', 'KPI', 'Value', 'Unit', 'Status'])
        self.assertEqual(build_manuscript_recommendation(result.cost_summary, no_kpis).status, 'NOT_READY')
        with self.assertRaises(ValueError):
            costing.build_cost_summary(scenario=SCENARIO_ID, events=result.events,
                inventory_snapshot=result.inventory, product_master=self.inputs['product_master'],
                route_master=pd.DataFrame(), operating_cost_reference=pd.DataFrame(), assumption_register=pd.DataFrame())
        self.assertTrue(result.events.Cost_Layer.eq('SUPPLIER_INBOUND_TRANSPORT').all())
        self.assertTrue(result.events.Cost_Status.str.startswith('NOT_READY').all())

    def test_existing_engines_keep_original_scenarios_and_manila_first_transfers(self):
        # Small synthetic runs only. Exact before/after equality checks isolation.
        demand = self.inputs['demand'].copy()
        later = demand.copy(); later['Forecast_Week'] = (pd.to_datetime(later.Forecast_Week) + pd.Timedelta(days=70)).dt.strftime('%Y-%m-%d')
        demand = pd.concat([demand, later], ignore_index=True)
        arguments = dict(demand=demand, inventory_policy=policy_df(), hub_region_map=mapping_df(),
                         client_lead_time_rules=lead_rules(), random_seed=42)
        baseline = {scenario: MedTekSimulation(scenario=scenario, **arguments).run()
                    for scenario in ('CENTRALIZED', 'DECENTRALIZED')}
        existing_events = baseline['DECENTRALIZED'][0]
        transfers = existing_events[existing_events.Event_Type.eq('STOCK_TRANSFER_DISPATCH')]
        self.assertFalse(transfers.empty)
        self.assertTrue(transfers.Hub_ID.eq('MANILA').all())
        imports = existing_events[existing_events.Event_Type.eq('REPLENISHMENT_RECEIPT') & existing_events.Source.eq('SUPPLIER')]
        self.assertFalse(imports.empty)
        self.assertTrue(imports.Hub_ID.eq('MANILA').all())
        self.make().run_isolated()
        for scenario in baseline:
            after = MedTekSimulation(scenario=scenario, **arguments).run()
            for left, right in zip(baseline[scenario], after):
                assert_frame_equal(left, right)
        with self.assertRaises(SimulationInputError):
            MedTekSimulation(scenario=SCENARIO_ID, **arguments)


if __name__ == '__main__':
    unittest.main()
