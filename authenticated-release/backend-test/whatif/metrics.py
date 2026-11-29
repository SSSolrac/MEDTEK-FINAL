"""Cohort cost ledger and capacities: measured fixture events, explicit modeled inputs."""
import math
import pandas as pd
from analytics.simulation.kpi import build_kpi_summary
from analytics.simulation.kpi_contract import KPI_CODE_MAP

def compute(events,snapshot,values,network):
 v=values;T=v['evaluation_horizon_days'];receipts=events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')];deliveries=events[events.Event_Type.eq('DELIVERY_COMPLETED')]
 hubs=sorted(set(snapshot.Hub_ID));areas=float(snapshot.Inventory_Quantity_Day_Area.sum());inbound=float(receipts.Quantity.sum());outbound=float(deliveries.Quantity.sum());handling=inbound+outbound
 costs=[]
 def component(code,keys,formula):
  missing=[k for k in keys if v[k] is None];value=None if missing else float(formula())
  if value is not None and (not math.isfinite(value) or value<0):raise ValueError('Invalid modeled cost: '+code)
  costs.append(dict(code=code,value=value,unit='PHP',status='UNAVAILABLE' if missing else 'READY_MODELED',missing_parameters=missing,accounting='COUNTED_ONCE'))
 def weighted(df,prefix):return sum(float(r['Quantity'])*v[prefix+('manila' if r['Hub_ID']=='MANILA' else 'regional')] for r in df.to_dict('records'))
 component('SUPPLIER_INBOUND',sorted({'inbound_per_unit_'+('manila' if h=='MANILA' else 'regional') for h in receipts.Hub_ID})+['supplier_per_shipment'],lambda:weighted(receipts,'inbound_per_unit_')+len(receipts)*v['supplier_per_shipment'])
 component('CUSTOMER_DELIVERY',sorted({'delivery_per_unit_'+('manila' if h=='MANILA' else 'regional') for h in deliveries.Hub_ID})+['delivery_per_shipment'],lambda:weighted(deliveries,'delivery_per_unit_')+len(deliveries)*v['delivery_per_shipment'])
 component('INVENTORY_HOLDING',['unit_value','holding_annual_rate'],lambda:areas*v['unit_value']*v['holding_annual_rate']/365.)
 component('WAREHOUSE',sorted({'warehouse_per_day_'+('manila' if h=='MANILA' else 'regional') for h in hubs}),lambda:T*sum(v['warehouse_per_day_'+('manila' if h=='MANILA' else 'regional')] for h in hubs))
 component('LABOR_HANDLING',['labor_per_handling_unit'],lambda:handling*v['labor_per_handling_unit'])
 component('OTHER_EXPLICIT',['other_per_day'],lambda:T*v['other_per_day'])
 complete=all(c['value'] is not None for c in costs);known=[c['value'] for c in costs if c['value'] is not None];partial=math.fsum(known) if known else None;tlc=partial if complete else None
 base=build_kpi_summary(events,scenario=network,inventory_snapshot=snapshot)
 output=[]
 for k in base.to_dict('records'):
  code=KPI_CODE_MAP[k['KPI']]
  if code=='STOCKOUT_EVENT_RATE':continue
  value=float(k['Value']) if k['Status']=='READY' and pd.notna(k['Value']) else None
  output.append(dict(code=code,name=k['KPI'],value=value,unit=k['Unit'],status='READY_MODELED' if value is not None else 'UNAVAILABLE',definition=k['Definition'],reason=k['Notes'],evidence_origin='ENGINEERING_FIXTURE'))
 bycode={k['code']:k for k in output}
 bycode['TOTAL_LOGISTICS_COST'].update(value=tlc,status='READY_MODELED' if complete else 'PARTIAL_COST_ONLY' if known else 'UNAVAILABLE',definition='Sum of six disjoint explicit modeled cost components over the declared common horizon; no legacy transfer costs.',reason='Explicit fixture assumptions only; not verified company TLC.')
 basis=v['resource_basis'];capacity_key='storage_capacity_units' if basis=='STORAGE' else 'handling_capacity_per_day'
 denominator=None if basis is None or v[capacity_key] is None else v[capacity_key]*len(hubs)*T
 consumption=areas if basis=='STORAGE' else handling
 util=None if denominator is None else 100*consumption/denominator
 bycode['RESOURCE_UTILIZATION'].update(value=util,status='UNAVAILABLE' if util is None else 'READY_MODELED',unit='%',definition=('On-hand PC-days / available storage PC-days' if basis=='STORAGE' else 'Receipt plus outbound handling-PC / declared available handling-PC')+' ×100; report-only capacities, no capacity queue.',reason='Modeled capacity, not verified operational capacity. Values above 100% indicate declared-capacity overload; never clamped.')
 return dict(kpis=output,cost_components=costs,partial_cost_subtotal=partial,total_logistics_cost=tlc,resource=dict(basis=basis,consumption=consumption,capacity_time_denominator=denominator,utilization_pct=util,over_capacity=None if util is None else util>100,capacity_behavior='REPORT_ONLY_NOT_FLOW_CONSTRAINED'),active_hubs=hubs)
