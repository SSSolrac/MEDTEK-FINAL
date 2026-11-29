"""Static translation only. Company input frames remain unapproved and cannot execute."""
from pathlib import Path
from dataclasses import dataclass
import hashlib,json,math,copy,threading
from collections import OrderedDict
_TRANSLATION_CACHE=OrderedDict()
_TRANSLATION_LOCK=threading.RLock()
import pandas as pd
VERSION='GOVERNED_ADAPTER_V1'
SCOPES={'FLOW549':(549,309125.8480934727),'COSTED476':(476,287676.22221877455)}
GEOGRAPHIC={'NCR','NORTH LUZON','CENTRAL LUZON','SOUTH LUZON','NORTH VISAYAS','SOUTH VISAYAS','MINDANAO'}
KPI_CODES=['TOTAL_LOGISTICS_COST','LEAD_TIME','DELIVERY_SERVICE_LEVEL_OTIF','STOCKOUT_OCCURRENCE','ORDER_FULFILLMENT_RATE','PRODUCT_AVAILABILITY','RESOURCE_UTILIZATION']
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def identity(x):return hashlib.sha256(canonical(x)).hexdigest()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def number(v,label,positive=False):
 if type(v) not in [int,float] or not math.isfinite(v) or v<0 or positive and v<=0:raise ValueError('INVALID_NUMBER:'+label)
 return float(v)
def read(p):return pd.read_csv(p,float_precision='round_trip',low_memory=False)
def ref(root,x):
 p=(root/x['path']).resolve()
 if not p.is_relative_to(root.resolve()) or not p.is_file() or sha(p)!=x['sha256']:raise ValueError('REFERENCE_INTEGRITY:'+str(x.get('path')))
 return p

def frame_hash(f):
 return hashlib.sha256(f.sort_values(list(f.columns)).to_csv(index=False,float_format='%.17g').encode()).hexdigest()
@dataclass
class Translation:
 config:dict
 scope:str
 demand:pd.DataFrame
 frames:dict
 products:dict
 provenance:list
 values:dict
 accounting:dict
 lineage:dict
 cost_boundary:dict
 def summary(self):
  return dict(adapter_version=VERSION,configuration_id=self.config['configuration_id'],scope=self.scope,network=self.config['network'],product_count=len(self.products),demand_rows=len(self.demand),accounting=self.accounting,lineage=self.lineage,assumptions=self.provenance,effective_parameters=self.values,execution_state='DENIED',engine_constructor_called=False,validation_status='STRUCTURALLY_VALIDATED_PENDING_APPROVAL',kpis=[dict(code=k,value=None,status='PARTIAL_COST_ONLY' if k=='TOTAL_LOGISTICS_COST' and self.scope=='FLOW549' else 'BLOCKED_COST_BOUNDARY_APPROVAL' if k=='TOTAL_LOGISTICS_COST' else 'MODELED_PREREQUISITES_VALIDATED_NOT_EXECUTED') for k in KPI_CODES],resource_behavior='REPORT_ONLY_NOT_CAPACITY_CONSTRAINED',source_route_approval='PENDING_APPROVAL',stock_states=len(self.frames['inventory_policy']),profile_id=self.lineage['profile_id'])

