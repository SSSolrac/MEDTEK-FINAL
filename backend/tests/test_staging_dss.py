from tests.staging_support import BaseCase
from services.staging_result_repository import StagingResultRepository
from services.staging_dss_service import StagingDSSService
class DSSTests(BaseCase):
    def test_seven_weights_and_scores_withheld(self):
        rid=self.completed();s=StagingDSSService(StagingResultRepository(self.repo));e=s.evaluation(rid)
        self.assertEqual(e['evaluation_status'],'NOT_READY');self.assertIsNone(e['centralized_score']);self.assertIsNone(e['decentralized_score'])
        self.assertEqual(sum(x['weight'] for x in e['scoring_rule']['items']),100)
        self.assertEqual(next(x['weight'] for x in e['scoring_rule']['items'] if x['kpi_code']=='RESOURCE_UTILIZATION'),5)
        r=s.recommendation(rid);self.assertIsNone(r['recommended_network']);self.assertNotEqual(r['status'],'READY');self.assertIn('withheld',r['summary'].lower())
    def test_result_reference_mismatch_cannot_be_published(self):
        rid=self.completed();r=self.repo.get('result',rid);r['package_id']=self.b
        with self.assertRaises(ValueError):StagingResultRepository(self.repo).validate(r)
