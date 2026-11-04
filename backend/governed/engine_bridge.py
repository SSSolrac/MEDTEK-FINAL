"""A random-number coupling hook only; routing, stock and replenishment stay inherited."""
import hashlib
from whatif.engine import WhatIfDirectSimulation
class PairedExperimentEngine(WhatIfDirectSimulation):
 def __init__(self,*,random_seed,**kwargs):self.paired_seed=random_seed;self._paired_customer_key=None;super().__init__(random_seed=random_seed,**kwargs)
 def _schedule_customer_delivery(self,**kwargs):
  self._paired_customer_key=(kwargs['state'].product_id,kwargs['region'],float(kwargs['demand_day']))
  try:return super()._schedule_customer_delivery(**kwargs)
  finally:self._paired_customer_key=None
 def _sample_lead_time(self,movement_class,transport_mode):
  if self._paired_customer_key is None:return super()._sample_lead_time(movement_class,transport_mode)
  rule=self._lead_time_rule(movement_class,transport_mode)
  if rule['distribution']=='FIXED':return rule['expected']
  key=repr((self.paired_seed,self._paired_customer_key)).encode();u=int.from_bytes(hashlib.sha256(key).digest()[:8],'big')/2**64
  return rule['min']+(rule['max']-rule['min'])*u
