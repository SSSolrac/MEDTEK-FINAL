"""Per-SKU cost/capacity assembly around the established six service/inventory KPI formulas."""
import math
import pandas as pd
from analytics.simulation.kpi import build_kpi_summary
from analytics.simulation.kpi_contract import KPI_CODE_MAP
from governed.adapter import KPI_CODES,number

def compute(events,snapshot,t,*,cost_boundary_approved=False):
 p=t.products;v=t.values;a=t.config['assumptions'];get=lambda k:a[k]['value'];T=v['evaluation_horizon_days'];hubs=t.config['active_hubs'];components=[]
 receipts=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')];delivery=events[events.Event_Type.eq('DELIVERY_COMPLETED')]
 if not set(events.Product_ID.dropna())<=set(p) or not set(snapshot.Product_ID)<=set(p):raise ValueError('KPI_WORKLOAD_MISMATCH')
 requested=float(t.demand.Regional_Forecast_Qty.sum());delivered=float(delivery.Quantity.sum())
 if abs(requested-delivered)>1e-8:raise ValueError('INCOMPLETE_OR_DUPLICATED_DELIVERY_COHORT')
 def component(code,terms):
  known=[];missing=[]
  for key,value in terms:
   if value is None:missing.append(key)
   else:known.append(number(float(value),code))
  subtotal=math.fsum(known) if known else None
  components.append(dict(code=code,value=None if missing else math.fsum(known),known_subtotal=subtotal,status='PARTIAL' if missing else 'READY_MODELED',missing=missing,accounting='COUNTED_ONCE'))
 multiplier=v['transport_cost_multiplier'];inbound=[]
 for idx,x in receipts.iterrows():
  w=p[x.Product_ID]['Unit_Weight_KG'];inbound.append((str(idx),None if any(z is None for z in [w,get('P15_INBOUND_BUNDLE'),multiplier]) else x.Quantity*w*get('P15_INBOUND_BUNDLE')*multiplier))
 component('SUPPLIER_INBOUND_BUNDLE',inbound)
 customer=[];land=get('P17_CUSTOMER_LAND');groups={(x['Hub_ID'],x['Region'],x['Transport_Mode']):x['Rate_Group'] for x in v['land_rate_groups']}
 for idx,x in delivery.iterrows():
  if x.Transport_Mode=='SEA':cost=get('P16_CUSTOMER_SEA')
  elif x.Transport_Mode=='LAND':
   w=p[x.Product_ID]['Unit_Weight_KG'];group=groups.get((x.Hub_ID,x.Region,x.Transport_Mode));rate=None if land is None else land.get(group)
   cost=None if w is None or rate is None or any(z is None for z in rate) else rate[0]+math.ceil(max(0.,x.Quantity*w-5.))*rate[1]
  else:cost=None # No silent AIR tariff/rate invention; reference uses LAND/SEA only.
  customer.append((str(idx),None if cost is None or multiplier is None else cost*multiplier))
 component('CUSTOMER_DELIVERY',customer)
 holding=[]
 for _,x in snapshot.iterrows():
  unit=p[x.Product_ID]['Unit_Cost_PHP'];holding.append((x.Product_ID+'@'+x.Hub_ID,None if unit is None or v['holding_rate'] is None else x.Inventory_Quantity_Day_Area*unit*v['holding_rate']/365.))
 component('CAPITAL_RISK_HOLDING',holding)
 utility=get('P20_UTILITIES') or {};pay=get('P21_PAYROLL') or {};effectivepay=dict(pay,MANILA=get('P22_MANILA_PAYROLL'));prorate=12*T/365.
 component('FACILITY_UTILITIES',[(h,None if utility.get(h) is None else utility[h]*prorate) for h in hubs])
 component('FACILITY_PAYROLL',[(h,None if effectivepay.get(h) is None else effectivepay[h]*prorate) for h in hubs])
 component('OTHER_FACILITY_ALLOWANCE',[(h,None if utility.get(h) is None or effectivepay.get(h) is None or v['other_facility_ratio'] is None else (utility[h]+effectivepay[h])*v['other_facility_ratio']*prorate) for h in hubs])
 if len({x['code'] for x in components})!=len(components):raise ValueError('DUPLICATED_COST_COMPONENT')
 complete=all(x['value'] is not None for x in components);subtotal=math.fsum(x['known_subtotal'] for x in components if x['known_subtotal'] is not None) if any(x['known_subtotal'] is not None for x in components) else None
 total=math.fsum(x['value'] for x in components) if complete and cost_boundary_approved else None
 # Preserve established service/stock/availability formulas and stable seven codes.
 base=build_kpi_summary(events,scenario=t.config['network'],inventory_snapshot=snapshot);kpis=[]
 for x in base.to_dict('records'):
  code=KPI_CODE_MAP[x['KPI']]
  if code not in KPI_CODES:continue
  value=float(x['Value']) if x['Status']=='READY' and pd.notna(x['Value']) else None
  kpis.append(dict(code=code,name=x['KPI'],value=value,status='READY_MODELED' if value is not None else 'UNAVAILABLE',unit=x['Unit'],definition=x['Definition'],reason=x['Notes'],evidence_origin='ENGINEERING_DEMO'))
 indexed={x['code']:x for x in kpis};indexed['TOTAL_LOGISTICS_COST'].update(value=total,status='READY_MODELED' if total is not None else 'PARTIAL_COST_ONLY' if not complete and subtotal is not None else 'UNAVAILABLE' if not complete else 'BLOCKED_COST_BOUNDARY_APPROVAL',definition='Six disjoint bounded modeled cost components; not actual full-company TLC.',reason='Missing evidence remains unknown. Source direct-use/tax limitations persist; explicit fixture cost boundary is not company approval.')
 cap=get('P25_CAPACITY') or {};hours=cap.get('hours_per_weekday');days=cap.get('days_per_week');teams=v.get('capacity_teams');minutes=v.get('handling_minutes')
 if any(x is None for x in [hours,days,teams,minutes]):denominator=None;consumption=None;util=None
 else:
  for key,x in [('hours',hours),('days',days),('teams',teams),('minutes',minutes)]:number(x,key,positive=True)
  start=pd.Timestamp(t.config['runtime']['start']);dates=pd.date_range(start,periods=math.ceil(T),freq='D');weekdays=sum(x.weekday()<days for x in dates);denominator=weekdays*hours*60*teams*len(hubs);consumption=(len(receipts)+len(delivery))*minutes;util=100*consumption/denominator
 indexed['RESOURCE_UTILIZATION'].update(value=util,status='READY_MODELED' if util is not None else 'UNAVAILABLE',unit='%',definition='Receipt/dispatch job-minutes / available active-hub team-minutes ×100; REPORT_ONLY, not an enforced queue.',reason='Explicit hypothetical capacity; do not sum incompatible SKU units or clamp overload.')
 return dict(kpis=kpis,cost_components=components,partial_cost_subtotal=subtotal,total_logistics_cost=total,cost_boundary_approved=cost_boundary_approved,resource=dict(basis='HANDLING_JOB_MINUTES',job_count=len(receipts)+len(delivery),consumption=consumption,capacity_time_denominator=denominator,utilization_pct=util,capacity_behavior='REPORT_ONLY_NOT_FLOW_CONSTRAINED'),recommended_network=None)
