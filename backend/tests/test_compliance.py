"""Disposable adviser-compliance fixtures, never operational evidence."""
from tests.staging_support import BaseCase
from pathlib import Path
import unittest,json,copy,math
from unittest.mock import patch
import pandas as pd
from compliance.marts import MartStore
from compliance.ingestion import Warehouse
from compliance.pipeline import Pipeline
from compliance.october import evaluate,DEFAULT,fit_predict
from compliance.routing import resolve_fixture,validate_routes,topology_status
from compliance.evidence import cost_total,COMPONENTS,FORMULAS
from compliance.decision import compare,policy
from services.staging_settings import StagingError
CSV=b'record_id,invoice_date,product_id,base_qty,base_uom,region,eligible\nX,2025-10-01,P1,10,PC,NCR,true\n'

def tx():return [dict(invoice_date=f'2025-{i:02d}-01',product_id='P',base_uom='PC',base_qty=float(i),eligible=True) for i in range(1,11)]
def evidence():return dict(actuals_authenticated=True,point_in_time_eligibility=True,base_uom_authenticated=True,complete_month_coverage=True)
def cfg():return dict(DEFAULT,minimum_train_months=3)
class MartTests(BaseCase):
 def test_atomic_failure_and_independent_refresh(self):
  m=MartStore(self.root/'marts');r=dict(month='2025-10',product_id='P',base_uom='PC',region='NCR',quantity=1.)
  with self.assertRaises(RuntimeError):m.publish('historical',[r],lineage={'source_hashes':['TEST']},fail_after=0)
  self.assertEqual(m.versions('historical'),[])
  a=m.publish('historical',[r],lineage={'source_hashes':['TEST']});self.assertEqual(a['version'],m.publish('historical',[r],lineage={'source_hashes':['TEST']})['version'])
  f=m.publish('forecasting',[dict(Product_ID='P',Forecast_Week='2026-01-04',Forecast_Qty=2.)],lineage={'source_hashes':['TEST'],'package_id':self.a})
  m.publish('historical',[dict(r,quantity=2.)],lineage={'source_hashes':['TEST2']})
  self.assertEqual(m.get('forecasting',f['version'])['records'][0]['Forecast_Qty'],2.)
 def test_unique_key_lineage_dependency_and_nonfinite(self):
  m=MartStore(self.root/'marts');r=dict(Product_ID='P',Forecast_Week='2026-01-04',Forecast_Qty=1.)
  with self.assertRaises(StagingError):m.publish('forecasting',[r,r],lineage={'source_hashes':['T'],'package_id':self.a})
  a=m.publish('forecasting',[r],lineage={'source_hashes':['T'],'package_id':self.a})
  with self.assertRaises(StagingError):m.publish('simulation',[],lineage={'source_hashes':['T'],'package_id':self.b,'candidate_id':'x'},dependencies={'forecasting':a['version']})
  with self.assertRaises((ValueError,StagingError)):m.publish('historical',[dict(month='X',product_id='P',base_uom='PC',region='NCR',quantity=float('nan'))],lineage={'source_hashes':['T']})
 def test_all_five_marts_and_hash_tamper(self):
  m=MartStore(self.root/'marts');base={'source_hashes':['T'],'package_id':self.a,'candidate_id':'x'}
  f=m.publish('forecasting',[],lineage=base);s=m.publish('simulation',[],lineage=base,dependencies={'forecasting':f['version']});k=m.publish('kpi',[],lineage=base,dependencies={'simulation':s['version']});d=m.publish('dss',[],lineage=base,dependencies={'kpi':k['version']})
  self.assertEqual(m.get('dss',d['version'])['row_count'],0)
  with m.db() as c:c.execute('UPDATE publications SET manifest=? WHERE name=?',(json.dumps({'tampered':True}),'dss'))
  with self.assertRaises((StagingError,KeyError)):m.get('dss',d['version'])
