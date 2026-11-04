import pandas as pd
from tests.staging_support import BaseCase
from services.scenario_coverage import assess_products,allocation_ledger
from services.saved_forecast_service import SavedForecastService
from services.staging_settings import StagingError
class ConservationTests(BaseCase):
    def test_all_keys_and_each_quantity_including_unknown_and_interco(self):
        f=SavedForecastService(self.repo).data(self.a);l,res=allocation_ledger(f,self.refs['shares'],assess_products(f,self.refs))
        self.assertLessEqual(res,1e-6);self.assertEqual(len(l.groupby(['Product_ID','Forecast_Week'])),4)
        self.assertIn('UNKNOWN_REGION',set(l.Region));self.assertIn('INTERCO',set(l.Region));self.assertEqual(l.Regional_Forecast_Qty.sum(),20)
        self.assertEqual(l[l.Region.eq('NCR')].Regional_Forecast_Qty.sum(),6)
        self.assertTrue(l.Reason.eq('EXACT_ZERO_QUANTITY').any());self.assertTrue(l.Disposition.eq('HOLD').any())
    def test_dust_retained_and_scenarios_independent(self):
        f=SavedForecastService(self.repo).data(self.a);f.loc[f.Product_ID.eq('P1'),'Forecast_Qty']=1e-10
        l,_=allocation_ledger(f,self.refs['shares'],assess_products(f,self.refs));self.assertTrue(l.Reason.eq('NUMERICAL_DUST_RETAINED').any())
        self.assertGreater(l.Regional_Forecast_Qty.sum(),0)
    def test_bad_shares_never_renormalized(self):
        f=SavedForecastService(self.repo).data(self.a);p=assess_products(f,self.refs)
        for value in [-.1,float('nan'),1.1]:
            sh=self.refs['shares'].copy();sh.loc[0,'Observed_Regional_Share']=value
            with self.assertRaises(StagingError):allocation_ledger(f,sh,p)
    def test_no_reference_retains_one_hundred_percent_unknown(self):
        f=SavedForecastService(self.repo).data(self.a);l,_=allocation_ledger(f,pd.DataFrame(),assess_products(f,{}))
        self.assertEqual(set(l.Region),{'UNKNOWN_REGION'});self.assertEqual(l.Regional_Forecast_Qty.sum(),20)
