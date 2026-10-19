"""Isolated accounting/coverage fixtures; no production readers or execution."""
from dataclasses import replace
import math
import unittest
import tempfile
from pathlib import Path

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError, build_direct_hub_requirements
from analytics.simulation.direct_supplier_hub_readiness import (
    ASSIGNMENT_COLUMNS, SUPPLY_BALANCE_COLUMNS, audit_demand_coverage, quantity_matches,
    validate_terminal_accounting, compare_terminal_scope, delivery_horizon_evidence,
)
from analytics.simulation.tests import test_direct_supplier_hub_fulfillment as fixtures
from analytics.simulation.tests import test_direct_supplier_hub_methodology as method_fixtures
from analytics.simulation.direct_supplier_hub_methodology import validate_methodology_pair
from analytics.simulation import kpi


class CoverageTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        self.fixture = fixture
        self.inputs = fixture.inputs
        self.policy = pd.DataFrame([dict(Scenario='DECENTRALIZED', Product_ID='P1', Hub_ID=hub,
            Required_Policy_Flag=True, Policy_Ready_Flag=True, Policy_Status='SYNTHETIC_READY')
            for hub in ['MANILA', 'CEBU']])

    def audit(self, **changes):
        args = dict(demand=self.inputs['demand'], hub_region_map=self.inputs['hub_region_map'], inventory_policy=self.policy)
        return audit_demand_coverage(**(args | changes))

    def split_tiny(self):
        demand = self.inputs['demand'].iloc[:1].copy()
        demand['Region'] = 'MINDANAO'; demand['Regional_Forecast_Qty'] = 1.4978328229720452e-9
        mapping = self.inputs['hub_region_map'].copy()
        mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .5143567783603802
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .4856432216396198
        return demand, mapping

    def test_every_source_row_reconciles_and_inputs_are_unchanged(self):
        before = self.inputs['demand'].copy(deep=True)
        evidence = self.audit()
        self.assertTrue(evidence.source_reconciliation.Conserved.all())
        self.assertEqual(math.fsum(evidence.allocations.Required_Qty), 12.)
        self.assertEqual(evidence.product_hubs.Allocation_Rows.sum(), 3)
        assert_frame_equal(before, self.inputs['demand'])
        self.assertEqual(evidence.status, 'NOT_READY')

    def test_tiny_splits_are_preserved_with_exact_float_products_and_blockers(self):
        demand, mapping = self.split_tiny()
        evidence = self.audit(demand=demand, hub_region_map=mapping)
        expected = [float(demand.iloc[0].Regional_Forecast_Qty) * share for share in [.5143567783603802, .4856432216396198]]
        self.assertEqual(evidence.allocations.Required_Qty.tolist(), expected)
        self.assertTrue(evidence.allocations.Required_Qty.between(0., 1e-9).all())
        self.assertTrue(evidence.allocations.Precision_Status.eq('BLOCKED_CUSTOMER_QUANTITY_TOLERANCE').all())
        self.assertTrue(evidence.source_reconciliation.Conserved.all())
        self.assertFalse(quantity_matches(expected[0], 0.))

    def test_full_engine_precision_block_is_preserved(self):
        self.inputs['demand']['Regional_Forecast_Qty'] = 5e-10
        self.fixture.replan()
        self.fixture.failed('DEMAND_PRECISION_UNSUPPORTED')

    def test_zero_rows_preserved_in_source_evidence_without_creating_demand(self):
        demand = self.inputs['demand'].copy(); demand.loc[0, 'Regional_Forecast_Qty'] = 0.
        evidence = self.audit(demand=demand)
        self.assertEqual(len(evidence.source_reconciliation), 3)
        self.assertEqual(len(evidence.allocations), 2)
        self.assertTrue(evidence.source_reconciliation.Conserved.all())

    def test_numerical_underflow_blocks_instead_of_creating_zero_allocation(self):
        demand, mapping = self.split_tiny(); demand['Regional_Forecast_Qty'] = 5e-324
        mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .1
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .9
        with self.assertRaisesRegex(DirectHubInputError, 'ALLOCATION_UNDERFLOW'):
            build_direct_hub_requirements(demand, mapping)

    def test_missing_policy_and_legacy_fallback_are_distinct_and_never_redirected(self):
        policy = self.policy.iloc[[0]].copy()
        evidence = self.audit(inventory_policy=policy)
        regional = evidence.allocations[evidence.allocations.Hub_ID.eq('CEBU')]
        self.assertTrue(regional.Stocking_Policy_Classification.eq('MISSING_POLICY_ROW').all())
        policy = self.policy.copy()
        policy.loc[policy.Hub_ID.eq('CEBU'), ['Required_Policy_Flag', 'Policy_Ready_Flag', 'Policy_Status']] = [False, False, 'MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE']
        evidence = self.audit(inventory_policy=policy)
        self.assertEqual(evidence.allocations.Hub_ID.tolist().count('CEBU'), 2)
        self.assertTrue(evidence.allocations.loc[evidence.allocations.Hub_ID.eq('CEBU'), 'Stocking_Policy_Classification'].eq('LEGACY_MANILA_FALLBACK_ONLY').all())

    def assignments(self):
        return pd.DataFrame([dict(Product_ID='P1', Hub_ID=hub, Fulfillment_Mode=mode,
            Evidence_Source='TEST_ONLY', Approval_Status='APPROVED',
            Client_Approval_Reference='TEST_CLIENT', Adviser_Approval_Reference='TEST_ADVISER')
            for hub, mode in [('MANILA', 'MANILA_SERVED'), ('CEBU', 'SUPPLIER_DIRECT')]])

    def test_approvals_distinguished_without_claiming_lane_eligibility(self):
        evidence = self.audit(assignments=self.assignments())
        self.assertEqual(set(evidence.allocations.Assignment_Status), {
            'APPROVED_MANILA_SERVED', 'APPROVED_DIRECT_ASSIGNMENT_LANE_VALIDATION_STILL_REQUIRED'})
        self.assertTrue(evidence.allocations.Execution_Coverage_Status.str.startswith('NOT_READY').all())

    def test_unapproved_assignments_and_regional_manila_redirection_stay_blocked(self):
        for field in ['Approval_Status', 'Evidence_Source', 'Client_Approval_Reference', 'Adviser_Approval_Reference']:
            assignments = self.assignments(); assignments[field] = ''
            self.assertTrue(self.audit(assignments=assignments).allocations.Assignment_Status.eq('UNAPPROVED_ASSIGNMENT').all())
        assignments = self.assignments(); assignments['Fulfillment_Mode'] = 'MANILA_SERVED'
        evidence = self.audit(assignments=assignments)
        self.assertTrue(evidence.allocations.loc[evidence.allocations.Hub_ID.eq('CEBU'), 'Assignment_Status'].eq('BLOCKED_REDIRECTION_REQUIRES_APPROVED_MAPPING').all())

    def test_duplicate_and_unknown_assignment_references_block(self):
        assignments = self.assignments()
        for frame in [pd.concat([assignments, assignments.iloc[:1]]), assignments.assign(Product_ID='UNKNOWN')]:
            with self.assertRaises(DirectHubInputError):
                self.audit(assignments=frame)
        with self.assertRaisesRegex(DirectHubInputError, 'STOCKING_POLICY_KEYS'):
            self.audit(inventory_policy=pd.concat([self.policy, self.policy.iloc[:1]]))


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.orders = pd.DataFrame([dict(Order_ID='A', Product_ID='P', Hub_ID='CEBU', Demand_Qty=10., Released_Qty=6., Delivered_Qty=4., Backorder_Qty=4., In_Transit_Qty=2.)])
        self.inventory = pd.DataFrame([dict(Product_ID='P', Hub_ID='CEBU', Opening_Qty=2., Supplier_Received_Qty=5.,
            Transfer_In_Qty=0., Transfer_Out_Qty=0., Customer_Released_Qty=6., Final_On_Hand=1., Final_Backorders=4., Final_On_Order=3., Final_Transfer_On_Order=0.)])
        self.supply = pd.DataFrame([dict(Supplier_Order_ID='S', Product_ID='P', Hub_ID='CEBU', Ordered_Qty=8., Received_Qty=5., Outstanding_Qty=3.)])

    def validate(self, **changes):
        return validate_terminal_accounting(**(dict(orders=self.orders, inventory=self.inventory, supply=self.supply,
            horizon_days=7., observed_day=7., boundary='EXCLUSIVE', opening_transfer_in_transit_qty=0., transfer_in_transit_qty=0.) | changes))

    def test_incomplete_orders_backorders_supply_and_intransit_are_valid_outcomes(self):
        result = self.validate()
        self.assertEqual(result.status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertEqual(result.summary['Fully_Delivered_Order_Count'], 0)
        self.assertEqual(result.summary['Backorder_Qty'], 4.)
        self.assertEqual(result.summary['Outstanding_Supply_Qty'], 3.)
        self.assertEqual(result.summary['In_Transit_Qty'], 2.)
        for key in ['Operational_Status', 'TLC_Status', 'Resource_Utilization_Status', 'Final_Recommendation_Status']:
            self.assertEqual(result.summary[key], 'NOT_READY')

    def test_each_conservation_equation_and_cross_ledger_link_detects_loss(self):
        for argument, frame, field in [('orders', self.orders, 'Demand_Qty'), ('orders', self.orders, 'Delivered_Qty'),
            ('inventory', self.inventory, 'Final_On_Hand'), ('inventory', self.inventory, 'Final_Backorders'),
            ('inventory', self.inventory, 'Final_On_Order'), ('supply', self.supply, 'Ordered_Qty')]:
            changed = frame.copy(); changed[field] += 1.
            self.assertEqual(self.validate(**{argument: changed}).status, 'NOT_READY')

    def test_no_absolute_tolerance_can_erase_an_entire_small_demand(self):
        orders = self.orders.copy(); orders[['Demand_Qty', 'Released_Qty', 'Delivered_Qty', 'Backorder_Qty', 'In_Transit_Qty']] = [5e-10, 0., 0., 0., 0.]
        self.assertEqual(self.validate(orders=orders).status, 'NOT_READY')

    def test_missing_negative_nan_and_duplicate_balances_block(self):
        for value in [None, -1., float('nan'), float('inf'), True]:
            orders = self.orders.astype(object).copy(); orders.loc[0, 'Backorder_Qty'] = value
            with self.assertRaises(DirectHubInputError):
                self.validate(orders=orders)
        with self.assertRaises(DirectHubInputError):
            self.validate(orders=self.orders.drop(columns='In_Transit_Qty'))
        with self.assertRaises(DirectHubInputError):
            self.validate(supply=pd.concat([self.supply, self.supply]))

    def test_no_inbound_requires_explicit_empty_supply_schema_and_zero_balances(self):
        inventory = self.inventory.copy(); inventory[['Opening_Qty', 'Supplier_Received_Qty', 'Final_On_Order']] = [7., 0., 0.]
        self.assertEqual(self.validate(inventory=inventory, supply=pd.DataFrame(columns=SUPPLY_BALANCE_COLUMNS)).status, 'RECONCILED_ISOLATED_ACCOUNTING_ONLY')

    def test_scope_requires_same_workload_horizon_boundary_and_observation(self):
        left = self.validate()
        self.assertTrue(compare_terminal_scope(left, self.validate()))
        for change in [dict(horizon_days=8.), dict(observed_day=8.), dict(boundary='INCLUSIVE'),
                       dict(orders=self.orders.assign(Order_ID='DIFFERENT'))]:
            self.assertFalse(compare_terminal_scope(left, self.validate(**change)))
        with self.assertRaises(DirectHubInputError):
            self.validate(boundary=None)

    def test_horizon_partition_keeps_boundary_and_post_horizon_deliveries(self):
        events = pd.DataFrame([dict(Event_Type='DELIVERY_COMPLETED', Order_ID='A', Simulation_Day=day, Quantity=1.) for day in [6., 7., 8.]])
        before = events.copy(deep=True)
        result = delivery_horizon_evidence(events, horizon_days=7.)
        self.assertEqual(result.Reporting_Position.tolist(), ['BEFORE_HORIZON', 'AT_HORIZON', 'AFTER_HORIZON'])
        self.assertEqual(result.Quantity.sum(), 3.)
        assert_frame_equal(before, events)

    def test_wrong_destination_cannot_hide_behind_global_totals(self):
        orders = self.orders.assign(Hub_ID='MANILA')
        with self.assertRaisesRegex(DirectHubInputError, 'TERMINAL_STATE_REFERENCES'):
            self.validate(orders=orders)
        other = self.inventory.assign(Hub_ID='MANILA', Opening_Qty=0., Supplier_Received_Qty=0.,
            Customer_Released_Qty=0., Final_On_Hand=0., Final_Backorders=0., Final_On_Order=0.)
        inventory = pd.concat([self.inventory, other], ignore_index=True)
        self.assertEqual(self.validate(orders=orders, inventory=inventory).status, 'NOT_READY')

    def test_transfer_pipeline_requires_explicit_conservation(self):
        inventory = self.inventory.copy()
        inventory['Transfer_Out_Qty'] = .5
        inventory['Final_On_Hand'] = .5
        self.assertEqual(self.validate(inventory=inventory).status, 'NOT_READY')
        self.assertEqual(self.validate(inventory=inventory, transfer_in_transit_qty=.5).status,
                         'RECONCILED_ISOLATED_ACCOUNTING_ONLY')

    def test_post_horizon_observation_is_exposed_not_silently_capped(self):
        self.assertTrue(self.validate(observed_day=20.).summary['Post_Horizon_Observation'])

    def test_kpi_denominators_preserved_for_unfinished_and_post_horizon_orders(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        result = fixture.make().run_isolated()
        events = result.events.copy()
        events = events[~(events.Event_Type.eq('DELIVERY_COMPLETED') & events.Hub_ID.eq('CEBU'))]
        logical = kpi._logical_customer_orders(events)
        self.assertEqual(len(logical), 3)
        self.assertEqual(logical.In_Full_Flag.sum(), 1)
        self.assertAlmostEqual(kpi.calculate_otif(events).value, 100./3.)
        self.assertEqual(kpi.calculate_lead_time(events).value, 1.)
        self.assertTrue(delivery_horizon_evidence(result.events, horizon_days=14.).Reporting_Position.eq('AFTER_HORIZON').any())

    def test_empty_customer_history_is_a_comparison_blocker_not_a_crash(self):
        fixture = method_fixtures.DirectHubMethodologyTests(); fixture.setUp()
        direct = fixture.make().run_isolated()
        report = validate_methodology_pair(fixture.central(), replace(direct, events=direct.events.iloc[:0]),
                                          comparison_policy=fixture.comparison)
        self.assertEqual(report.status, 'NOT_READY')
        self.assertEqual(report.report.set_index('Check_ID').loc['UNMET_ORDER_TREATMENT', 'Status'], 'FAIL')

    def test_methodology_no_longer_auto_passes_unfinished_orders(self):
        fixture = method_fixtures.DirectHubMethodologyTests(); fixture.setUp()
        central = fixture.central(); direct = fixture.make().run_isolated()
        events = direct.events[~direct.events.Event_Type.eq('DELIVERY_COMPLETED')]
        report = validate_methodology_pair(central, replace(direct, events=events), comparison_policy=fixture.comparison)
        self.assertEqual(report.report.set_index('Check_ID').loc['UNMET_ORDER_TREATMENT', 'Status'], 'FAIL')
        self.assertEqual(report.status, 'NOT_READY')



class EvidenceWriterTests(unittest.TestCase):
    def write_inputs(self, root):
        fixture = CoverageTests(); fixture.setUp()
        frames = {
            'SIM_DEMAND_INPUT.csv': fixture.inputs['demand'],
            'SIM_HUB_REGION_MAP.csv': fixture.inputs['hub_region_map'],
            'SIM_INVENTORY_POLICY.csv': fixture.policy,
            'SIM_SATELLITE_PRODUCT_POLICY.csv': pd.DataFrame([dict(Product_ID='P1',
                Product_Subcategory_2025='TEST_ONLY', Active_Sales_Months_2025=12,
                Fast_Moving_Flag=True, Satellite_Eligible_Flag=True, Eligibility_Source='TEST_ONLY',
                Eligibility_Status='SATELLITE_STOCKED', Fast_Moving_Min_Active_Months=9)])}
        root.mkdir()
        for name, frame in frames.items():
            frame.to_csv(root / name, index=False)
        return {name: (root / name).read_bytes() for name in frames}

    def test_writer_conserves_fixture_demand_and_never_changes_input_bytes(self):
        from analytics.simulation.demand_coverage_audit import write_coverage_evidence
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); inputs = root / 'inputs'
            before = self.write_inputs(inputs)
            summary = write_coverage_evidence(inputs, root / 'evidence')
            self.assertEqual(summary['Eligible_Source_Rows'], 3)
            self.assertEqual(summary['Hub_Allocation_Rows'], 3)
            self.assertTrue(summary['Per_Source_Conservation'])
            for name, content in before.items():
                self.assertEqual(content, (inputs / name).read_bytes())

    def test_writer_refuses_existing_evidence_or_input_descendants(self):
        from analytics.simulation.demand_coverage_audit import write_coverage_evidence
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); inputs = root / 'inputs'; self.write_inputs(inputs)
            evidence = root / 'existing'; evidence.mkdir()
            marker = evidence / 'marker.txt'; marker.write_text('KEEP')
            with self.assertRaises(FileExistsError):
                write_coverage_evidence(inputs, evidence)
            self.assertEqual(marker.read_text(), 'KEEP')
            with self.assertRaises(ValueError):
                write_coverage_evidence(inputs, inputs / 'new-child')
            self.assertFalse((inputs / 'new-child').exists())

    def test_writer_rejects_repository_production_data_tree(self):
        from analytics.simulation.demand_coverage_audit import write_coverage_evidence
        with tempfile.TemporaryDirectory() as directory:
            inputs = Path(directory) / 'inputs'; self.write_inputs(inputs)
            backend = Path(__file__).resolve().parents[3]
            target = backend / 'data' / 'PHASE_2EA_MUST_NOT_CREATE'
            self.assertFalse(target.exists())
            with self.assertRaises(ValueError):
                write_coverage_evidence(inputs, target)
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
