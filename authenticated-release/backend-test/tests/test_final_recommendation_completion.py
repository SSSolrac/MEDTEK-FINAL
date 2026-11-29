"""Disposable complete evidence; never company approvals, prices or final results."""
import json
import unittest
from copy import deepcopy
from fastapi.testclient import TestClient
from database.models import CostResult, KPIResult, Recommendation, ScenarioResult, WeightedEvaluation
from database.weighted_evaluations import persist_evaluation, read_evaluation
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.recommendation import build_manuscript_recommendation
from analytics.simulation.tests import test_weighted_evaluation as weighted_fixtures
from tests import test_weighted_evaluation_api as fixtures


class FinalRecommendationCompletionTests(unittest.TestCase):
    def setUp(self):
        fixtures.WeightedEvaluationAPITests.setUp(self)
        self.run.workload_hash='a'*64
        self.run.simulation_horizon_days=364
        for scenario in self.db.query(ScenarioResult):
            scenario.requested_quantity=100
            scenario.logical_order_count=10
            cost=self.db.query(CostResult).filter_by(scenario_result_id=scenario.scenario_result_id,cost_code='TOTAL_LOGISTICS_COST').one()
            cost.amount=60 if scenario.scenario_name=='CENTRALIZED' else 40
            cost.status='READY'
            for kpi in self.db.query(KPIResult).filter_by(scenario_result_id=scenario.scenario_result_id):
                kpi.value={'LEAD_TIME':10,'DELIVERY_SERVICE_LEVEL_OTIF':95,'ORDER_FULFILLMENT_RATE':97,'PRODUCT_AVAILABILITY':95,'STOCKOUT_EVENT_RATE':3,'RESOURCE_UTILIZATION':80}[kpi.kpi_code]
                kpi.status='READY'
        self.db.commit()
        # Same values as independently calculated existing scorer fixtures.
        sample=weighted_fixtures.WeightedEvaluationTests();sample.setUp()
        self.cost_frame,self.kpi_frame=sample.costs,sample.kpis
        self.rule=weighted_fixtures.approved_test_rule()

    def tearDown(self):fixtures.WeightedEvaluationAPITests.tearDown(self)
    def url(self,name):return f'/api/simulation/runs/{self.run.simulation_run_id}/{name}'
    def save(self):
        e=build_weighted_evaluation(self.cost_frame,self.kpi_frame,scoring_rule=self.rule)
        persist_evaluation(self.db,self.run.simulation_run_id,e);self.db.commit();return e

    def test_weighted_winner_overrides_opposite_diagnostic_without_writes(self):
        diagnostic=self.db.query(Recommendation).one();diagnostic.status='PROVISIONAL';diagnostic.recommended_scenario='CENTRALIZED';self.db.commit()
        self.save();response=self.client.get(self.url('recommendation'));self.assertEqual(response.status_code,200)
        r=response.json();self.assertEqual(r['status'],'READY',r);self.assertEqual(r['recommended_scenario'],'DECENTRALIZED')
        self.assertAlmostEqual(r['score_difference'],6)
        self.assertEqual(r['diagnostic_recommended_scenario'],'CENTRALIZED')
        self.assertIn('weighted',r['summary'].lower());self.assertEqual(self.db.query(Recommendation).one().recommended_scenario,'CENTRALIZED')

    def test_complete_scored_pair_needs_no_legacy_diagnostic_row(self):
        self.db.query(Recommendation).delete();self.save()
        r=self.client.get(self.url('recommendation'));self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['recommended_scenario'],'DECENTRALIZED')

    def test_both_winner_directions_and_tie(self):
        for amounts,winner in [([20,80],'CENTRALIZED'),([80,20],'DECENTRALIZED'),([40,40],None)]:
            c=self.cost_frame.copy();c.Total_Logistics_Cost=amounts
            e=build_weighted_evaluation(c,self.kpi_frame,scoring_rule=self.rule)
            d=build_manuscript_recommendation(c,self.kpi_frame,evaluation=e)
            self.assertEqual(d.recommended_scenario,winner)

    def test_historical_decline_metadata_cannot_change_scores_or_recommendation(self):
        expected=build_weighted_evaluation(self.cost_frame,self.kpi_frame,scoring_rule=self.rule)
        winner=build_manuscript_recommendation(self.cost_frame,self.kpi_frame,evaluation=expected).recommended_scenario
        for decline in [-23.018,-19.,0.,100.]:
            costs=self.cost_frame.copy();kpis=self.kpi_frame.copy()
            costs['experiment_decline_pct']=[decline,-decline]
            kpis['experiment_decline_pct']=decline
            evaluation=build_weighted_evaluation(costs,kpis,scoring_rule=self.rule)
            self.assertEqual(evaluation,expected)
            self.assertEqual(build_manuscript_recommendation(costs,kpis,evaluation=evaluation).recommended_scenario,winner)

    def test_conditional_advisory_requires_explicit_result_and_rejects_other_forecast(self):
        from unittest.mock import patch
        from services.capstone_results import read_conditional_advisory,scenario_a_advisory_binding,publish_conditional_advisory
        from services.staging_settings import StagingError
        with patch.dict('os.environ',{'MEDTEK_CONDITIONAL_ADVISORY_ID':''}):
            with self.assertRaises(StagingError) as error:
                read_conditional_advisory()
            self.assertEqual(error.exception.code,'ADVISORY_UNAVAILABLE')
        with self.assertRaisesRegex(ValueError,'EXACT_SCENARIO_A'):
            scenario_a_advisory_binding({},'B_minus19')
        with patch('services.staging_settings.StagingSettings.from_env',side_effect=AssertionError('No publication of incomplete results')):
            self.assertIsNone(publish_conditional_advisory({}, {}, {}))

    def test_conditional_advisory_read_endpoint_is_unavailable_without_saved_a_result(self):
        from unittest.mock import patch
        with patch.dict('os.environ',{'MEDTEK_CONDITIONAL_ADVISORY_ID':''}):
            response=self.client.get('/api/simulation/capstone/advisory')
        self.assertEqual(response.status_code,404)
        self.assertEqual(response.json()['detail']['code'],'ADVISORY_UNAVAILABLE')

    def test_conditional_advisory_api_exposes_research_ready_without_forging_approval(self):
        from unittest.mock import patch
        record={
            'advisory_id':'a'*64,'official':False,'scope':'COSTED476',
            'result':{
                'Conditional_Weighted_Evaluation':{
                    'evaluation_status':'READY','centralized_score':73.6,'decentralized_score':64.4,
                    'scenarios':[
                        {'scenario':'CENTRALIZED','items':[{'kpi_code':'TOTAL_LOGISTICS_COST','raw_value':100.0}],'overall_score':73.6},
                        {'scenario':'DECENTRALIZED','items':[{'kpi_code':'TOTAL_LOGISTICS_COST','raw_value':200.0}],'overall_score':64.4},
                    ],
                },
                'Conditional_Cost_Comparison':{
                    'Status':'CONDITIONAL_PAIRED_COSTS_READY','Centralized_Full_TLC':100.0,
                    'Proposed_Decentralized_Full_TLC':200.0,
                },
                'Decision_Evidence':{'Conditional_Preference':{
                    'Status':'CONDITIONAL_SCENARIO_PREFERENCE','Preferred_Scenario':'CENTRALIZED',
                    'Strict_Recommendation_Status':'NOT_READY',
                }},
                'Final_Operating_Recommendation_Status':'NOT_READY',
            },
        }
        with patch('services.capstone_results.read_conditional_advisory',return_value=record):
            response=self.client.get('/api/simulation/capstone/advisory')
        self.assertEqual(response.status_code,200)
        payload=response.json()
        self.assertEqual(payload['evaluation_status'],'READY')
        self.assertEqual(payload['evaluation_scope'],'RESEARCH_SCENARIO_ONLY')
        self.assertEqual(payload['final_recommendation']['distribution_model'],'CENTRALIZED')
        self.assertEqual(payload['official_approval_status'],'NOT_GRANTED')
        self.assertFalse(payload['official'])
        # Strict operational evidence is preserved, not relabeled as approved.
        self.assertEqual(payload['result']['Final_Operating_Recommendation_Status'],'NOT_READY')

    def test_research_projection_keeps_equal_cost_networks_distinct(self):
        from services.capstone_results import conditional_advisory_response
        record={'official':False,'result':{
            'Conditional_Weighted_Evaluation':{'evaluation_status':'READY','centralized_score':60.,'decentralized_score':70.,
                'scenarios':[{'scenario':name,'items':[{'kpi_code':'TOTAL_LOGISTICS_COST','raw_value':100.}]} for name in ['CENTRALIZED','DECENTRALIZED']]},
            'Conditional_Cost_Comparison':{'Status':'CONDITIONAL_PAIRED_COSTS_READY','Centralized_Full_TLC':100.,'Proposed_Decentralized_Full_TLC':100.},
            'Decision_Evidence':{'Conditional_Preference':{'Status':'CONDITIONAL_SCENARIO_PREFERENCE','Preferred_Scenario':'DECENTRALIZED'}}}}
        response=conditional_advisory_response(record)
        self.assertEqual(response['final_recommendation']['distribution_model'],'DECENTRALIZED')
        self.assertEqual(set(response['scenario_evidence']),{'CENTRALIZED','DECENTRALIZED'})
        record['result']['Conditional_Weighted_Evaluation']['scenarios'][1]['scenario']='CENTRALIZED'
        with self.assertRaisesRegex(ValueError,'IDENTITY_INVALID'):
            conditional_advisory_response(record)

    def test_stale_raw_kpi_withholds_stored_ready_scores(self):
        self.save();row=self.db.query(KPIResult).filter_by(kpi_code='LEAD_TIME').first();row.value=77;self.db.commit()
        r=self.client.get(self.url('recommendation')).json();self.assertIsNone(r['recommended_scenario'])
        self.assertNotEqual(r['evaluation_status'],'READY')

    def test_changed_workload_and_incomplete_run_cannot_reuse_scores(self):
        self.save();self.run.workload_hash='b'*64;self.db.commit()
        self.assertIsNone(self.client.get(self.url('recommendation')).json()['recommended_scenario'])
        self.run.workload_hash='a'*64;self.run.status='RUNNING';self.db.commit()
        self.assertNotEqual(read_evaluation(self.db,self.run.simulation_run_id)['evaluation_status'],'READY')

    def test_mismatched_network_demand_and_missing_horizon_block(self):
        self.save();s=self.db.query(ScenarioResult).first();s.requested_quantity=99;self.db.commit()
        self.assertIsNone(self.client.get(self.url('recommendation')).json()['recommended_scenario'])
        s.requested_quantity=100;self.run.simulation_horizon_days=None;self.db.commit()
        self.assertIsNone(self.client.get(self.url('recommendation')).json()['recommended_scenario'])

    def test_provisional_tlc_flag_never_scores_even_if_status_ready(self):
        self.cost_frame['Provisional_Flag']=True
        self.assertNotEqual(build_weighted_evaluation(self.cost_frame,self.kpi_frame,scoring_rule=self.rule)['evaluation_status'],'READY')

    def test_forged_or_foreign_evaluation_does_not_select(self):
        e=build_weighted_evaluation(self.cost_frame,self.kpi_frame,scoring_rule=self.rule)
        for field in ['score_difference','centralized_score']:
            bad=deepcopy(e);bad[field]+=50
            self.assertIsNone(build_manuscript_recommendation(self.cost_frame,self.kpi_frame,evaluation=bad).recommended_scenario)
        other=self.cost_frame.copy();other.Total_Logistics_Cost=[20,90]
        self.assertIsNone(build_manuscript_recommendation(other,self.kpi_frame,evaluation=e).recommended_scenario)

    def test_tampered_stored_json_never_selects(self):
        self.save();row=self.db.query(WeightedEvaluation).one();e=json.loads(row.result_json);e['score_difference']=-99;row.result_json=json.dumps(e);self.db.commit()
        r=self.client.get(self.url('recommendation'));self.assertEqual(r.status_code,200);self.assertIsNone(r.json()['recommended_scenario'])

    def test_api_invalid_saved_numbers_and_provisional_tlc_are_unavailable(self):
        for value in [None,-1,float('inf')]:
            k=self.db.query(KPIResult).filter_by(kpi_code='RESOURCE_UTILIZATION').first();k.value=value;k.status='READY'
            cost=self.db.query(CostResult).filter_by(cost_code='TOTAL_LOGISTICS_COST').first();cost.amount=value;cost.status='READY';self.db.commit()
            for endpoint,field,code,key in [('kpis','kpis','RESOURCE_UTILIZATION','value'),('costs','costs','TOTAL_LOGISTICS_COST','amount')]:
                response=self.client.get(self.url(endpoint));self.assertEqual(response.status_code,200)
                row=next(r for r in response.json()['scenarios'][0][field] if r['code']==code)
                self.assertIsNone(row[key]);self.assertEqual(row['status'],'NOT_READY')
        cost.amount=40;cost.provisional_flag=True;self.db.commit()
        row=next(r for r in self.client.get(self.url('costs')).json()['scenarios'][0]['costs'] if r['code']=='TOTAL_LOGISTICS_COST')
        self.assertIsNone(row['amount']);self.assertTrue(row['provisional'])

    def test_malformed_saved_evaluation_is_blocked_without_server_error(self):
        self.save();row=self.db.query(WeightedEvaluation).one()
        for payload in ['[]','null','{broken']:
            row.result_json=payload;self.db.commit()
            r=self.client.get(self.url('recommendation'));self.assertEqual(r.status_code,200)
            self.assertIsNone(r.json()['recommended_scenario']);self.assertEqual(r.json()['evaluation_status'],'NOT_READY')

    def test_saved_cost_and_kpi_contracts_keep_complete_values_and_old_run_link(self):
        self.save()
        for endpoint,field in [('costs','costs'),('kpis','kpis')]:
            r=self.client.get(self.url(endpoint));self.assertEqual(r.status_code,200);self.assertEqual(len(r.json()['scenarios']),2)
            self.assertTrue(all(s[field] for s in r.json()['scenarios']))
        before=self.run.forecast_run_id
        self.client.get(self.url('recommendation'));self.assertEqual(self.run.forecast_run_id,before)

