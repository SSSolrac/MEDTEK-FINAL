"""The combined presentation API cannot execute or mutate research/official state."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.staging_support import BaseCase
from api.release_main import create_app

class ResearchReleaseTests(BaseCase):
    def test_original_and_saved_package_contracts_share_one_read_only_server(self):
        with TestClient(create_app(self.settings)) as c:
            health=c.get('/api/staging/v1/health')
            self.assertEqual(health.status_code,200)
            self.assertFalse(health.json()['execution_enabled'])
            self.assertEqual(health.json()['official_selection_status'],'PENDING')
            self.assertEqual(c.get('/api/staging/v1/forecast-scenarios').status_code,200)
            routes=c.get('/openapi.json').json()['paths']
            for path in ['/api/analytics','/api/forecast-options','/api/simulation/capstone/advisory','/api/analytics/revised-scenario']:
                self.assertIn(path,routes)
    def test_every_mutation_is_denied_before_any_numerical_engine(self):
        with patch('services.capstone_simulation.compare',create=True,side_effect=AssertionError('No numerical execution')), TestClient(create_app(self.settings)) as c:
            for method,path in [('POST','/api/simulation/capstone/compare'),('POST','/api/staging/v1/official-selection'),('DELETE','/api/anything'),('PUT','/api/anything')]:
                response=c.request(method,path,json={})
                self.assertEqual(response.status_code,403)
                self.assertEqual(response.json()['detail']['code'],'RELEASE_READ_ONLY')
