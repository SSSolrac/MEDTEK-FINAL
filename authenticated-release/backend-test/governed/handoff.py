"""Non-executing binding into existing V2 workload/network/D22 permit lifecycles.
No constructor, simulation, enqueue, approval import or result publication occurs.
"""
import json,datetime,math
import pandas as pd
from governed.adapter import Adapter,identity,frame_hash,SCOPES
from governed.service import PACKAGE,fingerprint,environment
from services.staging_run_context import code_environment
from services.staging_settings import StagingError
from services.scenario_execution_contract import validate_permit,validate_network_permit
from compliance.network_contract import validate as validate_network
DECISIONS={
 'D1_PRODUCT_SCOPE':['ADVISER','DATA_OWNER'],
 'D2_OPENING_INVENTORY':['ADVISER'],
 'D3_REPLENISHMENT_SUPPLIER_TIMING':['ADVISER'],
 'D4_ROUTING':['ADVISER','DATA_OWNER'],
 'D5_COST_BOUNDARY':['ADVISER'],
 'D6_REPORT_ONLY_CAPACITY':['ADVISER'],
 'D7_EXPERIMENTAL_METHODOLOGY':['ADVISER'],
 'D8_NUMERICAL_EXECUTION':['RUN_AUTHORIZER']}
NETWORKS=['CENTRALIZED','DECENTRALIZED']
def fail(code,message):raise StagingError('HANDOFF_'+code,message,409)

def make_plan(repo,scope,seed,variant='REFERENCE',*,adapter=None,persist=True):
 if type(scope) is not str or scope not in SCOPES or type(seed) is not int or not 0<=seed<=2**32-1:raise StagingError('HANDOFF_REQUEST','Explicit known scope and uint32 seed required.',422)
 adapter=adapter or Adapter(PACKAGE)
 pair=[adapter.load(n,scope,variant) for n in NETWORKS]
 if pair[0].lineage['engine_demand_sha256']!=pair[1].lineage['engine_demand_sha256']:fail('PARITY','Network demand differs.')
 env=code_environment()
 plan=dict(schema='GOVERNED_EXECUTION_HANDOFF_V1',scope=scope,variant=variant,seed=seed,networks=NETWORKS,
  forecast_package_id=pair[0].config['forecast']['package_id'],forecast_sha256=pair[0].lineage['forecast_sha256'],
  configuration_ids={t.config['network']:t.config['configuration_id'] for t in pair},
  profile_ids={t.config['network']:t.lineage['profile_id'] for t in pair},
  engine_demand_sha256=pair[0].lineage['engine_demand_sha256'],
  admitted_comparison_sha256=frame_hash(pair[0].demand[['Product_ID','Forecast_Week','Region','Regional_Forecast_Qty']]),
  accounting=pair[0].accounting,adapter_code_sha256=fingerprint(),code_sha256=env['code_sha256'],environment_sha256=env['environment_sha256'],
  runtime_environment=environment(),input_frames={t.config['network']:{k:frame_hash(v) for k,v in t.frames.items()} for t in pair},
  required_decisions=DECISIONS,cost_boundary_sha256=identity(pair[0].cost_boundary),
  company_execution='DENIED',execution_enabled=False,official=False,company_workload_executed=False,
  origin='ENGINEERING_FIXTURE_PLAN' if adapter.fixture else 'PROPOSED_COMPANY_PLAN',
  lifecycle=dict(workload='EXISTING_GOVERNED_VERSION2',network='EXISTING_NETWORK_SPEC_AND_TWO_SIGNOFFS',approval='EXISTING_RECORDED_SOURCE_EVIDENCE',permit='EXISTING_D22_PLUS_BOUND_EVIDENCE_CAPSULE',worker='ADAPTER_RUNTIME_PROJECTION_REQUIRED; LEGACY_DISPATCH_IS_NOT_EQUIVALENT',publication='EXISTING_VALIDATED_RESULT_TO_KPI_TO_DSS; NO_DEMO_PUBLICATION'))
 key=repo.put('governed_handoff_plan',plan) if persist else identity(plan)
 return dict(plan,plan_id=key)

