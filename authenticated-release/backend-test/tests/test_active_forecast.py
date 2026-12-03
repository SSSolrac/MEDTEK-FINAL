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
            Final_Configuration_Used='Seasonal Only',Forecast_Status='READY',Final_Fit_Status='FALLBACK_ES')
            for week,quantity in [('2026-01-04','0.1'),('2026-01-11','0.2')]]
        self.selection=[{'Product_ID':'P1','Selected_Model':'SARIMA'}]

    def test_metadata_keeps_final_fallback_distinct_from_selected_model(self):
        rows,products,weeks,metrics=active.parse_evidence(csv_bytes(self.rows),csv_bytes(self.selection))
        self.assertEqual(products['P1'][0]['Final_Model_Used'],'EXPONENTIAL_SMOOTHING')
        self.assertEqual(metrics['P1']['Selected_Model'],'SARIMA')
        self.assertEqual(weeks,['2026-01-04','2026-01-11'])

    def test_duplicate_and_incomplete_weeks_are_rejected(self):
        with self.assertRaises(ValueError):active.parse_evidence(csv_bytes(self.rows+self.rows[:1]),csv_bytes(self.selection))
        self.rows[1]['Forecast_Week']='2026-01-18'
        with self.assertRaises(ValueError):active.parse_evidence(csv_bytes(self.rows),csv_bytes(self.selection))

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

if __name__=='__main__':unittest.main()
