import unittest
from unittest.mock import Mock, patch

import pandas as pd

from analytics.forecasting import portfolio_runner as pr


class PortfolioRunnerInterruptTests(unittest.TestCase):

    def test_interrupt_preserves_outputs_and_propagates_failure(self):
        panel = pd.DataFrame({
            "invoice_item_id": ["TEST-SKU"],
            "invoice_date": [pd.Timestamp("2025-01-05")],
            "weekly_sales_qty": [10.0],
        })

        with (
            patch.object(pr, "LOGGER", Mock()),
            patch.object(pr, "load_multi_year_sales", return_value=pd.DataFrame()),
            patch.object(pr, "create_multi_year_weekly_panel", return_value=panel),
            patch.object(pr, "select_model_for_sku", side_effect=KeyboardInterrupt),
            patch.object(pr, "save_checkpoint") as save_checkpoint,
            patch.object(pr, "save_master_results") as save_master,
            patch.object(pr, "save_summary") as save_summary,
        ):
            with self.assertRaisesRegex(
                ValueError,
                "Portfolio forecasting was interrupted before all selected products completed",
            ):
                pr.run_portfolio_forecasting(resume=False)

            self.assertTrue(save_checkpoint.called)
            self.assertTrue(save_master.called)
            self.assertTrue(save_summary.called)


if __name__ == "__main__":
    unittest.main()
