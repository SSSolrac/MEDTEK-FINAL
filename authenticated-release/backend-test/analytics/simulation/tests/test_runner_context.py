import hashlib
from types import SimpleNamespace
from unittest.mock import patch,Mock
import pandas as pd
from tests.staging_support import BaseCase
from services.staging_run_context import RunContext,code_environment
from analytics.simulation import runner
class RunnerContextTests(BaseCase):
    def test_run_one_mocked_engine_writes_only_context_and_no_overwrite(self):
        snapshot=lambda: {str(p.relative_to(runner.OUTPUT_ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in runner.OUTPUT_ROOT.rglob('*') if p.is_file()} if runner.OUTPUT_ROOT.exists() else None
        original_outputs=snapshot()
        wid,_=self.workload();w=self.repo.get('workload',wid)
        context=RunContext(self.settings,'fixture_job',1,self.a,wid,w['demand_workload_hash'])
        sim=Mock();sim.simulation_horizon_days=14.;sim.run.return_value=(pd.DataFrame(),pd.DataFrame())
        summary=pd.DataFrame([{'TLC_Status':'NOT_READY','Known_Provisional_Logistics_Cost_Subtotal':None}])
        args=dict(context=context,scenario='CENTRALIZED',demand=pd.DataFrame(),policy=pd.DataFrame(),hub_map=pd.DataFrame(),client_lead_time_rules=pd.DataFrame(),product_master=pd.DataFrame(),route_master=pd.DataFrame(),operating_cost_reference=pd.DataFrame(),assumption_register=pd.DataFrame(),inbound_cost_reference=pd.DataFrame(),two_go_rates=pd.DataFrame(),two_go_land_map=pd.DataFrame(),two_go_port_cluster_map=pd.DataFrame(),shipping_weights=pd.DataFrame(),allow_provisional_customer_transport=False,random_seed=42,workload_hash=w['demand_workload_hash'])
        with patch.object(runner,'MedTekSimulation',return_value=sim),patch.object(runner,'build_cost_summary',return_value=SimpleNamespace(summary=summary,detail=pd.DataFrame())):
            result=runner.run_one(**args);self.assertTrue(result['Event_Log'].startswith(str(self.settings.root)))
            with self.assertRaises(FileExistsError):runner.run_one(**args)
        self.assertEqual(snapshot(),original_outputs);self.assertIsNone(result['_KPI_FRAME'].iloc[0].Value)
        self.assertEqual(result['Simulation_Horizon_Days'],14.);self.assertIsNone(result['Completion_Event_Last_Day'])
    def test_code_and_environment_hashed_and_cli_delegates(self):
        e=code_environment();self.assertIn('analytics/simulation/engine.py',e['code_files']);self.assertIn('numpy',e['environment']['packages'])
        with patch('services.staging_worker.main') as call:runner.main();call.assert_called_once()
        with self.assertRaises(ValueError):runner._legacy_main_disabled()

    def test_explicit_bundle_carries_every_reference_and_same_workload(self):
        from services.staging_run_context import run_bundle
        wid,_=self.workload();w=self.repo.get('workload',wid)
        for role in ['lead_times','satellite_policy','routes','operating_costs','assumptions','inbound','two_go_rates','two_go_land_map','two_go_port_map','shipping_weights']:
            w['references'][role]=self.repo.blob(b'fixture\nTEST_ONLY\n')
        context=RunContext(self.settings,'bundle_fixture',1,self.a,wid,w['demand_workload_hash'])
        def fake(**kwargs):
            return {'Scenario':kwargs['scenario'],'Demand_Workload_SHA256':kwargs['workload_hash'],'_KPI_FRAME':pd.DataFrame(),
                    'Simulation_Horizon_Days':14.,'_COST_FRAME':pd.DataFrame([{'TLC_Status':'NOT_READY','Total_Logistics_Cost':None}])}
        with patch('services.scenario_preflight.preflight',return_value={'execution_ready':True}),patch.object(runner,'run_one',side_effect=fake) as call:
            out=run_bundle(self.repo,w,context,42)
            self.assertEqual(call.call_count,2);self.assertEqual({n['network'] for n in out['networks']},{'CENTRALIZED','DECENTRALIZED'})
            self.assertTrue(all(n['horizon_days']==14. for n in out['networks']))
            self.assertTrue(all(c.kwargs['context'] is context and 'product_master' in c.kwargs and 'shipping_weights' in c.kwargs for c in call.call_args_list))
