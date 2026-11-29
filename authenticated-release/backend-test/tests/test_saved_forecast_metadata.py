from tests.staging_support import BaseCase
from services.saved_forecast_service import SavedForecastService
class MetadataTests(BaseCase):
    def test_fallback_and_unavailable_metrics_not_borrowed(self):
        x=SavedForecastService(self.repo).metadata(self.b,'P2')
        self.assertEqual(x['model']['Final_Model_Used'],'EXPONENTIAL_SMOOTHING');self.assertEqual(x['model']['Fallback_Reason'],'TEST_FALLBACK')
        self.assertIsNone(x['backtest_metrics']);self.assertEqual(x['metrics_status'],'UNAVAILABLE')
    def test_missing_product_and_optional_training(self):
        from services.staging_settings import StagingError
        with self.assertRaises(StagingError):SavedForecastService(self.repo).metadata(self.a,'unknown')
