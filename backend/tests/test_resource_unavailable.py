import pandas as pd
from tests.staging_support import BaseCase
from services.scenario_metrics import calculate_supported
class ResourceTests(BaseCase):
    def test_no_capacity_not_inferred_from_demand_or_inventory(self):
        r=calculate_supported(network='DECENTRALIZED',inventory_snapshot=pd.DataFrame([{'Final_On_Hand':100000}]))
        ru=next(k for k in r['kpis'] if k['code']=='RESOURCE_UTILIZATION');self.assertIsNone(ru['value']);self.assertEqual(ru['status'],'NOT_READY')
    def test_explicit_synthetic_capacity_interface_only(self):
        r=calculate_supported(network='CENTRALIZED',resource_summary=pd.DataFrame([{'Busy_Time':5.,'Available_Time':10.}]))
        ru=next(k for k in r['kpis'] if k['code']=='RESOURCE_UTILIZATION');self.assertEqual(ru['value'],50.)
        r=calculate_supported(network='CENTRALIZED',resource_summary=pd.DataFrame([{'Busy_Time':5.,'Available_Time':None}]))
        self.assertIsNone(next(k for k in r['kpis'] if k['code']=='RESOURCE_UTILIZATION')['value'])
