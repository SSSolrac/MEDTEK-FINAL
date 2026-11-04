from unittest.mock import patch
import pandas as pd
from tests.staging_support import BaseCase
from services.staging_dss_service import result_payload,cost_contract,kpi_contract,StagingDSSService
class ProvisionalTests(BaseCase):
    def test_comparable_cost_uses_live_frames_not_legacy_file(self):
        rows=[{'Scenario':n,'Demand_Workload_SHA256':'TEST','_COST_FRAME':pd.DataFrame([{'Scenario':n,'TLC_Status':'NOT_READY','Total_Logistics_Cost':None}]),
               '_COST_DETAIL_FRAME':pd.DataFrame(),'_EVENT_FRAME':pd.DataFrame(),'_KPI_FRAME':pd.DataFrame(),'Simulation_Horizon_Days':14.} for n in ['CENTRALIZED','DECENTRALIZED']]
        comp=pd.DataFrame([{'Scenario':n,'Scenario_Comparable_Logistics_Cost':v,'Scenario_Comparable_Status':'PROVISIONAL','TLC_Status':'NOT_READY','Total_Logistics_Cost':None} for n,v in [('CENTRALIZED',100.),('DECENTRALIZED',90.)]])
        w={'scope_id':'TEST','policy_version':'TEST','reference_bundle_id':'TEST'}
        with patch('analytics.simulation.comparable_cost.build_scenario_comparable_cost',return_value=comp) as build:
            payload=result_payload(rows,w,assumption_register=pd.DataFrame());self.assertEqual(build.call_count,1)
            self.assertEqual(set(build.call_args.kwargs['scenario_events']),{'CENTRALIZED','DECENTRALIZED'})
        self.assertEqual(payload['networks'][1]['costs'][0]['Scenario_Comparable_Logistics_Cost'],90.)
        self.assertIsNone(payload['networks'][1]['costs'][0]['Total_Logistics_Cost'])
    def test_relative_service_profile_is_conditional_not_final(self):
        from analytics.simulation.recommendation import build_recommendation,build_manuscript_recommendation
        from analytics.simulation.weighted_evaluation import build_weighted_evaluation
        costs=pd.DataFrame([{'Scenario':n,'Scenario_Comparable_Logistics_Cost':v,'Scenario_Comparable_Status':'PROVISIONAL','Total_Logistics_Cost':None,'TLC_Status':'NOT_READY'} for n,v in [('CENTRALIZED',100.),('DECENTRALIZED',90.)]])
        rows=[]
        for network in ['CENTRALIZED','DECENTRALIZED']:
            vals={'LEAD_TIME':2. if network=='CENTRALIZED' else 1.,'DELIVERY_SERVICE_LEVEL_OTIF':95.,'STOCKOUT_EVENT_RATE':2.,'ORDER_FULFILLMENT_RATE':98.,'PRODUCT_AVAILABILITY':95.}
            for code,value in vals.items():rows.append({'Scenario':network,'KPI_Code':code,'Value':value,'Status':'READY','Unit':'days' if code=='LEAD_TIME' else '%'})
        kpis=pd.DataFrame(rows);d=build_recommendation(costs,kpis);e=build_weighted_evaluation(costs,kpis);final=build_manuscript_recommendation(costs,kpis,evaluation=e)
        self.assertEqual(d.relative_evidence_direction,'DECENTRALIZED');self.assertIsNone(final.recommended_scenario);self.assertEqual(final.status,'NOT_READY')
