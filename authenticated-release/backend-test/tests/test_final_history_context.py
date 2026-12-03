import unittest
from datetime import date
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from api.forecast_history import datamart_weekly_history


class FinalHistoryContextTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.db = Session(self.engine)
        self.db.execute(text('CREATE TABLE mart_sales_daily_coverage(invoice_date TEXT, source_record_count INTEGER)'))
        self.db.execute(text('CREATE TABLE mart_sales_daily_by_region_category(invoice_date TEXT, region TEXT, eligible_units TEXT, eligible_record_count INTEGER)'))
        for day, amount in [('2025-01-01','2.5'), ('2025-01-04','1.5'), ('2025-01-05','3'), ('2025-12-31','4')]:
            self.db.execute(text('INSERT INTO mart_sales_daily_coverage VALUES (:d, 2)'), {'d':day})
            self.db.execute(text("INSERT INTO mart_sales_daily_by_region_category VALUES (:d,'NCR',:q,1)"), {'d':day,'q':amount})

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_sunday_start_partial_boundaries_and_gaps(self):
        rows, context = datamart_weekly_history(self.db,date(2026,1,4),'All Regions',7)
        self.assertEqual(len(rows),53)
        self.assertEqual(rows[0],{'period':'2024-12-29','historical':4})
        self.assertEqual(rows[1],{'period':'2025-01-05','historical':3})
        self.assertIsNone(rows[2]['historical'])
        self.assertEqual(rows[-1],{'period':'2025-12-28','historical':4})
        self.assertEqual(context['totalQuantity'],11)
        self.assertEqual(context['sourceRecordCount'],8)
        self.assertEqual(context['eligibleRecordCount'],4)
        self.assertFalse(context['cohortMatched'])
        self.assertIsNone(context['productsWithRecords'])

    def test_invalid_evidence_is_not_partially_aggregated(self):
        self.db.execute(text("UPDATE mart_sales_daily_by_region_category SET eligible_units='NaN' WHERE invoice_date='2025-01-01'"))
        rows, context = datamart_weekly_history(self.db,date(2026,1,4),'All Regions',7)
        self.assertEqual(rows,[])
        self.assertEqual(context['status'],'UNAVAILABLE')

    def test_missing_regional_records_are_not_zero_sales(self):
        rows, context = datamart_weekly_history(self.db,date(2026,1,4),'Unknown region',7)
        self.assertEqual(rows,[])
        self.assertEqual(context['status'],'UNAVAILABLE')

if __name__ == '__main__':
    unittest.main()
