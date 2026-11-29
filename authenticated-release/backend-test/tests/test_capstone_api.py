"""Focused capstone API integration checks using synthetic, in-memory scenarios."""
import builtins
import copy
import json
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pandas.testing import assert_frame_equal

from api.routes.simulation import router
from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.engine import MedTekSimulation
from analytics.simulation.tests import test_capstone_scenario as fixtures
from services import capstone_simulation as service


class CapstoneAPIIntegrationTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.CapstoneTests()
        fixture.setUp()
        self.tables = fixture.tables
        self.payload = dict(tables={name: json.loads(frame.to_json(orient='records'))
                                   for name, frame in self.tables.items()}, random_seed=73)
        app = FastAPI()
        app.include_router(router)
        self.enterContext(patch.dict("os.environ", {"MEDTEK_CAPSTONE_API_TOKEN": "TEST_ONLY_TOKEN"}))
        self.client = self.enterContext(TestClient(app, headers={"X-Capstone-Token": "TEST_ONLY_TOKEN"}))

    def compare(self, payload=None):
        return self.client.post('/api/simulation/capstone/compare',
                                json=(payload or self.payload) | {'central_random_seed': 42})

    def test_success_identity_and_unresolved_cost_capacity_statuses(self):
        evaluated = self.client.post('/api/simulation/capstone/evaluate', json=self.payload)
        self.assertEqual(evaluated.status_code, 200, evaluated.text)
        result = evaluated.json()
        self.assertEqual({row['Scenario'] for row in result['KPI_Results']}, {SCENARIO_ID})
        self.assertFalse(result['Production_Runner_Registered'])
        compared = self.compare()
        self.assertEqual(compared.status_code, 200, compared.text)
        pair = compared.json()
        self.assertEqual(pair['Comparison_Status'], 'ALIGNED_FOR_ISOLATED_EVALUATION')
        self.assertEqual({row['Scenario'] for row in pair['Centralized_KPIs']}, {'CENTRALIZED'})
        self.assertEqual({row['Scenario'] for row in pair['Decentralized_KPIs']}, {SCENARIO_ID})
        for source in [result['Readiness'], pair]:
            for key in ['TLC_Status', 'Resource_Utilization_Status', 'Final_Recommendation_Status']:
                self.assertEqual(source[key], 'NOT_READY')
        self.assertEqual(pair['Production_Status'], 'NOT_READY')

    def test_decision_evidence_and_invalid_decision_input_handling(self):
        compared = self.compare()
        self.assertEqual(compared.status_code, 200, compared.text)
        evidence = compared.json()['Decision_Evidence']
        self.assertEqual(evidence['Conditional_Preference']['Status'], 'NOT_READY')
        self.assertEqual(len(evidence['Seven_KPI_Evidence']), 2)
        self.assertEqual({row['Dimension'] for row in evidence['Sensitivity']}, {
            'SUPPLIER_LEAD_TIME', 'INBOUND_FREIGHT', 'CUSTOMER_DELIVERY_COST',
            'HOLDING_COST', 'FACILITY_COST', 'RESOURCE_CAPACITY', 'SCORING',
        })
        payload = copy.deepcopy(self.payload)
        payload['tables']['decision_rules'] = [{'Rule_JSON': 'malformed confidential input'}]
        invalid = self.compare(payload)
        self.assertEqual(invalid.status_code, 422, invalid.text)
        self.assertNotIn('confidential', invalid.text)

    def test_missing_malformed_and_unapproved_inputs_are_422(self):
        cases = []
        missing = copy.deepcopy(self.payload)
        del missing['tables']['opening_inventory']
        cases.append(missing)
        nested = copy.deepcopy(self.payload)
        nested['tables']['lanes'][0]['Receiving_Hub'] = []
        cases.append(nested)
        unapproved = copy.deepcopy(self.payload)
        unapproved['tables']['lanes'][0]['Approval_Status'] = 'PENDING'
        cases.append(unapproved)
        missing_time = copy.deepcopy(self.payload)
        missing_time['tables']['lanes'][0]['Transport_Days'] = None
        cases.append(missing_time)
        for payload in cases:
            for endpoint in ['evaluate', 'compare']:
                with self.subTest(endpoint=endpoint, payload=cases.index(payload)):
                    body = payload | ({'central_random_seed': 42} if endpoint == 'compare' else {})
                    response = self.client.post('/api/simulation/capstone/' + endpoint, json=body)
                    self.assertEqual(response.status_code, 422, response.text)
        for malformed in [{}, {'tables': []}, {'tables': {'lanes': 'invalid'}, 'random_seed': 73}]:
            self.assertEqual(self.client.post('/api/simulation/capstone/evaluate', json=malformed).status_code, 422)

    def test_invalid_or_shared_random_seeds_are_blocked(self):
        for seed in [True, '73', 1.5, -1, None]:
            with self.subTest(seed=seed):
                self.assertEqual(self.client.post('/api/simulation/capstone/evaluate',
                                 json=self.payload | {'random_seed': seed}).status_code, 422)
                self.assertEqual(self.client.post('/api/simulation/capstone/compare',
                                 json=self.payload | {'central_random_seed': seed}).status_code, 422)
        self.assertEqual(self.client.post('/api/simulation/capstone/compare',
                         json=self.payload | {'central_random_seed': 73}).status_code, 422)

    def test_pair_uses_actual_scenario_policies_openings_and_identical_workload(self):
        captured = {}
        original_workflow = service._capstone_workflow

        class RecordedCentral(MedTekSimulation):
            def __init__(inner, **kwargs):
                captured['central_arguments'] = kwargs
                super().__init__(**kwargs)
                captured['central'] = inner
                captured['central_opening'] = {key: state.on_hand for key, state in inner.inventory.items()}

        def record_direct(*args, **kwargs):
            workflow = original_workflow(*args, **kwargs)
            captured['direct'] = workflow
            captured['direct_opening'] = {key: state.on_hand for key, state in workflow._kernel.inventory.items()}
            return workflow

        before = {name: frame.copy(deep=True) for name, frame in self.tables.items()}
        with patch.object(service, 'MedTekSimulation', RecordedCentral), \
                patch.object(service, '_capstone_workflow', side_effect=record_direct):
            pair = service.compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(pair['Comparison_Status'], 'ALIGNED_FOR_ISOLATED_EVALUATION')
        args = captured['central_arguments']
        self.assertEqual(args['scenario'], 'CENTRALIZED')
        assert_frame_equal(args['demand'], self.tables['demand'])
        assert_frame_equal(args['inventory_policy'], self.tables['serving_policy'])
        policy = self.tables['serving_policy']
        expected_central = {(row.Product_ID, row.Hub_ID): row.Initial_Inventory
                            for row in policy[policy.Scenario.eq('CENTRALIZED')].itertuples()}
        expected_direct = {(row.Product_ID, row.Hub_ID): row.Initial_Inventory
                           for row in self.tables['opening_inventory'].itertuples()}
        self.assertEqual(captured['central_opening'], expected_central)
        self.assertEqual(captured['direct_opening'], expected_direct)
        self.assertNotEqual(expected_central, expected_direct)
        assert_frame_equal(captured['central'].demand, MedTekSimulation._prepare_demand(self.tables['demand']))
        keys = ['Product_ID', 'Region', 'Forecast_Week']
        allocated = captured['direct']._requirements.groupby(keys).Required_Qty.sum()
        expected = self.tables['demand'].groupby(keys).Regional_Forecast_Qty.sum()
        pd.testing.assert_series_equal(allocated, expected, check_names=False)
        for name, frame in before.items():
            assert_frame_equal(frame, self.tables[name])

    def test_incompatible_actual_workload_cannot_be_aligned(self):
        class DriftedCentral(MedTekSimulation):
            def __init__(inner, **kwargs):
                kwargs['demand'] = kwargs['demand'].copy(deep=True)
                kwargs['demand']['Regional_Forecast_Qty'] *= 2
                super().__init__(**kwargs)

        with patch.object(service, 'MedTekSimulation', DriftedCentral):
            response = self.compare()
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result['Comparison_Status'], 'NOT_READY')
        self.assertEqual(result['Final_Recommendation_Status'], 'NOT_READY')
        self.assertTrue(any(row['Check_ID'] == 'SAME_WORKLOAD' and row['Status'] == 'FAIL'
                            for row in result['Comparison_Checks']))

    def readiness_directory(self, directory):
        for name, frame in [('SIM_DEMAND_INPUT.csv', self.tables['demand']),
                            ('SIM_HUB_REGION_MAP.csv', self.tables['hub_region_map']),
                            ('SIM_INVENTORY_POLICY.csv', self.tables['serving_policy']),
                            ('SIM_ASSUMPTION_REGISTER.csv', pd.DataFrame([
                                dict(Parameter='Supplier_to_Satellite_Lead_Time_Days', Value='PRIVATE_CLIENT_VALUE')]))]:
            frame.to_csv(Path(directory) / name, index=False)

    def test_real_readiness_omits_client_rows_and_reports_missing_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            self.readiness_directory(directory)
            reader = partial(service.capstone_readiness, directory)
            with patch.object(service, 'capstone_readiness', side_effect=reader):
                response = self.client.get('/api/simulation/capstone/readiness')
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['Eligible_Demand_Records'], 3)
            self.assertEqual(response.json()['TLC_Status'], 'NOT_READY')
            self.assertNotIn('PRIVATE_CLIENT_VALUE', response.text)
            for key in ['Precision_Blockers', 'Supplier_Regional_Time_Reference', 'Stocking_Proxy_Reference']:
                self.assertNotIn(key, response.json())
        with tempfile.TemporaryDirectory() as directory:
            reader = partial(service.capstone_readiness, directory)
            with patch.object(service, 'capstone_readiness', side_effect=reader):
                response = self.client.get('/api/simulation/capstone/readiness')
            self.assertEqual(response.json()['Preparation_Status'], 'INPUTS_REQUIRED')
            self.assertEqual(len(response.json()['Missing_Files']), 4)

    def test_malformed_readiness_inputs_are_422(self):
        for content in ['', 'Wrong_Column\ninvalid\n']:
            with tempfile.TemporaryDirectory() as directory:
                self.readiness_directory(directory)
                (Path(directory) / 'SIM_ASSUMPTION_REGISTER.csv').write_text(content)
                reader = partial(service.capstone_readiness, directory)
                with patch.object(service, 'capstone_readiness', side_effect=reader):
                    response = self.client.get('/api/simulation/capstone/readiness')
                self.assertEqual(response.status_code, 422, response.text)

    def test_endpoints_do_not_write_files_or_use_production_database(self):
        original_open = builtins.open

        def read_only_open(file, mode='r', *args, **kwargs):
            if any(flag in mode for flag in 'wax+'):
                raise AssertionError('Unexpected file write')
            return original_open(file, mode, *args, **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            self.readiness_directory(directory)
            reader = partial(service.capstone_readiness, directory)
            with patch.object(service, 'capstone_readiness', side_effect=reader), \
                    patch('builtins.open', side_effect=read_only_open), \
                    patch.object(pd.DataFrame, 'to_csv', side_effect=AssertionError('Unexpected CSV write')), \
                    patch.object(Path, 'write_text', side_effect=AssertionError('Unexpected text write')), \
                    patch.object(Path, 'write_bytes', side_effect=AssertionError('Unexpected bytes write')), \
                    patch('database.database.SessionLocal', side_effect=AssertionError('Unexpected database access')):
                self.assertEqual(self.client.get('/api/simulation/capstone/readiness').status_code, 200)
                self.assertEqual(self.client.post('/api/simulation/capstone/evaluate', json=self.payload).status_code, 200)
                self.assertEqual(self.compare().status_code, 200)

    def test_existing_router_access_dependencies_cover_all_capstone_routes(self):
        def deny_access():
            raise HTTPException(status_code=403, detail='Access denied')

        app = FastAPI()
        app.include_router(router, dependencies=[Depends(deny_access)])
        with TestClient(app) as client:
            for path, body in [('/capstone/readiness', None), ('/capstone/evaluate', self.payload),
                               ('/capstone/compare', self.payload | {'central_random_seed': 42}),
                               ('/runs/latest', None)]:
                response = (client.get('/api/simulation' + path) if body is None else
                            client.post('/api/simulation' + path, json=body))
                self.assertEqual(response.status_code, 403, response.text)

    def test_execution_access_is_closed_without_configured_or_valid_token(self):
        for endpoint in ['evaluate', 'compare']:
            payload = self.payload | ({'central_random_seed': 42} if endpoint == 'compare' else {})
            for headers in [{'X-Capstone-Token': ''}, {'X-Capstone-Token': 'INVALID'}]:
                self.assertEqual(self.client.post('/api/simulation/capstone/' + endpoint,
                    json=payload, headers=headers).status_code, 403)
            with patch.dict('os.environ', {'MEDTEK_CAPSTONE_API_TOKEN': ''}):
                self.assertEqual(self.client.post('/api/simulation/capstone/' + endpoint,
                    json=payload).status_code, 503)

    def test_frontend_contract_and_weighted_readiness_are_consistent(self):
        evaluated = self.client.post('/api/simulation/capstone/evaluate', json=self.payload).json()
        compared = self.compare().json()
        for payload, count in [(evaluated, 1), (compared, 2)]:
            self.assertEqual(payload['Contract_Version'], 'CAPSTONE_V1')
            self.assertEqual(len(payload['Scenarios']), count)
            self.assertEqual(payload['Recommendation']['Status'], 'NOT_READY')
            for scenario in payload['Scenarios']:
                self.assertEqual(scenario['Physical_Flow']['Demand_Quantity'], 12.)
                self.assertTrue(scenario['KPI_Results'])
                self.assertTrue(scenario['Cost_Results'])
                self.assertTrue(scenario['Evidence_Blockers'])
                self.assertNotIn('supplier_orders', scenario)
                self.assertNotIn('opening_inventory', scenario)
        self.assertEqual(compared['Weighted_Evaluation']['evaluation_status'], 'NOT_READY')
        self.assertIsNone(compared['Weighted_Evaluation']['centralized_score'])
        self.assertEqual(compared['Provisional_Service_Comparison']['Status'], 'DESCRIPTIVE_ONLY')
