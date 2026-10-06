from __future__ import annotations

import unittest

import pandas as pd

from analytics.simulation.costing import (
    _two_go_land_delivery_fallback,
    _two_go_weight_charge,
)


class TwoGoCostingTests(unittest.TestCase):
    def setUp(self):
        self.rates = pd.DataFrame([
            {
                "Rate_Card": "LAND_AIR_WEIGHT",
                "Rate_Group": "INTRA",
                "Weight_Threshold_KG": 5.0,
                "Base_Rate_First_Threshold_PHP": 219.0,
                "Excess_Rate_Per_KG_PHP": 63.0,
                "VAT_Rate": 0.12,
                "Rate_Ready_Flag": True,
            },
            {
                "Rate_Card": "LAND_AIR_WEIGHT",
                "Rate_Group": "LUZON",
                "Weight_Threshold_KG": 5.0,
                "Base_Rate_First_Threshold_PHP": 216.0,
                "Excess_Rate_Per_KG_PHP": 72.0,
                "VAT_Rate": 0.12,
                "Rate_Ready_Flag": True,
            },
        ])

        # Same Manila/NCR pair appears in both scenarios on purpose. The
        # scenario filter must prevent a many-to-many merge / double count.
        self.mapping = pd.DataFrame([
            {
                "Scenario": "CENTRALIZED",
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Rate_Group": "INTRA",
                "Mapping_Ready_Flag": True,
            },
            {
                "Scenario": "DECENTRALIZED",
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Rate_Group": "INTRA",
                "Mapping_Ready_Flag": True,
            },
            {
                "Scenario": "CENTRALIZED",
                "Hub_ID": "MANILA",
                "Region": "CENTRAL LUZON",
                "Rate_Group": "LUZON",
                "Mapping_Ready_Flag": True,
            },
        ])

        self.weights = pd.DataFrame([
            {
                "Product_ID": "P_NUMERIC",
                "Shipping_Weight_KG": 1.0,
                "2GO_Weight_Band_Status": None,
            },
            {
                "Product_ID": "P_BAND",
                "Shipping_Weight_KG": None,
                "2GO_Weight_Band_Status": "FIRST_5KG_BAND_ONLY",
            },
            {
                "Product_ID": "P_UNKNOWN",
                "Shipping_Weight_KG": None,
                "2GO_Weight_Band_Status": None,
            },
        ])

    def test_weight_charge_matches_workbook_structure(self):
        intra = self.rates[self.rates["Rate_Group"].eq("INTRA")].iloc[0]
        luzon = self.rates[self.rates["Rate_Group"].eq("LUZON")].iloc[0]

        self.assertAlmostEqual(
            _two_go_weight_charge(shipment_weight_kg=3.0, rate_row=intra),
            245.28,
            places=2,
        )
        self.assertAlmostEqual(
            _two_go_weight_charge(shipment_weight_kg=5.0, rate_row=intra),
            245.28,
            places=2,
        )
        self.assertAlmostEqual(
            _two_go_weight_charge(shipment_weight_kg=6.0, rate_row=intra),
            315.84,
            places=2,
        )
        self.assertAlmostEqual(
            _two_go_weight_charge(shipment_weight_kg=10.0, rate_row=luzon),
            645.12,
            places=2,
        )

    def test_scenario_specific_mapping_does_not_duplicate_events(self):
        events = pd.DataFrame([
            {
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Product_ID": "P_NUMERIC",
                "Quantity": 2.0,
            }
        ])

        total, detail, blockers = _two_go_land_delivery_fallback(
            deliveries=events,
            scenario="CENTRALIZED",
            two_go_rates=self.rates,
            two_go_land_map=self.mapping,
            shipping_weights=self.weights,
        )

        self.assertEqual(blockers, [])
        self.assertAlmostEqual(float(total), 245.28, places=2)
        self.assertEqual(sum(row["Event_Count"] for row in detail), 1)

    def test_numeric_band_and_residual_weight_statuses_are_traceable(self):
        events = pd.DataFrame([
            {
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Product_ID": "P_NUMERIC",
                "Quantity": 6.0,
            },
            {
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Product_ID": "P_BAND",
                "Quantity": 1.0,
            },
            {
                "Hub_ID": "MANILA",
                "Region": "NCR",
                "Product_ID": "P_UNKNOWN",
                "Quantity": 1.0,
            },
        ])

        total, detail, blockers = _two_go_land_delivery_fallback(
            deliveries=events,
            scenario="CENTRALIZED",
            two_go_rates=self.rates,
            two_go_land_map=self.mapping,
            shipping_weights=self.weights,
        )

        self.assertEqual(blockers, [])
        self.assertAlmostEqual(float(total), 315.84 + 245.28 + 245.28, places=2)

        statuses = {row["Product_ID"]: row for row in detail}
        self.assertEqual(statuses["P_NUMERIC"]["Status"], "READY_2GO_FALLBACK")
        self.assertAlmostEqual(statuses["P_NUMERIC"]["Shipment_Weight_KG"], 6.0)

        self.assertEqual(statuses["P_BAND"]["Weight_Status"], "READY_FIRST_5KG_BAND")
        self.assertTrue(pd.isna(statuses["P_BAND"]["Shipment_Weight_KG"]))

        self.assertEqual(
            statuses["P_UNKNOWN"]["Status"],
            "PROVISIONAL_2GO_BASE_RATE_WEIGHT_UNRESOLVED",
        )
        self.assertTrue(pd.isna(statuses["P_UNKNOWN"]["Shipment_Weight_KG"]))


if __name__ == "__main__":
    unittest.main()
