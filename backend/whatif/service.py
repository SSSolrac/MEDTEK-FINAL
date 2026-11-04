"""Atomic immutable engineering store, separate from forecast results/marts/approvals."""
from pathlib import Path
import os,json,hashlib,tempfile,copy,re,platform
import importlib.metadata as metadata
import pandas as pd
import numpy as np
from services.scenario_repository import identity,canonical
from services.staging_settings import StagingError
from analytics.simulation.engine import SimulationInputError
from whatif import profiles,fixtures
from whatif.engine import WhatIfDirectSimulation
from whatif.metrics import compute

ORIGIN='ENGINEERING_FIXTURE_NOT_MEDTEK_RESULTS'
class WhatIfService:
 def __init__(self,repo):self.repo=repo;self.root=repo.settings.path('whatif');self.root.mkdir(exist_ok=True)
 def environment(self):
  return dict(python=platform.python_version(),packages={k:metadata.version(k) for k in ["numpy","pandas","simpy"]})
 def fingerprint(self):
  root=Path(__file__).resolve().parents[1]
  paths=sorted((root/'whatif').glob('*.py'))+[root/'compliance/direct_engine.py',root/'analytics/simulation/engine.py',root/'analytics/simulation/kpi.py']
  return identity({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
 def put(self,kind,body):
  raw=canonical(body).encode();key=identity(body);folder=self.root/kind;folder.mkdir(exist_ok=True);dest=folder/(key+'.json')
  if dest.exists():
   if dest.read_bytes()!=raw:raise StagingError('WHATIF_HASH_CHANGED','Stored engineering artifact checksum changed.',409)
  else:
   fd,tmp=tempfile.mkstemp(dir=folder)
   try:
    with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    try:os.link(tmp,dest)
    except FileExistsError:
     if dest.read_bytes()!=raw:raise StagingError('WHATIF_HASH_CHANGED','Artifact publication conflict.',409)
   finally:os.unlink(tmp)
  return key
 def get(self,kind,key):
  if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{64}',key):raise StagingError('WHATIF_NOT_FOUND','Exact engineering artifact ID required.',404)
  path=self.root/kind/(key+'.json')
  if not path.is_file():raise StagingError('WHATIF_NOT_FOUND','Engineering artifact not found; no latest/legacy fallback.',404)
  try:body=json.loads(path.read_text());valid=identity(body)==key
  except (ValueError,TypeError):valid=False
  if not valid:raise StagingError('WHATIF_HASH_CHANGED','Stored engineering artifact checksum changed.',409)
  return body
 def save_profile(self,body):
  p=profiles.validate(body,self.repo)
  if p['parent_profile_id'] is not None:self.get('profiles',p['parent_profile_id'])
  key=self.put('profiles',p)
  return dict(profile_id=key,profile=p,flow_readiness='NOT_READY' if profiles.flow_blockers(p) else 'READY_FOR_ENGINEERING_FIXTURE',flow_blockers=profiles.flow_blockers(p),scope='ENGINEERING_FIXTURE_ONLY',actual_approval=False)
 def authorize_fixture(self,request):
  if request.get('execution_class')!='ENGINEERING_FIXTURE':raise StagingError('WHATIF_CAPSTONE_GATE','MedTek workload runs require a governed immutable workload, profile/scope/network signoffs and exact permit; official operations remain prohibited.',403)
  if request.get('acknowledge_fixture') is not True:raise StagingError('WHATIF_ACKNOWLEDGEMENT','Explicit fixture-only acknowledgement required.',403)
  if os.getenv('MEDTEK_WHATIF_FIXTURES_ENABLED')!='1':raise StagingError('WHATIF_FIXTURES_DISABLED','Fixture execution is disabled; opt-in isolated launcher required.',503)
  if type(request.get('seed')) is not int or not 0<=request['seed']<=2**32-1:raise StagingError('WHATIF_SEED','Exact uint32 seed required.')
 def run(self,request):
  self.authorize_fixture(request)
  if set(request)!={'execution_class','acknowledge_fixture','seed','profile_id','fixture_id'} or request['fixture_id']!=fixtures.FIXTURE_ID:raise StagingError('WHATIF_RUN_SCHEMA','Only the fixed disposable fixture may execute here; demand/package injection rejected.')
  profile=self.get('profiles',request['profile_id']);profiles.validate(profile,self.repo)
  if profiles.flow_blockers(profile):raise StagingError('WHATIF_INPUTS_NOT_READY','Required flow parameters unavailable.',409,{'parameters':profiles.flow_blockers(profile)})
  if any(i['approval_required'] for i in profile['parameters'].values()):raise StagingError('WHATIF_PROFILE_APPROVAL_REQUIRED','Profile explicitly requires approval; no approval inferred.',409)
  v=profiles.values(profile);full=fixtures.ledger();demand=full[full.Simulation_Eligible_Flag].copy();refs=fixtures.frames(v);result=[]
  workload_hash=identity(demand.to_dict('records'));code=self.fingerprint()
  for n in ['CENTRALIZED','DECENTRALIZED']:
   try:
    engine=WhatIfDirectSimulation(scenario=n,whatif_values=v,demand=demand,random_seed=request['seed'],**refs)
    events,snapshot=engine.run() # Actual SimPy event queue: synthetic engineering data only.
    metrics=compute(events,snapshot,v,n);checks=self.check(engine,events,snapshot,demand,v)
   except (SimulationInputError,ValueError,KeyError,TypeError) as exc:raise StagingError('WHATIF_INPUTS_BLOCKED',str(exc),409) from exc
   result.append(dict(network=n,demand_hash=workload_hash,horizon_days=v['evaluation_horizon_days'],completion_last_day=float(engine.env.now),checks=checks,**metrics,events=self.records(events),inventory=self.records(snapshot),supplier_plan=self.records(engine.direct_plan)))
  source=float(full.Regional_Forecast_Qty.sum());admitted=float(demand.Regional_Forecast_Qty.sum());excluded=float(full.loc[~full.Simulation_Eligible_Flag,'Regional_Forecast_Qty'].sum())
  body=dict(schema_version=1,model_version='WHATIF_DIRECT_V1',code_sha256=code,environment=self.environment(),environment_sha256=identity(self.environment()),profile_id=request['profile_id'],fixture_id=fixtures.FIXTURE_ID,seed=request['seed'],evidence_origin=ORIGIN,execution_class='ENGINEERING_FIXTURE',package_id=None,official=False,operationally_validated=False,workload_hash=workload_hash,accounting=dict(source_quantity=source,admitted_quantity=admitted,excluded_quantity=excluded,full_ledger=self.records(full),complete=abs(source-admitted-excluded)<1e-9),networks=result,recommended_network=None,insights=self.insights(result),limitations=['Disposable PC-unit fixture only, not the 758-product MedTek workload','Replenishment uses a declared forecast-driven plan; supply is unconstrained except explicit timing','Storage/handling capacities are report-only denominators, not queues or enforced constraints','Customer promises, modes, costs and stocks are explicit modeled fixture assumptions','All events drain inside a declared common horizon; idle hubs with stocked policies remain in capacity and cost scope','Overlapping service metrics are not weighted together; no automatic winner or official recommendation'])
  key=self.put('runs',body);return dict(body,run_id=key)
 @staticmethod
 def records(df):return json.loads(df.to_json(orient='records',date_format='iso',double_precision=15))
 @staticmethod
 def check(engine,events,snapshot,demand,v):
  received=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].groupby(['Product_ID','Hub_ID']).Quantity.sum();issued=events[events.Event_Type.isin(['FULFILLMENT','BACKORDER_FULFILLMENT'])].groupby(['Product_ID','Hub_ID']).Quantity.sum()
  for row in snapshot.to_dict('records'):
   key=(row['Product_ID'],row['Hub_ID']);balance=v['opening_inventory_units']+float(received.get(key,0))-float(issued.get(key,0))
   if abs(balance-row['Final_On_Hand'])>1e-8 or row['Final_On_Hand']<0 or row['Final_On_Order']>1e-8 or row['Final_Backorders']>1e-8:raise ValueError('WHATIF_INVENTORY_CONSERVATION')
  delivered=float(events.loc[events.Event_Type.eq('DELIVERY_COMPLETED'),'Quantity'].sum());q=float(demand.Regional_Forecast_Qty.sum())
  if abs(q-delivered)>1e-8:raise ValueError('WHATIF_DEMAND_CONSERVATION')
  if len(engine._orders)!=len(engine.direct_plan) or len(engine._receipts)!=len(engine.direct_plan):raise ValueError('WHATIF_SHIPMENT_DUPLICATION')
  if not events.Simulation_Day.is_monotonic_increasing:raise ValueError('WHATIF_EVENT_ORDER')
  return dict(inventory_conservation=True,demand_conservation=True,nonnegative_inventory=True,unique_supplier_shipments=True,placed_supplier_shipments=len(engine._orders),received_supplier_shipments=len(engine._receipts),requested_quantity=q,delivered_quantity=delivered)
 @staticmethod
 def insights(networks):
  a,b=networks;am={x['code']:x for x in a['kpis']};bm={x['code']:x for x in b['kpis']};rows=[]
  for code in am:
   av,bv=am[code]['value'],bm[code]['value'];rows.append(dict(code=code,centralized=av,decentralized=bv,decentralized_minus_centralized=None if av is None or bv is None else bv-av))
  return dict(status='CONDITIONAL_ENGINEERING_COMPARISON',recommended_network=None,differences=rows,message='Differences apply only to this immutable modeled fixture profile. Cost-service trade-offs are not a network winner.')
 def result(self,key):
  body=self.get('runs',key)
  if body['code_sha256']!=self.fingerprint():raise StagingError('WHATIF_CODE_CHANGED','Result belongs to a different engine version; retain for audit, do not present as current.',409)
  if body.get('environment_sha256')!=identity(self.environment()):raise StagingError('WHATIF_ENVIRONMENT_CHANGED','Result belongs to a different runtime environment.',409)
  p=self.get('profiles',body['profile_id']);profiles.validate(p,self.repo)
  if body['evidence_origin']!=ORIGIN or body['package_id'] is not None or body['official'] is not False or len(body['networks'])!=2 or any(n['demand_hash']!=body['workload_hash'] for n in body['networks']):raise StagingError('WHATIF_RESULT_LINEAGE','Engineering result lineage invalid.',409)
  return dict(body,run_id=key,assumption_profile=p)
 def sensitivity(self,request):
  self.authorize_fixture(request)
  if set(request)!={'execution_class','acknowledge_fixture','seed','profile_id','fixture_id','parameter','values'} or request['fixture_id']!=fixtures.FIXTURE_ID or not isinstance(request['parameter'],str) or request['parameter'] not in profiles.D or not isinstance(request['values'],list) or not 1<=len(request['values'])<=6:raise StagingError('WHATIF_SENSITIVITY','One declared parameter and 1–6 explicit values required.')
  if request['parameter']=='evaluation_horizon_days':raise StagingError('WHATIF_SENSITIVITY_HORIZON','Matched sensitivity requires a fixed evaluation horizon; create a separately labeled profile instead.')
  parameter=request['parameter'];base=self.get('profiles',request['profile_id']);base_request={k:v for k,v in request.items() if k not in ['parameter','values']};baseline=self.run(base_request);runs=[]
  for value in request['values']:
   p=copy.deepcopy(base);p['parent_profile_id']=request['profile_id'];p['name']='Engineering sensitivity: '+parameter;p['parameters'][parameter].update(value=value,input_type='UNAVAILABLE' if value is None else 'MODELED_ASSUMPTION',source='EXPLICIT_ENGINEERING_SENSITIVITY',justification='User-declared fixture-only sensitivity; no operational interpretation.')
   saved=self.save_profile(p);run=self.run(dict(base_request,profile_id=saved['profile_id']));runs.append(dict(parameter_value=value,profile_id=saved['profile_id'],run_id=run['run_id'],workload_hash=run['workload_hash'],networks=[dict(network=n['network'],kpis=n['kpis'],resource=n['resource'],partial_cost_subtotal=n['partial_cost_subtotal']) for n in run['networks']]))
  if any(r['workload_hash']!=baseline['workload_hash'] for r in runs):raise StagingError('WHATIF_SENSITIVITY_DEMAND','Matched demand required.',409)
  sensitivity=dict(profile_id=request['profile_id'],baseline_run_id=baseline['run_id'],workload_hash=baseline['workload_hash'],parameter=parameter,variants=runs,evidence_origin=ORIGIN,recommended_network=None,interpretation='Compare matched differences; conclusions depend on assumptions. Report-only capacity changes alter utilization, not delivery queues. No automatic winner.',code_sha256=self.fingerprint())
  key=self.put('sensitivity',sensitivity);return dict(sensitivity,sensitivity_id=key)
