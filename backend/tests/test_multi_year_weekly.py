import unittest

import pandas as pd

from app.data_loader import load_multi_year_sales
from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel,
    create_product_history_summary,
)


class MultiYearWeeklyTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        sales = load_multi_year_sales()
        cls.panel = create_multi_year_weekly_panel(sales)
        cls.summary = create_product_history_summary(cls.panel)

    def test_weekly_panel_is_not_empty(self):
        self.assertFalse(self.panel.empty)
        self.assertGreater(
            self.panel["invoice_item_id"].nunique(),
            0,
        )

    def test_weekly_panel_uses_complete_training_window(self):
        dates = pd.to_datetime(self.panel["invoice_date"])

        self.assertEqual(
            dates.min(),
            pd.Timestamp("2021-01-10"),
        )
        self.assertEqual(
            dates.max(),
            pd.Timestamp("2025-12-28"),
        )

    def test_weekly_panel_has_expected_fields(self):
        required = {
            "invoice_item_id",
            "invoice_date",
            "weekly_sales_qty",
        }

        self.assertTrue(required.issubset(self.panel.columns))

    def test_product_history_is_bounded_by_training_window(self):
        self.assertFalse(self.summary.empty)
        self.assertTrue((self.summary["Total_Weeks"] > 0).all())
        self.assertTrue((self.summary["Total_Weeks"] <= 260).all())
        self.assertTrue(
            (
                self.summary["Active_Weeks"]
                <= self.summary["Total_Weeks"]
            ).all()
        )
        self.assertTrue(
            (
                self.summary["Zero_Sales_Weeks"]
                <= self.summary["Total_Weeks"]
            ).all()
        )


if __name__ == "__main__":
    unittest.main()