class IngestTests(BaseCase):
 def test_duplicate_import_and_change_conflict_atomic(self):
  w=Warehouse(self.root/'warehouse');self.assertEqual(w.ingest(CSV)['status'],'IMPORTED');self.assertEqual(w.ingest(CSV)['status'],'UNCHANGED')
  with self.assertRaises(StagingError):w.ingest(CSV.replace(b',10,',b',11,'))
  self.assertEqual(w.historical()[0][0]['quantity'],10.)
 def test_quarantine_and_no_inferred_quantity_or_id(self):
  w=Warehouse(self.root/'warehouse');r=w.ingest(CSV+b'Y,invalid,P1,,PC,NCR,true\n');self.assertEqual(r['accepted'],1);self.assertEqual(r['quarantined'],1)
  with self.assertRaises(StagingError):w.ingest(CSV+CSV.split(b'\n')[1]+b'\n')
 def test_ineligible_rows_preserved_not_in_analytics(self):
  w=Warehouse(self.root/'warehouse');w.ingest(CSV.replace(b'true',b'false'));self.assertEqual(w.historical()[0],[])
  with __import__('compliance.marts',fromlist=['closing_connection']).closing_connection(w.path) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM facts').fetchone()[0],1)
class OctoberTests(BaseCase):
 def test_missing_evidence_never_fits(self):
  with patch('compliance.october.fit_predict',side_effect=AssertionError('No fit')):
   r=evaluate(tx(),year=2025,source_hashes=['TEST'],evidence={});self.assertEqual(r['status'],'NOT_VERIFIED')
 def test_cutoff_metrics_and_october_mutation_cannot_change_training(self):
  seen=[]
  def predict(train,model,c):seen.append((model,train.copy()));self.assertEqual(train.index.max(),pd.Timestamp('2025-09-01'));return 12.
  r=evaluate(tx(),year=2025,source_hashes=['TEST'],evidence=evidence(),config=cfg(),predictor=predict)
  self.assertEqual(r['metrics']['SARIMA']['MAE'],2.);self.assertEqual(r['metrics']['ES']['RMSE'],2.);self.assertEqual(r['metrics']['ES']['forecast_bias'],2.)
  changed=tx();changed[-1]['base_qty']=1000.
  r2=evaluate(changed,year=2025,source_hashes=['TEST2'],evidence=evidence(),config=cfg(),predictor=predict)
  self.assertEqual(r['results'][0]['training_sha256'],r2['results'][0]['training_sha256']);self.assertEqual(len(seen),4)
 def test_zero_targets_unmatched_units_failures_and_short_history(self):
  rows=tx();rows[-1]['base_qty']=0.
  r=evaluate(rows,year=2025,source_hashes=['T'],evidence=evidence(),config=cfg(),predictor=lambda *a:0.)
  self.assertIsNone(r['metrics']['ES']['MAPE']);self.assertEqual(r['metrics']['ES']['MAE'],0.)
  rows[-1]['base_uom']='BOX';r=evaluate(rows,year=2025,source_hashes=['T'],evidence=evidence(),config=cfg(),predictor=lambda *a:0.);self.assertEqual(r['status'],'NOT_VERIFIED')
  r=evaluate(tx(),year=2025,source_hashes=['T'],evidence=evidence());self.assertEqual(r['excluded'][0]['reason'],'INSUFFICIENT_PRE_CUTOFF_MONTHS')
  r=evaluate(tx(),year=2025,source_hashes=['T'],evidence=evidence(),config=cfg(),predictor=lambda *a:float('inf'));self.assertEqual(len(r['failures']),2)
 def test_actual_estimator_adapters_receive_only_training(self):
  # Stub external estimators; no real model is fit by the safe suite.
  from unittest.mock import MagicMock
  for model,target in [('SARIMA','statsmodels.tsa.statespace.sarimax.SARIMAX'),('ES','statsmodels.tsa.holtwinters.ExponentialSmoothing')]:
   mock=MagicMock();mock.return_value.fit.return_value.forecast.return_value=pd.Series([3.])
   series=pd.Series([1.,2.,3.],index=pd.date_range('2025-07-01',periods=3,freq='MS'))
   with patch(target,mock):self.assertEqual(fit_predict(series,model,cfg()),3.)
