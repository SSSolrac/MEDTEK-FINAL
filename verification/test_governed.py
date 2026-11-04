"""Company inputs: static only. All event queues: exact server-built miniature data."""
import unittest,os,sys,json,tempfile,copy,hashlib
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import pandas as pd
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'));sys.path.insert(0,str(R/'backend'));from release_config import configuration;os.environ.update(configuration());os.environ['MEDTEK_WHATIF_FIXTURES_ENABLED']='1'
from governed.adapter import Adapter,identity,canonical,sha,SCOPES,KPI_CODES
from governed.fixtures import build
from governed.service import run_fixture,get_result,authorize,PACKAGE
from governed.engine_bridge import PairedExperimentEngine
from governed.metrics import compute
from services.staging_settings import StagingSettings,StagingError
from database.migrate_staging_schema import initialize
from api.staging_main import create_app
from fastapi.testclient import TestClient
P='/api/staging/v1/governed'
class AdapterTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.company={}
  with patch('governed.engine_bridge.PairedExperimentEngine.__init__',side_effect=AssertionError('No company constructor')):
   for code in SCOPES:
    for n in ['CENTRALIZED','DECENTRALIZED']:cls.company[(code,n)]=Adapter(PACKAGE).load(n,code)
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=R/'backend/test-runs');self.root=Path(self.temp.name);self.adapter=build(self.root/'fixture',PACKAGE)
 def tearDown(self):self.temp.cleanup()
 def config(self,n='CENTRALIZED'):return json.loads((self.adapter.root/(n+'_EXPERIMENT_PROFILE.json')).read_text())
 def rehash(self,c):c['configuration_id']=identity({k:v for k,v in c.items() if k!='configuration_id'});return c
 def update_ref(self,c,ref,fn):
  p=self.adapter.root/ref['path'];fn(p);ref['sha256']=sha(p);return self.rehash(c)
 def demo(self,scope='COSTED476',seed=42):return run_fixture(dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope=scope,seed=seed),self.root)
 def engine(self,t):
  frames={k:v.copy() for k,v in t.frames.items()};frames['supplier_routes']['Status']='APPROVED';return PairedExperimentEngine(scenario=t.config['network'],whatif_values=t.values,demand=t.demand,random_seed=42,**frames)
 def test_company_four_structural_translations_and_no_execution(self):
  for (scope,n),t in self.company.items():
   self.assertEqual(len(t.products),SCOPES[scope][0]);self.assertAlmostEqual(t.accounting['proposed_quantity'],SCOPES[scope][1],places=8);self.assertEqual(t.summary()['execution_state'],'DENIED');self.assertEqual(set(t.frames['supplier_routes'].Status),{'PENDING_APPROVAL'})
 def test_company_network_parity_and_complete_accounting(self):
  for code in SCOPES:
   a=self.company[(code,'CENTRALIZED')];b=self.company[(code,'DECENTRALIZED')];self.assertEqual(a.lineage['engine_demand_sha256'],b.lineage['engine_demand_sha256']);self.assertEqual(a.lineage['source_demand_sha256'],b.lineage['source_demand_sha256']);self.assertAlmostEqual(a.accounting['proposed_quantity']+a.accounting['complement_quantity'],425717.5031884783,places=8);self.assertEqual(a.accounting['source_products'],758);self.assertEqual(a.accounting['source_records'],39416)
 def test_company_pending_cost_and_no_old_result(self):
  for t in self.company.values():
   s=t.summary();self.assertTrue(all(k['value'] is None for k in s['kpis']));self.assertIsNone(s['accounting']['actual_admitted_quantity']);self.assertNotIn('736',t.lineage.values());self.assertEqual(t.config['authorization'],'DENIED')
 def test_minis_both_schemas_transform_heterogeneous_units(self):
  for n in ['CENTRALIZED','DECENTRALIZED']:
   for code in SCOPES:
    t=self.adapter.load(n,code);self.assertTrue(t.demand.Simulation_Eligible_Flag.all());self.assertEqual(t.products['ENG-P1']['Base_UOM'],'PC')
    if code=='FLOW549':self.assertEqual(t.products['ENG-P2']['Base_UOM'],'BOX');self.assertIsNone(t.products['ENG-P2']['Unit_Cost_PHP'])
 def test_fixture_flow_partial_and_costed_allseven(self):
  for scope in SCOPES:
   b=self.demo(scope)
   for n in b['networks']:
    self.assertEqual(len(n['kpis']),7);k={x['code']:x for x in n['kpis']};self.assertEqual(set(k),set(KPI_CODES));self.assertEqual(n['stock_checks'],'PASS')
    if scope=='COSTED476':self.assertTrue(all(x['status']=='READY_MODELED' for x in k.values()))
    else:self.assertIsNone(k['TOTAL_LOGISTICS_COST']['value']);self.assertEqual(k['TOTAL_LOGISTICS_COST']['status'],'PARTIAL_COST_ONLY')
   self.assertIsNone(b['forecast_package_id']);self.assertFalse(b['company_workload_executed']);self.assertIsNone(b['recommended_network'])
 def test_deterministic_result_and_retrieval(self):
  a=self.demo();b=self.demo();self.assertEqual(a,b);self.assertEqual(get_result(a['run_id'],self.root),a)
 def test_capstone_and_official_denied_before_loading_or_constructor(self):
  with patch('governed.service.build',side_effect=AssertionError('No company data loading')),patch('governed.service.PairedExperimentEngine',side_effect=AssertionError('No execution')):
   for kind in ['CAPSTONE_EXPERIMENT','OFFICIAL_OPERATIONAL']:
    with self.assertRaises(StagingError) as cm:run_fixture(dict(execution_class=kind,scope='FLOW549',approved=True),self.root)
    self.assertEqual(cm.exception.status,403)
 def test_demo_injection_and_false_ack_denied(self):
  request=dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope='FLOW549',seed=42)
  for change in [{'package_id':'real'},{'demand':[]},{'acknowledge_fixture':1},{'seed':True},{'seed':-1},{'scope':'758'},{'scope':{}},{'scope':[]},{'approved':True}]:
   with self.subTest(change=change):
    with self.assertRaises(StagingError):authorize(dict(request,**change))
 def test_config_tamper_and_forged_approval(self):
  c=self.config();c['authorization']='APPROVED'
  with self.assertRaisesRegex(ValueError,'CONFIGURATION_INTEGRITY'):self.adapter.translate(c,'FLOW549')
  with self.assertRaisesRegex(ValueError,'PROPOSED_APPROVAL'):self.adapter.translate(self.rehash(c),'FLOW549')
 def test_ref_escape_or_tampering_rejected(self):
  c=self.config();c['forecast_file']['path']='../anything.csv'
  with self.assertRaisesRegex(ValueError,'REFERENCE_INTEGRITY'):self.adapter.translate(self.rehash(c),'FLOW549')
 def test_bad_units_not_silently_converted(self):
  c=self.config();r=c['scopes']['FLOW549']['product_inputs']
  def edit(p):x=json.loads(p.read_text());x[0]['Base_UOM']='CARTON';p.write_bytes(canonical(x))
  self.update_ref(c,r,edit)
  with self.assertRaisesRegex(ValueError,'MASTER_IDENTITY_OR_UOM'):self.adapter.translate(c,'FLOW549')
 def test_duplicate_master_identity_rejected(self):
  c=self.config();p=self.adapter.root/'inputs/references/master.csv';f=pd.read_csv(p);pd.concat([f,f.iloc[:1]]).to_csv(p,index=False);c['forecast']['references']['master']=sha(p)
  with self.assertRaisesRegex(ValueError,'MASTER_IDENTITY_OR_UOM'):self.adapter.translate(self.rehash(c),'FLOW549')
 def test_missing_costed_price_is_not_zero(self):
  c=self.config();r=c['scopes']['COSTED476']['product_inputs']
  def edit(p):x=json.loads(p.read_text());x[0]['Unit_Cost_PHP']=None;p.write_bytes(canonical(x))
  self.update_ref(c,r,edit)
  with self.assertRaisesRegex(ValueError,'COSTED_SCOPE_INCOMPLETE'):self.adapter.translate(c,'COSTED476')
 def test_negative_or_boolean_quantity_rejected(self):
  c=self.config();r=c['scopes']['FLOW549']['demand']
  def edit(p):f=pd.read_csv(p);f.loc[0,'Regional_Forecast_Qty']=-1;f.to_csv(p,index=False)
  self.update_ref(c,r,edit)
  with self.assertRaisesRegex(ValueError,'INVALID_NUMBER'):self.adapter.translate(c,'FLOW549')
 def test_source_unit_mismatch_detected(self):
  c=self.config();r=c['scopes']['FLOW549']['demand']
  def edit(p):f=pd.read_csv(p);f.loc[0,'Base_UOM']='BOTTLE';f.to_csv(p,index=False)
  self.update_ref(c,r,edit)
  with self.assertRaisesRegex(ValueError,'BASE_UOM_MISMATCH'):self.adapter.translate(c,'FLOW549')
 def test_scope_demand_quantity_mismatch(self):
  c=self.config();c['scopes']['FLOW549']['quantity']+=1
  with self.assertRaisesRegex(ValueError,'SCOPE_TOTAL'):self.adapter.translate(self.rehash(c),'FLOW549')
 def test_topology_loop_and_missing_hub_rejected(self):
  c=self.config('DECENTRALIZED');c['edges'].append(['MANILA','MANILA'])
  with self.assertRaisesRegex(ValueError,'NETWORK_TOPOLOGY'):self.adapter.translate(self.rehash(c),'FLOW549')
 def test_missing_supplier_route_blocks_existing_engine(self):
  t=self.adapter.load('DECENTRALIZED','COSTED476');t.frames['supplier_routes']=t.frames['supplier_routes'].iloc[0:0]
  with self.assertRaisesRegex(Exception,'ROUTE_UNAVAILABLE'):self.engine(t)
 def test_fallback_and_direct_quantity_flow(self):
  t=self.adapter.load('DECENTRALIZED','FLOW549');e=self.engine(t);events,snapshot=e.run();p2=events[events.Product_ID.eq('ENG-P2')&events.Event_Type.eq('DELIVERY_COMPLETED')];self.assertEqual(set(p2.Hub_ID),{'MANILA'});self.assertTrue(p2.Fallback_Flag.any());self.assertEqual(events[events.Event_Type.eq('DELIVERY_COMPLETED')].Quantity.sum(),58);self.assertEqual(len(e._orders),len(e.direct_plan));self.assertTrue(events.Simulation_Day.is_monotonic_increasing)
 def test_cost_boundary_not_self_approved(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run();m=compute(events,snap,t);self.assertIsNone(m['total_logistics_cost']);self.assertEqual(next(x for x in m['kpis'] if x['code']=='TOTAL_LOGISTICS_COST')['status'],'BLOCKED_COST_BOUNDARY_APPROVAL')
 def test_exact_cost_formulas_no_duplication_and_resource_jobs(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run();m=compute(events,snap,t,cost_boundary_approved=True);codes={x['code']:x for x in m['cost_components']};self.assertEqual(len(codes),6);self.assertAlmostEqual(sum(x['value'] for x in codes.values()),m['total_logistics_cost']);self.assertAlmostEqual(codes['SUPPLIER_INBOUND_BUNDLE']['value'],46*.25*418.62029205586106)
  area=float(snap.Inventory_Quantity_Day_Area.sum());self.assertAlmostEqual(codes['CAPITAL_RISK_HOLDING']['value'],area*10*.2/365);jobs=len(events[events.Event_Type.isin(['REPLENISHMENT_RECEIPT','DELIVERY_COMPLETED'])]);self.assertEqual(m['resource']['job_count'],jobs);self.assertEqual(m['resource']['capacity_time_denominator'],134400);self.assertAlmostEqual(m['resource']['utilization_pct'],jobs*10/134400*100)
 def test_resource_missing_not_zero_and_overload_unclamped(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run();t.values['capacity_teams']=None;m=compute(events,snap,t,cost_boundary_approved=True);self.assertIsNone(m['resource']['utilization_pct']);t.values['capacity_teams']=.000001;m=compute(events,snap,t,cost_boundary_approved=True);self.assertGreater(m['resource']['utilization_pct'],100)
 def test_mixed_products_prices_not_copied(self):
  t=self.adapter.load('CENTRALIZED','FLOW549');self.assertEqual(t.products['ENG-P1']['Unit_Cost_PHP'],10);self.assertIsNone(t.products['ENG-P2']['Unit_Cost_PHP']);e=self.engine(t);ev,snap=e.run();m=compute(ev,snap,t,cost_boundary_approved=True);self.assertIsNone(m['total_logistics_cost'])
 def test_unmatched_workload_refuses_kpis(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run();events.loc[0,'Product_ID']='REAL'
  with self.assertRaisesRegex(ValueError,'WORKLOAD_MISMATCH'):compute(events,snap,t)
 def test_provenance_preserved_and_variant_is_immutable(self):
  a=self.adapter.load('CENTRALIZED','FLOW549');b=self.adapter.load('CENTRALIZED','FLOW549','LOWER_PARAMETER_ENVELOPE');self.assertNotEqual(a.lineage['profile_id'],b.lineage['profile_id']);self.assertEqual(a.lineage['engine_demand_sha256'],b.lineage['engine_demand_sha256']);self.assertEqual(b.values['opening_days'],30)
  for x in a.provenance:self.assertTrue(x['Unit']);self.assertEqual(x['Effective_Approval'],'NOT_APPROVED');self.assertEqual(x['Immutable_Configuration_ID'],a.config['configuration_id'])
 def test_old_or_tampered_result_not_relabelled(self):
  with self.assertRaises(StagingError):get_result('0'*64,self.root)
  b=self.demo();path=self.root/'governed/runs'/(b['run_id']+'.json');x=json.loads(path.read_text());x['forecast_package_id']='old736';path.write_bytes(canonical(x))
  with self.assertRaises(StagingError):get_result(b['run_id'],self.root)
 def test_paired_customer_quantiles_use_logical_identity(self):
  outputs=[]
  for n in ['CENTRALIZED','DECENTRALIZED']:
   t=self.adapter.load(n,'COSTED476');e=self.engine(t);ev,_=e.run();row=ev[ev.Event_Type.eq('DELIVERY_COMPLETED')&ev.Region.eq('NCR')&ev.Demand_Day.eq(0)].iloc[0];outputs.append(row.Transit_Time_Days)
  self.assertEqual(outputs[0],outputs[1])
 def test_all_unknown_costs_remain_unavailable(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run()
  for key in ['P15_INBOUND_BUNDLE','P16_CUSTOMER_SEA','P17_CUSTOMER_LAND','P20_UTILITIES','P21_PAYROLL','P22_MANILA_PAYROLL']:t.config['assumptions'][key]['value']=None
  t.values['holding_rate']=None;t.values['other_facility_ratio']=None;m=compute(events,snap,t,cost_boundary_approved=True)
  self.assertIsNone(m['total_logistics_cost']);self.assertIsNone(m['partial_cost_subtotal']);self.assertTrue(all(x['value'] is None for x in m['cost_components']));self.assertEqual(next(x for x in m['kpis'] if x['code']=='TOTAL_LOGISTICS_COST')['status'],'UNAVAILABLE')
 def test_missing_land_mapping_does_not_invent_a_rate(self):
  t=self.adapter.load('CENTRALIZED','COSTED476');e=self.engine(t);events,snap=e.run();t.values['land_rate_groups']=[];m=compute(events,snap,t,cost_boundary_approved=True);self.assertIsNone(m['total_logistics_cost']);self.assertEqual(next(x for x in m['cost_components'] if x['code']=='CUSTOMER_DELIVERY')['status'],'PARTIAL')
 def test_concurrent_identical_publication_is_atomic(self):
  from concurrent.futures import ThreadPoolExecutor
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:self.demo(),range(2)))
  self.assertEqual(results[0]['run_id'],results[1]['run_id']);self.assertEqual(get_result(results[0]['run_id'],self.root),results[0])
 def test_malformed_result_is_structured_failure(self):
  b=self.demo();(self.root/'governed/runs'/(b['run_id']+'.json')).write_text('{')
  with self.assertRaises(StagingError) as cm:get_result(b['run_id'],self.root)
  self.assertEqual(cm.exception.status,409)
class APITests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=R/'backend/test-runs');settings=replace(StagingSettings.from_env(),root=Path(self.temp.name),database=Path(self.temp.name)/'catalog.db');initialize(settings);self.client=TestClient(create_app(settings))
 def tearDown(self):self.temp.cleanup()
 def test_api_capabilities_denial_invalid_profile_and_missing_results(self):
  r=self.client.get(P+'/capabilities');self.assertEqual(r.status_code,200);self.assertFalse(r.json()['company_execution_enabled']);self.assertEqual(self.client.get(P+'/profiles/INVALID/FLOW549').status_code,422)
  for kind in ['CAPSTONE_EXPERIMENT','OFFICIAL_OPERATIONAL']:self.assertEqual(self.client.post(P+'/runs',json={'execution_class':kind}).status_code,403)
  self.assertEqual(self.client.get(P+'/runs/'+'0'*64).status_code,404)
 def test_api_invalid_scope_type_is_422_not_500(self):
  r=self.client.post(P+'/runs',json=dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope={},seed=42));self.assertEqual(r.status_code,422)
 def test_api_demo_and_retrieval(self):
  r=self.client.post(P+'/runs',json=dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope='COSTED476',seed=42));self.assertEqual(r.status_code,200,r.text[:1000]);self.assertEqual(self.client.get(P+'/runs/'+r.json()['run_id']).json(),r.json())
if __name__=='__main__':unittest.main(verbosity=2)
