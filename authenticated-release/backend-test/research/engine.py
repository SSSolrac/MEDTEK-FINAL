"""Engineering-only release-calendar hook over the established paired engine.

Release cadence batches order placement onto an earlier release day; it does not
combine distinct forecast cohorts or charge invented per-shipment rates.
"""
import math
from governed.engine_bridge import PairedExperimentEngine
from governed.adapter import identity
class ResearchFixtureEngine(PairedExperimentEngine):
 def __init__(self,*,release_cadence_days=1,**kwargs):
  if type(release_cadence_days) not in [int,float] or release_cadence_days<=0:raise ValueError('INVALID_RELEASE_CADENCE')
  self.release_cadence_days=release_cadence_days
  super().__init__(**kwargs)
 def build_direct_plan(self):
  plan,targets=super().build_direct_plan()
  if self.release_cadence_days==1:return plan,targets
  for idx,row in plan.iterrows():
   day=math.floor(row.Order_Day/self.release_cadence_days)*self.release_cadence_days
   plan.loc[idx,'Order_Day']=day;plan.loc[idx,'Demand_Day']=day+row.Lead_Time_Days
   plan.loc[idx,'Shipment_ID']=identity(dict(base_shipment=row.Shipment_ID,release_day=day,cadence=self.release_cadence_days))
  return plan.sort_values(['Order_Day','Shipment_ID']),targets
