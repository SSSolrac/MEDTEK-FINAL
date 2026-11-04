"""Research contracts and real deterministic miniatures; no company numerical execution."""
import unittest,sys,os,json,tempfile,copy,math
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'backend'),str(R/'backend')]
from release_config import configuration
os.environ.update(configuration());os.environ['MEDTEK_WHATIF_FIXTURES_ENABLED']='1'
from research.scope import analyze
from research.assumptions import register,proposal
from research.accounting import reconcile,capacity,COMPONENTS
from research.kpis import evaluate,CONTRACT
from research.governance import template,submit,prepare_permit,verify_proposal
from research.sensitivity import design,run,compare
from research.evidence import status,HASHES
from services.staging_settings import StagingSettings,StagingError,clean_path
from services.scenario_repository import ScenarioRepository
from database.migrate_staging_schema import initialize
from api.staging_main import create_app
from fastapi.testclient import TestClient
class ResearchTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.scope=analyze()
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(dir=R/'backend/test-runs');self.root=Path(self.temp.name);settings=replace(StagingSettings.from_env(),root=self.root/'state',database=self.root/'state/catalog.db');initialize(settings);self.repo=ScenarioRepository(settings);self.client=TestClient(create_app(settings))
 def tearDown(self):self.temp.cleanup()
 def boundary(self):return dict(version=1,currency='PHP',period_days=365,required_components=['CUSTOMER_DELIVERY','CAPITAL_RISK_HOLDING'],interpretation='MODELED_NOT_OBSERVED')
 def item(self,code,value):return dict(item_id=code,component=code,event_id=code,owner='CENTRALIZED',value=value,currency='PHP',unit='PHP_PER_DECLARED_PERIOD',period_days=365,source='TEST',source_class='MODELED_ASSUMPTION',inclusion_rule='Count once')
 def cohort(self):return dict(workload_hash='test',expected_workload_hash='test',period_days=10,orders=[dict(order_id='1',base_uom='PC',requested=10,immediate=5,delivered=10,demand_day=0,completion_day=4,promise_days=3),dict(order_id='2',base_uom='PC',requested=10,immediate=10,delivered=10,demand_day=1,completion_day=3,promise_days=3)],inventory_states=[dict(sku='p',hub='MANILA',available_days=6,tracked_days=10)],cost=dict(status='COMPLETE_MODELED_TLC',total=150),resource=capacity('REPORT_ONLY_CAPACITY',30,60),execution_state='ENGINEERING_DEMO')
 def indexed(self,b):return {k['code']:k for k in evaluate(b)['kpis']}
 def test_758_partition_and_no_loss(self):
  s=self.scope;self.assertEqual(len(s['rows']),758);self.assertEqual(s['source_records'],39416)
  for scope,n in [('FLOW549',549),('COSTED476',476)]:
   self.assertEqual(sum(x[scope+'_member'] for x in s['rows']),n);self.assertAlmostEqual(math.fsum(x[scope+'_quantity']+x[scope+'_complement'] for x in s['rows']),s['source_quantity'],places=7)
 def test_region_category_month_denominators(self):
  for grouping in ['regions','categories']:
   self.assertAlmostEqual(math.fsum(x['full_quantity'] for x in self.scope[grouping]),self.scope['source_quantity'],places=7)
   for scope in ['FLOW549','COSTED476']:self.assertAlmostEqual(math.fsum(x[scope]['quantity'] for x in self.scope[grouping]),self.scope['scopes'][scope]['quantity'],places=7)
  self.assertEqual(len(self.scope['monthly']),12)
 def test_unknown_interco_not_redistributed(self):
  groups={x['label']:x for x in self.scope['regions']};self.assertIn('INTERCO',groups)
  self.assertEqual(groups['INTERCO']['FLOW549']['quantity'],0);self.assertTrue(any('UNKNOWN' in k for k in groups))
 def test_scope_reproducible(self):self.assertEqual(analyze()['analysis_id'],self.scope['analysis_id'])
 def test_register_hashes_and_unavailable(self):
  r=register();self.assertEqual(len(r['parameters']),31);self.assertTrue(all(x['parameter_hash'] for x in r['parameters']));self.assertEqual(next(x for x in r['parameters'] if x['parameter_id']=='safety_stock')['value'],None)
 def proposal(self):return dict(base_profile_id=register()['profile_id'],capacity_mode='REPORT_ONLY_CAPACITY',parameters=[dict(parameter_id='opening_days',value=30,unit='days',applicability='BOTH',source_class='MODELED_ASSUMPTION',evidence_reference='EXPLORATORY_TEST',derivation='Declared exposure window',valid_range=[0,90],sensitivity_bounds=[30,90])])
 def test_assumption_alternative_content_addressed(self):
  b=self.proposal();self.assertEqual(proposal(b),proposal(b));self.assertFalse(proposal(b)['execution_enabled'])
 def test_wrong_units_negative_unbalanced_network_and_false_provenance(self):
  for k,v in [('unit','kg'),('value',-1),('value',True),('applicability','DECENTRALIZED'),('source_class','VERIFIED_RECORD'),('sensitivity_bounds',[60,30])]:
   b=self.proposal();b['parameters'][0][k]=v
   with self.subTest(k=k,v=v),self.assertRaises(ValueError):proposal(b)
 def test_cost_sum_known_expected(self):
  out=reconcile(self.boundary(),[self.item('CUSTOMER_DELIVERY',100),self.item('CAPITAL_RISK_HOLDING',50)]);self.assertEqual(out['total'],150);self.assertEqual(out['status'],'COMPLETE_MODELED_TLC')
 def test_partial_cost_not_tlc(self):
  out=reconcile(self.boundary(),[self.item('CUSTOMER_DELIVERY',100),self.item('CAPITAL_RISK_HOLDING',None)]);self.assertIsNone(out['total']);self.assertEqual(out['known_subtotal'],100);self.assertEqual(out['status'],'PARTIAL_LOGISTICS_COST')
 def test_no_cost_unknown_not_zero(self):self.assertEqual(reconcile(self.boundary(),[])['status'],'UNAVAILABLE')
 def test_duplicate_cost_and_period_currency_unit(self):
  a=self.item('CUSTOMER_DELIVERY',100)
  with self.assertRaisesRegex(ValueError,'DUPLICATE'):reconcile(self.boundary(),[a,copy.deepcopy(a)])
  for k,v in [('period_days',366),('currency','USD'),('unit','PHP_PER_KG'),('value',float('nan')),('value',-1)]:
   b=copy.deepcopy(a);b[k]=v
   with self.subTest(k=k),self.assertRaises(ValueError):reconcile(self.boundary(),[b])
 def test_capacity_report_only_overload(self):
  c=capacity('REPORT_ONLY_CAPACITY',180,60);self.assertEqual(c['value'],300);self.assertTrue(c['over_capacity']);self.assertFalse(c['flow_constraints_enforced'])
 def test_capacity_undefined_and_constraints_denied(self):
  for a,b in [(0,0),(None,60),(60,None)]:self.assertIsNone(capacity('REPORT_ONLY_CAPACITY',a,b)['value'])
  with self.assertRaises(ValueError):capacity('CAPACITY_CONSTRAINED',60,60)
 def test_all_seven_independent_numerical_answers(self):
  k=self.indexed(self.cohort());expected={'TOTAL_LOGISTICS_COST':150,'DELIVERY_SERVICE_LEVEL_OTIF':50,'LEAD_TIME':3,'PRODUCT_AVAILABILITY':60,'STOCKOUT_OCCURRENCE':1,'ORDER_FULFILLMENT_RATE':75,'RESOURCE_UTILIZATION':50}
  self.assertEqual({c:x['value'] for c,x in k.items()},expected)
 def test_zero_orders_and_deliveries_undefined(self):
  b=self.cohort();b['orders']=[];k=self.indexed(b)
  for c in ['DELIVERY_SERVICE_LEVEL_OTIF','LEAD_TIME','STOCKOUT_OCCURRENCE','ORDER_FULFILLMENT_RATE']:self.assertIsNone(k[c]['value'])
 def test_partial_backorder_not_erased(self):
  b=self.cohort();b['orders'][0].update(delivered=5,completion_day=None);k=self.indexed(b);self.assertEqual(k['ORDER_FULFILLMENT_RATE']['value'],75);self.assertEqual(k['STOCKOUT_OCCURRENCE']['value'],1);self.assertEqual(k['LEAD_TIME']['value'],2);self.assertEqual(k['LEAD_TIME']['status'],'PARTIAL')
 def test_mixed_units_missing_promise_and_cost(self):
  b=self.cohort();b['orders'][0]['base_uom']='BOX';b['orders'][0]['promise_days']=None;b['cost']=dict(status='PARTIAL_LOGISTICS_COST',total=None);k=self.indexed(b)
  for c in ['ORDER_FULFILLMENT_RATE','DELIVERY_SERVICE_LEVEL_OTIF','TOTAL_LOGISTICS_COST']:self.assertIsNone(k[c]['value'])
 def test_pending_not_zero(self):
  b=self.cohort();b['execution_state']='PENDING_EXECUTION';self.assertTrue(all(x['status']=='PENDING_EXECUTION' and x['value'] is None for x in evaluate(b)['kpis']))
 def test_invalid_incomplete_events_and_mismatch(self):
  for change in ['mismatch','duplicate','quantity','time','state']:
   b=self.cohort()
   if change=='mismatch':b['expected_workload_hash']='other'
   if change=='duplicate':b['orders'].append(copy.deepcopy(b['orders'][0]))
   if change=='quantity':b['orders'][0]['immediate']=11
   if change=='time':b['orders'][0]['completion_day']=11
   if change=='state':b['inventory_states'][0]['available_days']=11
   with self.subTest(change=change),self.assertRaises(ValueError):evaluate(b)
 def test_evidence_frozen_both_and_no_accuracy(self):
  for s in ['A','B']:
   e=status(s);self.assertEqual(e['artifact_sha256'],HASHES[s]);self.assertIsNone(e['holdout_accuracy']);self.assertIsNone(e['realized_2026_accuracy']);self.assertEqual(e['historical_holdout'],'NOT_VERIFIED_INVALID_EVALUATION')
 def test_register_transitions_append_only_no_approval_api(self):
  r=template('a'*64)[0];a=submit(self.repo,dict(previous_id=None,record=r));r2=dict(r,status='SUBMITTED',version=2);submit(self.repo,dict(previous_id=a['record_id'],record=r2));self.assertEqual(self.repo.get('research_decision',a['record_id'])['record']['status'],'DRAFT')
  with self.assertRaisesRegex(ValueError,'STALE'):submit(self.repo,dict(previous_id=a['record_id'],record=r2))
  for st in ['APPROVED']:
   with self.assertRaises(StagingError):submit(self.repo,dict(previous_id=None,record=dict(r,status=st)))
 def test_approval_state_edges(self):
  r=template('a'*64)[0]
  with self.assertRaises(ValueError):submit(self.repo,dict(previous_id=None,record=dict(r,status='SUBMITTED')))
 def test_exact_permit_bindings_and_never_authorize(self):
  p=dict(forecast_sha256=HASHES['A'],forecast_package_id='p',engine_demand_sha256='w',scope='COSTED476',configuration_ids={'CENTRALIZED':'a','DECENTRALIZED':'b'},seed=101)
  a=prepare_permit(p,'profile','cost',[]);self.assertFalse(verify_proposal(a,a)['execution_allowed'])
  for k in a:
   x=copy.deepcopy(a);x[k]='TAMPER'
   with self.subTest(k=k),self.assertRaises(ValueError):verify_proposal(x,a)
 def test_capstone_official_denied_before_engine(self):
  with patch('research.sensitivity.PairedExperimentEngine',side_effect=AssertionError('No company engine')):
   for c in ['CAPSTONE_EXPERIMENT','OFFICIAL_OPERATIONAL']:
    with self.assertRaises(StagingError):run(dict(execution_class=c,acknowledge_fixture=True,scope='COSTED476',seed=101,cases=['REFERENCE']),self.root)
 def test_sensitivity_design_and_same_scope(self):
  d=design();self.assertEqual(len(d['cases']),27);self.assertEqual(d['range_class'],'EXPLORATORY_NOT_PROBABILISTIC')
 def test_engineering_pair_reproducible_and_disjoint_costs(self):
  b=dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope='COSTED476',seed=101,cases=['REFERENCE','opening_days_LOWER','regional_supplier_days_HIGHER','capacity_teams_HIGHER']);a=run(b,self.root);self.assertEqual(a,run(b,self.root));self.assertFalse(a['company_execution'])
  for c in a['results']:
   self.assertEqual(c['networks'][0]['demand_hash'],c['networks'][1]['demand_hash']);self.assertIsNone(c['comparison']['final_network_recommendation'])
   for n in c['networks']:self.assertEqual(n['cost']['reconciliation']['status'],'COMPLETE_MODELED_TLC')
 def test_mismatched_workload_cost_period_never_compare(self):
  a=dict(demand_hash='a',boundary_hash='b',period_days=10,metrics={})
  for k in ['demand_hash','boundary_hash','period_days']:
   b=dict(a);b[k]='mismatch'
   with self.assertRaises(ValueError):compare(a,b)
 def test_no_forced_winner_or_zero_percentage(self):
  a=dict(demand_hash='a',boundary_hash='b',period_days=10,metrics={x:0 for x in CONTRACT});b=copy.deepcopy(a);c=compare(a,b);self.assertIsNone(c['conditional_pareto_preference']);self.assertTrue(all(x['percentage_difference'] is None for x in c['kpis']))
 def test_invalid_api_and_approval_denial(self):
  for path,body,code in [('/assumptions',{},422),('/sensitivity/demo',dict(execution_class='CAPSTONE_EXPERIMENT',acknowledge_fixture=True,scope='FLOW549',seed=101,cases=['REFERENCE']),403),('/approvals',dict(previous_id=None,record=dict(template('a'*64)[0],status='APPROVED')),403),('/preparation',{},422)]:self.assertEqual(self.client.post('/api/staging/v1/research'+path,json=body).status_code,code)
 def test_api_contracts(self):
  for p in ['/assumptions','/kpi-contract','/sensitivity/design','/forecast-evidence/A','/forecast-evidence/B','/approvals/'+'a'*64]:self.assertEqual(self.client.get('/api/staging/v1/research'+p).status_code,200)
 def test_accepted_release_is_protected(self):
  with self.assertRaises(StagingError):clean_path(Path(os.environ['MEDTEK_PRIVATE_RELEASE_ROOT']).parent/'MedTek-Final-Engineering-Release/state')
