from tests.staging_support import BaseCase
class ContractTests(BaseCase):
    def test_all_planned_routes_and_mutation_surface(self):
        from api.staging_main import create_app
        app=create_app(self.settings);spec=app.openapi();prefix='/api/staging/v1'
        paths=['/health','/forecast-scenarios','/forecast-scenarios/{package_id}','/forecast-scenarios/{package_id}/forecast-options',
        '/forecast-scenarios/{package_id}/forecasts','/forecast-scenarios/{package_id}/coverage','/forecast-scenarios/{package_id}/assessments',
        '/assessments/{assessment_id}','/workloads/{workload_id}','/simulation-jobs','/simulation-jobs/{job_id}',
        '/forecast-scenarios/{package_id}/simulation-runs','/simulation-runs/{result_id}','/simulation-runs/{result_id}/kpis',
        '/simulation-runs/{result_id}/costs','/simulation-runs/{result_id}/evaluation','/simulation-runs/{result_id}/recommendation',
        '/simulation-runs/{result_id}/assumptions','/comparisons','/artifacts/{artifact_id}']
        for p in paths:self.assertIn(prefix+p,spec['paths'])
        self.assertFalse(any(x in str(spec['paths']) for x in ['/persist','recalculations','/latest']))
        self.assertFalse(any(method in spec['paths'][p] for p in spec['paths'] for method in ['delete','put','patch']))
    def test_openapi_client_rejects_unplanned_request_fields(self):
        with self.client() as c:
            r=c.post('/api/staging/v1/comparisons',json={'left_package_id':self.a,'right_package_id':self.b,'select_official':True})
            self.assertEqual(r.status_code,422)
            r=c.post(f'/api/staging/v1/forecast-scenarios/{self.a}/assessments',json={'source_path':'/etc/passwd'})
            self.assertEqual(r.status_code,422)
