import json
from pathlib import Path
from unittest.mock import patch
from tests.staging_support import BaseCase
from services.scenario_policy_contract import ScenarioPolicyContract,CONFIG
from services.staging_settings import StagingError
class FixedPolicyTests(BaseCase):
    def test_freeze_idempotent_sources_and_pending_signoff(self):
        svc=ScenarioPolicyContract(self.repo);before=self.repo.get('package',self.a)
        p=svc.create(self.a);again=svc.create(self.a)
        self.assertEqual(p['policy_id'],again['policy_id']);self.assertEqual(p['references'],self.ref_ids)
        self.assertEqual(p['status'],'PENDING_APPROVAL');self.assertFalse(p['recalculation_performed'])
        self.assertIn('NO_ABSENT_WEEK_ZERO_FILL',p['interpretation']['statistic_basis'])
        self.assertIn('NOT_OBSERVED_STOCK',p['interpretation']['initial_stock_basis'])
        self.assertEqual(self.repo.get('package',self.a),before)
    def test_new_interpretation_requires_revision_parent(self):
        svc=ScenarioPolicyContract(self.repo);p=svc.create(self.a)
        cfg=json.loads(CONFIG.read_text());cfg['rule_version']='TEST_NEXT_REVISION'
        local=self.root/'sources/policy.json';local.write_text(json.dumps(cfg))
        with patch('services.scenario_policy_contract.CONFIG',local):
            with self.assertRaises(StagingError):svc.create(self.a)
            with self.assertRaises(StagingError):svc.create(self.a,revision=2)
            new=svc.create(self.a,revision=2,parent_policy_id=p['policy_id'])
        self.assertNotEqual(new['policy_id'],p['policy_id']);self.assertEqual(svc.get(p['policy_id'])['policy_version'],'EXISTING_MEDTEK_RULES_V1')
    def test_no_refresh_or_cross_scenario_parent(self):
        svc=ScenarioPolicyContract(self.repo);p=svc.create(self.a)
        with self.assertRaises(StagingError):svc.create(self.a,mode='REFRESH_FROM_HISTORY')
        with self.assertRaises(StagingError):svc.create(self.b,revision=2,parent_policy_id=p['policy_id'])
