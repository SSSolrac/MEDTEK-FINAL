from tests.staging_support import BaseCase
class ArtifactAPITests(BaseCase):
    def test_download_registered_bytes_and_unknown_path(self):
        key=self.repo.get('package',self.a)['forecast_artifact']
        with self.client() as c:
            x=c.get('/api/staging/v1/artifacts/'+key);self.assertEqual(x.content,self.repo.artifact(key).read_bytes())
            for value in ['not-a-path','0'*64,'%2Fetc%2Fpasswd']:self.assertEqual(c.get('/api/staging/v1/artifacts/'+value).status_code,404)
    def test_download_tamper_fails(self):
        key=self.repo.get('package',self.a)['forecast_artifact'];p=self.repo.artifact(key);p.write_text('tamper')
        with self.client() as c:self.assertEqual(c.get('/api/staging/v1/artifacts/'+key).status_code,409)
