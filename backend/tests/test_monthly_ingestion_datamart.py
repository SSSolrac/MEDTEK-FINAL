import csv
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

from api.historical_datamart import HistoricalSalesDataMart
from api.historical_sales import (
    CATEGORY_FIELD,
    DATE_FIELD,
    ELIGIBILITY_FIELD,
    PRODUCT_FIELD,
    QUANTITY_FIELD,
    REGION_FIELD,
)
from api.routes.analytics import get_analytics
from automation import monthly_ingestion


class MonthlyIngestionDataMartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database_path = self.root / "medtek.sqlite"
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.commit()
        self.incoming = self.root / "incoming"
        self.incoming.mkdir()
        self.sales_directory = self.root / "sales"
        self.sales_directory.mkdir()
        self.fields = [DATE_FIELD, QUANTITY_FIELD, REGION_FIELD, CATEGORY_FIELD,
                       ELIGIBILITY_FIELD, PRODUCT_FIELD]
        for year in range(2021, 2026):
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(self.fields)
            sheet.append([date(year, 1, 15), "10.5", "NCR", "Consumable", True, "P1"])
            workbook.save(self.sales_directory / f"Sales_MODEL_READY_{year}.xlsx")
            workbook.close()
        self.csv_fields = [
            "invoice_id", "Line_No", "invoice_date", "invoice_item_id",
            "invoice_item_quantity_uom_item_base", "region_(sales)", "subcategory",
            "Forecast_Eligible_Flag",
        ]
        self.first_rows = [
            ["INV-1", "1", "2026-01-04", "P2", "3.25", "Central Visayas", "Consumable", "TRUE"],
            ["INV-2", "1", "2026-01-07", "P3", "99", "NCR", "Consumable", "FALSE"],
        ]
        self.first_file = self.incoming / "monthly_jan.csv"
        self.write_csv(self.first_file, self.first_rows)
        self.engine = create_engine(
            URL.create("sqlite", database=str(self.database_path)), poolclass=NullPool
        )
        self.mart = HistoricalSalesDataMart(self.engine)
    def tearDown(self):
        self.engine.dispose()
        self.temp.cleanup()

    def write_csv(self, path, rows):
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(self.csv_fields)
            writer.writerows(rows)

    def ingest(self):
        with patch.object(monthly_ingestion, "DB_PATH", self.database_path), \
             patch.object(monthly_ingestion, "INCOMING", self.incoming), \
             patch.object(monthly_ingestion, "HISTORICAL_SALES", self.sales_directory):
            monthly_ingestion.run()

    def analytics(self):
        return get_analytics(from_date=None, to_date=None, history=self.mart)

    def test_monthly_csv_bootstraps_history_and_reaches_api_marts(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.commit()

        self.ingest()
        result = self.analytics()
        self.assertEqual(result["period"]["to"], "2026-01-07")
        self.assertEqual(result["monthly"][-1], {
            "period": "2026-01", "sales": 3.25, "recordCount": 1, "sourceRecordCount": 2,
        })
        self.assertEqual(result["quality"]["totalUnits"], 55.75)
        self.assertEqual(result["quality"]["recordCount"], 6)
        self.assertEqual(result["quality"]["sourceRecordCount"], 7)
        self.assertEqual(result["quality"]["excludedRecordCount"], 1)
        self.assertEqual(len(result["sources"]), 6)

    def test_repeated_and_overlapping_files_do_not_duplicate_fact_sales(self):
        self.ingest()
        initial_total = self.analytics()["quality"]["totalUnits"]
        self.ingest()
        self.assertEqual(self.analytics()["quality"]["totalUnits"], initial_total)

        overlap = self.incoming / "monthly_overlap.csv"
        second = ["INV-3", "1", "2026-01-11", "P4", "2.75", "NCR", "Consumable", "YES"]
        self.write_csv(overlap, [self.first_rows[0], second])
        self.ingest()
        result = self.analytics()
        self.assertEqual(result["quality"]["totalUnits"], initial_total + 2.75)
        self.assertEqual(result["quality"]["recordCount"], 7)
        self.assertEqual(result["quality"]["sourceRecordCount"], 8)

    def test_invalid_csv_aborts_without_creating_ingestion_tables(self):
        invalid = self.incoming / "invalid.csv"
        self.write_csv(invalid, [["INV-X", "1", "not-a-date", "PX", "1", "NCR", "Consumable", "TRUE"]])
        with self.assertRaisesRegex(ValueError, "invalid invoice_date"):
            self.ingest()
        with closing(sqlite3.connect(self.database_path)) as connection:
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("sales_fact", tables)
        self.assertNotIn("monthly_sales_records", tables)

    def test_earlier_monthly_imports_are_migrated_into_data_mart(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("""CREATE TABLE monthly_sales_records (
                record_hash TEXT PRIMARY KEY, invoice_id TEXT NOT NULL, line_no TEXT NOT NULL,
                invoice_date TEXT NOT NULL, invoice_item_id TEXT NOT NULL,
                quantity_base TEXT NOT NULL, region TEXT, subcategory TEXT,
                forecast_eligible INTEGER NOT NULL, raw_record_json TEXT NOT NULL
            )""")
            connection.execute("""INSERT INTO monthly_sales_records VALUES
                ('legacy-hash', 'OLD-1', '1', '2026-01-03', 'OLD-P', '4',
                 'NCR', 'Consumable', 1, '{}')""")
            connection.commit()

        self.ingest()
        result = self.analytics()
        self.assertEqual(result["quality"]["totalUnits"], 59.75)
        self.assertEqual(result["quality"]["recordCount"], 7)
        self.assertEqual(result["quality"]["sourceRecordCount"], 8)
        with closing(sqlite3.connect(self.database_path)) as connection:
            migrated = connection.execute(
                "SELECT COUNT(*) FROM sales_fact WHERE fact_id='monthly:legacy-hash'"
            ).fetchone()[0]
        self.assertEqual(migrated, 1)


if __name__ == "__main__":
    unittest.main()
