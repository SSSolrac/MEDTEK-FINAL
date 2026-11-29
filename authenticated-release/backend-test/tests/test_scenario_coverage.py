from tests.staging_support import BaseCase
from services.saved_forecast_service import SavedForecastService
from services.scenario_coverage import assess_products
from services.scenario_workload_service import ScenarioWorkloadService
class CoverageTests(BaseCase):
    def test_unit_join_missing_cost_and_master_separate(self):
        p=assess_products(SavedForecastService(self.repo).data(self.a),self.refs)
        self.assertTrue(p[0]['physical_mapping_ready']);self.assertFalse(p[0]['unit_cost_ready']);self.assertIsNone(p[0]['unit_cost'])
        self.assertIn('MASTER_MISSING',p[1]['flow_blockers'])
    def test_duplicate_unit_or_flag_is_not_first_row_selected(self):
        import pandas as pd
        refs=dict(self.refs);m=refs['master'].copy();refs['master']=pd.concat([m,m.assign(Physical_Product_Flag=False)],ignore_index=True)
        p=assess_products(SavedForecastService(self.repo).data(self.a),refs)
        self.assertFalse(p[0]['physical_mapping_ready']);self.assertIn('ID_PHYSICAL_FLAG_CONFLICT',p[0]['flow_blockers'])
    def test_coverage_not_built_null_and_assessed_not_runnable(self):
        service=ScenarioWorkloadService(self.repo);self.assertIsNone(service.coverage(self.a)['admitted_quantity'])
        a=service.assess(self.a);self.assertEqual(a['source_products'],2);self.assertIsNone(a['admitted_quantity']);self.assertEqual(a['status'],'BLOCKED')
        self.assertEqual(self.repo.list('workload'),[])

    def test_injected_builder_never_calls_history_main_or_repairs_values(self):
        from unittest.mock import patch
        from analytics.data_preparation import simulation_input_builder as builder
        f=SavedForecastService(self.repo).data(self.a)
        with patch.object(builder,'main',side_effect=AssertionError('no main')),patch.object(builder,'load_multi_year_sales',side_effect=AssertionError('no histories')):
            products,ledger,residual=builder.assess_saved_forecast(forecast=f,references=self.refs)
            self.assertEqual(len(products),2);self.assertEqual(ledger.Regional_Forecast_Qty.sum(),20)
        f.loc[0,'Forecast_Qty']=-1
        from services.staging_settings import StagingError
        with self.assertRaises(StagingError):builder.assess_saved_forecast(forecast=f,references=self.refs)
