"""Immutable, typed assumption proposals. A proposal never grants approval."""
import json,math,copy
from governed.adapter import read,identity,number,sha
from governed.service import PACKAGE
CLASSES={'PROJECT_RECORD':'VERIFIED_RECORD','VALID_DERIVATION':'SUPPORTED_DERIVATION','EXTERNAL_METHOD_REFERENCE':'DOCUMENTED_REFERENCE','HYPOTHETICAL_MODEL':'MODELED_ASSUMPTION'}
STATES={'VERIFIED_RECORD','SUPPORTED_DERIVATION','DOCUMENTED_REFERENCE','MODELED_ASSUMPTION','UNAVAILABLE'}
# Explicit validation domains; these are software constraints, not company confidence intervals.
DOMAINS={'opening_days':('days',0,365),'safety_stock':('SKU_BASE_UNITS',0,None),'reorder_point':('SKU_BASE_UNITS',0,None),'replenishment_quantity':('SKU_BASE_UNITS',0,None),'replenishment_frequency':('days',0,365),'supplier_days':('days',0,365),'regional_supplier_days':('days',0,365),'customer_days':('days',0,90)}

def register():
 c=json.loads((PACKAGE/'CENTRALIZED_EXPERIMENT_PROFILE.json').read_text());reg=read(PACKAGE/'SIMULATION_ASSUMPTION_REGISTER.csv');out=[]
 for r in reg.to_dict('records'):
  val=json.loads(r['Reference_Value']);out.append(dict(parameter_id=r['Parameter_ID'],value=val,unit=r['Unit'],applicability=r['Network'],source_class=CLASSES[r['Evidence_Class']],evidence_reference=r['Source'],derivation=r['Calculation'],valid_range=None,sensitivity_bounds=r['Uncertainty_And_Sensitivity'],approval_state='DRAFT',version=1))
 # Existing forecast-offset policy has no reorder/safety stock thresholds: retain unavailable.
 for key in ['safety_stock','reorder_point','replenishment_quantity','replenishment_frequency']:
  out.append(dict(parameter_id=key,value=None,unit=DOMAINS[key][0],applicability='BOTH',source_class='UNAVAILABLE',evidence_reference='Existing FORECAST_OFFSET_CLAMP_AT_START policy',derivation='Not a threshold/EOQ policy; no invented threshold or cadence',valid_range=list(DOMAINS[key][1:]),sensitivity_bounds=None,approval_state='DRAFT',version=1))
 for x in out:x['parameter_hash']=identity(x)
 return dict(schema='RESEARCH_ASSUMPTIONS_V1',parameters=out,execution_enabled=False,profile_id=identity(out),source_sha256=sha(PACKAGE/'SIMULATION_ASSUMPTION_REGISTER.csv'))

def proposal(body):
 if set(body)!={'base_profile_id','parameters','capacity_mode'} or body['base_profile_id']!=register()['profile_id']:raise ValueError('ASSUMPTION_BASE_MISMATCH')
 if body['capacity_mode']!='REPORT_ONLY_CAPACITY':raise ValueError('CAPACITY_CONSTRAINED_UNSUPPORTED_EVENT_SEMANTICS')
 if not isinstance(body['parameters'],list) or not body['parameters']:raise ValueError('EMPTY_PARAMETERS')
 seen=set()
 for p in body['parameters']:
  fields={'parameter_id','value','unit','applicability','source_class','evidence_reference','derivation','valid_range','sensitivity_bounds'}
  if set(p)!=fields or p['parameter_id'] in seen:raise ValueError('PARAMETER_SCHEMA_OR_DUPLICATE')
  seen.add(p['parameter_id']);k=p['parameter_id']
  if k not in DOMAINS or p['unit']!=DOMAINS[k][0] or p['applicability']!='BOTH':raise ValueError('UNIT_OR_NETWORK_MISMATCH')
  if p['source_class'] not in STATES or not p['evidence_reference'] or not p['derivation']:raise ValueError('PARAMETER_PROVENANCE')
  v=p['value']
  if v is None:
   if p['source_class']!='UNAVAILABLE':raise ValueError('MISSING_VALUE_CLASS')
  else:
   number(v,k);lo,hi=DOMAINS[k][1:]
   if v<lo or hi is not None and v>hi:raise ValueError('VALUE_OUTSIDE_DOMAIN')
   if p['source_class']!='MODELED_ASSUMPTION':raise ValueError('NEW_NUMERIC_PROPOSALS_MUST_BE_LABELED_MODELED')
  for key in ['valid_range','sensitivity_bounds']:
   b=p[key]
   if b is not None:
    if not isinstance(b,list) or len(b)!=2:raise ValueError('INVALID_BOUNDS')
    a,z=[number(x,key) for x in b]
    if a>z or v is not None and not a<=v<=z:raise ValueError('INVALID_BOUNDS')
 return dict(schema='RESEARCH_ASSUMPTION_PROPOSAL_V1',**copy.deepcopy(body),approval_state='DRAFT',execution_enabled=False,version=1,profile_id=identity(body),application_status='PROPOSAL_ONLY_REQUIRES_ENGINE_POLICY_BINDING')
