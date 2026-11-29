from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.scoring_rules import manuscript_rule
from api.routes.simulation import router
from database.database import Base,get_db
from database.models import (ForecastRun,SimulationRun,ScenarioResult,CostResult,KPIResult,Recommendation,
    WeightedEvaluation,WeightedScenarioEvaluation,WeightedKPIEvaluation)
from database.weighted_evaluations import persist_evaluation,read_evaluation
from database.migrate_weighted_evaluation import migrate_weighted_evaluation
from database.migrate_import_registry import existing_table_digests

BACKEND=Path(__file__).resolve().parents[1]


class WeightedEvaluationAPITests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
        Base.metadata.create_all(self.engine);self.db=Session(self.engine)
        forecast=ForecastRun(model_type='TEST_FIXTURE',status='READY')
        self.db.add(forecast);self.db.flush()
        self.run=SimulationRun(forecast_run_id=forecast.forecast_run_id,status='READY',random_seed=42,workload_hash='stored')
        self.db.add(self.run);self.db.flush()
        self.costs=[];self.kpis=[]
        for scenario in ['CENTRALIZED','DECENTRALIZED']:
            row=ScenarioResult(simulation_run_id=self.run.simulation_run_id,scenario_name=scenario,status='READY')
            self.db.add(row);self.db.flush()
            self.db.add(CostResult(scenario_result_id=row.scenario_result_id,cost_code='TOTAL_LOGISTICS_COST',
                cost_name='Total Logistics Cost',amount=None,currency='PHP',status='NOT_READY',provisional_flag=False))
            # This ready/provisional diagnostic amount is deliberately never the TLC weighted input.
            self.db.add(CostResult(scenario_result_id=row.scenario_result_id,cost_code='SCENARIO_COMPARABLE_LOGISTICS_COST',
                cost_name='Comparable Cost',amount=100,currency='PHP',status='PROVISIONAL',provisional_flag=True))
            self.costs.append(dict(Scenario=scenario,Total_Logistics_Cost=None,TLC_Status='NOT_READY'))
            for code,value in [('LEAD_TIME',5),('DELIVERY_SERVICE_LEVEL_OTIF',80),('ORDER_FULFILLMENT_RATE',90),
                               ('PRODUCT_AVAILABILITY',95),('STOCKOUT_EVENT_RATE',10),('RESOURCE_UTILIZATION',None)]:
                status='NOT_READY' if value is None else 'READY';unit='days' if code=='LEAD_TIME' else '%'
                self.kpis.append(dict(Scenario=scenario,KPI_Code=code,Value=value,Status=status,Unit=unit))
                self.db.add(KPIResult(scenario_result_id=row.scenario_result_id,kpi_code=code,kpi_name=code,
                                      value=value,status=status,unit=unit))
        self.db.add(Recommendation(simulation_run_id=self.run.simulation_run_id,status='PROVISIONAL',
            recommended_scenario=None,cost_winner='DECENTRALIZED',service_winner='DECENTRALIZED',
            cost_comparison_status='PROVISIONAL',service_comparison_status='READY',
            recommendation_summary='Stored diagnostic summary',rationale='Stored diagnostic rationale'))
        self.db.commit()
        app=FastAPI();app.include_router(router)
        def test_db():yield self.db
        app.dependency_overrides[get_db]=test_db;self.client=TestClient(app)

    def tearDown(self):self.client.close();self.db.close();self.engine.dispose()
    def evaluation(self):return build_weighted_evaluation(pd.DataFrame(self.costs),pd.DataFrame(self.kpis))
    def url(self,name):return f'/api/simulation/runs/{self.run.simulation_run_id}/{name}'

    def test_evaluation_endpoint_legacy_contract(self):
        response=self.client.get(self.url('evaluation'));self.assertEqual(response.status_code,200)
        data=response.json();self.assertEqual(data['evaluation_status'],'NOT_READY')
        self.assertEqual(data['scoring_rule_version'],'MANUSCRIPT_WEIGHTED_V1');self.assertTrue(data['evaluation_blockers'])
        self.assertIsNone(data['centralized_score']);self.assertIsNone(data['decentralized_score']);self.assertIsNone(data['score_difference'])
        self.assertEqual(data['evidence_origin'],'READ_ONLY_LEGACY_RECONSTRUCTION')
        self.assertEqual(len(data['scenarios']),2)
        for scenario in data['scenarios']:
            self.assertEqual(len(scenario['items']),7)
            self.assertEqual(sum(item['weight'] for item in scenario['items']),100)
            for item in scenario['items']:self.assertIsNone(item['normalized_score'])
        self.assertEqual(self.db.query(WeightedEvaluation).count(),0)

    def test_recommendation_backward_compatible_keys_values_and_alias(self):
        data=self.client.get(self.url('recommendation')).json()
        expected={'simulation_run_id','status','recommended_scenario','cost_winner','service_winner',
            'cost_comparison_status','service_comparison_status','summary','recommendation_summary','rationale'}
        self.assertTrue(expected.issubset(data))
        self.assertEqual(data['status'],'PROVISIONAL');self.assertEqual(data['cost_winner'],'DECENTRALIZED')
        self.assertEqual(data['summary'],'Stored diagnostic summary');self.assertEqual(data['summary'],data['recommendation_summary'])
        self.assertEqual(data['rationale'],'Stored diagnostic rationale');self.assertEqual(data['evaluation_status'],'NOT_READY')
        self.assertIsNone(data['recommended_scenario'])

    def test_legacy_authoritative_diagnostic_winner_is_withheld_without_weighted_readiness(self):
        record=self.db.query(Recommendation).first();record.status='READY';record.recommended_scenario='DECENTRALIZED';self.db.commit()
        data=self.client.get(self.url('recommendation')).json()
        self.assertEqual(data['status'],'NOT_READY');self.assertIsNone(data['recommended_scenario'])
        self.assertEqual(data['diagnostic_recommended_scenario'],'DECENTRALIZED')
        self.assertEqual(self.db.query(Recommendation).first().recommended_scenario,'DECENTRALIZED') # no stored-row rewrite

    def test_persistence_round_trip_normalized_items_and_provenance(self):
        evaluation=self.evaluation();record=persist_evaluation(self.db,self.run.simulation_run_id,evaluation);self.db.commit()
        self.assertEqual(self.db.query(WeightedScenarioEvaluation).count(),2)
        self.assertEqual(self.db.query(WeightedKPIEvaluation).count(),14)
        stored=self.db.query(WeightedEvaluation).one()
        self.assertEqual(json.loads(stored.rule_json),evaluation['scoring_rule']);self.assertEqual(stored.scoring_rule_sha256,evaluation['scoring_rule_sha256'])
        self.assertIsNotNone(stored.created_at)
        ru=self.db.query(WeightedKPIEvaluation).filter(WeightedKPIEvaluation.kpi_code=='RESOURCE_UTILIZATION').first()
        self.assertEqual(float(ru.weight),5);self.assertEqual(ru.raw_status,'NOT_READY');self.assertIsNone(ru.weighted_contribution)
        self.assertEqual(json.loads(ru.provenance_json)['benchmark_provenance'],'MANUSCRIPT_PROPOSED_BENCHMARK')
        read=read_evaluation(self.db,self.run.simulation_run_id)
        for key,value in evaluation.items():self.assertEqual(read[key],value)
        self.assertEqual(self.client.get(self.url('evaluation')).json()['evidence_origin'],'STORED_EVALUATION')

    def test_rule_version_content_cannot_be_silently_changed(self):
        e=self.evaluation();persist_evaluation(self.db,self.run.simulation_run_id,e);self.db.commit()
        changed=self.evaluation();changed['scoring_rule_sha256']='0'*64
        with self.assertRaises(ValueError):persist_evaluation(self.db,self.run.simulation_run_id,changed)

    def test_missing_run_404(self):self.assertEqual(self.client.get('/api/simulation/runs/999999/evaluation').status_code,404)

    @unittest.skipUnless((BACKEND/"data/medtek_dss.db").is_file() and (BACKEND/"data/medtek_dss.db").stat().st_size > 0, "Requires private legacy database; never copy it into an integration checkout")
    def test_existing_production_run_retrievable_without_schema_or_byte_change(self):
        production=BACKEND/'data/medtek_dss.db';before=hashlib.sha256(production.read_bytes()).hexdigest()
        # Real read-only SQL connection; no activation or migration is invoked.
        engine=create_engine('sqlite:///file:'+str(production)+'?mode=ro&uri=true')
        with Session(engine) as db:
            app=FastAPI();app.include_router(router)
            def readonly():yield db
            app.dependency_overrides[get_db]=readonly
            with TestClient(app) as client:
                evaluation=client.get('/api/simulation/runs/1/evaluation')
                self.assertEqual(evaluation.status_code,200);self.assertEqual(evaluation.json()['evaluation_status'],'NOT_READY')
                self.assertEqual(client.get('/api/simulation/runs/1/recommendation').status_code,200)
                self.assertEqual(client.get('/api/simulation/runs/1/kpis').status_code,200)
                self.assertEqual(client.get('/api/simulation/runs/1/costs').status_code,200)
        engine.dispose();self.assertEqual(hashlib.sha256(production.read_bytes()).hexdigest(),before)

    @unittest.skipUnless((BACKEND/"data/medtek_dss.db").is_file() and (BACKEND/"data/medtek_dss.db").stat().st_size > 0, "Requires private legacy database; never copy it into an integration checkout")
    def test_additive_copy_migration_preserves_old_rows_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'copy.db';production=BACKEND/'data/medtek_dss.db'
            with closing(sqlite3.connect(production.resolve().as_uri()+'?mode=ro',uri=True)) as source,closing(sqlite3.connect(path)) as destination:source.backup(destination)
            engine=create_engine('sqlite:///'+str(path))
            with engine.connect() as connection:before=existing_table_digests(connection)
            migrate_weighted_evaluation(path)
            with engine.connect() as connection:
                self.assertEqual(existing_table_digests(connection,before),before)
                complete=existing_table_digests(connection)
            migrate_weighted_evaluation(path)
            with engine.connect() as connection:self.assertEqual(existing_table_digests(connection),complete)
            engine.dispose()

    @unittest.skipUnless((BACKEND/"data/medtek_dss.db").is_file() and (BACKEND/"data/medtek_dss.db").stat().st_size > 0, "Requires private legacy database; never copy it into an integration checkout")
    def test_weighted_migration_rejects_production_and_alias(self):
        path=BACKEND/'data/medtek_dss.db';before=hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):migrate_weighted_evaluation(path)
        with tempfile.TemporaryDirectory() as directory:
            alias=Path(directory)/'alias.db';alias.symlink_to(path)
            with self.assertRaises(ValueError):migrate_weighted_evaluation(alias)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)


if __name__=='__main__':unittest.main()