class RoutingTests(BaseCase):
 def test_actual_manila_fallback_and_cdo_davao_split(self):
  alloc={'MINDANAO':[('CDO',.4),('DAVAO',.6)]};inv={('P','MANILA'):object()}
  r=resolve_fixture('DECENTRALIZED',alloc,inv,'MINDANAO','P');self.assertEqual(len(r),1);self.assertEqual(r[0]['Fulfillment_Hub'],'MANILA');self.assertAlmostEqual(r[0]['Allocation_Share'],1.)
  inv[('P','CDO')]=object();r=resolve_fixture('DECENTRALIZED',alloc,inv,'MINDANAO','P');self.assertEqual({x['Fulfillment_Hub'] for x in r},{'CDO','MANILA'})
 def test_unreachable_and_missing_state(self):
  from analytics.simulation.engine import SimulationInputError
  with self.assertRaises(SimulationInputError):resolve_fixture('DECENTRALIZED',{'NCR':[('CEBU',1.)]}, {},'NCR','P')
  with self.assertRaises(SimulationInputError):resolve_fixture('DECENTRALIZED',{}, {},'INTERCO','P')
 def test_cycles_transfers_and_architecture_mismatch(self):
  edges=[dict(origin=a,destination=b,source_hash='TEST',evidence_status='APPROVED') for a,b in [('SUPPLIER','MANILA'),('MANILA','CEBU'),('CEBU','MANILA')]]
  r=validate_routes(edges,required_destinations=['DAVAO']);self.assertEqual(r['status'],'BLOCKED');self.assertTrue(any('CYCLE' in x for x in r['issues']));self.assertEqual(topology_status()['legacy_configuration_status'],'BLOCKED_ARCHITECTURE_MISMATCH')
class CostAndDecisionTests(BaseCase):
 def expenses(self):return [dict(expense_id=k,component=k,amount=1.,currency='PHP',period='2026',scope='TEST',status='VERIFIED',source_hash='TEST') for k in COMPONENTS]
 def test_cost_disjoint_complete_and_missing(self):
  es=self.expenses();r=cost_total(es,period='2026',scope='TEST');self.assertEqual(r['total_logistics_cost'],6.)
  self.assertIsNone(cost_total(es[:-1],period='2026',scope='TEST')['total_logistics_cost']);es[-1]['includes_expense_ids']=[es[0]['expense_id']];self.assertIsNone(cost_total(es,period='2026',scope='TEST')['total_logistics_cost'])
 def test_provisional_cost_and_currency_not_company_cost(self):
  for field,value in [('status','PROVISIONAL'),('currency','USD'),('amount',None)]:
   es=self.expenses();es[0][field]=value;self.assertEqual(cost_total(es,period='2026',scope='TEST')['status'],'NOT_READY')
 def test_seven_contracts_and_configurable_weights(self):
  self.assertEqual(len(FORMULAS),7);p=policy();weights={i['kpi_code']:i['weight'] for i in p['items']};weights['LEAD_TIME']+=5;weights['TOTAL_LOGISTICS_COST']-=5
  q=policy(weights);self.assertNotEqual(p['policy_id'],q['policy_id']);self.assertEqual(q['status'],'PENDING_APPROVAL')
  with self.assertRaises(StagingError):policy({'LEAD_TIME':100})
 def decision_inputs(self):
  rule=policy();rule.update(status='APPROVED',provenance='TEST_ONLY')
  for i in rule['items']:
   i.update(normalization_status='APPROVED',normalization_provenance='TEST_ONLY',normalization_method='FIXED_TARGET_RANGE' if i['direction']=='TARGET_RANGE' else 'FIXED_REFERENCE_LINEAR',normalization_parameters={'minimum_reference':0,'target_lower':75,'target_upper':85,'maximum_reference':100,'clamp':True} if i['direction']=='TARGET_RANGE' else {'lower_bound':0,'upper_bound':100,'clamp':True})
  values={k:80. for k in __import__('compliance.decision',fromlist=['REQUIRED']).REQUIRED};bind={k:'TEST' for k in __import__('compliance.decision',fromlist=['BINDINGS']).BINDINGS}
  left=dict(bind,network='CENTRALIZED',status='COMPLETE',metrics=values);right=dict(bind,network='DECENTRALIZED',status='COMPLETE',metrics=values.copy());return left,right,rule
 def test_tie_marginal_sensitivity_and_no_forced_winner(self):
  a,b,r=self.decision_inputs();self.assertIn('TIE',compare(a,b,r)['limitations']);b['metrics']['LEAD_TIME']=79.99
  q=compare(a,b,r,margin_threshold=1.,weight_sets=[{i['kpi_code']:i['weight'] for i in r['items']}]);self.assertIn('MARGINAL_DIFFERENCE',q['limitations']);self.assertIsNone(q['recommended_network']);self.assertEqual(len(q['sensitivity']),1)
 def test_mismatched_legacy_provisional_missing_and_unapproved_scales(self):
  a,b,r=self.decision_inputs()
  for field,value in [('workload_id','OLD736'),('status','PROVISIONAL')]:
   bad=dict(b);bad[field]=value;self.assertEqual(compare(a,bad,r)['status'],'NOT_READY')
  b['metrics'].pop('RESOURCE_UTILIZATION');self.assertIsNone(compare(a,b,r)['scores'])
  a,b,r=self.decision_inputs();r['status']='PENDING';self.assertEqual(compare(a,b,r)['status'],'NOT_READY')
