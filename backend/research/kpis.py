"""Independent cohort KPI oracle. No model fitting, execution or evidence publication."""
import math
from governed.adapter import number,identity,KPI_CODES
CONTRACT={
 'TOTAL_LOGISTICS_COST':('sum(disjoint complete boundary costs)','PHP','Complete declared modeled boundary; no partial subtotal substitution'),
 'DELIVERY_SERVICE_LEVEL_OTIF':('100 * orders delivered in full by promise / requested logical orders','%','Unserved/late orders remain denominator'),
 'LEAD_TIME':('sum(final completion time - demand time) / completed-in-full logical orders','days','Includes backlog wait; excludes incomplete orders; partial cohort disclosed'),
 'PRODUCT_AVAILABILITY':('100 * available SKU-hub state-days / tracked SKU-hub state-days','%','State time, not demand-weighted fill'),
 'STOCKOUT_OCCURRENCE':('count(logical orders with immediate fulfilled < requested)','events','Later recovery does not erase original failure'),
 'ORDER_FULFILLMENT_RATE':('100 * immediate fulfilled base quantity / requested base quantity','%','Single base-UOM cohort; mixed-UOM aggregate unavailable'),
 'RESOURCE_UTILIZATION':('100 * receipt+dispatch job minutes / modeled team minutes','%','REPORT_ONLY_CAPACITY; overload not clamped or enforced')}
VERSION=identity(CONTRACT)
def evaluate(body):
 fields={'workload_hash','expected_workload_hash','period_days','orders','inventory_states','cost','resource','execution_state'}
 if set(body)!=fields or body['workload_hash']!=body['expected_workload_hash']:raise ValueError('KPI_WORKLOAD_MISMATCH')
 number(body['period_days'],'period',positive=True)
 if body['execution_state'] not in ['ENGINEERING_DEMO','PENDING_EXECUTION']:raise ValueError('NO_COMPANY_RESULT_IMPORT')
 pending=body['execution_state']=='PENDING_EXECUTION';out={}
 def put(k,v,n,d,reason='',partial=False):
  out[k]=dict(code=k,value=None if pending else v,status='PENDING_EXECUTION' if pending else 'UNAVAILABLE' if v is None else 'PARTIAL' if partial else 'CALCULATED',numerator=n,denominator=d,unit=CONTRACT[k][1],equation=CONTRACT[k][0],reason=reason,evaluation_period_days=body['period_days'],evidence_origin='ENGINEERING_DEMO' if not pending else 'NO_EXECUTION')
 orders=body['orders'];seen=set();full=[];on_time=0;stockouts=0;rq=0;im=0;units=set();incomplete=False
 for x in orders:
  if set(x)!={'order_id','base_uom','requested','immediate','delivered','demand_day','completion_day','promise_days'} or not x['order_id'] or x['order_id'] in seen or not x['base_uom']:raise ValueError('ORDER_SCHEMA_OR_DUPLICATE')
  seen.add(x['order_id']);units.add(x['base_uom']);q=number(x['requested'],'requested',positive=True);i=number(x['immediate'],'immediate');d=number(x['delivered'],'delivered');day=number(x['demand_day'],'day');promise=None if x['promise_days'] is None else number(x['promise_days'],'promise')
  if i>q or d>q or day>=body['period_days']:raise ValueError('ORDER_QUANTITY_OR_PERIOD')
  rq+=q;im+=i;stockouts+=i<q
  complete=d>=q-1e-9
  if x['completion_day'] is not None:
   end=number(x['completion_day'],'completion')
   if end<day or end>body['period_days'] or not complete:raise ValueError('COMPLETION_CONTRACT')
   full.append(end-day)
   if promise is not None:on_time+=end-day<=promise
  else:incomplete=True
  if promise is None:incomplete=True
 valid_otif=all(x['promise_days'] is not None and (x['delivered']<x['requested']-1e-9 or x['completion_day'] is not None) for x in orders)
 put('DELIVERY_SERVICE_LEVEL_OTIF',100*on_time/len(orders) if orders and valid_otif else None,on_time,len(orders),'Finalized logical order cohort and promise required')
 put('LEAD_TIME',math.fsum(full)/len(full) if full else None,math.fsum(full) if full else None,len(full),'Completed-in-full cohort only',len(full)<len(orders))
 put('STOCKOUT_OCCURRENCE',stockouts if orders else None,stockouts,len(orders))
 put('ORDER_FULFILLMENT_RATE',100*im/rq if rq and len(units)==1 else None,im,rq,'Mixed units require per-UOM reporting; no silent conversion')
 states=body['inventory_states'];av=tr=0;keys=set()
 for s in states:
  if set(s)!={'sku','hub','available_days','tracked_days'} or (s['sku'],s['hub']) in keys:raise ValueError('STATE_SCHEMA_OR_DUPLICATE')
  keys.add((s['sku'],s['hub']));a=number(s['available_days'],'available');t=number(s['tracked_days'],'tracked')
  if a>t or t>body['period_days']:raise ValueError('STATE_DURATION')
  av+=a;tr+=t
 put('PRODUCT_AVAILABILITY',100*av/tr if tr else None,av,tr,'All declared states must be present; upstream snapshot contract validates coverage')
 cost=body['cost'];value=cost.get('total') if cost.get('status')=='COMPLETE_MODELED_TLC' else None
 if value is not None:number(value,'tlc')
 put('TOTAL_LOGISTICS_COST',value,value,1,'Only complete reconciled boundary; partial subtotal stays separate')
 resource=body['resource']
 from research.accounting import capacity
 checked=capacity(resource.get('mode'),resource.get('numerator_minutes'),resource.get('denominator_minutes'))
 if resource.get('value')!=checked['value']:raise ValueError('RESOURCE_NUMERATOR_DENOMINATOR_MISMATCH')
 put('RESOURCE_UTILIZATION',checked['value'],resource.get('numerator_minutes'),resource.get('denominator_minutes'),'Report-only modeled handling capacity')
 return dict(contract_version=VERSION,kpis=[out[k] for k in KPI_CODES],overall_weighted_score=None,recommendation=None,service_overlap_warning='OTIF and immediate fill are related service measures; no automatic weight redistribution')
