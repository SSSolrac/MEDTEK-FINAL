from dataclasses import replace
from fastapi.testclient import TestClient
from api.staging_main import create_app
from tests.staging_support import BaseCase
from services.staging_worker import perform_one
class SimulationAPITests(BaseCase):
    def test_post_poll_mock_worker_and_all_run_views(self):
        wid,aid=self.workload();base='/api/staging/v1'
        with self.client() as c:
            j=c.post(base+'/simulation-jobs',json={'workload_id':wid,'approval_id':aid,'seed':42,'idempotency_key':'http'});self.assertEqual(j.status_code,202,j.text)
            done=perform_one(self.repo,lambda repo,job:self.payload(job));rid=done['result_id']
            self.assertEqual(c.get(base+'/simulation-jobs/'+j.json()['id']).json()['status'],'COMPLETED')
            for suffix in ['', '/kpis','/costs','/assumptions','/evaluation','/recommendation']:
                self.assertEqual(c.get(base+'/simulation-runs/'+rid+suffix).status_code,200,suffix)
            self.assertEqual(len(c.get(f'{base}/forecast-scenarios/{self.a}/simulation-runs').json()),1)
            self.assertEqual(c.get(f'{base}/forecast-scenarios/{self.b}/simulation-runs').json(),[])
            self.assertEqual(c.get(base+'/simulation-runs/'+rid,params={'package_id':self.b}).status_code,409)
            self.assertEqual(c.get(base+'/workloads/'+wid).status_code,200)
    def test_invalid_seed_unknown_job_disabled_and_no_legacy(self):
        wid,aid=self.workload();base='/api/staging/v1'
        with TestClient(create_app(replace(self.settings,execution_enabled=False))) as c:
            data={'workload_id':wid,'approval_id':aid,'seed':42,'idempotency_key':'x'}
            self.assertEqual(c.post(base+'/simulation-jobs',json=data).status_code,503)
            data['seed']=True;self.assertEqual(c.post(base+'/simulation-jobs',json=data).status_code,422)
            self.assertEqual(c.get(base+'/simulation-jobs/old-run-1').status_code,404)
            self.assertEqual(c.get(base+'/simulation-runs/'+'0'*64).status_code,404)
            self.assertEqual(c.get('/api/simulation/runs/latest').status_code,404)
