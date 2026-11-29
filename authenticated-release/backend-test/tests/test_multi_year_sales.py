import unittest

import pandas as pd

from app.data_loader import load_multi_year_sales


class MultiYearSalesTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.sales = load_multi_year_sales()

    def test_all_five_historical_years_are_loaded(self):
        self.assertEqual(
            set(self.sales["Source_Year"].unique()),
            {2021, 2022, 2023, 2024, 2025},
        )

    def test_source_file_lineage_matches_source_year(self):
        expected = {
            year: f"Sales_MODEL_READY_{year}.xlsx"
            for year in range(2021, 2026)
        }

        for year, group in self.sales.groupby("Source_Year"):
            self.assertEqual(
                set(group["Source_File"].unique()),
                {expected[int(year)]},
            )

    def test_required_forecasting_columns_exist(self):
        required = {
            "invoice_date",
            "invoice_item_id",
            "invoice_item_quantity_uom_item_base",
            "Forecast_Eligible_Flag",
            "Source_Year",
            "Source_File",
        }

        self.assertTrue(required.issubset(self.sales.columns))

    def test_historical_data_has_no_origin_classification(self):
        self.assertNotIn("Data_Origin", self.sales.columns)

    def test_invoice_dates_match_identified_year(self):
        dates = pd.to_datetime(self.sales["invoice_date"], errors="coerce")

        valid = dates.notna()
        self.assertTrue(
            (
                dates.loc[valid].dt.year
                == self.sales.loc[valid, "Source_Year"]
            ).all()
        )


if __name__ == "__main__":
    unittest.main()
