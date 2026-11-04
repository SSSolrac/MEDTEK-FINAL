from tests.staging_support import BaseCase
class ScenarioAPITests(BaseCase):
    def test_catalog_explicit_selection_and_forecast_pagination_totals(self):
        with self.client() as c:
            base='/api/staging/v1';scenarios=c.get(base+'/forecast-scenarios').json();self.assertEqual(len(scenarios),2)
            self.assertTrue(all(x['official_selection_status']=='PENDING' and not x['official'] for x in scenarios))
            for pid,total in [(self.a,20),(self.b,40)]:
                x=c.get(f'{base}/forecast-scenarios/{pid}/forecasts?limit=1').json();self.assertEqual(x['quantity'],total);self.assertEqual(x['count'],4);self.assertEqual(len(x['records']),1)
                self.assertEqual(c.get(f'{base}/forecast-scenarios/{pid}').status_code,200)
                self.assertEqual(c.get(f'{base}/forecast-scenarios/{pid}/forecast-options').status_code,200)
            self.assertEqual(c.get(base+'/forecasts').status_code,404)
    def test_assessment_coverage_lineage_and_regions(self):
        with self.client() as c:
            base='/api/staging/v1';path=f'{base}/forecast-scenarios/{self.a}'
            self.assertIsNone(c.get(path+'/coverage').json()['admitted_quantity'])
            a=c.post(path+'/assessments',json={});self.assertEqual(a.status_code,201,a.text);aid=a.json()['assessment_id']
            self.assertEqual(c.get(base+'/assessments/'+aid).status_code,200)
            coverage=c.get(path+'/coverage',params={'assessment_id':aid}).json();self.assertEqual(coverage['count'],2)
            self.assertEqual(c.get(f'{base}/forecast-scenarios/{self.b}/coverage',params={'assessment_id':aid}).status_code,409)
            self.assertEqual(c.get(path+'/forecasts?region=NCR').status_code,409)
            r=c.get(path+'/forecasts',params={'region':'NCR','assessment_id':aid}).json();self.assertAlmostEqual(r['quantity'],6.)
            self.assertEqual(c.get(base+'/workloads/'+'0'*64).status_code,404)
    def test_invalid_filters_and_unknown_product(self):
        with self.client() as c:
            path=f'/api/staging/v1/forecast-scenarios/{self.a}'
            for q in ['limit=0','offset=-1','period=10000']:self.assertEqual(c.get(path+'/forecasts?'+q).status_code,422)
            x=c.get(path+'/forecasts?product=absent').json();self.assertEqual(x['count'],0)
            self.assertEqual(c.get(path+'/products/P2/model').json()['metrics_status'],'UNAVAILABLE')