class PipelineTests(BaseCase):
 def test_validation_only_does_not_refresh(self):
  p=Pipeline(self.repo);s=p.run(package_id=self.a,mode='validate');self.assertEqual(s['status'],'COMPLETED');self.assertEqual(p.marts.versions('forecasting'),[])
 def test_failed_refresh_retry_and_duplicate_business_data(self):
  path=self.root/'sources/month.csv';path.write_bytes(CSV);p=Pipeline(self.repo)
  bad=p.run(package_id=self.a,input_path=path,mode='run',fail_stage='historical_mart');self.assertEqual(bad['status'],'FAILED');self.assertEqual(p.marts.versions('historical'),[])
  good=p.run(package_id=self.a,input_path=path,mode='run');self.assertEqual(good['status'],'BLOCKED');self.assertEqual(len(p.marts.versions('historical')),1)
  again=p.run(package_id=self.a,input_path=path,mode='run');self.assertEqual(again['run_id'],good['run_id']);self.assertEqual(p.warehouse.historical()[0][0]['quantity'],10.)
  self.assertEqual(self.repo.list('result'),[])
 def test_failure_preserves_published_unrelated_mart(self):
  p=Pipeline(self.repo);s=p.run(package_id=self.a,mode='run',fail_stage='workload');self.assertEqual(s['status'],'FAILED');v=p.marts.versions('forecasting')
  p.run(package_id=self.b,mode='run',fail_stage='workload');self.assertEqual(len(p.marts.versions('forecasting')),2);self.assertEqual(p.marts.get('forecasting',v[0])['lineage']['package_id'],self.a)
 def test_recovery_and_unapproved_refresh_block(self):
  p=Pipeline(self.repo);s=p.run(package_id=self.a,mode='dry-run')
  with self.assertRaises(StagingError):p.recover(s['run_id'])
  p.recover(s['run_id'],attest_process_stopped=True)
  s=p.run(package_id=self.a,mode='run',forecast_request={'job_spec_id':'0'*64,'authorization_id':'0'*64});self.assertEqual(s['status'],'BLOCKED');self.assertEqual(s['stages']['forecast_refresh']['status'],'BLOCKED')
