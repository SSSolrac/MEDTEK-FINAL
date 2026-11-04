from unittest.mock import patch
from dataclasses import replace
import json,time
from tests.staging_support import BaseCase
from tests.final_support import promoted,permit
from services.saved_simulation_service import SavedSimulationService
from services.scenario_execution_contract import validate_permit,record_permit
from services.staging_worker import perform_one,child_execute
from services.staging_settings import StagingError
class FinalExecutionTests(BaseCase):
    def test_no_permit_no_version2_job_or_real_engine(self):
        out,_,_=promoted(self);s=SavedSimulationService(self.repo)
        with self.assertRaises(StagingError):s.enqueue(out['workload_id'],out['approval_id'],42,'x')
        self.assertEqual(self.repo.list('result'),[])
        # Old phase1 mock fixtures do not grant actual child execution authority.
        wid,aid=self.workload();job=s.enqueue(wid,aid,42,'legacy_mock');claimed=s.jobs.claim()
        with patch('services.staging_worker.run_bundle',side_effect=AssertionError('must not execute')):
            with self.assertRaises(StagingError):child_execute(self.repo,claimed)
    def test_governed_four_case_mock_execution_and_no_official_selection(self):
        cases=[]
        for package in [self.a,self.b]:
            out,c,_=promoted(self,package);pid=permit(self,out);s=SavedSimulationService(self.repo)
            j=s.enqueue(out['workload_id'],out['approval_id'],42,'governed_'+package,permit_id=pid)
            done=perform_one(self.repo,lambda repo,job:self.payload(job))
            self.assertEqual(done['status'],'COMPLETED',done)
            r=self.repo.get('result',done['result_id']);self.assertEqual(r['package_id'],package);self.assertEqual(len(r['networks']),2)
            cases.append((c,out,pid,done['result_id']))
        self.assertTrue(all(not p['official'] for p in self.repo.list('package')))
        from services.scenario_readiness import four_cases
        x=four_cases(self.repo,cases[0][0]['candidate_id'],cases[1][0]['candidate_id'],
            left_workload_id=cases[0][1]['workload_id'],right_workload_id=cases[1][1]['workload_id'],
            left_approval_id=cases[0][1]['approval_id'],right_approval_id=cases[1][1]['approval_id'],
            left_permit_id=cases[0][2],right_permit_id=cases[1][2],left_result_id=cases[0][3],right_result_id=cases[1][3])
        self.assertEqual(len(x['cases']),4);self.assertTrue(all(row['execution_status']=='COMPLETED' and row['evidence_origin']=='MOCK_TEST_ONLY' for row in x['cases']))
        self.assertTrue(all(row['strict_tlc'] is None and row['recommended_network'] is None for row in x['cases']))
    def test_permit_expiry_seed_code_and_disabled_defaults(self):
        out,_,_=promoted(self);pid=permit(self,out)
        validate_permit(self.repo,pid,out['workload_id'],out['approval_id'],42)
        with self.assertRaises(StagingError):validate_permit(self.repo,pid,out['workload_id'],out['approval_id'],43)
        with patch('services.scenario_execution_contract.time.time',return_value=time.time()+10000):
            with self.assertRaises(StagingError):validate_permit(self.repo,pid,out['workload_id'],out['approval_id'],42)
        with patch('services.scenario_execution_contract.code_environment',return_value={'code_sha256':'changed','environment_sha256':'changed'}):
            with self.assertRaises(StagingError):validate_permit(self.repo,pid,out['workload_id'],out['approval_id'],42)
        from services.scenario_repository import ScenarioRepository
        disabled=ScenarioRepository(replace(self.settings,execution_enabled=False))
        with self.assertRaises(StagingError):SavedSimulationService(disabled).enqueue(out['workload_id'],out['approval_id'],42,'off',permit_id=pid)
