import csv
import io
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from api import active_forecast as active

def csv_bytes(rows):
    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    return output.getvalue().encode()

class ActiveForecastTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(Product_ID='P1',Forecast_Week=week,Forecast_Qty=quantity,
            Selected_Model='SARIMA',Final_Model_Used='EXPONENTIAL_SMOOTHING',
            Selected_Configuration='Seasonal Only',Final_Configuration_Used='Seasonal Only',
            Forecast_Status='READY',Final_Fit_Status='FALLBACK_ES',Fallback_Reason='sample',
            Training_Start_Week='2022-01-02',Training_End_Week='2025-12-28',Training_Weeks='208')
            for week,quantity in [('2026-01-04','0.1'),('2026-01-11','0.2')]]
        self.selection=[{'Product_ID':'P1','Selected_Model':'SARIMA','Backtest_Folds':'4',
                         'Selected_Configuration':'Seasonal Only',
                         'Backtest_Observations':'52','SARIMA_Valid_Folds':'4',
                         **{key+'_'+metric:'0' for key in ('Selected','ES','SARIMA')
                            for metric in ('MAE','RMSE','MAPE','Forecast_Bias')}}]
        self.shares={
            'P1': {
                'CENTRAL LUZON': active.Decimal('0.25'),
                'MINDANAO': active.Decimal('0.50'),
            }
        }

    def test_metadata_keeps_final_fallback_distinct_from_selected_model(self):
        rows,products,weeks,metrics=active.parse_evidence(csv_bytes(self.rows),csv_bytes(self.selection))
        self.assertEqual(products['P1'][0]['Final_Model_Used'],'EXPONENTIAL_SMOOTHING')
        self.assertEqual(metrics['P1']['Selected_Model'],'SARIMA')
        self.assertEqual(weeks,['2026-01-04','2026-01-11'])
        counts = active.model_assignment_counts(products)
        self.assertEqual(counts['products'], 1)
        self.assertEqual(counts['selected']['SARIMA'], 1)
        self.assertEqual(counts['final']['EXPONENTIAL_SMOOTHING'], 1)
        self.assertEqual(counts['fallbacks'], 1)

    def test_duplicate_and_incomplete_weeks_are_rejected(self):
        with self.assertRaises(ValueError):active.parse_evidence(csv_bytes(self.rows+self.rows[:1]),csv_bytes(self.selection))
        self.rows[1]['Forecast_Week']='2026-01-18'
        with self.assertRaises(ValueError):active.parse_evidence(csv_bytes(self.rows),csv_bytes(self.selection))

    def test_selected_scores_are_not_replaced_by_fallback_scores(self):
        self.selection[0]['ES_MAE'] = '1'
        active.parse_evidence(csv_bytes(self.rows), csv_bytes(self.selection))
        self.selection[0]['Selected_MAE'] = '1'
        with self.assertRaises(ValueError):
            active.parse_evidence(csv_bytes(self.rows), csv_bytes(self.selection))

    def test_missing_mape_is_distinct_from_zero_and_missing_folds(self):
        for key in ('Selected_MAPE', 'SARIMA_MAPE', 'ES_MAPE'):
            self.selection[0][key] = ''
        active.parse_evidence(csv_bytes(self.rows), csv_bytes(self.selection))
        self.selection[0]['SARIMA_Valid_Folds'] = '3'
        with self.assertRaises(ValueError):
            active.parse_evidence(csv_bytes(self.rows), csv_bytes(self.selection))

    def test_selection_mismatch_is_rejected(self):
        self.selection[0]['Selected_Model']='EXPONENTIAL_SMOOTHING'
        with self.assertRaises(ValueError):active.parse_evidence(csv_bytes(self.rows),csv_bytes(self.selection))

    def test_changed_or_missing_evidence_cannot_fall_back(self):
        with patch.dict(active.os.environ,{'MEDTEK_ACTIVE_FORECAST_PATH':'/missing/forecast.csv'}):
            with self.assertRaises(HTTPException) as error:active.verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',active.FORECAST_SHA256)
        self.assertEqual(error.exception.status_code,503)

    def test_unapproved_selection_fails_closed(self):
        with patch.object(active,'owner_acceptance',return_value={'research_selection':'PENDING'}):
            with self.assertRaises(HTTPException):active.evidence()

    def test_modified_artifact_is_rejected_even_when_file_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'forecast.csv'
            path.write_bytes(csv_bytes(self.rows))
            with patch.dict(active.os.environ,{'MEDTEK_ACTIVE_FORECAST_PATH':str(path)}):
                with self.assertRaises(HTTPException) as error:
                    active.verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',active.FORECAST_SHA256)
            self.assertEqual(error.exception.status_code,503)

    def test_regional_share_parser_excludes_non_geographic_records(self):
        rows = [
            {'Product_ID':'P1','Customer_Region':'CENTRAL LUZON','Observed_Regional_Share':'0.25','Is_Geographic_Region':'True'},
            {'Product_ID':'P1','Customer_Region':'INTERCO','Observed_Regional_Share':'0.75','Is_Geographic_Region':'False'},
        ]
        parsed = active.parse_regional_shares(csv_bytes(rows))
        self.assertEqual(parsed, {'P1': {'CENTRAL LUZON': active.Decimal('0.25')}})

    def test_regional_share_parser_rejects_duplicate_and_overallocated_shares(self):
        duplicate = [
            {'Product_ID':'P1','Customer_Region':'NCR','Observed_Regional_Share':'0.4','Is_Geographic_Region':'True'},
            {'Product_ID':'P1','Customer_Region':'NCR','Observed_Regional_Share':'0.4','Is_Geographic_Region':'True'},
        ]
        with self.assertRaises(ValueError):
            active.parse_regional_shares(csv_bytes(duplicate))
        overallocated = [
            {'Product_ID':'P1','Customer_Region':'NCR','Observed_Regional_Share':'0.8','Is_Geographic_Region':'True'},
            {'Product_ID':'P1','Customer_Region':'MINDANAO','Observed_Regional_Share':'0.4','Is_Geographic_Region':'True'},
        ]
        with self.assertRaises(ValueError):
            active.parse_regional_shares(csv_bytes(overallocated))

    def test_regional_share_parser_allows_only_stored_precision_rounding(self):
        rounded_total = [
            {'Product_ID':'P1','Customer_Region':'NCR','Observed_Regional_Share':'0.50000000000000010','Is_Geographic_Region':'True'},
            {'Product_ID':'P1','Customer_Region':'MINDANAO','Observed_Regional_Share':'0.50000000000000010','Is_Geographic_Region':'True'},
        ]
        self.assertIn('P1', active.parse_regional_shares(csv_bytes(rounded_total)))
        substantive_overallocation = [
            {'Product_ID':'P1','Customer_Region':'NCR','Observed_Regional_Share':'0.500000000000001','Is_Geographic_Region':'True'},
            {'Product_ID':'P1','Customer_Region':'MINDANAO','Observed_Regional_Share':'0.500000000000001','Is_Geographic_Region':'True'},
        ]
        with self.assertRaises(ValueError):
            active.parse_regional_shares(csv_bytes(substantive_overallocation))

    def test_forecast_filters_by_historical_share_without_changing_all_regions(self):
        from starlette.requests import Request
        request = Request({'type':'http','method':'GET','path':'/api/forecasts','headers':[], 'query_string':b''})
        evidence = (
            self.rows,
            {'P1': self.rows},
            ['2026-01-04','2026-01-11'],
            {'P1': self.selection[0]},
            self.shares,
        )
        with patch.object(active, 'evidence', return_value=evidence), patch.object(
            active, 'owner_acceptance',
            return_value={'research_selection':'APPROVED','company_implementation_approval':'NOT_GRANTED'},
        ):
            national = active.forecast(request, '2026', 'All Products', 'All Regions', False, None)
            central = active.forecast(request, '2026', 'All Products', 'CENTRAL LUZON', False, None)
        self.assertAlmostEqual(national['demand'], 0.3)
        self.assertEqual(national['modelAssignmentCounts']['fallbacks'], 1)
        self.assertAlmostEqual(central['demand'], 0.075)
        self.assertEqual(national['series'][0]['forecast'], 0.1)
        self.assertEqual(central['series'][0]['forecast'], 0.025)
        self.assertAlmostEqual(central['regionalAllocation']['coveragePercent'], 75.0)
        self.assertAlmostEqual(central['regionalAllocation']['unallocatedQuantity'], 0.075)
        self.assertEqual(national['filters']['region'], 'All Regions')

    def test_missing_regional_allocation_is_not_reported_as_zero(self):
        from starlette.requests import Request
        request = Request({'type':'http','method':'GET','path':'/api/forecasts','headers':[], 'query_string':b''})
        evidence = (self.rows, {'P1': self.rows}, ['2026-01-04','2026-01-11'],
                    {'P1': self.selection[0]}, self.shares)
        with patch.object(active, 'evidence', return_value=evidence):
            with self.assertRaises(HTTPException) as error:
                active.forecast(request, '2026', 'P1', 'NCR', True, None)
        self.assertEqual(error.exception.status_code, 404)
        self.assertIn('No verified regional allocation', error.exception.detail)

    def test_regional_model_counts_only_include_contributing_products(self):
        from starlette.requests import Request
        request = Request({'type':'http','method':'GET','path':'/api/forecasts','headers':[], 'query_string':b''})
        second = [{**row, 'Product_ID':'P2'} for row in self.rows]
        evidence = (self.rows + second, {'P1':self.rows, 'P2':second},
                    ['2026-01-04','2026-01-11'],
                    {'P1':self.selection[0], 'P2':{**self.selection[0], 'Product_ID':'P2'}}, self.shares)
        with patch.object(active, 'evidence', return_value=evidence), patch.object(
            active, 'owner_acceptance',
            return_value={'research_selection':'APPROVED','company_implementation_approval':'NOT_GRANTED'},
        ):
            national = active.forecast(request, '2026', 'All Products', 'All Regions', False, None)
            regional = active.forecast(request, '2026', 'All Products', 'CENTRAL LUZON', False, None)
        self.assertEqual(national['products'], 2)
        self.assertEqual(regional['products'], 1)
        self.assertEqual(regional['modelAssignmentCounts']['products'], 1)
        self.assertEqual([row['product'] for row in regional['productModels']], ['P1'])
        self.assertEqual([row['Product_ID'] for row in regional['provenance']['modelDetails']], ['P1'])
        self.assertEqual(regional['regionalAllocation']['unallocatedQuantity'], 0.375)

if __name__=='__main__':unittest.main()
