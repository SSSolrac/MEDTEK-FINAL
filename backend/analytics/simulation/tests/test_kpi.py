from __future__ import annotations

import unittest

import pandas as pd

from analytics.simulation.kpi import build_kpi_summary


class KPITests(unittest.TestCase):
    def setUp(self):
        # Logical demand identity and hub allocation are required by the
        # corrected KPI contract; raw event rows alone are not orders.
        self.events = pd.DataFrame([
            {
                "Event_Type": "DEMAND_ARRIVAL",
                "Requested_Qty": 10,
                "Fulfilled_Qty": None,
            },
            {
                "Event_Type": "FULFILLMENT",
                "Requested_Qty": 10,
                "Fulfilled_Qty": 6,
            },
            {
                "Event_Type": "STOCKOUT",
                "Requested_Qty": 10,
                "Fulfilled_Qty": 6,
            },
            {
                "Event_Type": "BACKORDER_FULFILLMENT",
                "Requested_Qty": None,
                "Fulfilled_Qty": 4,
            },
        ])

        self.events['Simulation_Day'] = 0.
        self.events['Product_ID'] = 'P1'
        self.events['Region'] = 'NCR'
        self.events['Hub_ID'] = 'MANILA'
        self.events['Order_ID'] = 'ORDER_1'

    def test_order_fulfillment_is_immediate_fill_rate(self):
        out = build_kpi_summary(self.events, scenario="CENTRALIZED")
        row = out[out["KPI"].eq("Order Fulfillment Rate")].iloc[0]
        self.assertEqual(row["Status"], "READY")
        self.assertAlmostEqual(float(row["Value"]), 60.0)

    def test_stockout_remains_counted_after_backorder_fulfillment(self):
        out = build_kpi_summary(self.events, scenario="CENTRALIZED")
        row = out[out["KPI"].eq("Stockout Occurrence")].iloc[0]
        self.assertEqual(float(row["Value"]), 1.0)

    def test_product_availability_is_inventory_state_time(self):
        # Availability is a quantity-time measure, not a full-fill-at-demand flag.
        snapshot = pd.DataFrame([dict(Available_Duration_Days=7., Availability_Tracked_Days=10., Required_Policy_Flag=True)])
        out = build_kpi_summary(self.events, scenario="CENTRALIZED", inventory_snapshot=snapshot)
        row = out[out["KPI"].eq("Product Availability")].iloc[0]
        self.assertEqual(row['Status'], 'READY')
        self.assertAlmostEqual(float(row["Value"]), 70.)

    def test_unsupported_kpis_are_not_fabricated(self):
        # An identified undelivered order legitimately has OTIF=0; without
        # order identity, lead time/OTIF must instead remain unavailable.
        out = build_kpi_summary(self.events.drop(columns='Order_ID'), scenario="CENTRALIZED")
        not_ready = set(out.loc[out["Status"].eq("NOT_READY"), "KPI"])
        self.assertIn("Total Logistics Cost", not_ready)
        self.assertIn("Lead Time", not_ready)
        self.assertIn("Delivery Service Level / OTIF", not_ready)
        self.assertIn("Resource Utilization", not_ready)


if __name__ == "__main__":
    unittest.main()
