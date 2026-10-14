import unittest

import pandas as pd

from app.data_loader import load_multi_year_sales
from analytics.forecasting.preprocess import (
    prepare_sales_data,
    create_multi_year_weekly_panel,
)


class WeeklyQuantityValidationTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        sales = load_multi_year_sales()
        cls.prepared = prepare_sales_data(sales)
        cls.panel = create_multi_year_weekly_panel(sales)

    def test_weekly_panel_conserves_eligible_quantity(self):
        first_full_week = pd.Timestamp("2021-01-10")
        last_full_week = pd.Timestamp("2025-12-28")

        prepared = self.prepared.copy()

        prepared["week"] = (
            prepared["invoice_date"]
            .dt.to_period("W-SUN")
            .dt.end_time
            .dt.normalize()
        )

        eligible_window = prepared[
            prepared["week"].between(
                first_full_week,
                last_full_week,
            )
        ]

        transaction_total = (
            eligible_window[
                "invoice_item_quantity_uom_item_base"
            ].sum()
        )

        panel_total = self.panel["weekly_sales_qty"].sum()

        self.assertAlmostEqual(
            float(panel_total),
            float(transaction_total),
            delta=0.0001,
        )


if __name__ == "__main__":
    unittest.main()
