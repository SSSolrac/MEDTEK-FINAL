import json
from tests.staging_support import BaseCase
from tests.final_support import candidate
from services.scenario_package import frame
from services.scenario_workload_service import ScenarioWorkloadService
from services.scenario_governance import ScenarioGovernance
from services.staging_settings import StagingError
class HistoricalScopeTests(BaseCase):
    def test_independent_candidates_conserve_without_admission(self):
        _,a=candidate(self,self.a);_,b=candidate(self,self.b)
        self.assertNotEqual(a['candidate_id'],b['candidate_id']);self.assertEqual(a['scope_id'],b['scope_id'])
        self.assertAlmostEqual(a['candidate_physical_quantity'],6.);self.assertAlmostEqual(b['candidate_physical_quantity'],12.)
        for c,total in [(a,20),(b,40)]:
            l=frame(self.repo.artifact(c['ledger_artifact']).read_bytes())
            self.assertEqual(l.Regional_Forecast_Qty.sum(),total);self.assertFalse(l.Simulation_Eligible_Flag.any())
            self.assertEqual(l.groupby(['Product_ID','Forecast_Week']).ngroups,4)
            self.assertIn('INTERCO',set(l.Region));self.assertIn('UNKNOWN_REGION',set(l.Region));self.assertIsNone(c['admitted_quantity'])
            self.assertEqual(c['activation_status'],'BLOCKED')
        self.assertEqual(self.repo.list('workload'),[])
    def test_cannot_override_missing_master_with_approval(self):
        _,c=candidate(self);g=ScenarioGovernance(self.repo)
        req=g.scope_request(c['candidate_id']);self.assertTrue(all(d['disposition']=='HOLD' for d in req['decisions'].values()))
        decisions=req['decisions'];decisions['P2|UNKNOWN_REGION']={'disposition':'INCLUDE','reason':'try to bypass'}
        with self.assertRaises(StagingError):g.scope_request(c['candidate_id'],decisions)
        del decisions['P2|UNKNOWN_REGION']
        with self.assertRaises(StagingError):g.scope_request(c['candidate_id'],decisions)
    def test_candidate_tamper_and_wrong_policy_refused(self):
        p,c=candidate(self)
        with self.assertRaises(StagingError):ScenarioWorkloadService(self.repo).prepare_candidate(self.b,p['policy_id'])
        self.repo.artifact(c['ledger_artifact']).write_text('tampered')
        with self.assertRaises(StagingError):ScenarioWorkloadService(self.repo).candidate(c['candidate_id'])