def current_plan(repo,key,*,adapter=None):
 plan=repo.get('governed_handoff_plan',key)
 fresh=make_plan(repo,plan['scope'],plan['seed'],plan['variant'],adapter=adapter,persist=False)
 if fresh['plan_id']!=key:fail('STALE_PLAN','Code/environment/source/profile changed; new review and permit required.')
 return plan

def _source_json(repo,key):
 try:x=json.loads(repo.artifact(key).read_text())
 except (ValueError,OSError,TypeError) as exc:raise StagingError('HANDOFF_EVIDENCE','Readable immutable JSON evidence required.',409) from exc
 if not isinstance(x,dict):fail('EVIDENCE','Evidence must be a JSON object.')
 return x

def validate_binding(repo,request,*,adapter=None):
 required={'plan_id','workload_id','approval_id','permit_id','network_spec_id','network_signoff_ids','binding_artifact_id','claim_complete_tlc'}
 if set(request)!=required or type(request['claim_complete_tlc']) is not bool:raise StagingError('HANDOFF_BINDING_SCHEMA','Exact lifecycle identifiers and explicit TLC claim required.',422)
 plan=current_plan(repo,request['plan_id'],adapter=adapter)
 if request['claim_complete_tlc'] and plan['scope']!='COSTED476':fail('COST_SCOPE','FLOW549 may not claim complete TLC.')
 # Existing permit validation rechecks the original approval, scope, artifacts,
 # current code/environment, expiry and seed. No validation is bypassed.
 w=validate_permit(repo,request['permit_id'],request['workload_id'],request['approval_id'],plan['seed'])
 validate_network_permit(repo,request['permit_id'],request['network_spec_id'],request['network_signoff_ids'])
 spec,refs=validate_network(repo,request['network_spec_id'],request['workload_id'],request['network_signoff_ids'])
 permit=repo.get('execution_permit',request['permit_id']);source=_source_json(repo,permit['source_artifact'])
 if any(permit.get(k)!=v for k,v in source.items()):fail('PERMIT_SOURCE','Stored permit differs from its recorded source.')
 if w.get('schema_version')!=2 or w.get('package_id')!=plan['forecast_package_id']:fail('WORKLOAD','Wrong version or forecast package.')
 if request['binding_artifact_id'] not in permit['evidence_artifact_ids']:fail('CAPSULE','Binding capsule must be cited by the exact existing execution permit.')
 capsule=_source_json(repo,request['binding_artifact_id'])
 expected={'schema':'GOVERNED_ADAPTER_BINDING_V1','plan_id':request['plan_id'],'workload_id':request['workload_id'],'approval_id':request['approval_id'],'network_spec_id':request['network_spec_id'],'profile_ids':plan['profile_ids'],'configuration_ids':plan['configuration_ids'],'forecast_sha256':plan['forecast_sha256'],'engine_demand_sha256':plan['engine_demand_sha256'],'adapter_code_sha256':plan['adapter_code_sha256'],'code_sha256':plan['code_sha256'],'environment_sha256':plan['environment_sha256'],'seed':plan['seed'],'cost_boundary_sha256':plan['cost_boundary_sha256'],'claim_complete_tlc':request['claim_complete_tlc']}
 if set(capsule)!=set(expected)|{'decision_artifact_ids'} or any(capsule.get(k)!=v for k,v in expected.items()):fail('BINDING','Exact forecast, scope, profiles, cost boundary, code/environment and seed must agree.')
 decisions=capsule['decision_artifact_ids']
 if not isinstance(decisions,dict) or set(decisions)!=set(DECISIONS) or len(set(decisions.values()))!=8:fail('APPROVALS','Eight separate source decisions are required.')
 for decision,roles in DECISIONS.items():
  doc=_source_json(repo,decisions[decision]);fields={'schema','plan_id','decision_id','decision','approvers','accepted_profile_ids','approved_at','evidence_artifact_ids'}
  if set(doc)!=fields or doc['schema']!='GOVERNED_DECISION_V1' or doc['plan_id']!=request['plan_id'] or doc['decision_id']!=decision or doc['decision']!='APPROVED' or doc['accepted_profile_ids']!=plan['profile_ids']:fail('APPROVALS','Decision is pending or belongs to a different profile/plan.')
  people=doc['approvers']
  if not isinstance(people,list) or not people or any(set(p)!={'role','name'} or type(p['name']) is not str or not p['name'].strip() for p in people) or set(p['role'] for p in people)!=set(roles):fail('APPROVAL_ROLES','Named required approval roles are missing.')
  try:timestamp=datetime.datetime.fromisoformat(doc['approved_at'])
  except (ValueError,TypeError):fail('APPROVAL_DATE','Explicit timezone-aware approval timestamp required.')
  if timestamp.tzinfo is None or timestamp>datetime.datetime.now(datetime.timezone.utc):fail('APPROVAL_DATE','Approval timestamp must be timezone-aware and not future-dated.')
  if not isinstance(doc['evidence_artifact_ids'],list) or not doc['evidence_artifact_ids']:fail('APPROVAL_EVIDENCE','Source evidence is required; a label alone is not approval.')
  for a in doc['evidence_artifact_ids']:repo.artifact(a)
  if decision=='D8_NUMERICAL_EXECUTION' and people[0]['name']!=permit['authorized_by']:fail('AUTHORIZER','Execution decision and permit authorizer differ.')
 from services.scenario_package import frame
 from services.scenario_coverage import flag
 ledger=frame(repo.artifact(w['ledger_artifact']).read_bytes())
 if w.get('demand_artifact')!=w['ledger_artifact']:fail('LEDGER','The full accounted demand ledger is required.')
 mask=ledger.Simulation_Eligible_Flag.map(flag)
 if mask.isna().any():fail('FLAGS','Admission flags are ambiguous.')
 admitted=ledger.loc[mask.eq(True),['Product_ID','Forecast_Week','Region','Regional_Forecast_Qty']]
 if frame_hash(admitted)!=plan['admitted_comparison_sha256'] or not math.isclose(float(ledger.Regional_Forecast_Qty.sum()),plan['accounting']['source_quantity'],abs_tol=1e-8,rel_tol=0):fail('DEMAND','Approved demand, units, exclusions or quantity differ from the plan.')
 pair=[(adapter or Adapter(PACKAGE)).load(n,plan['scope'],plan['variant']) for n in NETWORKS]
 for role,frame_key in [('policy','inventory_policy'),('supplier_routes','supplier_routes')]:
  actual=refs[role]
  for t in pair:
   want=t.frames[frame_key].copy();found=actual[actual.Scenario.eq(t.config['network'])].copy()
   if role=='supplier_routes':want['Status']='APPROVED'
   if set(want.columns)-set(found.columns) or frame_hash(want)!=frame_hash(found[list(want.columns)]):fail('NETWORK_INPUTS','Approved policy/routes differ from translated profile, UOM or model initialization.')
 return dict(status='BINDING_VALIDATED_NOT_EXECUTION_AUTHORIZED',plan_id=request['plan_id'],workload_id=request['workload_id'],profile_ids=plan['profile_ids'],complete_tlc_claim=request['claim_complete_tlc'],execution_allowed=False,numerical_engine_constructed=False,jobs_created=0,results_created=0,official_activation=False,remaining_gate='EXPLICIT_ENABLEMENT_AND_ADAPTER_AWARE_DISPATCH_IN_A_SEPARATELY_AUTHORIZED_TASK')

def runtime_projection(repo,request,*,adapter=None):
 if not repo.settings.execution_enabled:raise StagingError('EXECUTION_DISABLED','Runtime projection disabled; no enablement inferred from validation.',503)
 checked=validate_binding(repo,request,adapter=adapter)
 plan=repo.get('governed_handoff_plan',request['plan_id']);pair=[(adapter or Adapter(PACKAGE)).load(n,plan['scope'],plan['variant']) for n in NETWORKS]
 # Approved runtime copy only after all existing checks; never rewrite source data.
 for t in pair:t.frames['supplier_routes']['Status']='APPROVED'
 return checked,pair # No engine, queue, result or mart publication.