class SavedImportCompletionTests(unittest.TestCase):
    def test_actual_append_only_cli_to_existing_recommendation_api(self):
        import os,sys,tempfile,subprocess
        from pathlib import Path
        from datetime import date
        import pandas as pd
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from fastapi import FastAPI
        from database.database import Base,get_db
        from database.models import ForecastRun,ForecastDemandAllocation,SimulationRun
        from api.routes.simulation import router
        from analytics.simulation.runner import demand_workload_hash
        from analytics.simulation.kpi_contract import KPI_CODE_MAP
        backend=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);engine=create_engine('sqlite:///'+str(root/'copy.db'));Base.metadata.create_all(engine)
            with Session(engine) as db:
                f=ForecastRun(model_type='SYNTHETIC_TEST_ONLY',status='READY');db.add(f);db.flush();fid=f.forecast_run_id
                db.add(ForecastDemandAllocation(forecast_run_id=fid,product_id='P1',region='NCR',forecast_week=date(2026,1,4),product_forecast_quantity=100,historical_region_share=1,regional_forecast_quantity=100,physical_product_flag=True,product_simulation_eligible_flag=True,simulation_eligible_flag=True));db.commit()
            demand=pd.DataFrame([dict(Product_ID='P1',Region='NCR',Forecast_Week='2026-01-04',Product_Forecast_Qty=100,Historical_Region_Share=1,Regional_Forecast_Qty=100,Physical_Product_Flag=True,Product_Simulation_Eligible_Flag=True,Simulation_Eligible_Flag=True)])
            sample=weighted_fixtures.WeightedEvaluationTests();sample.setUp();costs=sample.costs.assign(Simulation_Horizon_Days=364)
            kpis=sample.kpis.copy();names={v:k for k,v in KPI_CODE_MAP.items()};kpis['KPI']=kpis.KPI_Code.map(names)
            summary=pd.DataFrame([dict(Scenario=n,Random_Seed=42,Demand_Workload_SHA256=demand_workload_hash(demand),Requested_Qty=100,Fulfilled_Qty_Immediate=97) for n in ['CENTRALIZED','DECENTRALIZED']])
            for name,frame in [('demand',demand),('summary',summary),('costs',costs),('kpis',kpis)]:frame.to_csv(root/(name+'.csv'),index=False)
            (root/'rule.json').write_text(json.dumps(weighted_fixtures.approved_test_rule()))
            command=[sys.executable,'-B','-m','database.import_simulation_outputs','--database',str(root/'copy.db'),'--forecast-run-id',str(fid),'--summary',str(root/'summary.csv'),'--kpis',str(root/'kpis.csv'),'--costs',str(root/'costs.csv'),'--demand',str(root/'demand.csv'),'--archive-dir',str(root/'archive'),'--scoring-rule',str(root/'rule.json')]
            env=dict(os.environ,PYTHONPATH=str(backend),PYTHONDONTWRITEBYTECODE='1',DATABASE_URL='sqlite:///:memory:')
            for _ in range(2):
                result=subprocess.run(command,env=env,capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
            with Session(engine) as db:
                self.assertEqual(db.query(SimulationRun).count(),1);run=db.query(SimulationRun).one();self.assertEqual(run.forecast_run_id,fid)
                self.assertTrue(all(s.logical_order_count is None for s in db.query(ScenarioResult)))
                app=FastAPI();app.include_router(router);app.dependency_overrides[get_db]=lambda:db
                with TestClient(app) as client:
                    response=client.get(f'/api/simulation/runs/{run.simulation_run_id}/recommendation');self.assertEqual(response.status_code,200)
                    r=response.json();self.assertEqual(r['status'],'READY',r);self.assertEqual(r['recommended_scenario'],'DECENTRALIZED');self.assertAlmostEqual(r['score_difference'],6)
            engine.dispose()


class CostAggregationCompletionTests(unittest.TestCase):
    def calculate(self,supplier=10.,customer=20.,facility=30.,holding=40.,status='READY'):
        from unittest.mock import patch
        from analytics.simulation import costing
        import pandas as pd
        with patch.object(costing,'_supplier_inbound_cost_status',return_value=(supplier,'READY',[],[])), \
             patch.object(costing,'_stock_transfer_cost',return_value=(5.,'READY',[],[])), \
             patch.object(costing,'_customer_delivery_cost_proxy',return_value=(customer,customer,'READY',[],[])), \
             patch.object(costing,'_holding_cost',return_value=(holding,100.,.1,'READY',[],[])), \
             patch.object(costing,'_facility_cost',return_value=(facility,facility,status,[],[])):
            return costing.build_cost_summary(scenario='CENTRALIZED',events=pd.DataFrame(),inventory_snapshot=pd.DataFrame(),
                product_master=pd.DataFrame(),route_master=pd.DataFrame(),operating_cost_reference=pd.DataFrame(),
                assumption_register=pd.DataFrame()).summary.iloc[0]

    def test_supported_cost_layers_count_once_without_cogs_or_subtotals(self):
        r=self.calculate();self.assertEqual(r.TLC_Status,'READY');self.assertEqual(r.Total_Logistics_Cost,105.)

    def test_unknown_negative_nonfinite_and_overflow_costs_stay_unavailable(self):
        import pandas as pd
        for v in [None,-1,float('inf'),float('nan'),True]:
            with self.subTest(value=str(v)):
                r=self.calculate(customer=v);self.assertEqual(r.TLC_Status,'NOT_READY');self.assertTrue(pd.isna(r.Total_Logistics_Cost))
        r=self.calculate(supplier=1e308,customer=1e308);self.assertEqual(r.TLC_Status,'NOT_READY')

    def test_provisional_layer_is_not_strict_tlc(self):
        r=self.calculate(status='READY_PROVISIONAL_MONTHLY_BASELINE');self.assertEqual(r.TLC_Status,'NOT_READY')

if __name__=='__main__':unittest.main()
