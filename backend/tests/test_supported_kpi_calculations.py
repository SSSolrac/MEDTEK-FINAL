import pandas as pd
from tests.staging_support import BaseCase
from services.scenario_metrics import calculate_supported
class SupportedCalculationTests(BaseCase):
    def test_five_flow_kpis_and_rate_calculate_from_explicit_fixture_events(self):
        base=dict(Order_ID='TEST_ORDER',Product_ID='P1',Region='NCR',Hub_ID='MANILA',Simulation_Day=0.)
        events=pd.DataFrame([
            dict(base,Event_Type='DEMAND_ARRIVAL',Requested_Qty=10.),
            dict(base,Event_Type='FULFILLMENT',Requested_Qty=10.,Fulfilled_Qty=10.),
            dict(base,Event_Type='DELIVERY_COMPLETED',Quantity=10.,Delivery_Lead_Time_Days=2.,On_Time_Flag=True)])
        snapshot=pd.DataFrame([dict(Available_Duration_Days=7.,Availability_Tracked_Days=10.,Required_Policy_Flag=True)])
        result=calculate_supported(network='CENTRALIZED',events=events,inventory_snapshot=snapshot)
        values={k['code']:k['value'] for k in result['kpis']}
        for code,expected in {'LEAD_TIME':2.,'DELIVERY_SERVICE_LEVEL_OTIF':100.,'STOCKOUT_OCCURRENCE':0.,'ORDER_FULFILLMENT_RATE':100.,'PRODUCT_AVAILABILITY':70.,'STOCKOUT_EVENT_RATE':0.}.items():
            self.assertAlmostEqual(values[code],expected,msg=code)
        self.assertIsNone(values['TOTAL_LOGISTICS_COST']);self.assertIsNone(values['RESOURCE_UTILIZATION'])
    def test_missing_event_identity_cannot_create_ready_delivery_evidence(self):
        out=calculate_supported(network='CENTRALIZED')
        self.assertTrue(all(k['value'] is None and k['status']=='NOT_READY' for k in out['kpis']))
