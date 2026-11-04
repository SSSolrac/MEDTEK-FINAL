"""Small synthetic fixtures only; never operational forecasts or KPI results."""
from pathlib import Path
import tempfile,unittest,json
import pandas as pd
from services.staging_settings import StagingSettings
from services.scenario_repository import ScenarioRepository,identity,canonical
from services.scenario_package import validate_forecast
from database.migrate_staging_schema import initialize
from analytics.simulation.runner import demand_workload_hash
from services.staging_dss_service import kpi_contract

STAGING=Path(__file__).resolve().parents[1]

def forecast_bytes(multiplier=1):
    rows=[]
    for product in ['P1','P2']:
        for week,q in [('2026-01-04',0.),('2026-01-11',10.*multiplier)]:
            rows.append(dict(Product_ID=product,Forecast_Week=week,Forecast_Qty=q,Selected_Model='SARIMA',Selected_Configuration='(1,0,0)',
                 Final_Model_Used='EXPONENTIAL_SMOOTHING' if product=='P2' else 'SARIMA',Final_Configuration_Used='fixture',Final_Fit_Status='READY',Fallback_Reason='TEST_FALLBACK' if product=='P2' else None))
    return pd.DataFrame(rows).to_csv(index=False).encode()

class BaseCase(unittest.TestCase):
    def setUp(self):
        parent=STAGING/'test-runs';parent.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=parent);self.root=Path(self.temp.name);src=self.root/'sources';src.mkdir()
        self.settings=StagingSettings(self.root/'state',self.root/'state/catalog.db',(src,),execution_enabled=True)
        initialize(self.settings);self.repo=ScenarioRepository(self.settings)
        self.refs={
          'master':pd.DataFrame([dict(Product_ID='P1',UOM='PC',Physical_Product_Flag=True,Simulation_Eligible_Flag=True,Unit_Cost=None,Cost_Ready_Flag=False)]),
          'base_uom_evidence':pd.DataFrame([dict(Product_ID='P1',Selected_2025_Base_UOMs='["PC"]')]),
          'shares':pd.DataFrame([dict(Product_ID='P1',Customer_Region='NCR',Observed_Regional_Share=.6),dict(Product_ID='P1',Customer_Region='INTERCO',Observed_Regional_Share=.2)]),
          'policy':pd.DataFrame([dict(Product_ID='P1',Scenario=n,Hub_ID='MANILA',Policy_Ready_Flag=True,Required_Policy_Flag=True) for n in ['CENTRALIZED','DECENTRALIZED']]),
          'hub_map':pd.DataFrame([dict(Scenario=n,Region='NCR',Primary_Hub='MANILA',Active_Flag=True,Allocation_Share=1.) for n in ['CENTRALIZED','DECENTRALIZED']])}
        self.ref_ids={r:self.repo.blob(f.to_csv(index=False).encode()) for r,f in self.refs.items()}
        self.a=self.make_package('TEST_A',1);self.b=self.make_package('TEST_B',2)
    def tearDown(self):self.temp.cleanup()
    def make_package(self,label,m):
        data=forecast_bytes(m);f,stats=validate_forecast(data,2,2)
        return self.repo.put('package',dict(forecast_scenario_id=label,statistics=stats,forecast_artifact=self.repo.blob(data),selection_artifact=None,selection_provenance='UNAVAILABLE',
            references=self.ref_ids,reference_bundle_id=identity(self.ref_ids),official=False,official_selection_status='PENDING',package_status='VALIDATED',fixture='SYNTHETIC_TEST_ONLY'))
    def workload(self,package=None):
        package=package or self.a
        demand=pd.DataFrame([dict(Product_ID='P1',Region='NCR',Forecast_Week='2026-01-04',Product_Forecast_Qty=10.,Regional_Forecast_Qty=6.,Historical_Region_Share=.6,Simulation_Eligible_Flag=True)])
        art=self.repo.blob(demand.to_csv(index=False).encode())
        w={'status':'VALIDATED','package_id':package,'reference_bundle_id':identity(self.ref_ids),'references':self.ref_ids,
           'demand_artifact':art,'ledger_artifact':art,'demand_workload_hash':demand_workload_hash(demand),'scope_id':'TEST_MATCHED_SCOPE',
           'policy_version':'TEST_FIXED_POLICY','fixture':'SYNTHETIC_TEST_ONLY'}
        wid=self.repo.put('workload',w)
        aid=self.repo.put('approval',{'status':'APPROVED','workload_id':wid,'package_id':package,'reference_bundle_id':w['reference_bundle_id'],'policy_version':'TEST_APPROVAL_V1','fixture':'TEST_ONLY_NOT_REAL_APPROVAL'})
        return wid,aid
    def payload(self,job,*,value=0):
        from services.staging_dss_service import HEADLINE
        w=self.repo.get('workload',job['request']['workload_id'])
        ks=kpi_contract([{'code':'STOCKOUT_OCCURRENCE','value':value,'status':'READY','unit':'events'}])
        return {'networks':[{'network':n,'workload_hash':w['demand_workload_hash'],'kpis':ks,'costs':[{'Total_Logistics_Cost':None,'TLC_Status':'NOT_READY'}],'horizon_days':364.} for n in ['CENTRALIZED','DECENTRALIZED']],
                'scope_id':w['scope_id'],'policy_version':w['policy_version'],'metric_definition_version':'EXISTING_KPI_V1','evidence_origin':'MOCK_TEST_ONLY'}
    def completed(self,package=None):
        from services.saved_simulation_service import SavedSimulationService
        from services.staging_worker import perform_one
        wid,aid=self.workload(package);j=SavedSimulationService(self.repo).enqueue(wid,aid,42,'key_'+str(package or self.a))
        done=perform_one(self.repo,lambda repo,job:self.payload(job));self.assertEqual(done['status'],'COMPLETED',done)
        return done['result_id']
    def client(self):
        from fastapi.testclient import TestClient
        from api.staging_main import create_app
        return TestClient(create_app(self.settings))
