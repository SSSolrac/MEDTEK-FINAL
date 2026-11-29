"""Capstone scope regression: synthetic inputs, no production runs/writes."""
import json
import unittest
from unittest.mock import patch

import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pandas.testing import assert_frame_equal

from analytics.simulation.capstone_scenario import (
    SCOPE_REFERENCE, SERVING_ASSUMPTION, capstone_config, build_served_requirements,
    SERVICE_LANE_COLUMNS, validate_service_lanes,
)
from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError, ORDER_COLUMNS
from analytics.simulation.direct_supplier_hub_contract import validate_direct_supplier_hub_contract
from analytics.simulation.tests import test_direct_supplier_hub_fulfillment as fixtures
from analytics.simulation.tests.current_fixtures import policy_df, lead_rules
from services.capstone_simulation import evaluate_capstone, compare_capstone
from api.routes.simulation import router


class CapstoneTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        self.tables = {name: frame.copy(deep=True) for name, frame in fixture.inputs.items()
                       if name not in ['fulfillment_policy', 'customer_routes']}
        self.tables['config'] = capstone_config(['MANILA', 'CEBU'])
        self.tables['serving_policy'] = policy_df()
        self.tables['client_lead_time_rules'] = lead_rules()
        self.tables['lanes'] = self.tables['lanes'][list(SERVICE_LANE_COLUMNS)].copy()
        self.tables['lanes']['Approval_Status'] = 'CLIENT_PROVIDED'
        self.tables['execution_evidence'] = self.tables['execution_evidence'][[
            'Plan_Evidence_Source', 'Opening_Evidence_Source', 'Coverage_Evidence_Source', 'Approval_Scope_Reference']]

    def replan(self):
        requirements, trace = build_served_requirements(self.tables['demand'], self.tables['hub_region_map'], self.tables['serving_policy'])
        self.tables['supplier_orders'] = pd.DataFrame([dict(Supplier_Order_ID=f'TEST_PO_{index}',
            Requirement_ID=row.Requirement_ID, Lane_ID=f'L_TEST_{row.Receiving_Hub}',
            Quantity=row.Required_Qty, Order_Day=float(index)) for index, row in enumerate(requirements.itertuples())], columns=ORDER_COLUMNS)
        self.tables['opening_coverage'] = pd.DataFrame([dict(Requirement_ID=row.Requirement_ID, Opening_Coverage_Qty=0.)
            for row in requirements.itertuples()])
        return requirements, trace

    def fallback(self, hubs):
        policy = self.tables['serving_policy']
        mask = policy.Scenario.eq('DECENTRALIZED') & policy.Hub_ID.isin(hubs)
        policy.loc[mask, ['Required_Policy_Flag', 'Policy_Ready_Flag', 'Satellite_Eligible_Flag']] = False
        policy.loc[mask, 'Policy_Status'] = 'MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE'

    def test_established_topology_runs_without_invented_approval_or_freight(self):
        before = {key: frame.copy(deep=True) for key, frame in self.tables.items()}
        result = evaluate_capstone(self.tables, random_seed=73)
        receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.assertEqual(receipts.loc[receipts.Hub_ID.eq('CEBU'), 'Quantity'].sum(), 8.)
        self.assertEqual(result.events.loc[result.events.Event_Type.eq('DELIVERY_COMPLETED'), 'Quantity'].sum(), 12.)
        self.assertEqual(result.inventory.set_index('Hub_ID').loc['MANILA', 'Final_On_Hand'], 5.)
        self.assertTrue(result.cost_summary.Total_Logistics_Cost.isna().all())
        for key in ['TLC_Status', 'Resource_Utilization_Status', 'Final_Recommendation_Status']:
            self.assertEqual(result.readiness[key], 'NOT_READY')
        for name, frame in before.items():
            assert_frame_equal(frame, self.tables[name])

    def test_documented_nonstocked_products_serve_from_manila_with_trace(self):
        self.fallback(['CEBU'])
        requirements, trace = self.replan()
        self.assertTrue(requirements.Receiving_Hub.eq('MANILA').all())
        result = evaluate_capstone(self.tables, random_seed=73)
        arrivals = result.events[result.events.Event_Type.eq('DEMAND_ARRIVAL')]
        regional = arrivals[arrivals.Region.eq('NORTH VISAYAS')]
        self.assertTrue(regional.Hub_ID.eq('MANILA').all())
        self.assertTrue(regional.Serving_Assumption_ID.eq(SERVING_ASSUMPTION).all())
        self.assertTrue(regional.Original_Allocations_JSON.str.contains('CEBU').all())
        self.assertEqual(trace.Required_Qty.sum(), 12.)

    def test_split_fallback_consolidates_only_same_logical_destination(self):
        demand = self.tables['demand'].iloc[:1].copy()
        demand['Region'] = 'MINDANAO'; demand['Regional_Forecast_Qty'] = 1.4978328229720452e-9
        mapping = self.tables['hub_region_map']
        mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .5143567783603802
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .4856432216396198
        self.tables['demand'] = demand
        self.fallback(['CDO', 'DAVAO'])
        requirements, trace = self.replan()
        self.assertEqual(len(trace), 2)
        self.assertEqual(len(requirements), 1)
        self.assertEqual(requirements.iloc[0].Receiving_Hub, 'MANILA')
        self.assertAlmostEqual(requirements.iloc[0].Required_Qty / float(demand.iloc[0].Regional_Forecast_Qty), 1.)
        self.assertEqual(requirements.iloc[0].Allocation_Share, 1.)
        self.assertEqual(len(json.loads(requirements.iloc[0].Original_Allocations_JSON)), 2)
        self.assertTrue(trace.Original_Allocation_Share.gt(0).all())

    def test_missing_or_contradictory_stocking_policy_still_blocks(self):
        for field, value in [('Policy_Status', 'UNRESOLVED'), ('Policy_Source', '')]:
            policy = self.tables['serving_policy'].copy()
            self.fallback(['CEBU']); policy = self.tables['serving_policy'].copy()
            policy.loc[policy.Hub_ID.eq('CEBU'), field] = value
            with self.assertRaisesRegex(DirectHubInputError, 'SERVING_POLICY_UNSUPPORTED'):
                build_served_requirements(self.tables['demand'], self.tables['hub_region_map'], policy)
        policy = self.tables['serving_policy']; policy = policy[policy.Hub_ID.ne('CEBU')]
        with self.assertRaisesRegex(DirectHubInputError, 'SERVING_POLICY_MISSING'):
            build_served_requirements(self.tables['demand'], self.tables['hub_region_map'], policy)

    def test_missing_direct_time_and_transfer_substitution_are_specific_blockers(self):
        for field, value in [('Transport_Days', None), ('Customs_Days', None), ('Evidence_Source', 'STOCK_TRANSFER_REFERENCE')]:
            lanes = self.tables['lanes'].copy(); lanes.loc[1, field] = value
            tables = self.tables | {'lanes': lanes}
            with self.assertRaises(DirectHubInputError) as error:
                evaluate_capstone(tables, random_seed=73)
            self.assertTrue(any('SERVICE_LANE:' in code for code in error.exception.report.Check_ID))

    def test_documented_total_time_does_not_invent_zero_components(self):
        lanes = self.tables['lanes'].copy()
        fields = ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']
        lanes['Total_Inbound_Lead_Time_Days'] = lanes[fields].sum(axis=1)
        lanes['Lead_Time_Boundary'] = 'PROCESSING_TRANSPORT_CUSTOMS_TOTAL'
        lanes.loc[lanes.Receiving_Hub.eq('MANILA'), 'Transport_Mode'] = 'IMPORT'
        lanes = lanes.drop(columns=fields)
        result = evaluate_capstone(self.tables | {'lanes': lanes}, random_seed=73)
        receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.assertTrue(receipts.Lead_Time_Days.eq(12.).all())
        self.assertTrue(receipts.Supplier_Processing_Days.isna().all())
        self.assertTrue(receipts.Customs_Days.isna().all())

    def test_missing_freight_passes_service_but_not_strict_cost_contract(self):
        result = validate_service_lanes(self.tables['config'], self.tables['lanes'],
            supplier_origins=self.tables['supplier_origins'], product_master=self.tables['product_master'],
            product_groups=self.tables['product_groups'])
        self.assertEqual(result.contract_status, 'COMPLETE')
        strict = validate_direct_supplier_hub_contract(self.tables['config'], self.tables['lanes'],
            supplier_origins=self.tables['supplier_origins'], product_master=self.tables['product_master'])
        self.assertEqual(strict.contract_status, 'NOT_READY')
        self.assertTrue(strict.report.Status.eq('FAIL').any())

    def test_strict_cost_contract_reuses_scope_but_still_requires_lane_cost_approval(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        inputs = fixture.inputs
        args = {key: inputs[key] for key in ['lanes', 'supplier_origins', 'product_master', 'product_groups', 'assumption_register']}
        strict = validate_direct_supplier_hub_contract(self.tables['config'], **args)
        self.assertEqual(strict.contract_status, 'COMPLETE', strict.report.to_string())
        lanes = args['lanes'].copy(); lanes['Approval_Status'] = 'PENDING'
        blocked = validate_direct_supplier_hub_contract(self.tables['config'], **(args | {'lanes': lanes}))
        self.assertEqual(blocked.contract_status, 'NOT_READY')
        self.assertTrue(any('APPROVAL' in code for code in blocked.report.loc[blocked.report.Status.eq('FAIL'), 'Check_ID']))

    def test_retained_fifo_shortages_run_without_fabricated_supplier_orders(self):
        self.tables['supplier_orders'] = pd.DataFrame(columns=ORDER_COLUMNS)
        result = evaluate_capstone(self.tables, random_seed=73)
        self.assertEqual(result.inventory.Final_Backorders.sum(), 7.)
        self.assertEqual(result.inventory.Customer_Released_Qty.sum(), 5.)
        self.assertFalse(result.events.Event_Type.str.startswith('REPLENISHMENT').any())
        self.assertEqual(result.events.loc[result.events.Event_Type.eq('DEMAND_ARRIVAL'), 'Quantity'].sum(), 12.)

    def test_pair_reuses_policy_basis_without_fabricating_adviser_signatures(self):
        result = compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(result['Comparison_Status'], 'ALIGNED_FOR_ISOLATED_EVALUATION', result['Comparison_Checks'])
        self.assertEqual(result['Production_Status'], 'NOT_READY')
        self.assertEqual(result['Final_Recommendation_Status'], 'NOT_READY')
        self.assertTrue(result['Centralized_KPIs'])
        self.assertTrue(result['Decentralized_KPIs'])

    def test_pair_retains_incomplete_orders_as_measured_outcomes(self):
        self.tables['supplier_orders'] = pd.DataFrame(columns=ORDER_COLUMNS)
        result = compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(result['Comparison_Status'], 'ALIGNED_FOR_ISOLATED_EVALUATION', result['Comparison_Checks'])
        self.assertEqual(result['Final_Recommendation_Status'], 'NOT_READY')
        self.assertTrue(any(row['Check_ID'] == 'UNMET_ORDER_TREATMENT' and row['Status'] == 'PASS'
                            for row in result['Comparison_Checks']))

    def test_dss_evaluation_and_readiness_routes_are_isolated(self):
        app = FastAPI(); app.include_router(router)
        tables = {name: json.loads(frame.to_json(orient='records')) for name, frame in self.tables.items()}
        with patch.dict("os.environ", {"MEDTEK_CAPSTONE_API_TOKEN": "TEST_ONLY_TOKEN"}), \
                TestClient(app, headers={"X-Capstone-Token": "TEST_ONLY_TOKEN"}) as client:
            response = client.post('/api/simulation/capstone/evaluate', json=dict(tables=tables, random_seed=73))
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertEqual(payload['Service_Status'], 'SIMULATED')
            self.assertFalse(payload['Production_Runner_Registered'])
            self.assertEqual(payload['Readiness']['TLC_Status'], 'NOT_READY')
            with patch('services.capstone_simulation.capstone_readiness', return_value={'Scope_Reference': SCOPE_REFERENCE}):
                self.assertEqual(client.get('/api/simulation/capstone/readiness').json()['Scope_Reference'], SCOPE_REFERENCE)
            comparison = client.post('/api/simulation/capstone/compare', json=dict(tables=tables, random_seed=73, central_random_seed=42))
            self.assertEqual(comparison.status_code, 200, comparison.text)
            self.assertEqual(comparison.json()['Final_Recommendation_Status'], 'NOT_READY')
            tables['lanes'][1]['Transport_Days'] = None
            response = client.post('/api/simulation/capstone/evaluate', json=dict(tables=tables, random_seed=73))
            self.assertEqual(response.status_code, 422)
            self.assertTrue(any('Transport_Days' in row['Check_ID'] for row in response.json()['detail']))


if __name__ == '__main__':
    unittest.main()
