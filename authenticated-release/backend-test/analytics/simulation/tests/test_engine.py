from __future__ import annotations

import unittest

import pandas as pd

from analytics.simulation.engine import MedTekSimulation, SimulationInputError
from analytics.simulation.runner import demand_workload_hash


def demand(rows=None):
    if rows is None:
        rows = [
            {
                "Product_ID": "P1",
                "Region": "NCR",
                "Forecast_Week": "2026-01-05",
                "Regional_Forecast_Qty": 12.0,
                "Simulation_Eligible_Flag": True,
            }
        ]
    return pd.DataFrame(rows)


def policy(initial=5.0, s=5.0, S=20.0, lead=2.0):
    return pd.DataFrame([
        {
            "Scenario": "CENTRALIZED",
            "Product_ID": "P1",
            "Hub_ID": "MANILA",
            "Replenishment_Lead_Time_Days": lead,
            "Lead_Time_Source": "CLIENT_APPROVED_SUPPLIER_ROUTE",
            "Reorder_Point_s": s,
            "Order_Up_To_S": S,
            "Initial_Inventory": initial,
            "Policy_Ready_Flag": True,
        },
        {
            "Scenario": "DECENTRALIZED",
            "Product_ID": "P1",
            "Hub_ID": "MANILA",
            "Replenishment_Lead_Time_Days": lead,
            "Lead_Time_Source": "CLIENT_APPROVED_SUPPLIER_ROUTE",
            "Reorder_Point_s": s,
            "Order_Up_To_S": S,
            "Initial_Inventory": initial,
            "Policy_Ready_Flag": True,
        },
    ])


def mapping():
    return pd.DataFrame([
        {
            "Scenario": "DECENTRALIZED",
            "Region": "NCR",
            "Primary_Hub": "MANILA",
            "Active_Flag": True,
            "Mapping_Status": "APPROVED",
        }
    ])


class EngineTests(unittest.TestCase):
    def test_same_demand_fingerprint_is_scenario_independent(self):
        d = demand()
        self.assertEqual(demand_workload_hash(d), demand_workload_hash(d.copy()))

    def test_centralized_routes_every_region_to_manila(self):
        d = demand([
            {
                "Product_ID": "P1",
                "Region": "MINDANAO",
                "Forecast_Week": "2026-01-05",
                "Regional_Forecast_Qty": 1,
                "Simulation_Eligible_Flag": True,
            }
        ])
        sim = MedTekSimulation(
            scenario="CENTRALIZED",
            demand=d,
            inventory_policy=policy(initial=20),
            hub_region_map=mapping(),
        )
        self.assertEqual(sim.resolve_fulfillment_hub("MINDANAO"), "MANILA")

    def test_stockout_is_not_erased_after_replenishment(self):
        sim = MedTekSimulation(
            scenario="CENTRALIZED",
            # Upstream receipts follow the forecast plan after day 60, not a
            # reactive (s,S) PO within this fixture's former seven-day horizon.
            demand=demand([
                dict(Product_ID='P1', Region='NCR', Forecast_Week='2026-01-05', Regional_Forecast_Qty=12., Simulation_Eligible_Flag=True),
                dict(Product_ID='P1', Region='NCR', Forecast_Week='2026-03-16', Regional_Forecast_Qty=12., Simulation_Eligible_Flag=True),
            ]),
            inventory_policy=policy(initial=5, s=5, S=20, lead=60),
            hub_region_map=mapping(),
        )
        events, snapshot = sim.run()
        initial_stockouts = events[events["Event_Type"].eq("STOCKOUT") & events["Simulation_Day"].eq(0)]
        self.assertEqual(len(initial_stockouts), 1)
        self.assertEqual(float(initial_stockouts.iloc[0]["Unfulfilled_Qty"]), 7.)
        self.assertGreaterEqual(int(events["Event_Type"].eq("BACKORDER_FULFILLMENT").sum()), 1)
        self.assertTrue((snapshot["Final_On_Hand"] >= 0).all())
        self.assertTrue((snapshot["Final_On_Order"] >= 0).all())
        self.assertTrue((snapshot["Final_Backorders"] >= 0).all())

    def test_decentralized_rejects_stock_transfer_as_supplier_lead_time(self):
        p = policy()
        p.loc[p["Scenario"].eq("DECENTRALIZED"), "Lead_Time_Source"] = "STOCK_TRANSFER_HISTORY"
        with self.assertRaises(SimulationInputError):
            MedTekSimulation(
                scenario="DECENTRALIZED",
                demand=demand(),
                inventory_policy=p,
                hub_region_map=mapping(),
            )

    def test_negative_forecast_qty_is_blocked(self):
        d = demand()
        d.loc[0, "Regional_Forecast_Qty"] = -1
        with self.assertRaises(SimulationInputError):
            MedTekSimulation(
                scenario="CENTRALIZED",
                demand=d,
                inventory_policy=policy(),
                hub_region_map=mapping(),
            )


if __name__ == "__main__":
    unittest.main()
