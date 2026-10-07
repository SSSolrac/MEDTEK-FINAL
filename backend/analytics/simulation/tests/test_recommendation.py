import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.recommendation import build_recommendation, build_manuscript_recommendation, SERVICE_DIRECTIONS, comparable_cost_winner
from analytics.simulation.scoring_rules import manuscript_rule
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.runner import demand_workload_hash
from api.routes.simulation import router
from database.database import get_db
from database.import_simulation_outputs import import_simulation_outputs
from database.models import CostResult, Recommendation, SimulationRun

BACKEND = Path(__file__).resolve().parents[3]


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.costs = pd.DataFrame([
            dict(Scenario=s, Scenario_Comparable_Logistics_Cost=cost, Scenario_Comparable_Status='PROVISIONAL')
            for s, cost in [('CENTRALIZED', 250), ('DECENTRALIZED', 220)]])
        rows = []
        for scenario, values in [('CENTRALIZED', [10, 80, 20, 65, 90.5]),
                                  ('DECENTRALIZED', [4, 87, 12, 83, 94.8])]:
            for code, value in zip(SERVICE_DIRECTIONS, values):
                rows.append(dict(Scenario=scenario, KPI_Code=code, Value=value,
                                 Unit='days' if code=='LEAD_TIME' else '%', Status='READY'))
            rows.append(dict(Scenario=scenario, KPI_Code='RESOURCE_UTILIZATION', Value=np.nan,
                             Unit='%', Status='NOT_READY'))
        self.kpis = pd.DataFrame(rows)

    def result(self):
        return build_recommendation(self.costs, self.kpis)

    def set_kpi(self, scenario, code, value, status='READY'):
        mask = self.kpis.Scenario.eq(scenario) & self.kpis.KPI_Code.eq(code)
        self.kpis.loc[mask, 'Value'] = value
        self.kpis.loc[mask, 'Status'] = status

    def approve_costs(self):
        self.costs['Scenario_Comparable_Status'] = 'READY'

    def passing_winner(self):
        for code, value in [('DELIVERY_SERVICE_LEVEL_OTIF', 95), ('STOCKOUT_EVENT_RATE', 3),
                            ('ORDER_FULFILLMENT_RATE', 97), ('PRODUCT_AVAILABILITY', 96)]:
            self.set_kpi('DECENTRALIZED', code, value)

    def test_provisional_agreed_winners_no_final_recommendation(self):
        r = self.result()
        self.assertEqual((r.cost_winner, r.service_winner, r.relative_evidence_direction), ('DECENTRALIZED',)*3)
        self.assertEqual(r.status, 'PROVISIONAL'); self.assertIsNone(r.recommended_scenario)
        self.assertEqual(r.cost_comparison_status, 'PROVISIONAL')
        self.assertEqual(r.service_comparison_status, 'READY')
        self.assertIn('pending approvals', r.rationale)

    def test_ready_agreed_winners_passing_benchmarks(self):
        self.approve_costs(); self.passing_winner()
        r = self.result()
        self.assertEqual(r.status, 'READY'); self.assertEqual(r.recommended_scenario, 'DECENTRALIZED')
        self.assertIn('under the modeled conditions', r.recommendation_summary)
        self.assertIn('Resource Utilization', r.rationale)

    def test_ready_agreed_winners_failing_benchmarks(self):
        self.approve_costs()
        r = self.result()
        self.assertEqual(r.status, 'PROVISIONAL'); self.assertIsNone(r.recommended_scenario)
        self.assertIn('does not yet satisfy', r.rationale)

    def test_cost_service_tradeoff_no_weighted_decision(self):
        self.approve_costs(); self.costs['Scenario_Comparable_Logistics_Cost'] = [200, 220]
        r = self.result()
        self.assertEqual(r.cost_winner, 'CENTRALIZED'); self.assertEqual(r.service_winner, 'DECENTRALIZED')
        self.assertEqual(r.status, 'PROVISIONAL'); self.assertIsNone(r.recommended_scenario)
        self.assertIn('trade-off', r.rationale); self.assertIn('no approved weighting', r.rationale)

    def test_mixed_service_measures_have_no_dominance(self):
        self.approve_costs(); self.set_kpi('DECENTRALIZED', 'LEAD_TIME', 11)
        r = self.result()
        self.assertIsNone(r.service_winner); self.assertIsNone(r.recommended_scenario)
        self.assertEqual(r.service_comparison_status, 'READY'); self.assertEqual(r.status, 'PROVISIONAL')

    def test_both_resource_utilizations_unavailable_are_not_zero_or_fail(self):
        r = self.result()
        self.assertEqual(r.service_winner, 'DECENTRALIZED')
        for s in ['CENTRALIZED','DECENTRALIZED']:
            self.assertEqual(r.benchmarks[s]['RESOURCE_UTILIZATION']['status'], 'NOT_EVALUATED')
            self.assertIsNone(r.benchmarks[s]['RESOURCE_UTILIZATION']['value'])
        self.assertIn('not counted as pass or fail', r.rationale)

    def test_required_kpi_missing_in_one_or_both_scenarios_blocks_dominance(self):
        for scenario in ['CENTRALIZED', None]:
            with self.subTest(scenario=scenario):
                kpis = self.kpis[~(self.kpis.KPI_Code.eq('ORDER_FULFILLMENT_RATE') &
                                  (True if scenario is None else self.kpis.Scenario.eq(scenario)))]
                r = build_recommendation(self.costs, kpis)
                self.assertEqual(r.service_comparison_status, 'NOT_READY')
                self.assertIsNone(r.service_winner); self.assertEqual(r.status, 'NOT_READY')

    def test_cost_not_ready(self):
        self.costs.loc[0, 'Scenario_Comparable_Status'] = 'NOT_READY'
        r=self.result(); self.assertIsNone(r.cost_winner); self.assertEqual(r.status, 'NOT_READY')

    def test_exact_and_near_cost_ties(self):
        self.approve_costs()
        for cost in [220, 220.005]:
            with self.subTest(cost=cost):
                self.costs['Scenario_Comparable_Logistics_Cost'] = [cost, 220]
                r=self.result(); self.assertIsNone(r.cost_winner); self.assertIsNone(r.recommended_scenario)
                self.assertEqual(r.status, 'PROVISIONAL'); self.assertIn('tie within PHP 0.01',r.rationale)

    def test_current_seed42_outputs(self):
        root=BACKEND/'data/outputs/simulation_runs'
        costs=pd.read_csv(root/'SIM_COST_COMPARISON.csv'); kpis=pd.read_csv(root/'SIM_KPI_COMPARISON.csv')
        old_costs, old_kpis=costs.copy(deep=True),kpis.copy(deep=True)
        r=build_recommendation(costs,kpis)
        self.assertEqual(r.cost_winner,'DECENTRALIZED'); self.assertEqual(r.service_winner,'DECENTRALIZED')
        self.assertEqual(r.status,'PROVISIONAL'); self.assertIsNone(r.recommended_scenario)
        self.assertEqual(r.cost_comparison_status,'PROVISIONAL'); self.assertEqual(r.service_comparison_status,'READY')
        expected=['FAIL','FAIL','FAIL','PASS','NOT_EVALUATED']
        for scenario in ['CENTRALIZED','DECENTRALIZED']:
            self.assertEqual([b['status'] for b in r.benchmarks[scenario].values()],expected)
        assert_frame_equal(old_costs,costs); assert_frame_equal(old_kpis,kpis)

    def test_ready_resource_utilization_failure_blocks_final_recommendation(self):
        self.approve_costs(); self.passing_winner()
        for scenario in ['CENTRALIZED','DECENTRALIZED']:
            self.set_kpi(scenario,'RESOURCE_UTILIZATION',90)
        r=self.result(); self.assertEqual(r.status,'PROVISIONAL'); self.assertIsNone(r.recommended_scenario)
        self.assertEqual(r.benchmarks['DECENTRALIZED']['RESOURCE_UTILIZATION']['status'],'FAIL')

    def test_ready_resource_utilization_within_range(self):
        self.approve_costs(); self.passing_winner()
        for scenario in ['CENTRALIZED','DECENTRALIZED']:
            self.set_kpi(scenario,'RESOURCE_UTILIZATION',80)
        self.assertEqual(self.result().status,'READY')

    def test_one_sided_resource_utilization_is_not_comparable(self):
        self.set_kpi('DECENTRALIZED','RESOURCE_UTILIZATION',80)
        r=self.result(); self.assertEqual(r.service_comparison_status,'NOT_READY')
        self.assertIsNone(r.service_winner)

    def test_unready_or_invalid_service_values_do_not_enter_dominance(self):
        for value,status,unit in [(87,'PROVISIONAL','%'),(np.nan,'READY','%'),
                                   (float('inf'),'READY','%'),(101,'READY','%'),(0.87,'READY','PROPORTION')]:
            with self.subTest(value=value,status=status,unit=unit):
                self.set_kpi('DECENTRALIZED','DELIVERY_SERVICE_LEVEL_OTIF',value,status)
                self.kpis.loc[self.kpis.KPI_Code.eq('DELIVERY_SERVICE_LEVEL_OTIF'),'Unit']=unit
                self.assertEqual(self.result().service_comparison_status,'NOT_READY')
                self.assertIsNone(self.result().service_winner)

    def test_duplicate_required_records_block(self):
        self.kpis=pd.concat([self.kpis,self.kpis.iloc[[0]]],ignore_index=True)
        self.assertEqual(self.result().status,'NOT_READY')

    def test_all_service_ties_have_no_winner(self):
        for code in SERVICE_DIRECTIONS:
            value=self.kpis.loc[self.kpis.Scenario.eq('CENTRALIZED') & self.kpis.KPI_Code.eq(code),'Value'].iloc[0]
            self.set_kpi('DECENTRALIZED',code,value)
        self.assertIsNone(self.result().service_winner)

    def test_invalid_costs_do_not_substitute_strict_or_provisional_subtotal(self):
        self.costs['Total_Logistics_Cost']=[1,2];self.costs['Known_Provisional_Logistics_Cost_Subtotal']=[3,4]
        for value in [np.nan,float('inf'),-1]:
            with self.subTest(value=value):
                costs=self.costs.copy();costs['Scenario_Comparable_Logistics_Cost']=value
                self.assertEqual(build_recommendation(costs,self.kpis).status,'NOT_READY')

    def test_api_fields_and_existing_summary_alias_without_database_run(self):
        r=self.result(); recommendation=Recommendation(simulation_run_id=7,**r.persistence_fields())
        db=MagicMock()
        def query(model):
            q=MagicMock()
            if model is SimulationRun:q.filter.return_value.first.return_value=SimulationRun(simulation_run_id=7)
            if model is Recommendation:q.filter.return_value.order_by.return_value.first.return_value=recommendation
            return q
        db.query.side_effect=query
        app=FastAPI();app.include_router(router);app.dependency_overrides[get_db]=lambda:db
        with patch('api.routes.simulation.read_evaluation', return_value=build_weighted_evaluation(self.costs,self.kpis)), TestClient(app) as client:
            response=client.get('/api/simulation/runs/7/recommendation')
        self.assertEqual(response.status_code,200)
        data=response.json()
        for key,value in r.persistence_fields().items():
            self.assertEqual(data[key],value)
        self.assertEqual(data['summary'],data['recommendation_summary'])

    def test_mocked_importer_persists_the_shared_engine_result(self):
        demand=pd.DataFrame([dict(Product_ID='P',Region='NCR',Forecast_Week='2026-01-04',
                                 Regional_Forecast_Qty=1,Simulation_Eligible_Flag=True)])
        summary=pd.DataFrame([dict(Scenario=s,Random_Seed=42,Demand_Workload_SHA256=demand_workload_hash(demand))
                              for s in ['CENTRALIZED','DECENTRALIZED']])
        costs=self.costs.assign(TLC_Status='NOT_READY',Total_Logistics_Cost=np.nan)
        # The importer accepts runner CSV names; use the existing stable-name map.
        from analytics.simulation.kpi_contract import KPI_CODE_MAP
        names={v:k for k,v in KPI_CODE_MAP.items()}
        kpis=self.kpis.assign(KPI=self.kpis.KPI_Code.map(names))
        frames={'run_summary':summary,'kpi_comparison':kpis,'cost_comparison':costs,'demand_input':demand}
        bundle=MagicMock();bundle.content.side_effect=lambda key:json.dumps(manuscript_rule()).encode() if key=='scoring_rule' else frames[key].to_csv(index=False).encode()
        db=MagicMock();session=MagicMock();session.__enter__.return_value=db
        with patch('database.import_simulation_outputs.ensure_evaluation_schema'), \
             patch('database.import_simulation_outputs.checked_database_path'), \
             patch('database.import_simulation_outputs.snapshot_bundle',return_value=bundle) as snapshot, \
             patch('database.import_simulation_outputs.import_transaction'), \
             patch('database.import_simulation_outputs.Session',return_value=session), \
             patch('database.import_simulation_outputs.validate_forecast_link'), \
             patch('database.import_simulation_outputs.find_import',return_value=None), \
             patch('database.import_simulation_outputs.register_import'):
            import_simulation_outputs(database_path='unused',forecast_run_id=1,summary_path='unused',
                kpi_path='unused',cost_path='unused',demand_path='unused',archive_dir='unused')
        self.assertEqual(snapshot.call_args.kwargs['interpretation_version'], 'SIMULATION_V3_WEIGHTED_EVALUATION')
        record=next(c.args[0] for c in db.add.call_args_list if isinstance(c.args[0],Recommendation))
        expected=build_manuscript_recommendation(costs,kpis)
        for key,value in expected.persistence_fields().items():self.assertEqual(getattr(record,key),value)
        self.assertIsNone(record.recommended_scenario)


if __name__=='__main__':unittest.main()
