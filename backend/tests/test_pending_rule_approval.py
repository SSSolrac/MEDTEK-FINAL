from tests.staging_support import BaseCase
from tests.final_support import candidate
from services.scenario_governance import ScenarioGovernance
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.scoring_rules import WEIGHTS
import pandas as pd
class PendingRuleTests(BaseCase):
    def test_scales_and_weights_preserved_without_inventing_normalization(self):
        _,c=candidate(self);r=ScenarioGovernance(self.repo).rule_request(c['candidate_id'])
        self.assertEqual(r['status'],'PENDING');self.assertEqual(r['normalization_status'],'NOT_CONFIGURED')
        self.assertEqual({i['kpi_code']:i['weight'] for i in r['rule']['items']},WEIGHTS)
        self.assertTrue(all(i['normalization_method'] is None and i['normalization_parameters']=={} for i in r['rule']['items']))
        e=build_weighted_evaluation(pd.DataFrame(),pd.DataFrame());self.assertIsNone(e['centralized_score']);self.assertIsNone(e['score_difference'])
        self.assertIn('STRICT_TLC_UNAVAILABLE',r['numerical_blockers'])
    def test_external_fixed_rule_requires_recorded_signoff_and_cannot_cure_missing_kpis(self):
        import json
        from tests.final_support import promoted,permit
        from analytics.simulation.scoring_rules import manuscript_rule
        from services.scenario_governance import attach_recorded_rule
        from services.saved_simulation_service import SavedSimulationService
        from services.staging_worker import perform_one
        from services.staging_result_repository import StagingResultRepository
        from services.staging_dss_service import StagingDSSService
        from services.staging_settings import StagingError
        out,c,_=promoted(self);g=ScenarioGovernance(self.repo)
        rule=manuscript_rule();rule.update(status='APPROVED',scoring_rule_version='SYNTHETIC_FIXED_RULE_V1',provenance='SYNTHETIC_TEST_NOT_ACTUAL_APPROVAL')
        for item in rule['items']:
            item.update(normalization_status='APPROVED',normalization_provenance='SYNTHETIC_FIXED_REFERENCE')
            if item['direction']=='TARGET_RANGE':
                item.update(normalization_method='FIXED_TARGET_RANGE',normalization_parameters={'minimum_reference':0,'target_lower':10,'target_upper':20,'maximum_reference':30,'clamp':True})
            else:item.update(normalization_method='FIXED_REFERENCE_LINEAR',normalization_parameters={'lower_bound':0,'upper_bound':100,'clamp':True})
        path=self.root/'sources/test_rule.json';path.write_text(json.dumps(rule));r=g.rule_request(c['candidate_id'],path)
        self.assertEqual(r['normalization_status'],'PENDING_SIGNOFF')
        doc={'request_id':r['request_id'],'request_kind':'rule_request','role':'ADVISER','approver':'SYNTHETIC_TEST_ONLY','decision':'APPROVED',
             'evidence_artifact_ids':[self.repo.blob(b'SYNTHETIC_RULE_SIGNOFF')],'conflict_resolution':'NOT_APPLICABLE_TEST','accepted_assumptions':[]}
        signoff=self.root/'sources/rule_signoff.json';signoff.write_text(json.dumps(doc));record=g.record_signoff(signoff,attest_recorded=True)
        revised=attach_recorded_rule(self.repo,out['workload_id'],out['approval_id'],r['request_id'],record['record_id'])
        self.assertNotEqual(revised['workload_id'],out['workload_id']);pid=permit(self,revised)
        SavedSimulationService(self.repo).enqueue(revised['workload_id'],revised['approval_id'],42,'with_rule',permit_id=pid)
        done=perform_one(self.repo,lambda repo,job:self.payload(job));self.assertEqual(done['status'],'COMPLETED',done)
        e=StagingDSSService(StagingResultRepository(self.repo)).evaluation(done['result_id'])
        self.assertEqual(e['scoring_rule_version'],'SYNTHETIC_FIXED_RULE_V1');self.assertIsNone(e['centralized_score']);self.assertEqual(e['evaluation_status'],'NOT_READY')
        rule['items'][0]['normalization_parameters']['upper_bound']=200;path.write_text(json.dumps(rule))
        with self.assertRaises(StagingError):g.rule_request(c['candidate_id'],path)
