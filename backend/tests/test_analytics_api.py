import os
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from api.historical_sales import (
    CATEGORY_FIELD, DATE_FIELD, ELIGIBILITY_FIELD, PRODUCT_FIELD, QUANTITY_FIELD, REGION_FIELD,
    HistoricalSalesCache, historical_cache, historical_response, load_validated_history,
)
from api.routes.analytics import router


class AnalyticsAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.headers = [DATE_FIELD, QUANTITY_FIELD, REGION_FIELD, CATEGORY_FIELD, ELIGIBILITY_FIELD,
                        PRODUCT_FIELD, "Location_Code", "Simulation_Eligible_Flag"]
        self.rows = {}
        for year in range(2021, 2026):
            self.rows[year] = [
                [date(year, month, 1), str(Decimal(year - 2020) + Decimal(month) / 10), "NCR", "Consumable",
                 True, "P", "FULFILLMENT_ONLY", False] for month in range(1, 13)
            ]
        self.rows[2021] += [[date(2021, 1, 5), "2.25", None, None, True, "Q", "Cebu", False],
                            [date(2021, 2, 6), "1.75", " ", "", True, "Q", "Davao", False]]
        self.rows[2023].append([date(2023, 3, 7), "0.1", " interco ", "Spareparts", True, "Q", "Manila", False])
        self.rows[2024].append([date(2024, 4, 15), "not-numeric", "NCR", "Consumable", False, None, "Manila", False])
        self.rows[2025].append([date(2025, 12, 31), "12.5", "MINDANAO", "ENGINEERING SERVICES", True, "SERVICE", "Manila", False])
        for year in self.rows:
            self.write(year)
        self.history = HistoricalSalesCache(self.directory)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[historical_cache] = lambda: self.history
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def write(self, year, headers=None):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers or self.headers)
        for row in self.rows[year]:
            sheet.append(row)
        workbook.save(self.directory / f"Sales_MODEL_READY_{year}.xlsx")
        workbook.close()

    def get(self, params=None):
        response = self.client.get("/api/analytics", params=params or {})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_default_scope_and_source_coverage(self):
        data = self.get()
        self.assertEqual(data["period"], {"from": "2021-01-01", "to": "2025-12-31"})
        self.assertEqual(len(data["monthly"]), 60)
        self.assertEqual(data["quality"]["coveredMonths"], 60)
        self.assertEqual(data["quality"]["expectedMonths"], 60)
        self.assertEqual(data["quality"]["missingMonths"], [])
        self.assertEqual(len(data["sources"]), 5)
        self.assertEqual(data["quality"]["recordCount"], sum(r[4] is True for rows in self.rows.values() for r in rows))
        self.assertEqual(data["quality"]["sourceRecordCount"], sum(map(len, self.rows.values())))
        self.assertEqual(data["quality"]["excludedRecordCount"], 1)
        for source in data["sources"]:
            year = int(source["name"][-9:-5])
            self.assertEqual(source["periodFrom"], date(year, 1, 1).isoformat())
            self.assertEqual(source["eligibleRecordCount"], sum(r[4] is True for r in self.rows[year]))
        self.assertTrue(all(a["status"] == "READY" for a in data["availability"].values()))

    def test_every_month_exactly_reconciles_to_invoice_quantities(self):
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
        for key in ["regions", "products"]:
            self.assertEqual(sum(Decimal(str(row["units"])) for row in data[key]), total)
            self.assertEqual(sum(row["recordCount"] for row in data[key]), data["quality"]["recordCount"])
        self.assertEqual(Decimal(str(data["quality"]["totalUnits"])), total)

    def test_geography_exceptions_and_category_exceptions_are_preserved(self):
        data = self.get()
        regions = {r["name"]: r for r in data["regions"]}
        categories = {r["name"]: r for r in data["products"]}
        self.assertEqual(regions["Unspecified"]["units"], 4)
        self.assertEqual(regions["Unspecified"]["recordCount"], 2)
        self.assertEqual(regions["INTERCO"]["units"], .1)
        self.assertEqual(data["quality"]["missingRegionRows"], 2)
        self.assertEqual(data["quality"]["intercoRows"], 1)
        self.assertEqual(data["quality"]["unclassifiedCategoryRows"], 2)
        self.assertEqual(categories["Unclassified"]["units"], 4)
        self.assertEqual(data["regionField"], REGION_FIELD)
        self.assertNotIn("FULFILLMENT_ONLY", regions)
        self.assertNotIn("Cebu", regions)
        self.assertTrue(any("not a geographic region" in note for note in data["quality"]["notes"]))
        self.assertTrue(any("not redistributed" in note for note in data["quality"]["notes"]))

    def test_all_historical_groups_included_even_when_simulation_flag_false(self):
        data = self.get()
        self.assertGreater(data["quality"]["recordCount"], 0)
        services = next(c for c in data["products"] if c["name"] == "ENGINEERING SERVICES")
        self.assertEqual(services["units"], 12.5)
        self.assertEqual(services["recordCount"], 1)
        self.assertNotIn("Location_Code", data["regionField"])

    def test_late_december_records_stay_in_2025_and_daily_bounds_are_respected(self):
        data = self.get({"from": "2025-12-15", "to": "2025-12-31"})
        self.assertEqual(data["monthly"], [{"period": "2025-12", "sales": 12.5, "recordCount": 1, "sourceRecordCount": 1}])
        self.assertEqual(data["quality"]["coveredPeriod"], {"from": "2025-12-31", "to": "2025-12-31"})
        self.assertEqual(data["quality"]["expectedMonths"], 1)
        self.assertFalse(any(row["period"].startswith("2026") for row in data["monthly"]))

    def test_invalid_reversed_and_unsupported_dates_return_400_before_source_read(self):
        cases = [
            {"from": "0"}, {"from": ""}, {"from": "20210101"}, {"to": "2025-02-30"},
            {"from": "2021-13-01"}, {"from": "0000-01-01"}, {"from": "2024-01-02", "to": "2024-01-01"},
            {"from": "2020-12-31"}, {"to": "2026-01-01"}, {"from": "2021-1-1"},
        ]
        with patch.object(self.history, "get", side_effect=AssertionError("Date validation must run first")):
            for params in cases:
                response = self.client.get("/api/analytics", params=params)
                self.assertEqual(response.status_code, 400, params)
                self.assertIn("detail", response.json())

    def test_missing_months_are_not_filled_or_presented_as_ready(self):
        self.rows[2022] = [r for r in self.rows[2022] if r[0].month != 2]
        self.write(2022)
        data = self.get()
        self.assertEqual(len(data["monthly"]), 59)
        self.assertFalse(any(m["period"] == "2022-02" for m in data["monthly"]))
        self.assertEqual(data["quality"]["missingMonths"], ["2022-02"])
        self.assertTrue(all(a["status"] == "PROVISIONAL" for a in data["availability"].values()))
        self.assertEqual(self.get(), data)

    def test_zero_month_requires_observed_source_coverage_and_verified_eligibility(self):
        self.rows[2022][1][4] = False
        self.write(2022)
        data = self.get()
        month = next(r for r in data["monthly"] if r["period"] == "2022-02")
        self.assertEqual(month, {"period": "2022-02", "sales": 0, "recordCount": 0, "sourceRecordCount": 1})
        self.assertTrue(any("verified zero eligible units" in note for note in data["quality"]["notes"]))

    def test_dates_without_records_return_empty_sections_not_artificial_zero_values(self):
        data = self.get({"from": "2025-01-02", "to": "2025-01-03"})
        self.assertEqual(data["monthly"], [])
        self.assertEqual(data["regions"], [])
        self.assertEqual(data["products"], [])
        self.assertEqual(data["quality"]["recordCount"], 0)
        self.assertTrue(all(a["status"] == "NOT_READY" for a in data["availability"].values()))

    def test_cache_reuse_response_isolation_and_invalidation(self):
        with patch("api.historical_sales.load_validated_history", wraps=load_validated_history) as loader:
            first = self.get()
            first["monthly"][0]["sales"] = -1
            again = self.get()
            self.assertNotEqual(again["monthly"][0]["sales"], -1)
            self.get({"from": "2023-01-01", "to": "2023-12-31"})
            self.assertEqual(loader.call_count, 1)
            self.rows[2021][0][1] = "88.25"
            self.write(2021)
            path = self.directory / "Sales_MODEL_READY_2021.xlsx"
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
            changed = self.get()
            self.assertEqual(loader.call_count, 2)
            self.assertEqual(changed["monthly"][0]["sales"], 90.5)

    def test_failed_loads_are_not_cached_ready_and_recovery_reloads(self):
        self.rows[2021][0][1] = "NaN"
        self.write(2021)
        with patch("api.historical_sales.load_validated_history", wraps=load_validated_history) as loader:
            failed = self.get()
            self.assertEqual(failed["monthly"], [])
            self.assertIsNone(failed["quality"]["totalUnits"])
            self.assertIsNone(failed["quality"]["recordCount"])
            self.assertTrue(all(a["status"] == "NOT_READY" for a in failed["availability"].values()))
            self.assertIsNone(self.history._entry)
            self.get()
            self.assertEqual(loader.call_count, 2)
            self.rows[2021][0][1] = "1.1"
            self.write(2021)
            ready = self.get()
            self.assertEqual(loader.call_count, 3)
            self.assertEqual(ready["availability"]["monthly"]["status"], "READY")

    def test_missing_invalid_or_empty_workbooks_report_unavailable(self):
        path = self.directory / "Sales_MODEL_READY_2023.xlsx"
        original = path.read_bytes()
        path.unlink()
        self.assertEqual(self.get()["availability"]["monthly"]["status"], "NOT_READY")
        path.write_bytes(b"invalid workbook")
        self.assertEqual(self.get()["availability"]["regions"]["status"], "NOT_READY")
        path.write_bytes(original)
        self.write(2023, ["Wrong"] + self.headers[1:])
        self.assertEqual(self.get()["availability"]["products"]["status"], "NOT_READY")
        self.rows[2023] = []
        self.write(2023)
        self.assertEqual(self.get()["availability"]["monthly"]["status"], "NOT_READY")

    def test_sources_changing_during_validation_are_not_published(self):
        def changed_during_read(paths):
            snapshot = load_validated_history(paths)
            self.rows[2021][0][1] = "88.25"
            self.write(2021)
            return snapshot
        with patch("api.historical_sales.load_validated_history", side_effect=changed_during_read):
            data = self.get()
        self.assertIsNone(self.history._entry)
        self.assertIn("changed during validation", data["availability"]["monthly"]["reason"])
        self.assertEqual(data["monthly"], [])

    def test_invalid_eligible_dates_products_quantities_and_flags_fail_validation(self):
        for column, value in [(0, "invalid-date"), (0, date(2026, 1, 4)), (1, "Infinity"), (1, "-1"), (4, "unapproved-flag"), (5, None)]:
            original = self.rows[2021][0][column]
            self.rows[2021][0][column] = value
            self.write(2021)
            data = self.get()
            self.assertEqual(data["availability"]["monthly"]["status"], "NOT_READY", (column, value))
            self.rows[2021][0][column] = original

    def test_endpoint_does_not_access_database_or_modify_workbooks(self):
        import hashlib
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.directory.glob("*.xlsx")}
        with patch("database.database.SessionLocal", side_effect=AssertionError("Analytics must not access database sessions")), \
             patch("database.database.engine.connect", side_effect=AssertionError("Analytics must not access database connections")):
            self.assertEqual(self.get()["availability"]["monthly"]["status"], "READY")
        self.assertEqual(hashes, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.directory.glob("*.xlsx")})

    def assert_original_reader_equivalent(self):
        def original_rows(workbook, required):
            yield from workbook.worksheets[0].iter_rows(values_only=True)

        with patch("api.historical_sales.projected_rows", side_effect=original_rows):
            original = load_validated_history(self.history.source_paths())
        optimized = load_validated_history(self.history.source_paths())
        # Includes exact Decimal values and every invoice-day/region/category cell.
        self.assertEqual(optimized, original)
        for start, end in [(date(2021, 1, 1), date(2025, 12, 31)),
                           (date(2023, 1, 1), date(2023, 12, 31)),
                           (date(2025, 12, 15), date(2025, 12, 31)),
                           (date(2025, 1, 2), date(2025, 1, 3))]:
            self.assertEqual(historical_response(optimized, start, end),
                             historical_response(original, start, end))

    def rewrite_archive(self, year, transform):
        path = self.directory / f"Sales_MODEL_READY_{year}.xlsx"
        with ZipFile(path) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        transform(files)
        with ZipFile(path, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)

    def test_optimized_snapshot_and_all_response_evidence_equal_original_reader(self):
        self.assert_original_reader_equivalent()

    def test_excel_value_encodings_remain_identical_to_original_reader(self):
        from openpyxl.cell.rich_text import CellRichText, TextBlock
        from openpyxl.cell.text import InlineFont
        from openpyxl.utils.datetime import MAC_EPOCH

        path = self.directory / "Sales_MODEL_READY_2021.xlsx"
        workbook = load_workbook(path)
        workbook.epoch = MAC_EPOCH
        sheet = workbook.active
        sheet["B2"] = 0.30000000000000004
        sheet["B3"] = "=1/10"
        sheet["D2"] = CellRichText([TextBlock(InlineFont(b=True), "Con"), "sumable"])
        sheet["F2"] = "商品 α"
        workbook.save(path)
        workbook.close()
        namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

        def encodings(files):
            root = ElementTree.fromstring(files["xl/worksheets/sheet1.xml"])
            cells = {c.get("r"): c for c in root.iter(f"{{{namespace}}}c")}
            cells["B3"].find(f"{{{namespace}}}v").text = "0.1"
            cell = cells["C3"]
            cell.clear()
            cell.attrib.update({"r": "C3", "t": "s"})
            ElementTree.SubElement(cell, f"{{{namespace}}}v").text = "0"
            # Exercise ISO dates as well as styled serial dates in the 1904 epoch.
            cell = cells["A4"]
            cell.set("t", "d")
            cell.find(f"{{{namespace}}}v").text = "2021-03-01T00:00:00"
            for cell in root.find(f"{{{namespace}}}sheetData")[4]:
                cell.attrib.pop("r", None)
            files["xl/worksheets/sheet1.xml"] = ElementTree.tostring(root)
            files["xl/sharedStrings.xml"] = (
                f'<sst xmlns="{namespace}" count="1" uniqueCount="1"><si><t>NCR</t></si></sst>'
            ).encode()
            types = ElementTree.fromstring(files["[Content_Types].xml"])
            ElementTree.SubElement(types, "{http://schemas.openxmlformats.org/package/2006/content-types}Override", {
                "PartName": "/xl/sharedStrings.xml",
                "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml",
            })
            files["[Content_Types].xml"] = ElementTree.tostring(types)

        self.rewrite_archive(2021, encodings)
        self.assert_original_reader_equivalent()

    def test_blank_rows_and_rows_with_only_unrelated_values_keep_original_validation(self):
        self.rows[2021].append([None] * len(self.headers))
        self.write(2021)
        self.assert_original_reader_equivalent()
        self.rows[2021].append([None] * 6 + ["UNRELATED_VALUE", None])
        self.write(2021)
        data = self.get()
        self.assertEqual(data["availability"]["monthly"]["status"], "NOT_READY")
        self.assertIn("invoice date is invalid", data["availability"]["monthly"]["reason"])
        self.assertIsNone(self.history._entry)

    def test_duplicate_headers_still_fail_schema_validation(self):
        self.write(2021, self.headers + [DATE_FIELD])
        data = self.get()
        self.assertEqual(data["availability"]["monthly"]["status"], "NOT_READY")
        self.assertIn("incomplete or ambiguous", data["availability"]["monthly"]["reason"])

    def test_stale_or_corrupt_derived_files_cannot_supply_ready_evidence(self):
        # No disk cache is trusted or used, even if stale/corrupt files exist.
        (self.directory / "analytics-cache.json").write_text('{"availability":{"monthly":{"status":"READY"}}}')
        (self.directory / "monthly.csv").write_text("period,sales\n2021-01,999999999\n")
        self.assert_original_reader_equivalent()
        expected = self.get()
        (self.directory / "analytics-cache.json").write_text("corrupt cache")
        self.assertEqual(self.get(), expected)
        (self.directory / "Sales_MODEL_READY_2021.xlsx").write_bytes(b"corrupt source")
        data = self.get()
        self.assertTrue(all(a["status"] == "NOT_READY" for a in data["availability"].values()))
        self.assertIsNone(data["quality"]["totalUnits"])
        self.assertIsNone(self.history._entry)

    def test_truncated_source_xml_is_not_cached_ready_and_recovers(self):
        self.rewrite_archive(2021, lambda files: files.update({
            "xl/worksheets/sheet1.xml": files["xl/worksheets/sheet1.xml"][:-15],
        }))
        data = self.get()
        self.assertTrue(all(a["status"] == "NOT_READY" for a in data["availability"].values()))
        self.assertIsNone(self.history._entry)
        self.write(2021)
        self.assertEqual(self.get()["availability"]["monthly"]["status"], "READY")


if __name__ == "__main__":
    unittest.main()