class ComplianceAPITests(BaseCase):
 def test_new_readiness_and_mart_api(self):
  with self.client() as c:
   base='/api/staging/v1/compliance'
   self.assertEqual(c.get(base+'/routing').json()['status'],'IMPLEMENTED_INPUTS_BLOCKED');self.assertEqual(len(c.get(base+'/kpi-definitions').json()['formulas']),7)
   self.assertEqual(c.get(base+'/decision-policy').json()['status'],'PENDING_APPROVAL');self.assertFalse(c.get(base+'/forecast-intent').json()['activation_authorized'])
   r=c.post(base+'/pipelines',json={'package_id':self.a,'mode':'run'});self.assertEqual(r.status_code,201,r.text);run=r.json();self.assertEqual(run['status'],'BLOCKED')
   self.assertEqual(c.get(base+'/pipelines/'+run['run_id']).status_code,200)
   versions=c.get(base+'/marts/forecasting/versions').json()['versions'];self.assertEqual(c.get(base+'/marts/forecasting/'+versions[0]).status_code,200)
   self.assertEqual(c.get(base+'/cost-evidence/'+self.a).status_code,200)
   self.assertEqual(c.post(base+'/pipelines',json={'package_id':self.a,'mode':'run','approve':True}).status_code,422)
class ConfirmedKPIDomainTests(unittest.TestCase):
 def test_tlc_rejects_nonfinite_and_negative(self):
  from analytics.simulation.kpi import calculate_tlc
  for v in [-1.,float('inf')]:
   r=calculate_tlc(pd.DataFrame([{'TLC_Status':'READY','Total_Logistics_Cost':v}]))
   self.assertEqual(r.status,'NOT_READY');self.assertIsNone(r.value)
 def test_resource_rejects_negative_and_nonfinite_capacity(self):
  from analytics.simulation.kpi import calculate_resource_utilization
  for rows in [[{'Busy_Time':-1.,'Available_Time':10.}],[{'Busy_Time':1.,'Available_Time':float('inf')}],[{'Busy_Time':-1.,'Available_Time':10.},{'Busy_Time':2.,'Available_Time':10.}]]:
   r=calculate_resource_utilization(pd.DataFrame(rows));self.assertEqual(r.status,'NOT_READY');self.assertIsNone(r.value)
class MoreIntegrationTests(BaseCase):
 def test_reused_legacy_mart_exact_idempotency(self):
  w=Warehouse(self.root/'warehouse');w.ingest(CSV);w.ingest(CSV)
  from compliance.marts import closing_connection
  with closing_connection(w.path) as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM sales_fact').fetchone()[0],1)
   self.assertEqual(float(c.execute('SELECT eligible_units FROM mart_sales_daily_by_region_category').fetchone()[0]),10.)
 def test_run_result_to_kpi_and_dss_marts_only_with_bound_lineage(self):
  from tests.final_support import promoted,permit
  from services.saved_simulation_service import SavedSimulationService
  from services.staging_worker import perform_one
  from compliance.publication import publish_result
  out,c,_=promoted(self);pid=permit(self,out);svc=SavedSimulationService(self.repo)
  job=svc.enqueue(out['workload_id'],out['approval_id'],42,'martmock',permit_id=pid);done=perform_one(self.repo,lambda repo,j:self.payload(j))
  self.assertEqual(done['status'],'COMPLETED',done);m=MartStore(self.root/'marts');lin={'source_hashes':['TEST'],'package_id':self.a,'candidate_id':c['candidate_id']}
  f=m.publish('forecasting',[],lineage=lin);stages={'forecast_mart':{'publication':f['version']},'workload':{'candidate_id':c['candidate_id']}}
  k=publish_result(self.repo,m,done['result_id'],'kpi_mart',stages);stages['kpi_mart']=k;d=publish_result(self.repo,m,done['result_id'],'dss_mart',stages)
  self.assertEqual(len(m.get('kpi',k['publication'])['records']),16)
  self.assertIsNone(m.get('dss',d['publication'])['records'][0]['recommendation']['recommended_network'])
 def test_pipeline_lock_cannot_be_claimed_twice(self):
  from compliance.marts import closing_connection
  p=Pipeline(self.repo);r=p.run(package_id=self.a,mode='dry-run')
  with closing_connection(p.db) as c:c.execute('UPDATE runs SET locked=1 WHERE id=?',(r['run_id'],))
  with self.assertRaises(StagingError):p.run(package_id=self.a,mode='dry-run')
  p.recover(r['run_id'],attest_process_stopped=True)
  self.assertEqual(p.run(package_id=self.a,mode='dry-run')['status'],'COMPLETED')
