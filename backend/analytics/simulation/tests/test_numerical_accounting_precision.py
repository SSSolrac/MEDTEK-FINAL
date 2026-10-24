"""Regression cases for representable movement and linked FIFO replay.

All values are test-only. Never override model evidence, KPI metrics or source data.
"""
from __future__ import annotations

import math
import unittest

from analytics.simulation.direct_supplier_hub_engine import (
    DirectHubInputError, _checked_balance_change,
)
from analytics.simulation.direct_supplier_hub_terminal import (
    adapt_terminal, capture_opening,
)
from analytics.simulation.engine import MedTekSimulation
from analytics.simulation.tests.test_engine import demand, mapping, policy


class NumericalAccountingPrecisionTests(unittest.TestCase):
    def _legacy_backorder_run(self):
        model = MedTekSimulation(
            scenario='CENTRALIZED',
            demand=demand([
                dict(Product_ID='P1', Region='NCR', Forecast_Week='2026-01-05',
                     Regional_Forecast_Qty=12., Simulation_Eligible_Flag=True),
                dict(Product_ID='P1', Region='NCR', Forecast_Week='2026-03-16',
                     Regional_Forecast_Qty=12., Simulation_Eligible_Flag=True),
            ]),
            inventory_policy=policy(initial=5, s=5, S=20, lead=60),
            hub_region_map=mapping(),
        )
        opening = capture_opening(model)
        model.run()
        return model, opening

    def test_represented_tiny_supplier_movement_is_not_rejected_due_to_cancellation(self):
        before, delta = 1234., 6.4782e-10
        after = _checked_balance_change(before, delta)
        self.assertNotEqual(before, after)
        self.assertLessEqual(abs((after-before)-delta),
                             2*max(math.ulp(before), math.ulp(after)))

    def test_movements_that_disappear_or_go_negative_remain_blocked(self):
        with self.assertRaisesRegex(DirectHubInputError, 'QUANTITY_CHANGE_UNREPRESENTABLE'):
            _checked_balance_change(1e20, 5e-10)
        with self.assertRaisesRegex(DirectHubInputError, 'NEGATIVE_PHYSICAL_BALANCE'):
            _checked_balance_change(0., -5e-10)

    def test_unmodified_customer_fifo_and_terminal_reconcile(self):
        model, opening = self._legacy_backorder_run()
        self.assertEqual(
            adapt_terminal(model, opening, observed_day=float(model.env.now),
                           boundary='INCLUSIVE').status,
            'RECONCILED_ISOLATED_ACCOUNTING_ONLY',
        )

    def test_one_ulp_fifo_log_rounding_is_not_an_unlinked_customer(self):
        model, opening = self._legacy_backorder_run()
        recovery = next(row for row in model.logger.rows
                        if row['Event_Type'] == 'BACKORDER_FULFILLMENT')
        recovery['Quantity'] = math.nextafter(recovery['Quantity'], math.inf)
        # This is a test-only IEEE-754 representation difference; the engine's
        # customer queue and every physical delivery are unchanged.
        self.assertEqual(
            adapt_terminal(model, opening, observed_day=float(model.env.now),
                           boundary='INCLUSIVE').status,
            'RECONCILED_ISOLATED_ACCOUNTING_ONLY',
        )

    def test_genuinely_unlinked_positive_fifo_quantity_still_fails(self):
        model, opening = self._legacy_backorder_run()
        recovery = next(row for row in model.logger.rows
                        if row['Event_Type'] == 'BACKORDER_FULFILLMENT')
        recovery['Quantity'] += 0.01
        with self.assertRaisesRegex(DirectHubInputError, 'ADAPTER_UNLINKED_RECOVERY'):
            adapt_terminal(model, opening, observed_day=float(model.env.now),
                           boundary='INCLUSIVE')


if __name__ == '__main__':
    unittest.main()