class Adapter:
 def __init__(self,root,*,fixture=False):self.root=Path(root).resolve();self.fixture=fixture
 def load(self,network,scope,variant='REFERENCE'):
  if network not in ['CENTRALIZED','DECENTRALIZED'] or scope not in SCOPES:raise ValueError('UNKNOWN_NETWORK_OR_SCOPE')
  c=json.loads((self.root/(network+'_EXPERIMENT_PROFILE.json')).read_text())
  # Coalesce simultaneous profile previews. Recheck every pinned input on hits;
  # return detached frames so approval projections cannot mutate cached proposals.
  key=(str(self.root),self.fixture,c.get('configuration_id'),scope,variant)
  with _TRANSLATION_LOCK:
   if key in _TRANSLATION_CACHE:
    if identity({k:v for k,v in c.items() if k!='configuration_id'})!=c['configuration_id']:raise ValueError('CONFIGURATION_INTEGRITY')
    if not self.fixture and c['configuration_id'] not in json.loads((self.root/'PREPARATION_MANIFEST.json').read_text())['configurations'].values():raise ValueError('UNREGISTERED_COMPANY_CONFIGURATION')
    def verify(x):
     if isinstance(x,dict):
      if set(x)=={'path','sha256'}:ref(self.root,x)
      else:
       for y in x.values():verify(y)
     elif isinstance(x,list):
      for y in x:verify(y)
    verify(c)
    for name,digest in c['forecast']['references'].items():
     if sha(self.root/'inputs/references'/(name+'.csv'))!=digest:raise ValueError('REFERENCE_BUNDLE_IDENTITY:'+name)
    _TRANSLATION_CACHE.move_to_end(key)
    return copy.deepcopy(_TRANSLATION_CACHE[key])
   result=self.translate(c,scope,variant)
   _TRANSLATION_CACHE[key]=copy.deepcopy(result)
   if len(_TRANSLATION_CACHE)>64:_TRANSLATION_CACHE.popitem(last=False)
   return result
 def translate(self,c,scope,variant='REFERENCE'):
  root=self.root;body=dict(c);cid=body.pop('configuration_id')
  if c['schema']!='MEDTEK_REVIEW_EXPERIMENT_V1' or identity(body)!=cid:raise ValueError('CONFIGURATION_INTEGRITY')
  if not self.fixture and cid not in json.loads((root/'PREPARATION_MANIFEST.json').read_text())['configurations'].values():raise ValueError('UNREGISTERED_COMPANY_CONFIGURATION')
  if c['authorization']!='DENIED' or c['execution_enabled'] is not False or c['approvals'] or c['official_scenario_selected'] is not None:raise ValueError('PROPOSED_APPROVAL_NOT_ACCEPTED')
  if scope not in SCOPES or scope not in c['scopes']:raise ValueError('UNKNOWN_SCOPE')
  network=c['network'];hubs=['MANILA'] if network=='CENTRALIZED' else ['MANILA','CEBU','CDO','DAVAO'] if network=='DECENTRALIZED' else None
  if hubs is None or c['active_hubs']!=hubs or c['edges']!=[['SUPPLIER',h] for h in hubs]+[[h,'CUSTOMERS'] for h in hubs]:raise ValueError('NETWORK_TOPOLOGY')
  def all_refs(x):
   if isinstance(x,dict):
    if set(x)=={'path','sha256'}:ref(root,x)
    else:
     for v in x.values():all_refs(v)
   elif isinstance(x,list):
    for v in x:all_refs(v)
  all_refs(c)
  if set(c['kpis'])!=set(KPI_CODES) or any(x['value'] is not None for x in c['kpis'].values()) or c['runtime']['numerical_results'] is not None:raise ValueError('UNVERIFIED_RESULTS')
  for name,digest in c['forecast']['references'].items():
   if sha(root/'inputs/references'/(name+'.csv'))!=digest:raise ValueError('REFERENCE_BUNDLE_IDENTITY:'+name)
  forecast=read(ref(root,c['forecast_file']));meta=c['forecast']['statistics'];dates=pd.to_datetime(forecast.Forecast_Week,errors='raise')
  if c['forecast_file']['sha256']!=c['forecast']['forecast_artifact']:raise ValueError('FORECAST_HASH_LINK')
  if not self.fixture and (c['forecast_file']['sha256']!='985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9' or meta['products']!=758 or meta['weekly_records']!=39416):raise ValueError('COMPANY_FORECAST_IDENTITY')
  if len(forecast)!=meta['weekly_records'] or forecast.Product_ID.nunique()!=meta['products'] or forecast.duplicated(['Product_ID','Forecast_Week']).any() or not dates.dt.dayofweek.eq(6).all() or not dates.eq(dates.dt.normalize()).all():raise ValueError('FORECAST_KEYS_CALENDAR')
  expected=set(pd.date_range(meta['first_week'],meta['last_week'],freq='W-SUN').strftime('%Y-%m-%d'))
  if any(set(g.Forecast_Week)!=expected for _,g in forecast.groupby('Product_ID')):raise ValueError('FORECAST_MISSING_WEEK')
  for v in forecast.Forecast_Qty:number(v,'forecast')
  if not math.isclose(math.fsum(forecast.Forecast_Qty),meta['quantity'],abs_tol=1e-8,rel_tol=0):raise ValueError('FORECAST_TOTAL')
  s=c['scopes'][scope];d=read(ref(root,s['demand']));full=read(ref(root,c['accounting']['all_rows']));account=read(ref(root,s['accounting']));specs=json.loads(ref(root,s['product_inputs']).read_text())
  if s['approval']!='NOT_APPROVED' or s['actual_admitted_quantity'] is not None or len(set(s['products']))!=s['product_count'] or len(specs)!=s['product_count']:raise ValueError('SCOPE_IDENTITY_OR_APPROVAL')
  if set(d.Product_ID)!=set(s['products']) or d.duplicated(['Product_ID','Region','Forecast_Week']).any() or len(d)!=s['regional_week_rows'] or not d.Region.isin(GEOGRAPHIC).all() or not set(d.Forecast_Week)<=expected:raise ValueError('DEMAND_KEYS_REGION')
  if d.Simulation_Eligible_Flag.any():raise ValueError('SOURCE_UNEXPECTEDLY_ADMITTED')
  for v in d.Regional_Forecast_Qty:number(v,'demand',positive=True)
  q=math.fsum(d.Regional_Forecast_Qty)
  if not math.isclose(q,s['quantity'],abs_tol=1e-8,rel_tol=0):raise ValueError('SCOPE_TOTAL')
  if not self.fixture and (s['product_count']!=SCOPES[scope][0] or not math.isclose(q,SCOPES[scope][1],abs_tol=1e-8,rel_tol=0)):raise ValueError('UNSUPPORTED_SCOPE_EXPANSION')
  if self.fixture and (not set(forecast.Product_ID)<= {'ENG-P1','ENG-P2'} or meta['quantity']!=63 or meta['weekly_records']!=4):raise ValueError('FIXTURE_CANNOT_CONTAIN_COMPANY_DATA')
  fk=['Product_ID','Forecast_Week'];fq=full.groupby(fk).Regional_Forecast_Qty.sum();ff=forecast.set_index(fk).Forecast_Qty
  if set(fq.index)!=set(ff.index) or (fq-ff).abs().max()>1e-8:raise ValueError('FULL_FORECAST_RECONCILIATION')
  if len(account)!=len(full) or account.Execution_Authorized.any():raise ValueError('ACCOUNTING_STATE')
  pd.testing.assert_frame_equal(account[full.columns].reset_index(drop=True),full.reset_index(drop=True))
  mask=pd.MultiIndex.from_frame(full[['Product_ID','Forecast_Week','Region']]).isin(pd.MultiIndex.from_frame(d[['Product_ID','Forecast_Week','Region']]))
  if not (mask==account.Proposed_Scope_Member).all() or not math.isclose(math.fsum(full.loc[mask,'Regional_Forecast_Qty']),q,abs_tol=1e-8,rel_tol=0):raise ValueError('SCOPE_LEDGER_RECONCILIATION')
  products={}
  master=read(root/'inputs/references/master.csv')
  for x in specs:
   sku=x['Product_ID'];u=x['Base_UOM']
   if sku in products or sku not in s['products'] or type(u) is not str or not u.strip():raise ValueError('AMBIGUOUS_SKU_UOM')
   matches=master[master.Product_ID.eq(sku)&master.UOM.eq(u)]
   if len(matches)!=1 or not bool(matches.iloc[0].Physical_Product_Flag):raise ValueError('MASTER_IDENTITY_OR_UOM')
   for key in ['Unit_Cost_PHP','Unit_Weight_KG']:
    if x[key] is not None:number(x[key],key,positive=True)
   if scope=='COSTED476' and any(x[k] is None for k in ['Unit_Cost_PHP','Unit_Weight_KG']):raise ValueError('COSTED_SCOPE_INCOMPLETE')
   products[sku]=x
  if set(products)!=set(s['products']):raise ValueError('PRODUCT_SPEC_MISMATCH')
  if 'Base_UOM' in d and not d.Base_UOM.eq(d.Product_ID.map(lambda sku:products[sku]['Base_UOM'])).all():raise ValueError('DEMAND_BASE_UOM_MISMATCH')
  d=d.copy();d['Base_UOM']=d.Product_ID.map(lambda sku:products[sku]['Base_UOM'])
  # Internal proposed admission is explicit, never written to the saved source ledger.
  d['Simulation_Eligible_Flag']=True
  reg=read(ref(root,c['assumption_register']));provenance=reg.to_dict('records');by=reg.set_index('Parameter_ID')
  if set(by.index)!=set(c['assumptions']) or by.index.duplicated().any():raise ValueError('ASSUMPTION_REGISTER_KEYS')
  for key,x in c['assumptions'].items():
   row=by.loc[key]
   if row.Evidence_Class not in ['PROJECT_RECORD','VALID_DERIVATION','EXTERNAL_METHOD_REFERENCE','HYPOTHETICAL_MODEL']:raise ValueError('UNKNOWN_EVIDENCE_CLASS')
   if x['approval']!='NOT_APPROVED' or row.Approval_State!='NOT_APPROVED' or not row.Unit or not row.Source or not row.Calculation or json.loads(row.Reference_Value)!=x['value'] or row.Evidence_Class!=x['evidence_class']:raise ValueError('ASSUMPTION_PROVENANCE')
  if c['assumptions']['P10_CUSTOMER_MODE']['value']!='GEOGRAPHY_PROXY':raise ValueError('UNSUPPORTED_CUSTOMER_MODE')
  sensitivity=json.loads(ref(root,c['sensitivity']).read_text())
  if variant not in sensitivity['profiles']:raise ValueError('UNKNOWN_VARIANT')
  v=dict(sensitivity['profiles'][variant])
  if variant=='REFERENCE':
   for key,param in [('opening_days','P04_OPENING'),('regional_supplier_days','P08_SUPPLIER_REGIONAL'),('holding_rate','P19_HOLDING'),('other_facility_ratio','P23_OTHER_FACILITY'),('handling_minutes','P24_HANDLING_TIME')]:v[key]=c['assumptions'][param]['value']
   cap=c['assumptions']['P25_CAPACITY']['value'];v['capacity_teams']=None if cap is None else cap.get('teams_per_active_hub')
  for k,value in v.items():
   if value is not None:number(value,k,positive=True)
   elif k in ['opening_days','regional_supplier_days']:raise ValueError('REQUIRED_FLOW_PARAMETER:'+k)
  if v['opening_days'] not in [30,60,90]:raise ValueError('UNSUPPORTED_OPENING_EXPOSURE')
  a=c['assumptions'];val=lambda key:a[key]['value']
  if val('P06_REPLENISHMENT')!='FORECAST_OFFSET_CLAMP_AT_START' or c['runtime']['horizon_days']!=val('P12_HORIZON'):raise ValueError('UNSUPPORTED_POLICY_OR_HORIZON')
  horizon=number(val('P12_HORIZON'),'horizon',positive=True);promise=number(val('P11_PROMISE'),'promise',positive=True)
  if horizon<float((dates.max()-dates.min()).days)+15:raise ValueError('INCOMPLETE_HORIZON')
  opening=read(ref(root,s['network_projection']['opening']));allocation=read(ref(root,s['network_projection']['allocation']));keys=['Product_ID','Forecast_Week','Region']
  delta=allocation.groupby(keys).Projected_Quantity.sum()-d.set_index(keys).Regional_Forecast_Qty
  if delta.isna().any() or delta.abs().max()>1e-8 or set(allocation.Effective_Hub)-set(hubs):raise ValueError('ALLOCATION_CONSERVATION')
  if opening.duplicated(['Product_ID','Hub_ID']).any() or not opening.Observed_Opening_Inventory.isna().all() or opening.Execution_Authorized.any():raise ValueError('OPENING_PROVENANCE')
  policy=read(root/'inputs/references/policy.csv');p=policy[policy.Scenario.eq(network)&policy.Product_ID.isin(products)&policy.Required_Policy_Flag&policy.Policy_Ready_Flag]
  if set(zip(p.Product_ID,p.Hub_ID))!=set(zip(opening.Product_ID,opening.Hub_ID)):raise ValueError('STOCKING_INTENT_CHANGED')
  allocation['day']=(pd.to_datetime(allocation.Forecast_Week)-dates.min()).dt.days
  expected_open=allocation[allocation.day.lt(v['opening_days'])].groupby(['Product_ID','Effective_Hub']).Projected_Quantity.sum();rows=[];routes=[]
  for x in opening.to_dict('records'):
   sku=x['Product_ID'];hub=x['Hub_ID'];amount=number(x[f"Model_Opening_{v['opening_days']}D"],'opening');expected_amount=float(expected_open.get((sku,hub),0))
   if x['Base_UOM']!=products[sku]['Base_UOM'] or abs(amount-expected_amount)>1e-8 or x['Model_Initial_On_Order']!=0 or x['Model_Initial_Backorder']!=0:raise ValueError('OPENING_UNITS_OR_EXPOSURE')
   lead=number(val('P07_SUPPLIER_MANILA') if hub=='MANILA' else v['regional_supplier_days'],'supplier lead')
   rows.append(dict(Scenario=network,Product_ID=sku,Hub_ID=hub,Base_UOM=products[sku]['Base_UOM'],Initial_Inventory=amount,Initial_On_Order=0.,Initial_Backorder=0.,Policy_Ready_Flag=True,Required_Policy_Flag=True,Replenishment_Source='SUPPLIER_DIRECT',Replenishment_Lead_Time_Days=lead,Lead_Time_Source='PROPOSED_MODEL:'+cid))
   routes.append(dict(Scenario=network,Product_ID=sku,Hub_ID=hub,Origin='SUPPLIER',Lead_Time_Days=lead,Transport_Mode=c['runtime']['supplier_mode'],Source_SHA256=cid,Status='PENDING_APPROVAL'))
  rules=[]
  for movement in ['MANILA_TO_CUSTOMER','SATELLITE_TO_CUSTOMER']:
   for mode,bounds in val('P09_CUSTOMER_TRANSIT').items():
    lo,hi=[number(x,'customer duration',positive=True) for x in bounds]
    if hi<lo:raise ValueError('CUSTOMER_DURATION_RANGE')
    rules.append(dict(Movement_Class=movement,Transport_Mode=mode,Min_Lead_Time_Days=lo,Max_Lead_Time_Days=hi,Expected_Lead_Time_Days=(lo+hi)/2,Distribution='UNIFORM',Source='PROPOSED_RULE:'+cid,Direct_Model_Use_Flag=True))
  frames=dict(inventory_policy=pd.DataFrame(rows),supplier_routes=pd.DataFrame(routes),client_lead_time_rules=pd.DataFrame(rules),hub_region_map=read(ref(root,c['routing']['mapping'])))
  if frames['hub_region_map'].duplicated(['Scenario','Region','Primary_Hub']).any():raise ValueError('DUPLICATE_REGION_HUB')
  # Derive every effective allocation again from the declared map + stocked state set.
  stock=set(zip(opening.Product_ID,opening.Hub_ID));hm=frames['hub_region_map'];expected_rows=[]
  map_by_region={region:g.to_dict('records') for region,g in hm[hm.Scenario.eq(network)].groupby('Region')}
  for sku,week,region,qty in d[['Product_ID','Forecast_Week','Region','Regional_Forecast_Qty']].itertuples(index=False,name=None):
   mapping=map_by_region.get(region,[])
   if not mapping or abs(sum(float(x['Allocation_Share']) for x in mapping)-1)>1e-8:raise ValueError('REGION_MAPPING_MISSING')
   for mr in mapping:
    hub=mr['Primary_Hub'] if (sku,mr['Primary_Hub']) in stock else 'MANILA'
    if (sku,hub) not in stock:raise ValueError('FALLBACK_INVENTORY_MISSING')
    expected_rows.append((sku,week,region,hub,float(qty)*number(mr['Allocation_Share'],'share')))
  ex=pd.DataFrame(expected_rows,columns=keys+['Effective_Hub','Projected_Quantity']).groupby(keys+['Effective_Hub']).Projected_Quantity.sum();ac=allocation.groupby(keys+['Effective_Hub']).Projected_Quantity.sum()
  if set(ex.index)!=set(ac.index) or (ex-ac).abs().max()>1e-8:raise ValueError('ROUTING_PROJECTION_MISMATCH')
  for row in provenance:
   row.update(Immutable_Configuration_ID=cid,Applied_Scope=scope,Applied_Variant=variant,Effective_Approval='NOT_APPROVED')
  v=dict(v)
  for param,key in [('P19_HOLDING','holding_rate'),('P23_OTHER_FACILITY','other_facility_ratio')]:
   if val(param) is None:v[key]=None
  if val('P24_HANDLING_TIME') is None:v['handling_minutes']=None
  capacity=val('P25_CAPACITY')
  if capacity is None or capacity.get('teams_per_active_hub') is None:v['capacity_teams']=None
  if capacity is not None:
   for k,maximum in [('hours_per_weekday',24),('days_per_week',7)]:
    if capacity.get(k) is not None and (number(capacity[k],k,positive=True)>maximum or k=='days_per_week' and int(capacity[k])!=capacity[k]):raise ValueError('CAPACITY_PARAMETER_RANGE')
  lm=read(root/'inputs/references/two_go_land_map.csv')
  if lm.duplicated(['Scenario','Hub_ID','Region','Transport_Mode']).any():raise ValueError('AMBIGUOUS_LAND_RATE_MAP')
  values=dict(evaluation_horizon_days=horizon,promised_delivery_days=promise,manila_fallback=True,customer_mode_manila='GEOGRAPHY_PROXY',customer_mode_regional='GEOGRAPHY_PROXY',customer_days_manila=15,customer_days_regional=15,replenishment_policy='CLAMP_AT_START',land_rate_groups=lm[lm.Scenario.eq(network)][['Hub_ID','Region','Transport_Mode','Rate_Group']].to_dict('records'),**v)
  profile_id=identity(dict(adapter=VERSION,configuration_id=cid,scope=scope,variant=variant,parameters=values,demand_sha256=s['demand']['sha256']))
  effective={'P04_OPENING':v['opening_days'],'P08_SUPPLIER_REGIONAL':v['regional_supplier_days'],'P19_HOLDING':v['holding_rate'],'P23_OTHER_FACILITY':v['other_facility_ratio'],'P24_HANDLING_TIME':v['handling_minutes'],'P25_CAPACITY':None if capacity is None else dict(capacity,teams_per_active_hub=v['capacity_teams'])}
  for row in provenance:
   row.update(Effective_Value=json.dumps(effective.get(row['Parameter_ID'],json.loads(row['Reference_Value'])),allow_nan=False),Immutable_Experiment_Profile_ID=profile_id,Transport_Reference_Multiplier=v['transport_cost_multiplier'])
  accounting=dict(source_quantity=math.fsum(full.Regional_Forecast_Qty),proposed_quantity=q,complement_quantity=math.fsum(full.loc[~mask,'Regional_Forecast_Qty']),source_products=forecast.Product_ID.nunique(),source_records=len(forecast),actual_admitted_quantity=None,interco_quantity=math.fsum(full.loc[full.Region.eq('INTERCO'),'Regional_Forecast_Qty']),unknown_quantity=math.fsum(full.loc[~full.Region.isin(GEOGRAPHIC|{'INTERCO'}),'Regional_Forecast_Qty']),quantity_basis='HETEROGENEOUS_BASE_UOM_INDEX',full_accounting_sha256=s['accounting']['sha256'])
  lineage=dict(profile_id=profile_id,configuration_id=cid,forecast_sha256=c['forecast_file']['sha256'],source_demand_sha256=s['demand']['sha256'],engine_demand_sha256=frame_hash(d),source_scope=scope,variant=variant,transforms=['EXACT_BASE_UOM_JOIN','DECLARED_PROPOSED_ADMISSION_IN_MEMORY_ONLY','NETWORK_SPECIFIC_FORECAST_EXPOSURE','DIRECT_SUPPLIER_PENDING_APPROVAL'],company_workload=not self.fixture)
  return Translation(c,scope,d,frames,products,provenance,values,accounting,lineage,c['cost_boundary'])
