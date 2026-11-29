"""Operational tests use immutable snapshots and a genuine small staged pipeline."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd

from api.routes.recalculation import router, get_recalculation_service
from services.recalculation_service import RecalculationService, ARTIFACTS, STAGES, BACKEND, sha256
from services.source_validation import DATASETS, SourceValidationError, REQUIRED_SALES_COLUMNS
from services.recalculation_service import WorkspaceBusy, WorkspaceNotFound


class RecalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory(prefix='medtek-operational-')
        cls.root=Path(cls.temporary.name);cls.data=cls.root/'sources'
        shutil.copytree(BACKEND/'data/model_ready',cls.data/'model_ready')
        for folder in ['product','stock_transfer','3pl','forwarder_brokerage','2go','simulation_inputs']:
            shutil.copytree(BACKEND/'data/outputs'/folder,cls.data/'outputs'/folder)
        master=pd.read_csv(cls.data/'outputs/product/PRODUCT_SIMULATION_MASTER.csv')
        chosen=master[master.Product_ID.eq('801-DGN-COA-001')]
        if chosen.empty:raise AssertionError('Expected test catalog product is absent.')
        cls.product=str(chosen.iloc[0].Product_ID)
        chosen.to_csv(cls.data/'outputs/product/PRODUCT_SIMULATION_MASTER.csv',index=False)
        for year,filename in [(int(key[-4:]),value) for key,value in DATASETS.items()]:
            cls.sales_frame(year).to_excel(cls.data/'model_ready/sales'/filename,index=False)
        cls.production_before=sha256(BACKEND/'data/medtek_dss.db')

    @classmethod
    def sales_frame(cls,year,quantity=10.):
        dates=pd.date_range(f'{year}-01-01',f'{year}-12-31',freq='W-SUN')
        # Current DEC validation requires positive eligible satellite workload.
        # Use genuine NCR/Visayas/Mindanao coverage rather than weakening that
        # production rule to accept a Manila-only analytical comparison.
        return pd.DataFrame([dict(invoice_date=day,invoice_item_id=cls.product,
            invoice_item_quantity_uom_item_base=quantity,Forecast_Eligible_Flag=True,
            **{'region_(sales)':region,'territory_(sales_new)':region},subcategory='CONSUMABLE',
            customer_id='C_'+region,
            finalCustID='C_'+region,customer_name='Test customer '+region,Location_Code='MANILA')
            for day in dates for region in ['NCR','NORTH VISAYAS','MINDANAO']])


    @classmethod
    def tearDownClass(cls):
        if sha256(BACKEND/'data/medtek_dss.db')!=cls.production_before:
            raise AssertionError('Production database changed during operational tests.')
        cls.temporary.cleanup()

    def setUp(self):
        self.calls=[]
        self.service=RecalculationService(data_root=self.data,workspace_root=self.root/'jobs',stage_executor=self.fake_stage)
        self.token=self.service.create()['run_token']

    def fake_stage(self,runtime,stage,seed):
        self.calls.append(stage)
        if stage=='simulation':
            for key,relative in ARTIFACTS.items():
                target=runtime/relative;target.parent.mkdir(parents=True,exist_ok=True)
                source=BACKEND/relative
                if source.exists():shutil.copy2(source,target)
                else:target.write_text('Check_ID,Status\nTEST,PASS\n')
            # New evaluator is an independently generated artifact; no fake
            # scores or raw-value substitution is needed for the mocked worker.
            from analytics.simulation.weighted_evaluation import build_weighted_evaluation
            evaluation=build_weighted_evaluation(pd.read_csv(runtime/ARTIFACTS['costs']),pd.read_csv(runtime/ARTIFACTS['kpis']))
            (runtime/ARTIFACTS['evaluation']).write_text(json.dumps(evaluation))

    def stream(self,frame=None):
        stream=BytesIO();(self.sales_frame(2025) if frame is None else frame).to_excel(stream,index=False);stream.seek(0);return stream

    def test_versions_preserve_upload_bytes_and_do_not_overwrite_sources(self):
        before=sha256(self.data/'model_ready/sales'/DATASETS['SALES_2025'])
        first=self.service.stage(self.token,'SALES_2025','sales.xlsx',self.stream())
        second=self.service.stage(self.token,'SALES_2025','sales.xlsx',self.stream(self.sales_frame(2025,20.)))
        self.assertNotEqual(first['version'],second['version'])
        workspace=self.service._workspace(self.token)
        self.assertTrue((workspace/first['path']).exists());self.assertTrue((workspace/second['path']).exists())
        self.assertEqual(sha256(self.data/'model_ready/sales'/DATASETS['SALES_2025']),before)
        self.assertEqual(len(json.loads((workspace/'manifest.json').read_text())['uploads']),2)

    def test_schema_extension_unknown_dataset_and_path_safety(self):
        for dataset,filename,stream in [('OTHER','sales.xlsx',self.stream()),('SALES_2025','../sales.xlsx',self.stream()),
                                         ('SALES_2025','sales.csv',BytesIO(b'x')),('SALES_2025','sales.xlsx',BytesIO(b'invalid'))]:
            with self.subTest(dataset=dataset,filename=filename):
                with self.assertRaises(SourceValidationError):self.service.stage(self.token,dataset,filename,stream)
        with self.assertRaises(WorkspaceNotFound):self.service.result('../../data')
        invalid=self.sales_frame(2025).drop(columns=['invoice_date'])
        with self.assertRaises(SourceValidationError):self.service.stage(self.token,'SALES_2025','sales.xlsx',self.stream(invalid))

    def test_validation_gate_blocks_all_analytical_stages(self):
        data=self.root/'invalid_sources';shutil.copytree(self.data,data)
        pd.DataFrame({'bad':[1]}).to_excel(data/'model_ready/sales'/DATASETS['SALES_2025'],index=False)
        service=RecalculationService(data_root=data,workspace_root=self.root/'invalid_jobs',stage_executor=self.fake_stage)
        token=service.create()['run_token'];result=service.validate(token)
        self.assertEqual(result['validation_status'],'NOT_READY')
        with self.assertRaises(WorkspaceBusy):service.calculate(token)
        self.assertEqual(self.calls,[]);self.assertFalse(result['persistence_occurred'])

    def test_stage_order_structured_results_and_no_persistence(self):
        self.assertEqual(self.service.validate(self.token)['validation_status'],'READY')
        result=self.service.calculate(self.token)
        self.assertEqual(self.calls,list(STAGES));self.assertEqual(result['status'],'READY')
        self.assertFalse(result['persistence_occurred']);self.assertTrue(result['workload_hash'])
        self.assertTrue(result['assumption_register_sha256']);self.assertTrue(result['reference_hashes'])
        self.assertEqual(result['recommendation_status'],'PROVISIONAL')
        self.assertEqual(sha256(BACKEND/'data/medtek_dss.db'),self.production_before)

    def test_forecast_failure_stops_before_simulation(self):
        def fail(runtime,stage,seed):
            self.calls.append(stage)
            if stage=='forecast':raise SourceValidationError('Forecast failed safely.')
        self.service.stage_executor=fail;self.service.validate(self.token)
        result=self.service.calculate(self.token)
        self.assertEqual(result['status'],'FAILED');self.assertEqual(self.calls,['preparation','forecast'])
        self.assertFalse(result['persistence_occurred'])

    def test_checksums_rechecked_after_validation(self):
        self.service.validate(self.token)
        workspace=self.service._workspace(self.token)
        (workspace/'inputs/data/outputs/simulation_inputs/SIM_ASSUMPTION_REGISTER.csv').write_text('tampered')
        result=self.service.calculate(self.token)
        self.assertEqual(result['status'],'FAILED');self.assertEqual(self.calls,[])

    def test_same_workspace_execution_is_locked_and_completed_sources_are_frozen(self):
        self.service.validate(self.token)
        self.service.reserve(self.token)
        with self.assertRaises(WorkspaceBusy):self.service.reserve(self.token)
        with self.assertRaises(WorkspaceBusy):self.service.stage(self.token,'SALES_2025','sales.xlsx',self.stream())
        workspace=self.service._workspace(self.token)
        with self.service._lock(workspace):
            with self.assertRaises(WorkspaceBusy):
                with self.service._lock(workspace):pass
        self.service.execute(self.token)
        with self.assertRaises(WorkspaceBusy):self.service.validate(self.token)

    def test_download_tamper_is_detected(self):
        self.service.validate(self.token);self.service.calculate(self.token)
        path=self.service.artifact(self.token,'costs');path.write_text('changed')
        with self.assertRaises(SourceValidationError):self.service.artifact(self.token,'costs')
        with self.assertRaises(WorkspaceNotFound):self.service.artifact(self.token,'../../db')

    def test_production_persistence_path_is_rejected(self):
        with self.assertRaises(ValueError):self.service.persist(self.token,BACKEND/'data/medtek_dss.db')
        self.assertEqual(sha256(BACKEND/'data/medtek_dss.db'),self.production_before)

    def test_failed_explicit_activation_leaves_destination_bytes_unchanged(self):
        self.service.validate(self.token);self.service.calculate(self.token)
        database=self.root/'allowed-copy.db'
        with sqlite3.connect(database) as db:db.execute('CREATE TABLE keep_me (value TEXT)');db.execute("INSERT INTO keep_me VALUES ('original')")
        before=sha256(database)
        with patch('database.migrate_import_registry.migrate_import_registry'), \
             patch('database.import_forecast_outputs.import_forecast_outputs',return_value=1), \
             patch('database.import_simulation_outputs.import_simulation_outputs',side_effect=ValueError('blocked')):
            with self.assertRaises(ValueError):self.service.persist(self.token,database)
        self.assertEqual(sha256(database),before)
        self.assertFalse(self.service.result(self.token)['persistence_occurred'])

    def test_api_workflow_and_user_safe_errors(self):
        app=FastAPI();app.include_router(router);app.dependency_overrides[get_recalculation_service]=lambda:self.service
        with TestClient(app) as client:
            response=client.post('/api/recalculations/workspaces');self.assertEqual(response.status_code,201)
            token=response.json()['run_token']
            self.assertEqual(client.post(f'/api/recalculations/{token}/run',json={'seed':42}).status_code,409)
            upload=client.post(f'/api/recalculations/{token}/sources/SALES_2025',files={'file':('sales.xlsx',self.stream().getvalue())})
            self.assertEqual(upload.status_code,201)
            self.assertEqual(client.post(f'/api/recalculations/{token}/validate').json()['validation_status'],'READY')
            self.assertEqual(client.post(f'/api/recalculations/{token}/run',json={'seed':42}).status_code,202)
            self.assertEqual(client.get(f'/api/recalculations/{token}').json()['status'],'READY')
            self.assertEqual(client.get(f'/api/recalculations/{token}/artifacts/recommendation').status_code,200)
            with patch.dict('os.environ',{},clear=True):
                self.assertEqual(client.post(f'/api/recalculations/{token}/persist',json={}).status_code,503)
            with patch.dict('os.environ',{'MEDTEK_ACTIVATION_DATABASE':str(BACKEND/'data/medtek_dss.db')},clear=True):
                self.assertEqual(client.post(f'/api/recalculations/{token}/persist',json={'confirm_production':True}).status_code,403)
            self.assertEqual(client.get('/api/recalculations/bad-token').status_code,404)
            self.assertEqual(client.post(f'/api/recalculations/{token}/run',json={'seed':'42'}).status_code,422)

    def test_genuine_staged_sales_recalculation_uses_existing_analytics(self):
        # This is intentionally new staged demand, not the seed-42 reference.
        service=RecalculationService(data_root=self.data,workspace_root=self.root/'real_jobs')
        token=service.create()['run_token']
        service.stage(token,'SALES_2025','new-sales.xlsx',self.stream(self.sales_frame(2025,12.)))
        self.assertEqual(service.validate(token)['validation_status'],'READY')
        result=service.calculate(token)
        evidence=service._workspace(token)
        backup_pointer=Path('/tmp/medtek_operational_backup')
        backup_root=Path(backup_pointer.read_text().strip()) if backup_pointer.exists() else None
        if result['status']!='READY':
            if backup_root is not None:
                shutil.copytree(evidence,backup_root/'failed_staged_recalculation_proofs'/token,dirs_exist_ok=True)
            # Keep full private stage diagnostics when the integration fails.
            for log in evidence.glob('*.log'):
                print(log.name,log.read_text()[-6000:])
        self.assertEqual(result['status'],'READY',result['blockers'])
        self.assertEqual(result['forecast_status'],'READY');self.assertEqual(result['simulation_status'],'READY')
        self.assertFalse(result['persistence_occurred'])
        assumptions=pd.read_csv(service.artifact(token,'assumptions'))
        rate=assumptions[assumptions.Parameter.eq('Holding_Cost_Rate_Annual')].iloc[0]
        self.assertEqual(float(rate.Value),.2);self.assertFalse(rate.Applied_Flag)
        self.assertEqual(rate.Status,'PROPOSED_PENDING_ADVISER_APPROVAL')
        costs=pd.read_csv(service.artifact(token,'costs'));self.assertTrue(costs.TLC_Status.eq('NOT_READY').all())
        self.assertEqual(sha256(BACKEND/'data/medtek_dss.db'),self.production_before)
        # An explicit activation test uses an empty temporary schema, never
        # the production path. The direct importer guards remain unchanged.
        from sqlalchemy import create_engine
        from database.database import Base
        from database import models  # Register all ORM tables with Base.metadata.

        database=self.root/'real-activation-copy.db'
        engine=create_engine('sqlite:///'+str(database))
        Base.metadata.create_all(bind=engine)
        engine.dispose()
        activated=service.persist(token,database)
        self.assertTrue(activated['persistence_occurred'])
        self.assertGreater(activated['forecast_run_id'],0);self.assertGreater(activated['simulation_run_id'],0)
        self.assertEqual(sha256(BACKEND/'data/medtek_dss.db'),self.production_before)
        # Preserve proof after temporary fixture cleanup when an
        # external operational-backup location has been configured.
        if backup_root is not None:
            shutil.copytree(evidence,backup_root/'staged_recalculation_proofs'/token,dirs_exist_ok=True)


if __name__=='__main__':unittest.main()