class AdditionalContractTests(BaseCase):
 def test_month_boundary_timestamps_and_target_only_product(self):
  rows=tx();rows[-1]['invoice_date']='2025-10-31T23:59:59';rows.append(dict(invoice_date='2025-10-10',product_id='TARGET_ONLY',base_qty=9.,base_uom='PC',eligible=True))
  r=evaluate(rows,year=2025,source_hashes=['TEST'],evidence=evidence(),config=cfg(),predictor=lambda *a:10.)
  self.assertEqual(r['metrics']['ES']['MAE'],0.);self.assertEqual(r['target_only_products'],['TARGET_ONLY'])
 def test_immutable_forecast_job_authorization_and_no_target_passed_to_fit(self):
  from compliance.jobs import record_job,run_forecast_job
  from services.scenario_repository import identity,canonical
  spec={'transactions_artifact':self.repo.blob(canonical(tx()).encode()),'year':2025,'source_hashes':[self.repo.blob(b'TEST_SOURCE_ONLY')],'evidence':evidence(),'config':cfg()}
  src=self.root/'sources';(src/'spec.json').write_text(canonical(spec));auth={'job_spec_id':identity(spec),'status':'AUTHORIZED','authorized_by':'SYNTHETIC_TEST_ONLY','purpose':'ISOLATED_OCTOBER_VALIDATION'};(src/'auth.json').write_text(canonical(auth))
  with self.assertRaises(StagingError):record_job(self.repo,src/'spec.json',src/'auth.json')
  request=record_job(self.repo,src/'spec.json',src/'auth.json',attest_recorded=True)
  with patch('compliance.october.fit_predict',return_value=12.):result=run_forecast_job(self.repo,{k:request[k] for k in ['job_spec_id','authorization_id']})
  self.assertEqual(result['status'],'COMPLETED');self.assertEqual(len(self.repo.list('package')),2)
 def test_configurable_policy_api_and_bound_unavailable_result(self):
  from analytics.simulation.scoring_rules import WEIGHTS
  with self.client() as c:
   base='/api/staging/v1/compliance';r=c.post(base+'/decision-policies',json={'weights':WEIGHTS});self.assertEqual(r.status_code,201,r.text);pid=r.json()['draft_id']
   self.assertEqual(c.get(base+'/decision-policies/'+pid).json()['status'],'PENDING_APPROVAL')
   rid=self.completed();r=c.post(base+'/decision-comparisons',json={'result_id':rid,'policy_id':pid});self.assertEqual(r.status_code,200,r.text);self.assertIsNone(r.json()['recommended_network'])
 def test_scale_cannot_override_kpi_direction(self):
  from analytics.simulation.scoring_rules import WEIGHTS
  with self.assertRaises(StagingError):policy(scales={k:{'direction':'HIGHER'} for k in WEIGHTS})
