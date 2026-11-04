"""Explicit versioned parameter contract. No company defaults or inferred missing values."""
import copy,math,re
from services.staging_settings import StagingError
from services.scenario_repository import identity
D={}
def field(name,unit,default,*,low=0,high=1000000,choices=None,flow=False):
 D[name]=dict(unit=unit,minimum=low,maximum=high,choices=choices,fixture_default=default,required_for_flow=flow,applicability='ENGINEERING_FIXTURE_ONLY',approval_required_for_capstone=True)
field('opening_inventory_units','PC per stocked SKU/hub',10,flow=True)
field('replenishment_policy','policy','CLAMP_AT_START',choices=['CLAMP_AT_START','REQUIRE_OPENING_COVERAGE'],flow=True)
field('manila_fallback','boolean',True,choices=[True,False],flow=True)
for hub in ['manila','cebu','cdo','davao']:
 field('supplier_days_'+hub,'days',2 if hub=='manila' else 1,high=90,flow=True)
 if hub!='manila':field('stock_'+hub,'boolean',True,choices=[True,False],flow=True)
for region in ['manila','regional']:
 field('customer_days_'+region,'days',3 if region=='manila' else 1,low=.001,high=90,flow=True)
 field('supplier_mode_'+region,'mode','TEST_MODE',choices=['TEST_MODE','AIR','LAND','SEA','IMPORT'],flow=True)
 field('customer_mode_'+region,'mode','GEOGRAPHY_PROXY',choices=['GEOGRAPHY_PROXY','AIR','LAND','SEA'],flow=True)
 field('inbound_per_unit_'+region,'PHP/PC',2 if region=='manila' else 3)
 field('delivery_per_unit_'+region,'PHP/PC',3 if region=='manila' else 1)
 field('warehouse_per_day_'+region,'PHP/hub-day',5 if region=='manila' else 2)
field('promised_delivery_days','days',3,low=.001,high=365,flow=True)
field('evaluation_horizon_days','days',30,low=14,high=365,flow=True)
field('supplier_per_shipment','PHP/shipment',1)
field('delivery_per_shipment','PHP/shipment',1)
field('unit_value','PHP/PC',10,low=.001)
field('holding_annual_rate','fraction/year',.12,high=1)
field('labor_per_handling_unit','PHP/handling-PC',.1)
field('other_per_day','PHP/network-day',0)
field('storage_capacity_units','PC per stocked hub',100,low=.001)
field('handling_capacity_per_day','handling-PC per stocked hub-day',100,low=.001)
field('resource_basis','basis','HANDLING',choices=['HANDLING','STORAGE'])

def template():
 return dict(schema_version=1,model_version='WHATIF_DIRECT_V1',name='Disposable engineering profile',parent_profile_id=None,
  execution_class='ENGINEERING_FIXTURE',parameters={k:dict(value=v['fixture_default'],unit=v['unit'],input_type='MODELED_ASSUMPTION',source='DISPOSABLE_ENGINEERING_FIXTURE',justification='Formula and routing demonstration only; not a MedTek operational fact.',approval_required=False,applicability='ENGINEERING_FIXTURE_ONLY') for k,v in D.items()})

def validate(profile,repo):
 p=copy.deepcopy(profile)
 if set(p)!={'schema_version','model_version','name','parent_profile_id','execution_class','parameters'} or type(p['schema_version']) is not int or p['schema_version']!=1 or p['model_version']!='WHATIF_DIRECT_V1':raise StagingError('WHATIF_PROFILE_SCHEMA','Exact versioned profile schema required.')
 if p['execution_class']!='ENGINEERING_FIXTURE':raise StagingError('WHATIF_SCOPE_AUTHORIZATION','Only disposable engineering profiles may be recorded here; governed capstone execution is separate.',403)
 if not isinstance(p['name'],str) or not 1<=len(p['name'].strip())<=120:raise StagingError('WHATIF_PROFILE_NAME','Profile name must contain 1–120 characters.')
 if p['parent_profile_id'] is not None and (not isinstance(p['parent_profile_id'],str) or not re.fullmatch('[a-f0-9]{64}',p['parent_profile_id'])):raise StagingError('WHATIF_PROFILE_PARENT','Invalid parent profile identity.')
 if not isinstance(p['parameters'],dict) or set(p['parameters'])!=set(D):raise StagingError('WHATIF_PARAMETERS','All declared parameter keys are required; unknown keys are rejected.')
 for k,rule in D.items():
  item=p['parameters'][k]
  if not isinstance(item,dict) or set(item)!={'value','unit','input_type','source','justification','approval_required','applicability'}:raise StagingError('WHATIF_PARAMETER_SCHEMA','Parameter metadata contract incomplete: '+k)
  if item['unit']!=rule['unit'] or item['applicability']!='ENGINEERING_FIXTURE_ONLY' or type(item['approval_required']) is not bool:raise StagingError('WHATIF_PARAMETER_UNIT','Explicit unit, scope and boolean approval flag required: '+k)
  if item['input_type'] not in ['VERIFIED','REFERENCE_BASED','MODELED_ASSUMPTION','UNAVAILABLE'] or not all(isinstance(item[x],str) and 1<=len(item[x].strip())<=1000 for x in ['source','justification']):raise StagingError('WHATIF_PARAMETER_EVIDENCE','Parameter needs a type and source/justification: '+k)
  value=item['value']
  if value is None:
   if item['input_type']!='UNAVAILABLE':raise StagingError('WHATIF_UNAVAILABLE','Missing value must explicitly be UNAVAILABLE: '+k)
   continue
  if item['input_type']=='UNAVAILABLE':raise StagingError('WHATIF_UNAVAILABLE','Unavailable parameter must have null value: '+k)
  if rule['choices'] is not None:
   if not any(type(value) is type(x) and value==x for x in rule['choices']):raise StagingError('WHATIF_PARAMETER_CHOICE','Invalid declared choice: '+k)
  elif type(value) not in [int,float] or not math.isfinite(value) or not rule['minimum']<=value<=rule['maximum']:raise StagingError('WHATIF_PARAMETER_RANGE','Finite value in declared range required: '+k)
  if item['input_type'] in ['VERIFIED','REFERENCE_BASED']:
   # Source bytes can be validated, never their claimed business meaning.
   if not re.fullmatch('sha256:[a-f0-9]{64}',item['source']):raise StagingError('WHATIF_SOURCE_HASH','Verified/reference inputs must cite archived source bytes as sha256:<hash>.')
   repo.artifact(item['source'][7:])
 return p

def values(profile):return {k:v['value'] for k,v in profile['parameters'].items()}
def flow_blockers(profile):
 return [k for k,r in D.items() if r['required_for_flow'] and profile['parameters'][k]['value'] is None]
