"""Actual numerical engineering fixtures, distinct from mocked legacy integration tests."""
import unittest,json,os,sys,copy,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'));from release_config import configuration;os.environ.update(configuration());sys.path.insert(0,str(R/'backend'))
from services.staging_settings import StagingSettings,StagingError
from services.scenario_repository import ScenarioRepository
from database.migrate_staging_schema import initialize
from whatif.service import WhatIfService
from whatif.profiles import template,D
from whatif.fixtures import FIXTURE_ID
from fastapi.testclient import TestClient
from api.staging_main import create_app
P='/api/staging/v1/whatif'
class WhatIfTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=R/'backend/test-runs');root=Path(self.temp.name);self.settings=replace(StagingSettings.from_env(),root=root,database=root/'catalog.db');initialize(self.settings);self.repo=ScenarioRepository(self.settings);self.s=WhatIfService(self.repo);self.env=patch.dict(os.environ,{'MEDTEK_WHATIF_FIXTURES_ENABLED':'1'});self.env.start()
 def tearDown(self):self.env.stop();self.temp.cleanup()
 def profile(self,changes=None):
  p=template()
  for k,v in (changes or {}).items():p['parameters'][k].update(value=v,input_type='UNAVAILABLE' if v is None else 'MODELED_ASSUMPTION')
  return self.s.save_profile(p)['profile_id']
 def run_pair(self,changes=None):return self.s.run(dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=self.profile(changes),fixture_id=FIXTURE_ID))
 def k(self,n,code):return next(k['value'] for k in n['kpis'] if k['code']==code)
 def test_actual_fixture_executes_both_seven_kpis(self):
  r=self.run_pair();self.assertEqual(len(r['networks']),2);self.assertEqual(r['accounting']['source_quantity'],63);self.assertEqual(r['accounting']['admitted_quantity'],58);self.assertEqual(r['accounting']['excluded_quantity'],5)
  for n in r['networks']:
   self.assertEqual(len(n['kpis']),7);self.assertTrue(all(k['status']=='READY_MODELED' and k['value'] is not None for k in n['kpis']));self.assertTrue(n['checks']['inventory_conservation']);self.assertTrue(n['checks']['unique_supplier_shipments']);self.assertEqual(n['checks']['delivered_quantity'],58.)
  self.assertIsNone(r['package_id']);self.assertIsNone(r['recommended_network']);self.assertFalse(r['operationally_validated'])
 def test_hand_calculated_default_cost_and_inventory(self):
  r=self.run_pair();a,b=r['networks'];self.assertAlmostEqual(sum(i['Inventory_Quantity_Day_Area'] for i in a['inventory']),568);self.assertAlmostEqual(sum(i['Inventory_Quantity_Day_Area'] for i in b['inventory']),1460)
  self.assertAlmostEqual(self.k(a,'TOTAL_LOGISTICS_COST'),120+184+568*10*.12/365+150+11.6)
  self.assertAlmostEqual(self.k(b,'TOTAL_LOGISTICS_COST'),162+114+1460*10*.12/365+330+11.6)
  self.assertAlmostEqual(self.k(a,'ORDER_FULFILLMENT_RATE'),45/58*100);self.assertAlmostEqual(self.k(b,'ORDER_FULFILLMENT_RATE'),100)
  for code,av,bv in [('LEAD_TIME',3.4,2.2),('DELIVERY_SERVICE_LEVEL_OTIF',80,100),('STOCKOUT_OCCURRENCE',2,0),('PRODUCT_AVAILABILITY',58/60*100,100)]:self.assertAlmostEqual(self.k(a,code),av);self.assertAlmostEqual(self.k(b,code),bv)
  self.assertAlmostEqual(self.k(a,'RESOURCE_UTILIZATION'),116/(100*30)*100);self.assertAlmostEqual(self.k(b,'RESOURCE_UTILIZATION'),116/(100*4*30)*100)
 def test_no_duplicate_costs_handling_and_warehouse(self):
  r=self.run_pair()
  for n in r['networks']:
   c=n['cost_components'];self.assertEqual(len(c),6);self.assertEqual(len({x['code'] for x in c}),6);self.assertAlmostEqual(sum(x['value'] for x in c),n['total_logistics_cost']);self.assertAlmostEqual(next(x['value'] for x in c if x['code']=='LABOR_HANDLING'),11.6)
 def test_zero_inventory_backorders_do_not_go_negative(self):
  r=self.run_pair({'opening_inventory_units':0})
  for n in r['networks']:
   self.assertGreater(self.k(n,'STOCKOUT_OCCURRENCE'),0);self.assertTrue(all(i['Final_On_Hand']>=0 and i['Final_Backorders']==0 for i in n['inventory']));self.assertEqual(n['checks']['delivered_quantity'],58)
 def test_zero_supplier_duration_order_before_receipt(self):
  r=self.run_pair({k:0 for k in D if k.startswith('supplier_days_')})
  for n in r['networks']:self.assertEqual(self.k(n,'ORDER_FULFILLMENT_RATE'),100);self.assertEqual(self.k(n,'STOCKOUT_OCCURRENCE'),0)
 def test_full_fallback_conserves_quantities(self):
  r=self.run_pair({'stock_cebu':False,'stock_cdo':False,'stock_davao':False});a,b=r['networks'];self.assertEqual(b['active_hubs'],['MANILA']);self.assertEqual(self.k(a,'TOTAL_LOGISTICS_COST'),self.k(b,'TOTAL_LOGISTICS_COST'));self.assertEqual(a['checks']['received_supplier_shipments'],b['checks']['received_supplier_shipments'])
 def test_partial_fallback_no_duplicates(self):
  n=self.run_pair({'stock_cdo':False})['networks'][1];self.assertNotIn('CDO',n['active_hubs']);self.assertTrue(n['checks']['demand_conservation']);self.assertEqual(len({r['Shipment_ID'] for r in n['supplier_plan']}),len(n['supplier_plan']))
 def test_disabled_fallback_fails_explicitly(self):
  with self.assertRaises(StagingError) as cm:self.run_pair({'manila_fallback':False})
  self.assertEqual(cm.exception.code,'WHATIF_INPUTS_BLOCKED')
 def test_require_coverage_policy_blocks_shortage_and_accepts_sufficient(self):
  with self.assertRaises(StagingError):self.run_pair({'replenishment_policy':'REQUIRE_OPENING_COVERAGE','opening_inventory_units':0})
  r=self.run_pair({'replenishment_policy':'REQUIRE_OPENING_COVERAGE','opening_inventory_units':30})
  for n in r['networks']:self.assertTrue(n['checks']['demand_conservation'])
 def test_missing_cost_partial_not_complete_tlc(self):
  n=self.run_pair({'unit_value':None})['networks'][0];self.assertIsNone(self.k(n,'TOTAL_LOGISTICS_COST'));self.assertGreater(n['partial_cost_subtotal'],0);self.assertIsNone(next(c['value'] for c in n['cost_components'] if c['code']=='INVENTORY_HOLDING'))
 def test_all_costs_unavailable_never_subtotal_zero(self):
  missing={k:None for k in ['inbound_per_unit_manila','inbound_per_unit_regional','delivery_per_unit_manila','delivery_per_unit_regional','unit_value','warehouse_per_day_manila','warehouse_per_day_regional','labor_per_handling_unit','other_per_day']}
  for n in self.run_pair(missing)['networks']:self.assertIsNone(n['partial_cost_subtotal']);self.assertIsNone(n['total_logistics_cost']);self.assertTrue(all(c['value'] is None for c in n['cost_components']));self.assertEqual(next(k['status'] for k in n['kpis'] if k['code']=='TOTAL_LOGISTICS_COST'),'UNAVAILABLE')
 def test_capacity_missing_and_overload_not_clamped(self):
  n=self.run_pair({'handling_capacity_per_day':None})['networks'][0];self.assertIsNone(self.k(n,'RESOURCE_UTILIZATION'))
  n=self.run_pair({'handling_capacity_per_day':.01})['networks'][0];self.assertGreater(self.k(n,'RESOURCE_UTILIZATION'),100);self.assertTrue(n['resource']['over_capacity'])
 def test_storage_resource_hand_formula(self):
  n=self.run_pair({'resource_basis':'STORAGE'})['networks'][0];self.assertAlmostEqual(self.k(n,'RESOURCE_UTILIZATION'),568/(100*30)*100)
 def test_unavailable_flow_never_runs(self):
  with patch('whatif.service.WhatIfDirectSimulation.run',side_effect=AssertionError('Must not execute')):
   with self.assertRaises(StagingError) as cm:self.run_pair({'supplier_days_cebu':None})
  self.assertEqual(cm.exception.code,'WHATIF_INPUTS_NOT_READY')
 def test_horizon_truncation_rejected(self):
  with self.assertRaises(StagingError):self.run_pair({'supplier_days_manila':90,'evaluation_horizon_days':14})
 def test_invalid_values_metadata_and_types(self):
  for k,value in [('opening_inventory_units',True),('supplier_days_manila',-1),('unit_value',float('inf')),('holding_annual_rate',2),('stock_cebu','true'),('resource_basis','NONSENSE')]:
   with self.subTest(k=k):
    with self.assertRaises(StagingError):self.profile({k:value})
  for edit in ['unit','source','justification']:
   p=template();p['parameters']['unit_value'][edit]=''
   with self.assertRaises(StagingError):self.s.save_profile(p)
 def test_unverified_source_claim_rejected(self):
  p=template();p['parameters']['unit_value']['input_type']='VERIFIED'
  with self.assertRaises(StagingError):self.s.save_profile(p)
 def test_profile_immutability_idempotency_and_tamper(self):
  id1=self.profile();self.assertEqual(id1,self.profile());self.assertNotEqual(id1,self.profile({'opening_inventory_units':11}));p=self.s.root/'profiles'/(id1+'.json');p.write_text('{}')
  with self.assertRaises(StagingError):self.s.get('profiles',id1)
 def test_exact_run_reproducibility_and_code_lineage(self):
  r=self.run_pair();r2=self.run_pair();self.assertEqual(r,r2);self.assertEqual(self.s.result(r['run_id'])['run_id'],r['run_id'])
  with patch.object(self.s,'fingerprint',return_value='changed'):
   with self.assertRaises(StagingError):self.s.result(r['run_id'])
 def test_sensitivity_inventory_demand_constant(self):
  pid=self.profile();r=self.s.sensitivity(dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=pid,fixture_id=FIXTURE_ID,parameter='opening_inventory_units',values=[0,30]));self.assertEqual(len(r['variants']),2);self.assertTrue(all(v['workload_hash']==r['workload_hash'] for v in r['variants']));self.assertIsNone(r['recommended_network']);a,b=r['variants'];self.assertNotEqual(a['networks'][0]['kpis'],b['networks'][0]['kpis'])
 def test_capacity_sensitivity_changes_utilization_not_flow(self):
  request=dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=self.profile(),fixture_id=FIXTURE_ID,parameter='handling_capacity_per_day',values=[50,100]);r=self.s.sensitivity(request);a,b=r['variants'];self.assertAlmostEqual(self.k(a['networks'][0],'RESOURCE_UTILIZATION'),2*self.k(b['networks'][0],'RESOURCE_UTILIZATION'));self.assertEqual(self.k(a['networks'][0],'LEAD_TIME'),self.k(b['networks'][0],'LEAD_TIME'))
 def test_authorization_classes_and_false_ack(self):
  for execution_class,ack in [('CAPSTONE_EXPERIMENT',True),('OPERATIONAL',True),('ENGINEERING_FIXTURE',False),('ENGINEERING_FIXTURE',1)]:
   with self.assertRaises(StagingError):self.s.run(dict(execution_class=execution_class,acknowledge_fixture=ack,seed=42,profile_id=self.profile(),fixture_id=FIXTURE_ID))
  with patch.dict(os.environ,{'MEDTEK_WHATIF_FIXTURES_ENABLED':'0'}):
   with self.assertRaises(StagingError) as cm:self.run_pair()
   self.assertEqual(cm.exception.code,'WHATIF_FIXTURES_DISABLED')
 def test_cannot_inject_business_workload_or_approve_parameter(self):
  request=dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=self.profile(),fixture_id=FIXTURE_ID,package_id='real')
  with self.assertRaises(StagingError):self.s.run(request)
  p=template();p['parameters']['unit_value']['approval_required']=True;pid=self.s.save_profile(p)['profile_id']
  with self.assertRaises(StagingError):self.s.run({k:v for k,v in dict(request,profile_id=pid).items() if k!='package_id'})
 def test_missing_inapplicable_regional_cost_does_not_block_central_tlc(self):
  a,b=self.run_pair({'inbound_per_unit_regional':None})['networks'];self.assertIsNotNone(self.k(a,'TOTAL_LOGISTICS_COST'));self.assertIsNone(self.k(b,'TOTAL_LOGISTICS_COST'))
 def test_promise_changes_service_without_changing_transit(self):
  a=self.run_pair({'promised_delivery_days':1})['networks'][0];b=self.run_pair({'promised_delivery_days':10})['networks'][0];self.assertEqual(self.k(a,'LEAD_TIME'),self.k(b,'LEAD_TIME'));self.assertLess(self.k(a,'DELIVERY_SERVICE_LEVEL_OTIF'),self.k(b,'DELIVERY_SERVICE_LEVEL_OTIF'))
  for n in [a,b]:self.assertTrue(all('independent modeled delivery promise' in e['Notes'] for e in n['events'] if e['Event_Type']=='DELIVERY_COMPLETED'))
 def test_cost_and_lead_sensitivity_preserve_demand(self):
  base=dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=self.profile(),fixture_id=FIXTURE_ID)
  for parameter,values in [('delivery_per_unit_manila',[1,5]),('supplier_days_manila',[1,6])]:
   r=self.s.sensitivity(dict(base,parameter=parameter,values=values));self.assertTrue(all(v['workload_hash']==r['workload_hash'] for v in r['variants']));code='TOTAL_LOGISTICS_COST' if parameter.startswith('delivery') else 'LEAD_TIME';self.assertNotEqual(self.k(r['variants'][0]['networks'][0],code),self.k(r['variants'][1]['networks'][0],code))
 def test_sensitivity_invalid_parameters_and_horizon_block(self):
  base=dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=self.profile(),fixture_id=FIXTURE_ID,values=[14,30])
  for parameter in [{},'evaluation_horizon_days','INVALID']:
   with self.assertRaises(StagingError):self.s.sensitivity(dict(base,parameter=parameter))
 def test_reproducible_partial_results_across_process_hash_seeds(self):
  import subprocess
  code="""import os,sys,json,tempfile
from pathlib import Path
from dataclasses import replace
sys.path.insert(0,str(Path('backend').resolve()))
from services.staging_settings import StagingSettings
from services.scenario_repository import ScenarioRepository
from database.migrate_staging_schema import initialize
from whatif.profiles import template
from whatif.service import WhatIfService
with tempfile.TemporaryDirectory(dir='backend/test-runs') as tmp:
 root=Path(tmp).resolve();settings=replace(StagingSettings.from_env(),root=root,database=root/'catalog.db');initialize(settings);svc=WhatIfService(ScenarioRepository(settings));p=template()
 for k in ['inbound_per_unit_manila','inbound_per_unit_regional']:p['parameters'][k].update(value=None,input_type='UNAVAILABLE')
 pid=svc.save_profile(p)['profile_id'];r=svc.run(dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=pid,fixture_id='ENGINEERING_TWO_WEEK_V1'));print(r['run_id'])
"""
  ids=[subprocess.check_output([sys.executable,'-c',code],cwd=R,env=dict(os.environ,PYTHONHASHSEED=seed,PYTHONDONTWRITEBYTECODE='1'),text=True).strip() for seed in ['1','999']];self.assertEqual(ids[0],ids[1])
 def test_all_new_api_operations_real_calculation_and_export(self):
  c=TestClient(create_app(self.settings));self.assertEqual(c.get(P+'/capabilities').status_code,200);p=c.get(P+'/profile-template').json();r=c.post(P+'/profiles',json=p);self.assertEqual(r.status_code,200);pid=r.json()['profile_id'];self.assertEqual(c.get(P+'/profiles/'+pid).status_code,200);body=dict(execution_class='ENGINEERING_FIXTURE',acknowledge_fixture=True,seed=42,profile_id=pid,fixture_id=FIXTURE_ID);r=c.post(P+'/runs',json=body);self.assertEqual(r.status_code,200,r.text);rid=r.json()['run_id'];self.assertEqual(c.get(P+'/runs/'+rid).status_code,200);export=c.get(P+'/runs/'+rid+'/export');self.assertEqual(export.status_code,200);self.assertIn('attachment',export.headers['content-disposition']);self.assertEqual(export.json()['run_id'],rid);r=c.post(P+'/sensitivity',json=dict(body,parameter='opening_inventory_units',values=[0,30]));self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(c.get(P+'/runs/latest').status_code,404);self.assertEqual(c.post(P+'/runs',json=dict(body,execution_class='OPERATIONAL')).status_code,403);self.assertEqual(c.post(P+'/runs',json=dict(body,seed=True)).status_code,422)
  self.assertEqual(self.repo.list('result'),[]);self.assertEqual(self.repo.list('workload'),[])
if __name__=='__main__':unittest.main(verbosity=2)
