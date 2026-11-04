"""Separate governed namespace; numerical execution is hard-limited to built-in miniatures."""
from pathlib import Path
import tempfile,json,os,hashlib,platform
import importlib.metadata as metadata
import pandas as pd
from services.staging_settings import StagingError
from governed.adapter import Adapter,identity,SCOPES,sha,canonical
from governed.fixtures import build
from governed.engine_bridge import PairedExperimentEngine
from governed.metrics import compute
ROOT=Path(__file__).resolve().parents[2]
PACKAGE=Path(os.getenv('MEDTEK_PRIVATE_PACKAGE_ROOT',str(ROOT/'.private/experiment-package'))).resolve()

def environment():return dict(python=platform.python_version(),packages={k:metadata.version(k) for k in ['numpy','pandas','simpy']})

def fingerprint():
 files=sorted(Path(__file__).resolve().parent.glob('*.py'))+[ROOT/'backend/whatif/engine.py',ROOT/'backend/compliance/direct_engine.py',ROOT/'backend/analytics/simulation/engine.py',ROOT/'backend/analytics/simulation/kpi.py']
 return identity({str(p.relative_to(ROOT)):sha(p) for p in files})
def preview(network,scope,variant='REFERENCE'):
 try:return Adapter(PACKAGE).load(network,scope,variant).summary()
 except FileNotFoundError as exc:raise StagingError('PRIVATE_EVIDENCE_REQUIRED','Verified private experiment package must be configured separately.',503) from exc
 except (ValueError,KeyError,TypeError,AssertionError) as exc:raise StagingError('GOVERNED_INPUT_INVALID',str(exc),422) from exc

def authorize(body):
 state=body.get('execution_class')
 if state=='OFFICIAL_OPERATIONAL':raise StagingError('GOVERNED_OFFICIAL_DISABLED','Official operation is outside this adapter.',403)
 if state=='CAPSTONE_EXPERIMENT':raise StagingError('GOVERNED_CAPSTONE_DENIED','No company permit is installed. Scope/method/cost approval and exact run authorization are required; a submitted approval flag is not a permit.',403)
 if state!='ENGINEERING_DEMO':raise StagingError('GOVERNED_EXECUTION_CLASS','Explicit engineering class required.',403)
 if os.getenv('MEDTEK_WHATIF_FIXTURES_ENABLED')!='1':raise StagingError('GOVERNED_DEMO_DISABLED','Opt-in disposable demonstration is disabled.',503)
 if set(body)!={'execution_class','acknowledge_fixture','scope','seed'} or body['acknowledge_fixture'] is not True or type(body['scope']) is not str or body['scope'] not in SCOPES or type(body['seed']) is not int or not 0<=body['seed']<=2**32-1:raise StagingError('GOVERNED_DEMO_SCHEMA','Exact synthetic scope, acknowledgement and uint32 seed required.',422)