class ExtendedResearchTests(unittest.TestCase):
 setUp=ResearchTests.setUp
 tearDown=ResearchTests.tearDown
 item=ResearchTests.item
 boundary=ResearchTests.boundary
 # Reuse fixture setup, but do not inherit the base test methods a second time.
 @classmethod
 def setUpClass(cls):pass
 def test_scope_cache_detaches_and_rechecks_manifest(self):
  a=analyze();first=a['rows'][0]['product_id'];a['rows'][0]['product_id']='MUTATED';self.assertEqual(analyze()['rows'][0]['product_id'],first)
  with patch('research.scope.sha',return_value='0'*64):
   with self.assertRaisesRegex(ValueError,'MANIFEST_CHANGED'):analyze()
 def test_capacity_numeric_contract_cannot_be_forged(self):
  b=ResearchTests.cohort(self);b['resource']['value']=999
  with self.assertRaisesRegex(ValueError,'RESOURCE_NUMERATOR'):evaluate(b)
 def test_all_27_fixture_cases_and_conservation(self):
  b=dict(execution_class='ENGINEERING_DEMO',acknowledge_fixture=True,scope='COSTED476',seed=202,cases=list(design()['cases']))
  a=run(b,self.root);self.assertEqual(len(a['results']),27)
  for c in a['results']:
   self.assertEqual(c['networks'][0]['demand_hash'],c['networks'][1]['demand_hash'])
   for n in c['networks']:
    self.assertEqual(len(n['kpi_statuses']),7);self.assertEqual(n['cost']['reconciliation']['status'],'COMPLETE_MODELED_TLC');self.assertTrue(n['cost']['calculations'])
 def test_mirror_requires_prior_external_authorization(self):
  from research.governance import mirror_existing_approvals
  with self.assertRaises(StagingError):mirror_existing_approvals(self.repo,{})
 def test_result_binding_rejects_old_fixture_and_missing_authorization(self):
  from research.lifecycle import validate_result_binding
  for result in [{'execution_class':'ENGINEERING_DEMO'},{'execution_class':'OLD_736'},{}]:
   with self.assertRaises(ValueError):validate_result_binding(result,{})
 def test_duplicate_same_transport_leg_rejected(self):
  a=self.item('CUSTOMER_DELIVERY',100);b=self.item('SUPPLIER_INBOUND_BUNDLE',100);b['event_id']=a['event_id'];boundary=self.boundary();boundary['required_components']=['CUSTOMER_DELIVERY','SUPPLIER_INBOUND_BUNDLE']
  with self.assertRaisesRegex(ValueError,'DUPLICATE_TRANSPORT'):reconcile(boundary,[a,b])
if __name__=='__main__':unittest.main(verbosity=2)
