"""All amounts, shipment manifests and approvals are synthetic test fixtures."""
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_inbound_costing import (
    MANIFEST_COLUMNS, RULE_COLUMNS, SHIPMENT_COLUMNS, build_direct_supplier_inbound_cost,
)
from analytics.simulation.direct_supplier_hub_engine import DirectSupplierHubReplenishment
from analytics.simulation.tests import test_direct_supplier_hub_engine as fixtures
from analytics.simulation import kpi
from analytics.simulation.recommendation import build_manuscript_recommendation


class DirectSupplierInboundCostTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DirectSupplierHubEngineTests(); fixture.setUp()
        self.supplier_inputs = fixture.inputs
        self.events = DirectSupplierHubReplenishment(**self.supplier_inputs).run_isolated().events
        receipts = self.events[self.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.shipments = pd.DataFrame([dict(Shipment_ID=f'TEST_SHIP_{index}', Lane_ID=row.Lane_ID,
            Supplier_ID=row.Supplier_ID, Supplier_Origin_ID=row.Supplier_Origin_ID, Receiving_Hub=row.Hub_ID,
            Transport_Mode=row.Transport_Mode, Receipt_Day=row.Simulation_Day, Freight_Charge_Reference=f'TEST_CHARGE_{index}',
            Manifest_Evidence_Source='TEST_ONLY_MANIFEST', Approval_Status='APPROVED',
            Approval_Reference='TEST_ONLY_APPROVAL', Approved_By='TEST_ONLY_APPROVER') for index, row in enumerate(receipts.itertuples())])
        self.lines = pd.DataFrame([dict(Shipment_ID=f'TEST_SHIP_{index}', Supplier_Order_ID=row.Supplier_Order_ID, Quantity=row.Quantity)
                                  for index, row in enumerate(receipts.itertuples())])
        self.rules = pd.DataFrame([dict(Lane_ID=row.Lane_ID, Freight_Calculation_Rule='FLAT_PER_SHIPMENT',
            Boundary_Cost_Calculation_Rule='FIXED_PER_SHIPMENT', Shipment_Count_Basis='EXPLICIT_MANIFEST_SHIPMENTS',
            Cost_Source_Type='APPROVED_SUPPLIER_QUOTE', Evidence_Source='TEST_ONLY_SUPPLIER_QUOTE', Tax_Boundary='SEPARATE',
            Lane_Rate_Evidence_Source=row.Evidence_Source, Component_Currency='PHP',
            Tax_Cost=7., Tax_Evidence='TEST_ONLY_TAX_RULE', Product_Cost_Included_Components_JSON='[]',
            Landed_Cost_Review_Status='APPROVED_NO_OVERLAP', Landed_Cost_Review_Reference=row.Landed_Cost_Overlap_Review_Reference,
            Approval_Status='APPROVED', Approval_Reference='TEST_ONLY_APPROVAL', Approved_By='TEST_ONLY_APPROVER')
            for row in self.supplier_inputs['lanes'].itertuples()])

    def build(self, **changes):
        inputs = {field: self.supplier_inputs[field] for field in ['config', 'lanes', 'supplier_origins',
            'product_master', 'product_groups', 'assumption_register']}
        inputs.update(events=self.events, shipments=self.shipments, manifest_lines=self.lines, costing_rules=self.rules)
        return build_direct_supplier_inbound_cost(**(inputs | changes))

    def blocked(self, code, **changes):
        result = self.build(**changes)
        self.assertEqual(result.status, 'NOT_READY')
        self.assertIsNone(result.amount_php)
        self.assertTrue(result.detail.empty)
        self.assertIn(code, set(result.report.Check_ID), result.report.to_string())
        self.assertTrue(result.summary.TLC_Status.eq('NOT_READY').all())

    def test_explicit_flat_shipments_produce_only_an_isolated_estimate(self):
        result = self.build()
        self.assertEqual(result.status, 'VALIDATED_ISOLATED_INBOUND_ESTIMATE', result.report.to_string())
        self.assertEqual(result.amount_php, 441.)  # 3 * synthetic (123 + 8 + 9 + 7)
        self.assertTrue(result.detail.Cost_Layer.eq('SUPPLIER_INBOUND_TRANSPORT').all())
        self.assertTrue(result.summary.Total_Logistics_Cost.isna().all())
        self.assertEqual(kpi.calculate_tlc(result.summary).status, 'NOT_READY')
        self.assertEqual(kpi.calculate_resource_utilization(None).status, 'NOT_READY')
        self.assertEqual(build_manuscript_recommendation(result.summary,
            pd.DataFrame(columns=['Scenario', 'KPI', 'Value', 'Unit', 'Status'])).status, 'NOT_READY')

    def test_consolidated_orders_are_charged_once_per_supplied_shipment(self):
        orders = self.supplier_inputs['supplier_orders'].copy()
        orders.loc[orders.Lane_ID.eq('L_TEST_CEBU'), 'Order_Day'] = 1.
        self.events = DirectSupplierHubReplenishment(**(self.supplier_inputs | {'supplier_orders': orders})).run_isolated().events
        cebu = self.shipments.Receiving_Hub.eq('CEBU')
        ids = self.shipments.loc[cebu, 'Shipment_ID'].tolist()
        self.shipments.loc[cebu, 'Receipt_Day'] = 13.
        self.shipments = self.shipments[self.shipments.Shipment_ID.ne(ids[1])].copy()
        self.lines.loc[self.lines.Shipment_ID.eq(ids[1]), 'Shipment_ID'] = ids[0]
        result = self.build()
        self.assertEqual(result.amount_php, 294., result.report.to_string())
        self.assertEqual(len(result.detail), 2)

    def test_split_physical_shipments_need_distinct_charges_and_conserve_quantity(self):
        shipment = self.shipments.iloc[:1].assign(Shipment_ID='TEST_SPLIT', Freight_Charge_Reference='TEST_SPLIT_CHARGE')
        split = self.lines.iloc[:1].assign(Shipment_ID='TEST_SPLIT', Quantity=1.)
        self.lines.loc[0, 'Quantity'] -= 1.
        result = self.build(shipments=pd.concat([self.shipments, shipment], ignore_index=True),
                            manifest_lines=pd.concat([self.lines, split], ignore_index=True))
        self.assertEqual(result.amount_php, 588., result.report.to_string())

    def test_duplicate_headers_charges_and_manifest_lines_block(self):
        self.blocked('SHIPMENTS_KEYS', shipments=pd.concat([self.shipments, self.shipments.iloc[:1]], ignore_index=True))
        duplicate = self.shipments.copy(); duplicate.loc[1, 'Freight_Charge_Reference'] = duplicate.loc[0, 'Freight_Charge_Reference']
        self.blocked('FREIGHT_CHARGES_KEYS', shipments=duplicate)
        self.blocked('MANIFEST_KEYS', manifest_lines=pd.concat([self.lines, self.lines.iloc[:1]], ignore_index=True))

    def test_order_counts_are_never_assumed_to_be_shipment_counts(self):
        self.blocked('MANIFEST_REQUIRED', shipments=pd.DataFrame(columns=SHIPMENT_COLUMNS), manifest_lines=pd.DataFrame(columns=MANIFEST_COLUMNS))
        rules = self.rules.copy(); rules['Shipment_Count_Basis'] = 'ONE_PER_FORECAST_ORDER'
        self.blocked('UNSUPPORTED_COST_RULE', costing_rules=rules)

    def test_missing_columns_are_explicit_blockers(self):
        for field in SHIPMENT_COLUMNS:
            self.blocked('SHIPMENTS_COLUMNS', shipments=self.shipments.drop(columns=field))
        for field in MANIFEST_COLUMNS:
            self.blocked('MANIFEST_COLUMNS', manifest_lines=self.lines.drop(columns=field))
        for field in RULE_COLUMNS:
            self.blocked('COST_RULES_COLUMNS', costing_rules=self.rules.drop(columns=field))

    def test_missing_rate_does_not_become_zero_or_a_transfer_rate(self):
        lanes = self.supplier_inputs['lanes'].astype(object).copy(); lanes.loc[0, 'Freight_Rate'] = None
        self.blocked('LANE:L_TEST_MANILA:FREIGHT_RATE', lanes=lanes)
        lanes = self.supplier_inputs['lanes'].copy(); lanes.loc[0, 'Cost_Reference_Class'] = 'TRANSFER_REPLENISHMENT'
        self.blocked('LANE:L_TEST_MANILA:SUPPLIER_FREIGHT_EVIDENCE', lanes=lanes)

    def test_missing_or_unapproved_cost_and_shipment_references_block(self):
        for field in ['Approval_Status', 'Approval_Reference', 'Approved_By']:
            rules = self.rules.copy(); rules.loc[0, field] = ''
            self.blocked('COST_RULE_APPROVAL', costing_rules=rules)
            shipments = self.shipments.copy(); shipments.loc[0, field] = ''
            self.blocked('SHIPMENT_APPROVAL', shipments=shipments)
        for value in ['STOCK_TRANSFER_HISTORY', 'INBOUND_COST_REFERENCE.csv', '3PL_ROUTE_COST_REFERENCE.csv']:
            rules = self.rules.copy(); rules['Evidence_Source'] = value
            self.blocked('SUPPLIER_COST_SOURCE', costing_rules=rules)

    def test_foreign_currency_weight_tiers_and_percentage_methods_block(self):
        lanes = self.supplier_inputs['lanes'].copy(); lanes['Freight_Currency'] = 'USD'
        self.blocked('UNSUPPORTED_CURRENCY', lanes=lanes)
        rules = self.rules.copy(); rules['Component_Currency'] = 'USD'
        self.blocked('COMPONENT_CURRENCY', costing_rules=rules)
        rules = self.rules.copy(); rules['Lane_Rate_Evidence_Source'] = 'UNRELATED_QUOTE'
        self.blocked('LANE_RATE_EVIDENCE', costing_rules=rules)
        lanes = self.supplier_inputs['lanes'].copy(); lanes['Freight_Rate_Unit'] = 'PER_KG'
        self.blocked('UNSUPPORTED_COST_RULE', lanes=lanes)
        for field, value in [('Freight_Calculation_Rule', 'WEIGHT_TIERS'), ('Boundary_Cost_Calculation_Rule', 'PERCENT_OF_VALUE')]:
            rules = self.rules.copy(); rules[field] = value
            self.blocked('UNSUPPORTED_COST_RULE', costing_rules=rules)

    def test_landed_cost_overlap_requires_matching_review_and_component_boundaries(self):
        for field in ['Landed_Cost_Review_Status', 'Landed_Cost_Review_Reference']:
            rules = self.rules.copy(); rules[field] = 'PENDING'
            self.blocked('LANDED_COST_REVIEW', costing_rules=rules)
        for included in ['["FREIGHT"]', '["DUTIES"]', '["TAX"]']:
            rules = self.rules.copy(); rules['Product_Cost_Included_Components_JSON'] = included
            self.blocked('LANDED_COST_DOUBLE_COUNTING', costing_rules=rules)

    def test_explicit_included_product_cost_is_not_charged_again(self):
        lanes = self.supplier_inputs['lanes'].astype(object).copy()
        lanes['Duties_Boundary'] = 'INCLUDED_IN_PRODUCT_COST'; lanes['Duties_Cost'] = None
        rules = self.rules.copy(); rules['Product_Cost_Included_Components_JSON'] = '["DUTIES"]'
        result = self.build(lanes=lanes, costing_rules=rules)
        self.assertEqual(result.amount_php, 417., result.report.to_string())
        self.assertTrue(result.detail.DUTIES_Cost_PHP.eq(0).all())

    def test_taxes_and_receiving_cannot_be_missing_or_duplicated(self):
        for value in [None, -1., float('inf')]:
            rules = self.rules.astype(object).copy(); rules['Tax_Cost'] = value
            self.blocked('SEPARATE_COMPONENT_COST', costing_rules=rules)
        rules = self.rules.copy(); rules['Tax_Evidence'] = ''
        self.blocked('COST_BOUNDARY_EVIDENCE', costing_rules=rules)
        rules = self.rules.copy(); rules['Tax_Boundary'] = 'INCLUDED_IN_FREIGHT'
        self.blocked('DUPLICATE_INCLUDED_COST', costing_rules=rules)

    def test_manifest_unknown_order_or_quantity_mismatch_blocks(self):
        for field, value, code in [('Supplier_Order_ID', 'UNKNOWN', 'MANIFEST_ORDER_REFERENCES'),
                                   ('Shipment_ID', 'UNKNOWN', 'MANIFEST_SHIPMENT_REFERENCES'),
                                   ('Quantity', 99., 'MANIFEST_QUANTITY_CONSERVATION')]:
            lines = self.lines.copy(); lines.loc[0, field] = value
            self.blocked(code, manifest_lines=lines)

    def test_supplier_and_shipment_origin_destination_and_timing_must_agree(self):
        for field, value, code in [('Receiving_Hub', 'CEBU', 'SHIPMENT_LANE_IDENTITY'),
                                   ('Supplier_Origin_ID', 'UNKNOWN', 'SHIPMENT_LANE_IDENTITY'),
                                   ('Receipt_Day', 99., 'SHIPMENT_RECEIPT_IDENTITY')]:
            shipments = self.shipments.copy(); shipments.loc[0, field] = value
            self.blocked(code, shipments=shipments)
        events = self.events.copy(); events.loc[events.Event_Type.eq('REPLENISHMENT_RECEIPT'), 'Simulation_Day'] += 1
        self.blocked('RECEIPT_TIME_MATCH', events=events)
        events = self.events.copy(); events['Movement_Class'] = 'MANILA_TO_SATELLITE'
        self.blocked('SUPPLIER_LANE_ELIGIBILITY', events=events)

    def test_duplicate_receipts_or_absent_events_do_not_create_charges(self):
        self.blocked('SUPPLIER_EVENTS_KEYS', events=pd.concat([self.events, self.events.iloc[:1]], ignore_index=True))
        self.blocked('INBOUND_EVENTS_REQUIRED', events=self.events.iloc[:0])

    def test_costing_never_changes_supplied_evidence_or_results(self):
        frames = [self.events, self.shipments, self.lines, self.rules, self.supplier_inputs['lanes']]
        before = [frame.copy(deep=True) for frame in frames]
        self.build()
        for actual, expected in zip(frames, before):
            assert_frame_equal(actual, expected)
