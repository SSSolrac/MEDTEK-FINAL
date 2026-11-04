"""Real copied catalogs and immutable artifacts; never fit or simulate."""
import unittest,os,json,sys,math,hashlib,io
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'));from release_config import configuration;os.environ.update(configuration());sys.path.insert(0,str(R/'backend'))
from fastapi.testclient import TestClient
from api.staging_main import create_app
from services.scenario_package import frame
from services.staging_settings import StagingSettings,StagingError
from dataclasses import replace
A='a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982';B='e3e08f9ff4af1b65505cf99d41e681f7a07f4a8a33dc8acdcdea4077f0ae8e35';P='/api/staging/v1'
class IntegrationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=create_app();cls.client=TestClient(cls.app)
 def get(self,path):r=self.client.get(P+path);self.assertEqual(r.status_code,200,r.text[:500]);return r.json()
 def test_default_is_presentation_only(self):
  d=self.get('/ui/config');self.assertEqual(d['primary_package_id'],A);self.assertFalse(d['execution_enabled']);self.assertEqual(d['official_selection_status'],'PENDING');self.assertFalse(d['visibility_is_authorization'])
 def test_visibility_flag_does_not_remove_sensitivity_package(self):
  from unittest.mock import patch
  with patch.dict(os.environ,{'ENABLE_SENSITIVITY_SCENARIO':'false'}):self.assertFalse(self.get('/ui/config')['sensitivity_visible']);self.assertEqual(self.get('/ui/forecasts/'+B)['product_count'],758)
 def test_months_exactly_match_saved_sunday_dates(self):
  for key in [A,B]:
   d=self.get('/ui/forecasts/'+key);p=self.app.state.repo.get('package',key);f=frame(self.app.state.repo.artifact(p['forecast_artifact']).read_bytes());f['month']=f.Forecast_Week.str[:7]
   expected=f.groupby('month').Forecast_Qty.sum().to_dict();self.assertEqual(len(d['weekly']),52);self.assertEqual(d['record_count'],39416)
   for r in d['monthly']:self.assertAlmostEqual(r['quantity'],expected[r['period']],places=7)
   self.assertAlmostEqual(math.fsum(x['quantity'] for x in d['monthly']),d['quantity'],places=7)
 def test_product_metadata_and_no_backtest_substitution(self):
  sku=self.get('/ui/forecasts/'+A)['products'][0];a=self.get('/ui/forecasts/'+A+'?product='+sku);b=self.get('/ui/forecasts/'+B+'?product='+sku);self.assertEqual(a['record_count'],52);self.assertEqual(a['product_model']['metrics_status'],'READY');self.assertIsNone(b['product_model']['backtest_metrics']);self.assertEqual(b['october_holdout'],'NOT_VERIFIED')
 def test_history_default_and_real_source_quantity(self):
  d=self.get('/ui/historical');self.assertEqual(d['year'],2025);self.assertEqual(d['evidence'],'SELECTED_2025_SOURCE_BACKED');self.assertAlmostEqual(d['quantity'],428439.9232933333,places=6);self.assertAlmostEqual(sum(x['quantity'] for x in d['regions']),d['quantity'],places=6);self.assertAlmostEqual(sum(x['quantity'] for x in d['categories']),d['quantity'],places=6)
 def test_old_years_are_explicit_aggregate_evidence(self):
  for y in [2021,2022,2023]:
   d=self.get('/ui/historical?year='+str(y));self.assertEqual(d['evidence'],'CORRECTED_AUDIT_DERIVED_SCENARIO');self.assertIsNone(d['regions']);self.assertIsNone(d['categories']);self.assertEqual(d['options']['products'],[])
 def test_exact_2024_details_remain_labeled_constructed(self):
  d=self.get('/ui/historical?year=2024');self.assertEqual(d['evidence'],'SELECTED_2024_SOURCE_BACKED_CONSTRUCTED_SCENARIO');self.assertIsNotNone(d['regions']);self.assertAlmostEqual(d['quantity'],424715.902164,places=6)
 def test_region_and_product_filter_conserve_source(self):
  d=self.get('/ui/historical');q=[]
  for region in d['options']['regions']:
   from urllib.parse import quote
   r=self.get('/ui/historical?region='+quote(region));self.assertEqual(len(r['regions']),1);q.append(r['quantity'])
  self.assertAlmostEqual(sum(q),d['quantity'],places=6);self.assertIn('INTERCO',d['options']['regions']);self.assertIn('UNKNOWN_REGION',d['options']['regions'])
 def test_category_id_field_verified(self):
  cfg=json.loads((Path(os.environ['MEDTEK_PRESENTATION_CONFIG'])).read_text());self.assertEqual(cfg['category_id_field'],'New Product Id');self.assertTrue(any(sku in cfg['category_mapping'] for sku in self.get('/ui/forecasts/'+A)['products']))
 def test_complete_scope_and_unavailable_kpis(self):
  for key in [A,B]:
   d=self.get('/ui/simulation/'+key);self.assertEqual(d['source_products'],758);self.assertEqual(d['source_records'],39416);self.assertIsNone(d['admitted_quantity']);self.assertAlmostEqual(sum(d['conditional_quantities'].values()),d['source_quantity'],places=6);self.assertEqual(sum(d['product_eligibility_counts'].values()),758);self.assertTrue(all(k['value'] is None for k in d['kpis']));self.assertEqual(len(d['kpis']),7);self.assertEqual(d['results'],[]);self.assertIsNone(d['recommendation']['recommended_network'])
 def test_invalid_inputs_not_zero_or_legacy(self):
  for path,status in [('/ui/historical?year=2020',422),('/ui/historical?year=2021&region=NCR',409),('/ui/historical?region=INVALID',422),('/ui/forecasts/'+A+'?product=INVALID',404),('/simulation-runs/latest',404),('/ui/forecasts/'+'0'*64,404)]:self.assertEqual(self.client.get(P+path).status_code,status)
 def test_unapproved_execution_stays_blocked(self):
  r=self.client.post(P+'/simulation-jobs',json={'workload_id':'0'*64,'approval_id':'0'*64,'seed':42,'idempotency_key':'integration-denial'});self.assertEqual(r.status_code,503);self.assertEqual(r.json()['detail']['code'],'EXECUTION_DISABLED');self.assertEqual(self.app.state.repo.list('result'),[])
 def test_distinct_marts_and_unsupported_results(self):
  d=self.get('/ui/automation/'+A);m={x['name']:x for x in d['marts']};self.assertEqual(len(m),5);self.assertEqual(m['kpi']['versions'],[]);self.assertEqual(m['dss']['versions'],[]);self.assertFalse(d['execution_enabled'])
 def test_compliance_source_rejected_as_runtime(self):
  from services.staging_settings import clean_path
  with self.assertRaises(StagingError):clean_path(Path.home()/'Downloads/MedTek-Adviser-Compliance/state')
 def test_forecast_identity_unchanged(self):
  for key,h in [(A,'985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9'),(B,'dd4ee7b42bd3daff7eeb27ee092bd03e35eedf6f5703f5d96db8f1dbf87f066d')]:
   d=self.get('/ui/forecasts/'+key);self.assertEqual(d['forecast_artifact'],h)
if __name__=='__main__':unittest.main(verbosity=2)
