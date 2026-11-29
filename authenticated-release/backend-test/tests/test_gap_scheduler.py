"""CLI contract tests use mocks and disposable files; no fitting/worker execution."""
from tests.staging_support import BaseCase,STAGING
from unittest.mock import patch
from types import SimpleNamespace
from contextlib import redirect_stdout
import runpy,sys,io,json,os
class SchedulerCLITests(BaseCase):
    def invoke(self,selector):
        root=self.root/'sources';path=root/'monthly.csv';path.write_text('SYNTHETIC_TEST_ONLY')
        forecast={'spec_id':'1'*64,'authorization_id':'2'*64,'model_for_workload':'SARIMA'}
        simulation={'workload_id':'3'*64,'approval_id':'4'*64}
        args=['compliance.py','--package-id',self.a,'--mode','run',selector,str(root if selector=='--incoming' else path),'--forecast-request',json.dumps(forecast),'--simulation-request',json.dumps(simulation)]
        repo=SimpleNamespace(settings=SimpleNamespace(input_roots=(root,)))
        with patch.dict(os.environ),patch.object(sys,'argv',args),patch('services.scenario_repository.ScenarioRepository',return_value=repo),patch('compliance.pipeline.Pipeline') as factory,redirect_stdout(io.StringIO()):
            factory.return_value.run.return_value={'status':'COMPLETED'}
            with self.assertRaises(SystemExit) as exit:runpy.run_path(str(STAGING/'tools/compliance.py'),run_name='__main__')
            self.assertEqual(exit.exception.code,0)
            kwargs=factory.return_value.run.call_args.kwargs
            self.assertEqual(kwargs['forecast_request'],forecast);self.assertEqual(kwargs['simulation_request'],simulation)
    def test_scheduled_incoming_preserves_requested_refresh_and_simulation(self):self.invoke('--incoming')
    def test_explicit_file_and_scheduled_directory_have_same_contract(self):self.invoke('--input')
