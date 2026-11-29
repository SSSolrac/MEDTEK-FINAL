from tests.staging_support import BaseCase
from services.staging_dss_service import kpi_contract,HEADLINE
class KPIContractTests(BaseCase):
    def test_seven_headline_plus_rate_and_zero_not_missing(self):
        k=kpi_contract([{'code':'STOCKOUT_OCCURRENCE','value':0.,'status':'READY','unit':'events'}]);self.assertEqual(len(k),8)
        self.assertEqual(sum(x['role']=='headline' for x in k),7)
        self.assertEqual(next(x['value'] for x in k if x['code']=='STOCKOUT_OCCURRENCE'),0.)
        self.assertTrue(all(x['value'] is None for x in k if x['code']!='STOCKOUT_OCCURRENCE'))
    def test_unavailable_not_zero_nonfinite_rejected(self):
        x=kpi_contract([{'code':'TOTAL_LOGISTICS_COST','value':0,'status':'NOT_READY'}]);self.assertIsNone(x[0]['value'])
        with self.assertRaises(ValueError):kpi_contract([{'code':'TOTAL_LOGISTICS_COST','value':float('nan'),'status':'READY'}])
        with self.assertRaises(ValueError):kpi_contract([{'code':'LEAD_TIME','value':float('inf'),'status':'READY'}])

    def test_invalid_ready_metrics_and_missing_strict_costs_rejected_or_null(self):
        from services.staging_dss_service import cost_contract
        for value in [None,-1,True,101]:
            with self.assertRaises(ValueError):kpi_contract([{'code':'ORDER_FULFILLMENT_RATE','value':value,'status':'READY'}])
        costs=cost_contract([{'Total_Logistics_Cost':0,'TLC_Status':'NOT_READY','Known_Provisional_Logistics_Cost_Subtotal':10}])
        self.assertIsNone(costs[0]['Total_Logistics_Cost']);self.assertEqual(costs[0]['Known_Provisional_Logistics_Cost_Subtotal'],10)

    def test_kpi_units_match_stable_codes(self):
        with self.assertRaises(ValueError):kpi_contract([{'code':'STOCKOUT_EVENT_RATE','value':2,'status':'READY','unit':'events'}])
        with self.assertRaises(ValueError):kpi_contract([{'code':'LEAD_TIME','value':2,'status':'READY','unit':'%'}])
