import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from api.historical_datamart import HistoricalSalesDataMart, historical_datamart
from api.historical_sales import (
    CATEGORY_FIELD,
    DATE_FIELD,
    ELIGIBILITY_FIELD,
    HistoricalEvidenceError,
    PRODUCT_FIELD,
    QUANTITY_FIELD,
    REGION_FIELD,
)
from api.routes.analytics import router
from automation.initialize_sales_datamart import initialize


class AnalyticsDataMartAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sales_directory = self.root / "sales"
        self.sales_directory.mkdir()
        self.database_path = self.root / "analytics.sqlite"
        self.headers = [DATE_FIELD, QUANTITY_FIELD, REGION_FIELD, CATEGORY_FIELD,
                        ELIGIBILITY_FIELD, PRODUCT_FIELD]
        self.rows = {}
        for year in range(2021, 2026):
            self.rows[year] = [
                [date(year, month, 1), str(Decimal(year - 2020) + Decimal(month) / 10),
                 "NCR", "Consumable", True, "P"]
                for month in range(1, 13)
            ]
        self.rows[2021] += [
            [date(2021, 1, 5), "2.25", None, None, True, "Q"],
            [date(2021, 2, 6), "1.75", " ", "", True, "Q"],
        ]
        self.rows[2023].append(
            [date(2023, 3, 7), "0.1", " interco ", "Spareparts", True, "Q"]
        )
        self.rows[2024].append(
            [date(2024, 4, 15), "not-numeric", "NCR", "Consumable", False, None]
        )
        self.rows[2025].append(
            [date(2025, 12, 31), "12.5", "MINDANAO", "ENGINEERING SERVICES", True, "SERVICE"]
        )
        for year in self.rows:
            self.write(year)
        self.engine = create_engine(URL.create("sqlite", database=str(self.database_path)))
        self.history = HistoricalSalesDataMart(self.engine)
        self.rebuild_mart()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[historical_datamart] = lambda: self.history
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.temp.cleanup()

    def write(self, year, rows=None, headers=None):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers or self.headers)
        for row in self.rows[year] if rows is None else rows:
            sheet.append(row)
        workbook.save(self.sales_directory / f"Sales_MODEL_READY_{year}.xlsx")
        workbook.close()

    def rebuild_mart(self):
        with closing(sqlite3.connect(self.database_path, timeout=30)) as connection:
            return initialize(connection, self.sales_directory)

    def get(self, params=None):
        response = self.client.get("/api/analytics", params=params or {})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_default_scope_and_source_coverage_match_existing_contract(self):
        data = self.get()
        self.assertEqual(data["period"], {"from": "2021-01-01", "to": "2025-12-31"})
        self.assertEqual(len(data["monthly"]), 60)
        self.assertEqual(data["quality"]["coveredMonths"], 60)
        self.assertEqual(data["quality"]["expectedMonths"], 60)
        self.assertEqual(data["quality"]["missingMonths"], [])
        self.assertEqual(len(data["sources"]), 5)
        self.assertEqual(
            data["quality"]["recordCount"],
            sum(row[4] is True for rows in self.rows.values() for row in rows),
        )
        self.assertEqual(data["quality"]["sourceRecordCount"], sum(map(len, self.rows.values())))
        self.assertEqual(data["quality"]["excludedRecordCount"], 1)
        self.assertTrue(all(item["status"] == "READY" for item in data["availability"].values()))

    def test_chart_totals_reconcile_and_exception_buckets_are_preserved(self):
        data = self.get()
        expected = {}
        for rows in self.rows.values():
            for row in rows:
                if row[4] is True:
                    month = row[0].strftime("%Y-%m")
                    expected[month] = expected.get(month, Decimal(0)) + Decimal(row[1])
        actual = {row["period"]: Decimal(str(row["sales"])) for row in data["monthly"]}
        self.assertEqual(actual, expected)
        total = sum(expected.values())
        self.assertEqual(Decimal(str(data["quality"]["totalUnits"])), total)
        for key in ("regions", "products"):
            self.assertEqual(sum(Decimal(str(row["units"])) for row in data[key]), total)
            self.assertEqual(sum(row["recordCount"] for row in data[key]), data["quality"]["recordCount"])
        regions = {row["name"]: row for row in data["regions"]}
        categories = {row["name"]: row for row in data["products"]}
        self.assertEqual(regions["Unspecified"]["recordCount"], 2)
        self.assertEqual(regions["INTERCO"]["units"], .1)
        self.assertEqual(categories["Unclassified"]["units"], 4)
        self.assertEqual(data["quality"]["missingRegionRows"], 2)
        self.assertEqual(data["quality"]["intercoRows"], 1)
        self.assertEqual(data["quality"]["unclassifiedCategoryRows"], 2)

    def test_partial_month_date_filter_uses_invoice_date_bounds(self):
        data = self.get({"from": "2025-12-15", "to": "2025-12-31"})
        self.assertEqual(data["monthly"], [{
            "period": "2025-12", "sales": 12.5, "recordCount": 1, "sourceRecordCount": 1,
        }])
        self.assertEqual(data["quality"]["coveredPeriod"], {
            "from": "2025-12-31", "to": "2025-12-31",
        })

    def test_missing_months_are_not_filled_and_remain_provisional(self):
        self.rows[2022] = [row for row in self.rows[2022] if row[0].month != 2]
        self.write(2022)
        self.rebuild_mart()
        data = self.get()
        self.assertEqual(len(data["monthly"]), 59)
        self.assertEqual(data["quality"]["missingMonths"], ["2022-02"])
        self.assertTrue(all(item["status"] == "PROVISIONAL" for item in data["availability"].values()))

    def test_zero_sales_month_requires_observed_coverage(self):
        self.rows[2022][1][4] = False
        self.write(2022)
        self.rebuild_mart()
        data = self.get()
        february = next(row for row in data["monthly"] if row["period"] == "2022-02")
        self.assertEqual(february, {
            "period": "2022-02", "sales": 0, "recordCount": 0, "sourceRecordCount": 1,
        })
        self.assertTrue(any("verified zero eligible units" in note for note in data["quality"]["notes"]))

    def test_dynamic_default_period_includes_new_monthly_data(self):
        from database.sales_datamart import FactRow, insert_facts, register_source
        monthly_fact = FactRow(
            fact_id="monthly:test-2026", source_key="monthly:test", invoice_date="2026-01-10",
            product_id="P2", quantity_base="2.5", region="CEBU", subcategory="Consumable",
            forecast_eligible=1, missing_region=0, interco=0, unclassified_category=0,
        )
        with closing(sqlite3.connect(self.database_path)) as connection:
            insert_facts(connection, [monthly_fact])
            register_source(
                connection, source_key="monthly:test", name="monthly.csv", source_type="monthly_csv",
                sha256="a" * 64, period_from="2026-01-10", period_to="2026-01-10",
                source_record_count=1, eligible_record_count=1,
            )
            connection.commit()
        data = self.get()
        self.assertEqual(data["period"]["to"], "2026-01-10")
        self.assertEqual(data["monthly"][-1], {
            "period": "2026-01", "sales": 2.5, "recordCount": 1, "sourceRecordCount": 1,
        })
        self.assertEqual(len(data["sources"]), 6)

    def test_invalid_or_out_of_range_dates_are_rejected_before_analytics_query(self):
        cases = [
            {"from": "0"}, {"from": "20210101"}, {"to": "2025-02-30"},
            {"from": "2021-13-01"}, {"from": "2024-01-02", "to": "2024-01-01"},
            {"from": "2020-12-31"}, {"to": "2026-01-01"}, {"from": "2021-1-1"},
        ]
        with patch.object(self.history, "get", side_effect=AssertionError("Query should not run")):
            for params in cases:
                response = self.client.get("/api/analytics", params=params)
                self.assertEqual(response.status_code, 400, params)

    def test_reinitialization_is_idempotent_and_replaces_changed_historical_source(self):
        before = self.get()["monthly"][0]["sales"]
        self.rebuild_mart()
        self.assertEqual(self.get()["monthly"][0]["sales"], before)
        self.rows[2021][0][1] = "88.25"
        self.write(2021)
        self.rebuild_mart()
        changed = self.get()
        self.assertEqual(changed["monthly"][0]["sales"], 90.5)
        self.rebuild_mart()
        self.assertEqual(self.get()["monthly"][0]["sales"], 90.5)

    def test_failed_backfill_keeps_last_validated_mart_intact(self):
        before = self.get()
        self.rows[2021][0][1] = "Infinity"
        self.write(2021)
        with self.assertRaises(HistoricalEvidenceError):
            self.rebuild_mart()
        self.assertEqual(self.get(), before)

    def test_api_reads_curated_database_tables_not_workbooks(self):
        with patch("api.historical_sales.load_validated_history", side_effect=AssertionError("Workbook read")):
            data = self.get()
        self.assertEqual(data["availability"]["monthly"]["status"], "READY")
        self.assertIn("Data Mart tables", " ".join(data["quality"]["notes"]))

    def test_uninitialized_database_reports_not_ready(self):
        empty_path = self.root / "empty.sqlite"
        empty_engine = create_engine(URL.create("sqlite", database=str(empty_path)))
        empty_mart = HistoricalSalesDataMart(empty_engine)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[historical_datamart] = lambda: empty_mart
        with TestClient(app) as client:
            response = client.get("/api/analytics")
        empty_engine.dispose()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(section["status"] == "NOT_READY" for section in response.json()["availability"].values()))
        self.assertIn("Data Mart has not been initialized", response.json()["quality"]["notes"][0])


if __name__ == "__main__":
    unittest.main()