class IndependentFormulaTests(unittest.TestCase):
 def test_hand_calculated_service_and_resource_metrics(self):
  from services.scenario_metrics import calculate_supported
  events=[]
  for order,requested,filled,day in [('O1',10.,8.,0.),('O2',20.,20.,7.)]:
   base=dict(Order_ID=order,Product_ID='P',Region='NCR',Hub_ID='MANILA',Simulation_Day=day)
   events += [dict(base,Event_Type='DEMAND_ARRIVAL',Requested_Qty=requested),dict(base,Event_Type='FULFILLMENT',Requested_Qty=requested,Fulfilled_Qty=filled)]
   if order=='O1':events += [dict(base,Event_Type='DELIVERY_COMPLETED',Quantity=4.,Delivery_Lead_Time_Days=2.,On_Time_Flag=True),dict(base,Event_Type='DELIVERY_COMPLETED',Quantity=6.,Delivery_Lead_Time_Days=4.,On_Time_Flag=False)]
   else:events.append(dict(base,Event_Type='DELIVERY_COMPLETED',Quantity=20.,Delivery_Lead_Time_Days=2.,On_Time_Flag=True))
  snapshot=pd.DataFrame([dict(Available_Duration_Days=5.,Availability_Tracked_Days=10.,Required_Policy_Flag=True),dict(Available_Duration_Days=2.,Availability_Tracked_Days=10.,Required_Policy_Flag=True)])
  result=calculate_supported(network='CENTRALIZED',events=pd.DataFrame(events),inventory_snapshot=snapshot,resource_summary=pd.DataFrame([dict(Busy_Time=10.,Available_Time=20.),dict(Busy_Time=5.,Available_Time=30.)]))
  values={k['code']:k['value'] for k in result['kpis']}
  expected={'LEAD_TIME':3.,'DELIVERY_SERVICE_LEVEL_OTIF':50.,'ORDER_FULFILLMENT_RATE':100*28/30,'PRODUCT_AVAILABILITY':35.,'STOCKOUT_OCCURRENCE':1.,'STOCKOUT_EVENT_RATE':50.,'RESOURCE_UTILIZATION':30.}
  for k,v in expected.items():self.assertAlmostEqual(values[k],v,msg=k)
 def test_hand_calculated_strict_cost_components(self):
  from analytics.simulation.kpi import calculate_tlc
  components={'Replenishment_Transportation_Cost':3.,'Customer_Delivery_Transportation_Cost':4.,'Inventory_Holding_Cost':5.,'Facility_Warehouse_Cost':6.,'Other_Approved_Logistics_Cost':7.}
  self.assertEqual(calculate_tlc(pd.DataFrame([components])).value,25.)
  components['Inventory_Holding_Cost']=None;self.assertIsNone(calculate_tlc(pd.DataFrame([components])).value)
class WeeklyRefreshTests(BaseCase):
 def spec(self):return {'cutoff':'2025-09-28','horizon':2,'frequency':'W-SUN','minimum_train_weeks':3,'zero_absent_weeks':False,'sarima_order':[1,0,0],'sarima_seasonal_order':[0,0,0,52],'es_trend':None,'es_seasonal':None,'seasonal_periods':52,'source_hashes':['TEST'],'evidence':dict(actuals_authenticated=True,point_in_time_eligibility=True,base_uom_authenticated=True,complete_week_coverage=True)}
 def rows(self):return [dict(invoice_date=d,product_id='P',base_qty=q,base_uom='PC',eligible=True) for d,q in [('2025-09-14',1.),('2025-09-21',2.),('2025-09-28',3.),('2025-10-05',9999.)]]
 def test_cutoff_future_observations_and_no_final_package_replacement(self):
  from compliance.refresh import refresh
  seen=[]
  def predict(train,model,spec,horizon):seen.append(train.tolist());return [4.,5.]
  r=refresh(self.rows(),spec=self.spec(),predictor=predict);self.assertEqual(seen,[[1.,2.,3.],[1.,2.,3.]]);self.assertEqual(r['predictions']['ES'][0]['Forecast_Week'],'2025-10-05');self.assertFalse(r['frozen_packages_replaced'])
 def test_missing_provenance_invalid_cutoff_and_bad_predictions(self):
  from compliance.refresh import refresh
  spec=self.spec();spec['evidence']={};self.assertEqual(refresh(self.rows(),spec=spec)['status'],'NOT_VERIFIED')
  spec=self.spec();spec['cutoff']='2025-09-30'
  with self.assertRaises(StagingError):refresh(self.rows(),spec=spec)
  r=refresh(self.rows(),spec=self.spec(),predictor=lambda *a:[float('inf'),0.]);self.assertEqual(len(r['failures']),2)
 def test_authorized_mock_refresh_is_new_mart_versions_not_frozen_catalog(self):
  from compliance.refresh import record,run
  from services.scenario_repository import canonical,identity
  spec={'transactions_artifact':self.repo.blob(canonical(self.rows()).encode()),'configuration':self.spec()};spec['configuration']['source_hashes']=[self.repo.blob(b'TEST_SOURCE')];src=self.root/'sources';(src/'refresh.json').write_text(canonical(spec));(src/'auth.json').write_text(canonical({'spec_id':identity(spec),'authorized_by':'TEST_ONLY','purpose':'ISOLATED_EXPERIMENTAL_WEEKLY_REFRESH'}))
  with self.assertRaises(StagingError):record(self.repo,src/'refresh.json',src/'auth.json')
  request=record(self.repo,src/'refresh.json',src/'auth.json',attest_recorded=True);m=MartStore(self.root/'marts')
  with patch('compliance.refresh.fit_horizon',return_value=[4.,5.]):out=run(self.repo,request,m)
  self.assertEqual(out['status'],'COMPLETED');self.assertEqual(len(m.versions('forecasting')),2);self.assertEqual(len(self.repo.list('package')),2);self.assertFalse(out['automatic_simulation_activation'])
