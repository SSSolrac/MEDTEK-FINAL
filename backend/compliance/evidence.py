"""Cost-source registry, nonoverlapping expense ledger and precise KPI contracts."""
import math,json
from services.scenario_package import frame
from services.staging_settings import StagingError
COST_ROLES={'master','routes','operating_costs','assumptions','inbound','two_go_rates','two_go_land_map','two_go_port_map','shipping_weights'}
COMPONENTS={'SUPPLIER_TRANSPORT','STOCK_TRANSFER','CUSTOMER_DELIVERY','HOLDING','FACILITY','OTHER_APPROVED'}
FORMULAS={
'TOTAL_LOGISTICS_COST':{'formula':'supplier transportation + interhub transfers + customer delivery + holding + facility + other approved costs; exclude COGS','unit':'PHP','denominator':None,'inputs':['expense_id','component','amount','currency','period','scope','source_hash'],'aggregation':'sum of disjoint expenses over matching scope/period'},
'DELIVERY_SERVICE_LEVEL_OTIF':{'formula':'100 * completed on-time in-full logical customer orders / logical orders','unit':'%','denominator':'logical customer orders','inputs':['Order_ID','Requested_Qty','DELIVERY_COMPLETED','On_Time_Flag'],'aggregation':'recombine hub split allocations before counting'},
'LEAD_TIME':{'formula':'sum(logical completed customer order lead days) / completed logical customer orders','unit':'days','denominator':'completed logical orders','inputs':['Order_ID','Delivery_Lead_Time_Days','Quantity'],'aggregation':'order completion, not raw split deliveries'},
'ORDER_FULFILLMENT_RATE':{'formula':'100 * immediately fulfilled quantity / requested quantity','unit':'%','denominator':'requested quantity','inputs':['FULFILLMENT','Simulation_Day','Product_ID','Region','Requested_Qty','Fulfilled_Qty'],'aggregation':'sum quantities, exclude later backorder recovery'},
'PRODUCT_AVAILABILITY':{'formula':'100 * sum(available duration days) / sum(required tracked duration days)','unit':'%','denominator':'required product-hub tracked days','inputs':['Available_Duration_Days','Availability_Tracked_Days','Required_Policy_Flag'],'aggregation':'duration weighted over required states'},
'STOCKOUT_OCCURRENCE':{'formula':'count(logical demand events where immediate fulfilled < requested)','unit':'events','denominator':None,'inputs':['FULFILLMENT','Product_ID','Region','Simulation_Day','Requested_Qty','Fulfilled_Qty'],'aggregation':'recombine split allocations; supporting rate=100*count/logical events'},
'RESOURCE_UTILIZATION':{'formula':'100 * sum(busy capacity-time) / sum(available capacity-time)','unit':'%','denominator':'defensible resource capacity-time','inputs':['Busy_Time','Available_Time'],'aggregation':'capacity-time weighted; unavailable without resource model'}}
OVERLAPS=['OTIF and lead time share delivery timeliness outcomes.','Immediate fill, stockout rate and availability share stock sufficiency outcomes but use quantity/event/time denominators.','Stockout count and supporting rate are one weighted criterion, never two.','Five service criteria together carry 65% in the inherited example; weights are configurable business proposals, not approved by the handout.']

def registry(repo,package_id):
 p=repo.get('package',package_id);out=[]
 for role,key in sorted(p['references'].items()):
  if role not in COST_ROLES:continue
  rows=frame(repo.artifact(key).read_bytes()).astype(object)
  for i,row in enumerate(rows.to_dict('records'),2):
   for field,value in row.items():
    if value is None or isinstance(value,float) and not math.isfinite(value):value=None
    out.append({'role':role,'source_hash':key,'csv_row':i,'field':field,'raw_value':value,'validation_status':'SOURCE_RECORDED_NOT_INDEPENDENTLY_AUTHENTICATED',
      'company_cost_verified':False,'scope':'EXACT_PACKAGE_REFERENCE','evidence_provenance':'See source row metadata; source presence is not cost approval'})
 return {'package_id':package_id,'records':out,'status':'RECORDED_REFERENCES_WITH_LIMITATIONS','strict_TLC':None,'cost_boundaries':sorted(COMPONENTS),'no_assumed_zero':True}

def cost_total(expenses,*,period,scope,required_components=COMPONENTS):
 seen=set();covered=set();values=[];issues=[]
 if set(required_components)!=COMPONENTS:issues.append('INVALID_REQUIRED_COMPONENTS_FOR_STRICT_TLC')
 if not isinstance(period,str) or not period.strip() or not isinstance(scope,str) or not scope.strip():issues.append('MISSING_PERIOD_OR_SCOPE')
 for e in expenses:
  key=e.get('expense_id');included=e.get('includes_expense_ids',[])
  if not isinstance(included,list) or any(not isinstance(k,str) or not k.strip() for k in included):
   issues.append('INVALID_INCLUDED_EXPENSE_IDENTITIES');included=[]
  ids=set(included)|({key} if isinstance(key,str) and key.strip() else set())
  if not isinstance(key,str) or not key.strip() or seen&ids:issues.append('DUPLICATE_OR_OVERLAPPING_EXPENSE')
  seen.update(ids)
  if e.get('component') not in COMPONENTS:issues.append('UNKNOWN_COMPONENT')
  covered.add(e.get('component'));value=e.get('amount')
  if type(value) not in {int,float} or not math.isfinite(value) or value<0:issues.append('MISSING_OR_INVALID_AMOUNT')
  elif e.get('status')=='VERIFIED' and e.get('source_hash') and e.get('currency')=='PHP' and e.get('period')==period and e.get('scope')==scope and e.get('amount_basis','TOTAL_EXPENSE')=='TOTAL_EXPENSE':values.append(value)
  else:issues.append('UNVERIFIED_OR_INCOMPATIBLE_COST')
 if set(required_components)-covered:issues.append('MISSING_COMPONENT')
 try:total=math.fsum(values)
 except OverflowError:total=None;issues.append('COST_OVERFLOW')
 return {'status':'NOT_READY' if issues else 'READY','total_logistics_cost':None if issues else total,'issues':sorted(set(issues))}
