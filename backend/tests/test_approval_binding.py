import json
from unittest.mock import patch
from tests.staging_support import BaseCase
from tests.final_support import candidate,scope_request,signed,promoted
from services.scenario_governance import ScenarioGovernance
from services.saved_simulation_service import SavedSimulationService
from services.staging_settings import StagingError
class ApprovalTests(BaseCase):
    def test_pending_records_do_not_approve_from_file_labels(self):
        _,c=candidate(self);g=ScenarioGovernance(self.repo);r=g.scope_request(c['candidate_id'])
        self.assertEqual(r['status'],'PENDING');self.assertIn('REQUIRES_EXPLICIT_RESOLUTION',r['signoff_conflict'])
        self.assertEqual(g.request(r['request_id'])['recorded_signoff_roles'],[]);self.assertEqual(self.repo.list('approval'),[])
    def test_attestation_source_roles_and_exact_scope_required(self):
        _,c=candidate(self);req=scope_request(self,c);g=ScenarioGovernance(self.repo)
        with self.assertRaises(StagingError):g.record_signoff(self.root/'sources/nonexistent.json')
        owner=signed(self,req,'DATA_OWNER');adviser=signed(self,req,'ADVISER')
        with self.assertRaises(StagingError):g.promote(req['request_id'],adviser['record_id'],owner['record_id'])
        _,c2=candidate(self,self.b);r2=scope_request(self,c2)
        with self.assertRaises(StagingError):g.promote(r2['request_id'],owner['record_id'],adviser['record_id'])
    def test_mocked_promotion_preserves_all_quantities_and_verifies_sources(self):
        out,c,req=promoted(self)
        w=SavedSimulationService(self.repo).validated_workload(out['workload_id'],out['approval_id'])
        self.assertEqual(w['source_quantity'],20.);self.assertEqual(w['admitted_quantity'],6.)
        self.assertEqual(w['references'],self.ref_ids)
        from services.scenario_package import frame
        ledger=frame(self.repo.artifact(w['ledger_artifact']).read_bytes());self.assertEqual(ledger.Regional_Forecast_Qty.sum(),20.)
        record=self.repo.get('recorded_approval',w['signoff_record_ids'][0]);self.repo.artifact(record['source_artifact']).write_text('tamper')
        with self.assertRaises(StagingError):SavedSimulationService(self.repo).validated_workload(out['workload_id'],out['approval_id'])
    def test_hold_or_invalid_real_preflight_cannot_promote(self):
        _,c=candidate(self);g=ScenarioGovernance(self.repo);req=g.scope_request(c['candidate_id']);o=signed(self,req,'DATA_OWNER');a=signed(self,req,'ADVISER')
        with self.assertRaises(StagingError):g.promote(req['request_id'],o['record_id'],a['record_id'])
        self.assertEqual(self.repo.list('workload'),[])
