"""Event-owned, disjoint cost boundary with explicit partial and unknown semantics."""
import math
from governed.adapter import identity,number
COMPONENTS=['SUPPLIER_INBOUND_BUNDLE','CUSTOMER_DELIVERY','CAPITAL_RISK_HOLDING','FACILITY_UTILITIES','FACILITY_PAYROLL','OTHER_FACILITY_ALLOWANCE']

def reconcile(boundary,items):
 if set(boundary)!={'version','currency','period_days','required_components','interpretation'} or boundary['currency']!='PHP' or boundary['interpretation']!='MODELED_NOT_OBSERVED':raise ValueError('COST_BOUNDARY_SCHEMA')
 number(boundary['period_days'],'period',positive=True)
 required=boundary['required_components']
 if not isinstance(required,list) or len(required)!=len(set(required)) or not set(required)<=set(COMPONENTS) or not required:raise ValueError('COST_BOUNDARY_COMPONENTS')
 seen=set();transport_legs=set();totals={k:[] for k in required};unknown=[]
 for x in items:
  fields={'item_id','component','event_id','owner','value','currency','unit','period_days','source','source_class','inclusion_rule'}
  if set(x)!=fields or x['component'] not in required or x['currency']!='PHP' or x['unit']!='PHP_PER_DECLARED_PERIOD' or x['period_days']!=boundary['period_days'] or not all(x[k] for k in ['item_id','event_id','owner','source','inclusion_rule']):raise ValueError('COST_ITEM_CONTRACT')
  if x['source_class'] not in ['VERIFIED_RECORD','SUPPORTED_DERIVATION','DOCUMENTED_REFERENCE','MODELED_ASSUMPTION','UNAVAILABLE']:raise ValueError('COST_PROVENANCE')
  key=(x['component'],x['event_id'],x['owner'])
  if key in seen or any(y['item_id']==x['item_id'] for y in items if y is not x):raise ValueError('DUPLICATE_COST_OWNERSHIP')
  if x['component'] in ['SUPPLIER_INBOUND_BUNDLE','CUSTOMER_DELIVERY']:
   leg=(x['event_id'],x['owner'])
   if leg in transport_legs:raise ValueError('DUPLICATE_TRANSPORT_LEG')
   transport_legs.add(leg)
  seen.add(key)
  if x['value'] is None:unknown.append(x['item_id'])
  else:totals[x['component']].append(number(x['value'],'cost'))
 missing=[c for c,v in totals.items() if not v];known=math.fsum(v for vs in totals.values() for v in vs) if any(totals.values()) else None
 complete=not unknown and not missing
 return dict(status='COMPLETE_MODELED_TLC' if complete else 'PARTIAL_LOGISTICS_COST' if known is not None else 'UNAVAILABLE',total=known if complete else None,known_subtotal=known,missing_components=missing,unknown_items=unknown,components={c:math.fsum(v) if v else None for c,v in totals.items()},boundary_hash=identity(boundary),ledger_hash=identity(items),interpretation='MODELED_NOT_OBSERVED')

