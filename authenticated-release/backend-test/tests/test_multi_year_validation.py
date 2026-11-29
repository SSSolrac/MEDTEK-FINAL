import math
import unittest
from pathlib import Path

import pandas as pd

from app.data_loader import load_multi_year_sales


class MultiYearValidationTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.sales = load_multi_year_sales()
        cls.sales_dir = Path("data/model_ready/sales")

    def test_all_annual_workbooks_exist(self):
        expected = {
            f"Sales_MODEL_READY_{year}.xlsx"
            for year in range(2021, 2026)
        }

        actual = {
            path.name
            for path in self.sales_dir.glob("Sales_MODEL_READY_*.xlsx")
        }

        self.assertEqual(actual, expected)

    def test_each_annual_workbook_contains_required_contract_columns(self):
        required = {
            "invoice_date",
            "invoice_item_id",
            "invoice_item_quantity_uom_item_base",
            "Forecast_Eligible_Flag",
            "region_(sales)",
            "subcategory",
            "customer_id",
            "finalCustID",
            "customer_name",
            "Location_Code",
            "territory_(sales_new)",
        }

        for year in range(2021, 2026):
            path = self.sales_dir / f"Sales_MODEL_READY_{year}.xlsx"
            columns = set(pd.read_excel(path, nrows=0).columns)
            self.assertTrue(
                required.issubset(columns),
                msg=f"Missing required columns in {path.name}",
            )

    def test_forecast_eligible_rows_have_valid_core_fields(self):
        eligible = self.sales[
            self.sales["Forecast_Eligible_Flag"].isin([True, 1])
        ].copy()

        self.assertGreater(len(eligible), 0)

        dates = pd.to_datetime(
            eligible["invoice_date"],
            errors="coerce",
        )

        quantities = pd.to_numeric(
            eligible["invoice_item_quantity_uom_item_base"],
            errors="coerce",
        )

        products = (
            eligible["invoice_item_id"]
            .fillna("")
            .astype(str)
            .str.strip()
        )

        self.assertTrue(dates.notna().all())
        self.assertTrue(quantities.notna().all())
        self.assertTrue(quantities.map(math.isfinite).all())
        self.assertTrue((quantities >= 0).all())
        self.assertTrue(products.ne("").all())
        self.assertTrue(
            (
                dates.dt.year
                == eligible["Source_Year"]
            ).all()
        )


if __name__ == "__main__":
    unittest.main()