class FinalIntegrityTests(BaseCase):
 def test_pipeline_failure_event_retained_after_successful_retry(self):
  from compliance.marts import closing_connection
  p=Pipeline(self.repo);r=p.run(package_id=self.a,mode='run',fail_stage='workload');p.run(package_id=self.a,mode='run')
  with closing_connection(p.db) as c:events=[json.loads(x[0]) for x in c.execute('SELECT body FROM events WHERE run_id=? ORDER BY seq',(r['run_id'],))]
  self.assertTrue(any(e.get('status')=='FAILED' for e in events));self.assertEqual(events[-1]['status'],'BLOCKED')
 def test_no_blank_units_or_boolean_quantities_in_experiment(self):
  for field,value in [('base_uom',''),('base_qty',True)]:
   rows=tx();rows[0][field]=value
   with self.assertRaises(StagingError):evaluate(rows,year=2025,source_hashes=['T'],evidence=evidence(),config=cfg())
 def test_overlapping_import_normalized_identical_records_do_not_double_count(self):
  w=Warehouse(self.root/'warehouse');w.ingest(CSV);w.ingest(CSV+b'\n')
  self.assertEqual(w.historical()[0][0]['quantity'],10.)
class NoFabricatedTargetTests(BaseCase):
 def test_training_zero_convention_never_fabricates_october_actual(self):
  rows=tx()[:-1]
  r=evaluate(rows,year=2025,source_hashes=['T'],evidence=evidence(),config=dict(cfg(),zero_absent_months=True),predictor=lambda *a:(_ for _ in ()).throw(AssertionError('Target missing; no fitting should occur')))
  self.assertEqual(r['status'],'NOT_VERIFIED');self.assertEqual(r['failures'],[]);self.assertEqual(r['excluded'][0]['reason'],'TARGET_OBSERVATION_MISSING')
class FrozenBaselineProtectionTests(BaseCase):
 def test_accepted_staging_cannot_be_a_new_runtime_destination(self):
  from services.staging_settings import StagingSettings
  frozen=Path.home()/'Downloads/MedTek-Staging'
  with self.assertRaises(StagingError):StagingSettings(frozen/'state',frozen/'state/catalog.db',(self.root/'sources',))
 def test_all_imported_final_forecasts_remain_exact_original_identities(self):
  from services.scenario_package import KNOWN
  self.assertEqual(KNOWN['A']['sha256'],'985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9')
  self.assertEqual(KNOWN['B']['sha256'],'dd4ee7b42bd3daff7eeb27ee092bd03e35eedf6f5703f5d96db8f1dbf87f066d')
