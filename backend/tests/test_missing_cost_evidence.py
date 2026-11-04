import pandas as pd
from tests.staging_support import BaseCase
from services.scenario_metrics import calculate_supported,reference_cost_diagnostics
from services.staging_dss_service import cost_contract
class MissingCostTests(BaseCase):
    def test_missing_tlc_and_zero_placeholder_not_final_cost(self):
        result=calculate_supported(network='CENTRALIZED',cost_summary=pd.DataFrame([{'TLC_Status':'NOT_READY','Total_Logistics_Cost':0}]))
        k=next(k for k in result['kpis'] if k['code']=='TOTAL_LOGISTICS_COST');self.assertIsNone(k['value']);self.assertEqual(k['status'],'NOT_READY')
        self.assertIsNone(cost_contract([{'TLC_Status':'NOT_READY','Total_Logistics_Cost':0}])[0]['Total_Logistics_Cost'])
    def test_reference_missing_holding_not_assumed_zero_or_applied(self):
        r=reference_cost_diagnostics(self.repo,self.a);self.assertIsNone(r['strict_tlc']);self.assertEqual(r['holding_rate_reference'],[])
        self.assertEqual(r['holding_rate_action'],'NO_AUTOMATIC_APPLICATION')
    def test_known_cost_only_with_complete_supported_evidence(self):
        result=calculate_supported(network='CENTRALIZED',cost_summary=pd.DataFrame([{'TLC_Status':'READY','Total_Logistics_Cost':123.}]))
        k=next(k for k in result['kpis'] if k['code']=='TOTAL_LOGISTICS_COST');self.assertEqual(k['value'],123.)