def run_fixture(body,state_root):
 authorize(body) # Always before profile loading, translation or any engine constructor.
 root=Path(state_root)/'governed';root.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=root,prefix='miniature-') as work:
  adapter=build(work,PACKAGE);translations=[adapter.load(n,body['scope']) for n in ['CENTRALIZED','DECENTRALIZED']]
  if translations[0].lineage['engine_demand_sha256']!=translations[1].lineage['engine_demand_sha256']:raise StagingError('GOVERNED_PARITY','Paired input mismatch.',409)
  networks=[]
  for t in translations:
   if set(t.demand.Product_ID)-{'ENG-P1','ENG-P2'} or t.accounting['source_quantity']!=63. or not t.lineage['company_workload'] is False:raise StagingError('GOVERNED_FIXTURE_IDENTITY','Only server-built synthetic package may execute.',403)
   refs={k:v.copy() for k,v in t.frames.items()}
   # Explicit disposable fixture permission, never a company-data approval transition.
   refs['supplier_routes']['Status']='APPROVED'
   engine=PairedExperimentEngine(scenario=t.config['network'],whatif_values=t.values,demand=t.demand,random_seed=body['seed'],**refs)
   events,snapshot=engine.run()
   received=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].groupby(['Product_ID','Hub_ID']).Quantity.sum();issued=events[events.Event_Type.isin(['FULFILLMENT','BACKORDER_FULFILLMENT'])].groupby(['Product_ID','Hub_ID']).Quantity.sum();opening=t.frames['inventory_policy'].set_index(['Product_ID','Hub_ID']).Initial_Inventory
   for x in snapshot.to_dict('records'):
    key=(x['Product_ID'],x['Hub_ID'])
    if abs(opening[key]+received.get(key,0)-issued.get(key,0)-x['Final_On_Hand'])>1e-8 or x['Final_On_Hand']<0 or x['Final_On_Order']>1e-8 or x['Final_Backorders']>1e-8:raise ValueError('GOVERNED_STOCK_BALANCE')
   if len(engine._orders)!=len(engine.direct_plan) or len(engine._receipts)!=len(engine.direct_plan) or not events.Simulation_Day.is_monotonic_increasing:raise ValueError('GOVERNED_SHIPMENT_SEQUENCE')
   metrics=compute(events,snapshot,t,cost_boundary_approved=body['scope']=='COSTED476')
   records=lambda f:json.loads(f.to_json(orient='records',date_format='iso',double_precision=15))
   networks.append(dict(network=t.config['network'],profile_id=t.lineage['profile_id'],demand_hash=t.lineage['engine_demand_sha256'],accounting=t.accounting,lineage=t.lineage,assumptions=t.provenance,modeled_parameters=t.values,stock_checks='PASS',supplier_shipments=len(engine.direct_plan),events=records(events),inventory=records(snapshot),**metrics))
 result=dict(schema='GOVERNED_DEMO_RESULT_V1',adapter_version='GOVERNED_ADAPTER_V1',execution_class='ENGINEERING_DEMO',evidence_origin='DETERMINISTIC_MINIATURE_NOT_MEDTEK_RESULT',scope=body['scope'],seed=body['seed'],forecast_package_id=None,company_workload_executed=False,official=False,recommended_network=None,code_sha256=fingerprint(),environment=environment(),networks=networks,company_execution='DENIED',synthetic_cost_boundary_permission='FIXTURE_ONLY_NOT_COMPANY_APPROVAL',input_profiles_remain='DENIED')
 key=identity(result);runs=root/'runs';runs.mkdir(exist_ok=True);path=runs/(key+'.json')
 if path.exists() and path.read_bytes()!=canonical(result):raise StagingError('GOVERNED_RESULT_CHANGED','Existing result identity mismatch.',409)
 fd,temp=tempfile.mkstemp(dir=runs)
 try:
  with os.fdopen(fd,'wb') as f:f.write(canonical(result));f.flush();os.fsync(f.fileno())
  try:os.link(temp,path)
  except FileExistsError:
   if path.read_bytes()!=canonical(result):raise StagingError('GOVERNED_RESULT_CHANGED','Concurrent result publication conflict.',409)
 finally:os.unlink(temp)
 return dict(result,run_id=key)

def get_result(key,state_root):
 import re
 if not re.fullmatch('[a-f0-9]{64}',key):raise StagingError('GOVERNED_RESULT_NOT_FOUND','Exact miniature result ID required.',404)
 p=Path(state_root)/'governed/runs'/(key+'.json')
 if not p.is_file():raise StagingError('GOVERNED_RESULT_NOT_FOUND','No result in this namespace; no old-result fallback.',404)
 try:
  b=json.loads(p.read_text())
  if not isinstance(b,dict):raise ValueError('Result must be an object')
 except (ValueError,TypeError) as exc:raise StagingError('GOVERNED_RESULT_LINEAGE','Result is malformed; no fallback permitted.',409) from exc
 if identity(b)!=key or b.get('code_sha256')!=fingerprint() or b.get('environment')!=environment() or b.get('company_workload_executed') is not False or b.get('forecast_package_id') is not None or b.get('execution_class')!='ENGINEERING_DEMO':raise StagingError('GOVERNED_RESULT_LINEAGE','Result has changed or has incompatible origin/code.',409)
 return dict(b,run_id=key)
