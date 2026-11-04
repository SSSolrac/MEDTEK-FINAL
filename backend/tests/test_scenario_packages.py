import pandas as pd,json
from tests.staging_support import BaseCase,forecast_bytes
from services.scenario_package import validate_forecast,register
from services.staging_settings import StagingError
class PackageTests(BaseCase):
    def test_synthetic_calendar_keys_and_known_zero(self):
        f,s=validate_forecast(forecast_bytes(),2,2);self.assertEqual(s['weekly_records'],4);self.assertTrue(f.Forecast_Qty.eq(0).any())
    def test_bad_calendar_duplicate_negative_nonfinite_and_id(self):
        for col,val in [('Forecast_Week','2026-01-05'),('Forecast_Qty',-1),('Forecast_Qty',float('inf')),('Product_ID',' P1')]:
            f=pd.read_csv(__import__('io').BytesIO(forecast_bytes()));f.loc[0,col]=val
            with self.assertRaises(StagingError):validate_forecast(f.to_csv(index=False).encode(),2,2)
        f=pd.read_csv(__import__('io').BytesIO(forecast_bytes()));f.loc[1]=f.loc[0]
        with self.assertRaises(StagingError):validate_forecast(f.to_csv(index=False).encode(),2,2)
    def test_immutable_idempotent_and_tamper(self):
        b=self.repo.get('package',self.a);self.assertEqual(self.repo.put('package',b),self.a)
        p=self.repo.artifact(b['forecast_artifact']);p.write_bytes(p.read_bytes()+b'\n')
        with self.assertRaises(StagingError):self.repo.artifact(b['forecast_artifact'])
    def test_registration_rejects_wrong_hash_and_b_selection(self):
        p=self.root/'sources/f.csv';p.write_bytes(forecast_bytes())
        with self.assertRaises(StagingError):register(self.repo,'A',p)
    def test_unknown_scenario_and_source_allowlist(self):
        with self.assertRaises(StagingError):register(self.repo,'C',self.root/'sources/no.csv')
        with self.assertRaises(StagingError):self.settings.source('/etc/passwd')
