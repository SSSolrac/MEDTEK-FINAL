from tests.staging_support import BaseCase
from services.scenario_comparison import ScenarioComparison,delta
class ComparisonTests(BaseCase):
    def test_forecast_deltas_missing_results_and_zero_reference(self):
        with self.client() as c:
            r=c.post('/api/staging/v1/comparisons',json={'left_package_id':self.a,'right_package_id':self.b});self.assertEqual(r.status_code,200,r.text)
            x=r.json();self.assertEqual(x['forecast']['difference'],20);self.assertEqual(x['logistics']['status'],'UNAVAILABLE');self.assertIsNone(x['logistics']['networks']);self.assertEqual(x['official_selection_status'],'PENDING')
        self.assertIsNone(delta(0,1)['percent']);self.assertIsNone(delta(None,1)['difference'])
    def test_matched_result_scope_missing_metric_delta_null(self):
        left=self.completed(self.a);right=self.completed(self.b)
        x=ScenarioComparison(self.repo).compare(self.a,self.b,left,right)
        self.assertEqual(x['logistics']['status'],'COMPATIBLE_RESULT_SCOPE')
        k=x['logistics']['networks'][0]['kpis'];self.assertIsNone(next(x['difference'] for x in k if x['code']=='TOTAL_LOGISTICS_COST'))
    def test_wrong_scenario_result_rejected(self):
        rid=self.completed(self.a)
        with self.assertRaises(ValueError):ScenarioComparison(self.repo).compare(self.a,self.b,None,rid)

    def test_incompatible_scope_has_no_numerical_comparison(self):
        left=self.completed(self.a);right=self.completed(self.b)
        body=self.repo.get('result',right);body['policy_version']='DIFFERENT_POLICY';changed=self.repo.put('result',body)
        x=ScenarioComparison(self.repo).compare(self.a,self.b,left,changed)
        self.assertEqual(x['logistics']['status'],'UNAVAILABLE');self.assertIn('policy_version',x['logistics']['confounders']);self.assertIsNone(x['logistics']['networks'])
