"""Narrow What-If extension of the existing direct engine, not a replacement engine."""
import pandas as pd,math
from compliance.direct_engine import DirectHubSimulation
from analytics.simulation.engine import SimulationInputError
from services.scenario_repository import identity
class WhatIfDirectSimulation(DirectHubSimulation):
 def __init__(self,*,whatif_values,**kwargs):
  self.whatif_values=whatif_values
  super().__init__(**kwargs)
  self.observation_horizon_days=float(whatif_values['evaluation_horizon_days'])
  reporting=whatif_values.get('reporting_horizon_days',self.observation_horizon_days)
  if isinstance(reporting,bool) or not isinstance(reporting,(int,float)) or not math.isfinite(reporting) or not 0<reporting<=self.observation_horizon_days:raise SimulationInputError('WHATIF_REPORTING_HORIZON_INVALID')
  self.simulation_horizon_days=float(reporting)
  if self.last_demand_day>=self.simulation_horizon_days:raise SimulationInputError('WHATIF_DEMAND_OUTSIDE_REPORTING_COHORT')
  last=max(self.last_demand_day,max((r['Demand_Day'] for r in self.direct_plan.to_dict('records')),default=0))+max(whatif_values['customer_days_manila'],whatif_values['customer_days_regional'])
  if last>self.observation_horizon_days:raise SimulationInputError('WHATIF_HORIZON_TOO_SHORT: supply and delivery must finish inside declared common horizon')
 def run(self):
  events,snapshot=super().run() # Drain every scheduled event; never stop at reporting day.
  if float(self.env.now)>self.observation_horizon_days:raise SimulationInputError('WHATIF_EVENT_DRAIN_EXCEEDS_OBSERVATION')
  return events,snapshot
 def resolve_region_allocations(self,region,product_id):
  allocations=super().resolve_region_allocations(region,product_id)
  if not self.whatif_values['manila_fallback'] and any(a['Fallback_Flag'] for a in allocations):raise SimulationInputError('WHATIF_FALLBACK_DISABLED_NO_STOCKED_ROUTE')
  return allocations
 def _customer_delivery_mode(self,*,fulfillment_hub,region):
  kind='manila' if fulfillment_hub=='MANILA' else 'regional';choice=self.whatif_values['customer_mode_'+kind]
  if choice=='GEOGRAPHY_PROXY':return super()._customer_delivery_mode(fulfillment_hub=fulfillment_hub,region=region)
  return choice,'EXPLICIT_ENGINEERING_MODELED_MODE_NOT_MEDTEK'
 def _complete_customer_delivery(self,**kwargs):
  kwargs['on_time_threshold_days']=self.whatif_values['promised_delivery_days']
  yield from super()._complete_customer_delivery(**kwargs)
  row=self.logger.rows[-1]
  if row['Event_Type']!='DELIVERY_COMPLETED' or row['Order_ID']!=kwargs['order_id']:raise SimulationInputError('WHATIF_DELIVERY_EVENT_IDENTITY')
  row['Notes']='ENGINEERING_FIXTURE_ONLY: elapsed demand-to-completion time; fixed declared transit and an independent modeled delivery promise, not an observed MedTek SLA or client lead-time range.'
 def build_direct_plan(self):
  if self.whatif_values['replenishment_policy']=='REQUIRE_OPENING_COVERAGE':return super().build_direct_plan()
  rows=[]
  for r in self.demand.to_dict('records'):
   for a in self.resolve_region_allocations(r['Region'],r['Product_ID']):
    rows.append(dict(Product_ID=r['Product_ID'],Hub_ID=a['Fulfillment_Hub'],Forecast_Week=r['Forecast_Week'],Quantity=r['Regional_Forecast_Qty']*a['Allocation_Share']))
  grouped=pd.DataFrame(rows).groupby(['Product_ID','Hub_ID','Forecast_Week'],as_index=False).Quantity.sum();plan=[]
  for r in grouped.to_dict('records'):
   route=self.direct_routes[(r['Product_ID'],r['Hub_ID'])];day=float((pd.Timestamp(r['Forecast_Week'])-self.start_date).days);lead=route['Lead_Time_Days'];order=max(0.,day-lead)
   row=dict(r,Forecast_Week=pd.Timestamp(r['Forecast_Week']).date().isoformat(),Demand_Day=order+lead,Order_Day=order,Lead_Time_Days=lead,Transport_Mode=route['Transport_Mode'],Route_Source_SHA256=route['Source_SHA256']);row['Shipment_ID']=identity(dict(version='WHATIF_CLAMP_AT_START_V1',scenario=self.scenario,**row));plan.append(row)
  return pd.DataFrame(plan).sort_values(['Order_Day','Shipment_ID']),{key:0. for key in self.inventory}