def from_governed(metrics,t,events=None,snapshot=None):
 if events is None or snapshot is None:raise ValueError('EVENT_LEVEL_COST_EVIDENCE_REQUIRED')
 T=t.values['evaluation_horizon_days'];boundary=dict(version=1,currency='PHP',period_days=T,required_components=COMPONENTS,interpretation='MODELED_NOT_OBSERVED');items=[];calculations=[]
 a=t.config['assumptions'];get=lambda k:a[k]['value'];v=t.values;p=t.products
 def add(code,event,owner,value,formula,inputs):
  items.append(dict(item_id=code+':'+event+':'+owner,component=code,event_id=event,owner=owner,value=value,currency='PHP',unit='PHP_PER_DECLARED_PERIOD',period_days=T,source=t.lineage['profile_id'],source_class='MODELED_ASSUMPTION',inclusion_rule='Exclusive cost ownership; payroll excludes variable labor; holding excludes facility expenses'))
  calculations.append(dict(item_id=items[-1]['item_id'],formula=formula,inputs=inputs))
 receipts=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')];deliveries=events[events.Event_Type.eq('DELIVERY_COMPLETED')]
 for idx,x in receipts.iterrows():
  w=p[x.Product_ID]['Unit_Weight_KG'];rate=get('P15_INBOUND_BUNDLE');m=v['transport_cost_multiplier'];value=None if any(z is None for z in [w,rate,m]) else x.Quantity*w*rate*m
  add('SUPPLIER_INBOUND_BUNDLE','RECEIPT:'+str(idx),x.Hub_ID,value,'qty * base-unit kg * modeled PHP/kg * multiplier',dict(quantity=float(x.Quantity),base_uom=p[x.Product_ID]['Base_UOM'],kg_per_base_unit=w,php_per_kg=rate,multiplier=m))
 if receipts.empty:add('SUPPLIER_INBOUND_BUNDLE','NO_RECEIPTS',t.config['network'],0.,'Verified empty event set: no inbound charge',{})
 groups={(x['Hub_ID'],x['Region'],x['Transport_Mode']):x['Rate_Group'] for x in v['land_rate_groups']};land=get('P17_CUSTOMER_LAND')
 for idx,x in deliveries.iterrows():
  w=p[x.Product_ID]['Unit_Weight_KG'];mode=x.Transport_Mode;inputs=dict(quantity=float(x.Quantity),base_uom=p[x.Product_ID]['Base_UOM'],kg_per_base_unit=w,mode=mode,multiplier=v['transport_cost_multiplier'])
  if mode=='SEA':value=get('P16_CUSTOMER_SEA');inputs['php_per_dispatch']=value
  elif mode=='LAND':
   group=groups.get((x.Hub_ID,x.Region,mode));rate=None if land is None else land.get(group);inputs['rate_group']=group;inputs['base_and_excess_php']=rate
   value=None if w is None or rate is None or any(z is None for z in rate) else rate[0]+math.ceil(max(0.,x.Quantity*w-5.))*rate[1]
  else:value=None
  value=None if value is None or v['transport_cost_multiplier'] is None else value*v['transport_cost_multiplier']
  add('CUSTOMER_DELIVERY','DELIVERY:'+str(idx),x.Hub_ID,value,'SEA per modeled dispatch; LAND first5kg + ceil(excess kg)*rate; times multiplier',inputs)
 if deliveries.empty:add('CUSTOMER_DELIVERY','NO_DELIVERIES',t.config['network'],0.,'Verified empty event set: no delivery charge',{})
 for _,x in snapshot.iterrows():
  unit=p[x.Product_ID]['Unit_Cost_PHP'];rate=v['holding_rate'];value=None if unit is None or rate is None else x.Inventory_Quantity_Day_Area*unit*rate/365.
  add('CAPITAL_RISK_HOLDING','INVENTORY:'+x.Product_ID,x.Hub_ID,value,'quantity-day area * base-unit cost * annual capital/risk rate /365',dict(base_unit_cost=unit,annual_rate=rate,quantity_day_area=float(x.Inventory_Quantity_Day_Area)))
 utility=get('P20_UTILITIES') or {};pay=dict(get('P21_PAYROLL') or {},MANILA=get('P22_MANILA_PAYROLL'));prorate=12*T/365.
 for h in t.config['active_hubs']:
  u=utility.get(h);pval=pay.get(h);other=v['other_facility_ratio']
  add('FACILITY_UTILITIES','FACILITY:UTILITIES',h,None if u is None else u*prorate,'monthly utility *12*period/365',dict(monthly_php=u,period_days=T))
  add('FACILITY_PAYROLL','FACILITY:PAYROLL',h,None if pval is None else pval*prorate,'monthly payroll *12*period/365; no duplicate handling labor',dict(monthly_php=pval,period_days=T))
  add('OTHER_FACILITY_ALLOWANCE','FACILITY:OTHER',h,None if any(z is None for z in [u,pval,other]) else (u+pval)*other*prorate,'(utility+payroll)*declared allowance ratio*12*period/365',dict(monthly_utilities=u,monthly_payroll=pval,ratio=other,period_days=T))
 reconciled=reconcile(boundary,items)
 for c in metrics['cost_components']:
  expected=c['value'];observed=reconciled['components'][c['code']]
  if expected is not None and (observed is None or not math.isclose(expected,observed,rel_tol=1e-12,abs_tol=1e-8)):raise ValueError('INDEPENDENT_COST_RECONCILIATION_FAILED')
 return dict(boundary=boundary,ledger=items,calculations=calculations,reconciliation=reconciled)

def capacity(mode,job_minutes,capacity_minutes):
 if mode!='REPORT_ONLY_CAPACITY':raise ValueError('CAPACITY_CONSTRAINED_UNSUPPORTED_EVENT_SEMANTICS')
 a=None if job_minutes is None else number(job_minutes,'job minutes');b=None if capacity_minutes is None else number(capacity_minutes,'capacity minutes')
 v=None if a is None or b is None or b==0 else 100*a/b
 return dict(mode=mode,unit='%',numerator_minutes=a,denominator_minutes=b,value=v,status='CALCULATED' if v is not None else 'UNAVAILABLE',over_capacity=None if v is None else v>100,flow_constraints_enforced=False,supported_categories=['HANDLING_LABOR_TIME'],unsupported_categories=['STORAGE','VEHICLE_CAPACITY','PHYSICAL_THROUGHPUT'])
