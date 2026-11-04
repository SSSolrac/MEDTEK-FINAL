from unittest.mock import patch
from dataclasses import replace
import time
from tests.staging_support import BaseCase
from services.saved_simulation_service import SavedSimulationService
from services.scenario_repository import ScenarioRepository
from services.staging_worker import perform_one
from services.staging_settings import StagingError
class JobTests(BaseCase):
    def test_seed_and_disabled_execution(self):
        wid,aid=self.workload()
        for seed in [True,-1,2**32,1.5]:
            with self.assertRaises(StagingError):SavedSimulationService(self.repo).enqueue(wid,aid,seed,'x')
        disabled=ScenarioRepository(replace(self.settings,execution_enabled=False))
        with self.assertRaises(StagingError):SavedSimulationService(disabled).enqueue(wid,aid,42,'x')
        with self.assertRaises(StagingError):perform_one(disabled)
    def test_approval_bound_to_workload_and_package(self):
        wid,aid=self.workload();wrong=self.repo.put('approval',{'status':'APPROVED','workload_id':wid,'package_id':self.b,'reference_bundle_id':self.repo.get('workload',wid)['reference_bundle_id']})
        with self.assertRaises(StagingError):SavedSimulationService(self.repo).enqueue(wid,wrong,42,'x')
    def test_idempotency_lock_completion(self):
        wid,aid=self.workload();s=SavedSimulationService(self.repo);a=s.enqueue(wid,aid,0,'x');b=s.enqueue(wid,aid,0,'x');self.assertEqual(a['id'],b['id'])
        with self.assertRaises(StagingError):s.enqueue(wid,aid,1,'x')
        c=s.jobs.claim();self.assertEqual(c['status'],'RUNNING');self.assertIsNone(s.jobs.claim());s.jobs.heartbeat(c['id'])
        s.jobs.recover(time.time()+1);s.jobs.retry(c['id']);done=perform_one(self.repo,lambda repo,job:self.payload(job))
        self.assertEqual(done['status'],'COMPLETED');self.assertEqual(done['attempt'],2);self.assertIsNotNone(done['result_id'])
    def test_failure_has_no_published_result_and_retry(self):
        wid,aid=self.workload();s=SavedSimulationService(self.repo);j=s.enqueue(wid,aid,42,'x')
        def fail(repo,job):raise RuntimeError('private filesystem detail')
        done=perform_one(self.repo,fail);self.assertEqual(done['status'],'FAILED');self.assertIsNone(done['result_id']);self.assertEqual(self.repo.list('result'),[])
        self.assertEqual(done['error'],'WORKER_FAILED');s.jobs.retry(j['id']);self.assertEqual(perform_one(self.repo,lambda repo,job:self.payload(job))['status'],'COMPLETED')
    def test_code_change_and_partial_network_rejected(self):
        wid,aid=self.workload();s=SavedSimulationService(self.repo);s.enqueue(wid,aid,42,'x')
        with patch('services.staging_worker.code_environment',return_value={'code_sha256':'changed','environment_sha256':'changed'}):
            done=perform_one(self.repo,lambda *_:self.fail('executor must not run'))
        self.assertEqual(done['error'],'CODE_CHANGED');s.jobs.retry(done['id'])
        def bad(repo,job):
            p=self.payload(job);p['networks'].pop();return p
        done=perform_one(self.repo,bad);self.assertEqual(done['error'],'RESULT_PAIR');self.assertEqual(self.repo.list('result'),[])

    def test_output_artifact_tamper_invalidates_result(self):
        from services.staging_result_repository import StagingResultRepository
        rid=self.completed();body=self.repo.get('result',rid)
        artifact=body['execution_manifest_artifact'];path=self.repo.artifact(artifact);path.write_text('changed')
        with self.assertRaises(StagingError):StagingResultRepository(self.repo).get(rid)

    def test_input_tamper_stops_before_executor(self):
        wid,aid=self.workload();s=SavedSimulationService(self.repo);j=s.enqueue(wid,aid,42,'x')
        w=self.repo.get('workload',wid);self.repo.artifact(w['demand_artifact']).write_text('changed')
        done=perform_one(self.repo,lambda *_:self.fail('executor must not run'))
        self.assertEqual(done['status'],'FAILED');self.assertIsNone(done['result_id'])

    def test_durable_restart_and_workspace_lock_contention(self):
        import fcntl
        wid,aid=self.workload();s=SavedSimulationService(self.repo);j=s.enqueue(wid,aid,42,'x')
        fresh=SavedSimulationService(ScenarioRepository(self.settings));self.assertEqual(fresh.jobs.get(j['id'])['status'],'QUEUED')
        lock=self.settings.path('jobs',j['id'],'.lock');lock.parent.mkdir(parents=True)
        with lock.open('a') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            done=perform_one(self.repo,lambda *_:self.fail('locked executor must not run'))
            self.assertEqual(done['status'],'FAILED');self.assertIsNone(done['result_id'])

    def test_subprocess_runtime_limit_kills_child_and_keeps_log(self):
        from unittest.mock import Mock
        from services.staging_worker import subprocess_executor
        wid,aid=self.workload();s=SavedSimulationService(self.repo);j=s.enqueue(wid,aid,42,'x');job=s.jobs.claim()
        process=Mock();process.poll.return_value=None
        with patch('services.staging_worker.subprocess.Popen',return_value=process),patch('services.staging_worker.time.monotonic',side_effect=[0,100000]):
            with self.assertRaises(StagingError):subprocess_executor(self.repo,job)
        process.kill.assert_called_once();process.wait.assert_called_once()
        self.assertTrue(self.settings.path('jobs',j['id'],'attempt_1','worker.log').is_file())
