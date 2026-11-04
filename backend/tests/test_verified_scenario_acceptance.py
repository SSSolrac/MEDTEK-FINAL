"""Acceptance checks read exact saved forecasts; no numerical simulations."""
from pathlib import Path
import tempfile,unittest,json,os
from dataclasses import replace
import pandas as pd
from tests.staging_support import STAGING
from services.staging_settings import StagingSettings,StagingError
from services.scenario_repository import ScenarioRepository
from services.scenario_package import register,KNOWN,validate_forecast,frame
from services.scenario_workload_service import ScenarioWorkloadService
from services.saved_forecast_service import SavedForecastService
from services.scenario_comparison import ScenarioComparison
from database.migrate_staging_schema import initialize
@unittest.skipUnless(os.getenv('MEDTEK_PRIVATE_RELEASE_ROOT'), 'Private verified sales and forecasts required')
class VerifiedScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=STAGING/'test-runs');D=Path.home()/'Downloads'
        cfg=json.loads((STAGING/'staging-config.json').read_text())
        cls.settings=StagingSettings(Path(cls.temp.name)/'state',Path(cls.temp.name)/'state/catalog.db',tuple(Path(x) for x in cfg['MEDTEK_STAGING_INPUT_ROOTS'].split(':')))
        initialize(cls.settings);cls.repo=ScenarioRepository(cls.settings)
        ids=json.loads((STAGING/'evidence/REGISTERED_PACKAGES.json').read_text())
        live_settings=StagingSettings(Path(cfg['MEDTEK_STAGING_ROOT']),Path(cfg['MEDTEK_SCENARIO_CATALOG']),cls.settings.input_roots)
        lr=ScenarioRepository(live_settings);pa=lr.get('package',ids['A'])
        # Independent copies of frozen blobs into a disposable test catalog.
        refs={role:lr.artifact(key) for role,key in pa['references'].items()}
        # Blob paths are read-only sources for this temporary repository.
        cls.settings=replace(cls.settings,input_roots=cls.settings.input_roots+(live_settings.root/'blobs',))
        cls.repo=ScenarioRepository(cls.settings)
        cls.a=register(cls.repo,'A',D/'SALES_FORECAST_OUTPUT.csv',selection_path=D/'FORECAST_MODEL_SELECTION_RESULTS.csv',references=refs)
        cls.b=register(cls.repo,'B',D/'SALES_FORECAST_OUTPUT (1).csv',references=refs)
        cls.assessments={key:ScenarioWorkloadService(cls.repo).assess(key) for key in [cls.a,cls.b]}
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_exact_saved_hashes_idempotency_and_no_official_selection(self):
        for key,label,total in [(self.a,'A',425717.5031884783),(self.b,'B',429412.57094939577)]:
            p=self.repo.get('package',key);self.assertEqual(p['forecast_artifact'],KNOWN[label]['sha256']);self.assertEqual(p['statistics']['products'],758);self.assertEqual(p['statistics']['weekly_records'],39416)
            self.assertAlmostEqual(p['statistics']['quantity'],total,places=8);self.assertFalse(p['official']);self.assertEqual(p['official_selection_status'],'PENDING')
            self.assertEqual(self.repo.put('package',p),key)
            f=SavedForecastService(self.repo).data(key);self.assertTrue(f.groupby('Product_ID').Forecast_Week.nunique().eq(52).all())
    def test_all_product_week_quantities_conserved_in_both_scenarios(self):
        for key,a in self.assessments.items():
            l=frame(self.repo.artifact(a['ledger_artifact']).read_bytes());f=SavedForecastService(self.repo).data(key)
            self.assertEqual(l.Product_ID.nunique(),758);self.assertEqual(len(l.groupby(['Product_ID','Forecast_Week'])),39416)
            actual=l.groupby(['Product_ID','Forecast_Week']).Regional_Forecast_Qty.sum();source=f.set_index(['Product_ID','Forecast_Week']).Forecast_Qty
            self.assertLessEqual(float(abs(actual-source).max()),1e-6);self.assertAlmostEqual(sum(a['conditional_accounting_quantities'].values()),a['source_quantity'],places=6)
            self.assertFalse(l.Simulation_Eligible_Flag.any());self.assertEqual(a['status'],'BLOCKED');self.assertIsNone(a['admitted_quantity'])
            self.assertIn('INTERCO',set(l.Region));self.assertIn('UNKNOWN_REGION',set(l.Region));self.assertEqual(len(self.repo.list('workload')),0)
    def test_real_model_artifacts_not_crossed_and_b_rejects_a_selection(self):
        service=SavedForecastService(self.repo);product=service.data(self.a).Product_ID.iloc[0]
        self.assertEqual(service.metadata(self.a,product)['metrics_status'],'READY');self.assertIsNone(service.metadata(self.b,product)['backtest_metrics'])
        D=Path.home()/'Downloads'
        with self.assertRaises(StagingError):register(self.repo,'B',D/'SALES_FORECAST_OUTPUT (1).csv',selection_path=D/'FORECAST_MODEL_SELECTION_RESULTS.csv')
    def test_saved_sensitivity_and_no_legacy_results(self):
        x=ScenarioComparison(self.repo).compare(self.a,self.b)
        self.assertTrue(x['forecast']['same_keys']);self.assertAlmostEqual(x['forecast']['difference'],3695.0677609174745,places=8)
        from services.staging_result_repository import StagingResultRepository
        self.assertEqual(StagingResultRepository(self.repo).for_package(self.a),[]);self.assertEqual(StagingResultRepository(self.repo).for_package(self.b),[])
