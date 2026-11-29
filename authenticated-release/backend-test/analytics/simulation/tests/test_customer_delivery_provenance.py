"""In-memory/temporary fixtures only: never run preparation or production outputs."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.data_preparation import simulation_input_builder as builder
from analytics.data_preparation.billing_provenance import (
    DOCUMENT_COUNT_COLUMNS, PROVENANCE_COLUMNS,
)
from analytics.simulation import costing
from analytics.simulation.tests import test_costing_2go as two_go_fixtures

billing = importlib.import_module("analytics.data_preparation.3pl_billing_preparation")


def transactions():
    docs = ["Sales Invoice", "Sales Invioce", "Transfer Order",
            "Sales Invoice / Transfer Order", None, "Gatepass"]
    rows = []
    for provider, descriptions in [("A", docs), ("B", ["Tranfer Order"])]:
        for i, doc in enumerate(descriptions):
            rows.append(dict(
                Route_ID=f"MANILA_CEBU_SEA_{provider}",
                Origin_Normalized="MANILA", Destination_Normalized="CEBU",
                Transport_Mode_Normalized="SEA", Logistics_Provider_Normalized=provider,
                Document_Type=doc, Billing_Amount=float((i + 1) * 100),
                Cost_Reference_Use_Flag=True, Shipment_Quantity=10.,
                Actual_Weight=2., Volumetric_Weight_or_CBM=1.,
                Air_Chargeable_Weight_Reference=np.nan,
                Air_Cost_Per_Chargeable_Weight=np.nan, Shipment_Date="2025-01-01",
            ))
    excluded = dict(rows[0], Document_Type="Transfer Order", Billing_Amount=99999.,
                    Cost_Reference_Use_Flag=False)
    return pd.DataFrame([*rows, excluded])


def route_master(reference):
    stock = pd.DataFrame([dict(
        Origin_Hub="MANILA", Destination_Hub="CEBU", Transport_Mode="SEA",
        Logistics_Provider="A", Historical_Shipment_Count=2,
        Typical_Transfer_Cost_Median=800., Typical_Sea_Lead_Time_Days_Median=7.,
    )])
    with TemporaryDirectory() as tmp:
        stock_path, billing_path = Path(tmp) / "stock.csv", Path(tmp) / "billing.csv"
        stock.to_csv(stock_path, index=False)
        reference.to_csv(billing_path, index=False)
        with patch.object(builder, "STOCK_TRANSFER_ROUTE_CSV", stock_path), \
                patch.object(builder, "THREE_PL_ROUTE_CSV", billing_path):
            return builder.build_route_parameter_master()


def delivery_events(mode="SEA", region="VISAYAS"):
    # Two fragments of one demand record plus one different product.
    return pd.DataFrame([dict(
        Event_Type="DELIVERY_COMPLETED", Order_ID=order, Product_ID=product,
        Region=region, Hub_ID="MANILA", Transport_Mode=mode, Quantity=qty,
    ) for order, product, qty in [("O1", "P_NUMERIC", 1.),
                                 ("O1", "P_NUMERIC", 2.), ("O2", "P_BAND", 1.)]])


def proxy(events, routes, flag=False, **kwargs):
    inputs = dict(events=events, route_master=routes, scenario="CENTRALIZED",
                  allow_provisional_proxy=flag, two_go_rates=pd.DataFrame(),
                  two_go_land_map=pd.DataFrame(), shipping_weights=pd.DataFrame(),
                  two_go_port_cluster_map=pd.DataFrame([dict(
                      Project_Location_Alias="CEBU", Broad_Region="VISAYAS")]))
    inputs.update(kwargs)
    return costing._customer_delivery_cost_proxy(**inputs)


class DocumentClassificationTests(unittest.TestCase):
    def test_missing_unknown_case_whitespace_typos_and_combined_documents(self):
        examples = {
            "SALES_ONLY": ["Sales Invoice", "  sales\tINVOICE  ", "Sales Invioce",
                           "Sale Invoice", "Sales Invoices / Issuance Slip", "Sales Order"],
            "TRANSFER_ONLY": ["Transfer Order", "Tranfer Order", "TRANSFER / Issuance Slip"],
            "MIXED_SALES_TRANSFER": ["Sales Invoice and Transfer Order",
                                     "Transfer Order/Sales Invioce/Issuance Slip",
                                     "Transfer Order / Sales Order", "Sale Invoice;TRANSFER ORDER"],
            "OTHER_OR_UNCLASSIFIED": [None, pd.NA, np.nan, "", "  ", "Gate Pass",
                                      "Trust Receipt Agreement", "presales invoice", "invoice"],
        }
        for expected, values in examples.items():
            for value in values:
                with self.subTest(value=value):
                    self.assertEqual(billing.classify_document_type(value), expected)


class RouteEvidenceTests(unittest.TestCase):
    def test_route_counts_reconcile_and_original_statistics_survive(self):
        source = transactions()
        before = source.copy(deep=True)
        result = billing.build_route_cost_reference(source).set_index("Logistics_Provider_Normalized")
        self.assertEqual(result.loc["A", "Historical_Shipment_Count"], 6)
        self.assertEqual(result.loc["A", "Cost_Sample_Count"], 6)
        self.assertEqual(result.loc["A", "Median_3PL_Billing_Amount"], 350.)
        self.assertEqual(result.loc["A", "Mean_3PL_Billing_Amount"], 350.)
        self.assertEqual(result.loc["A", "Min_3PL_Billing_Amount"], 100.)
        self.assertEqual(result.loc["A", "Max_3PL_Billing_Amount"], 600.)
        self.assertEqual(result.loc["A", "Sales_Only_Median_Billing_Amount"], 150.)
        self.assertEqual(result.loc["A", list(DOCUMENT_COUNT_COLUMNS.values())].tolist(), [2, 1, 1, 2])
        self.assertTrue(result[list(DOCUMENT_COUNT_COLUMNS.values())].sum(axis=1)
                        .eq(result.Historical_Shipment_Count).all())
        self.assertTrue(pd.isna(result.loc["B", "Sales_Only_Median_Billing_Amount"]))
        self.assertTrue(result.Customer_Delivery_Evidence_Review_Status.str.startswith("REVIEW_REQUIRED").all())
        assert_frame_equal(source, before)

    def test_sales_only_is_still_review_required(self):
        source = transactions().iloc[:2]
        row = billing.build_route_cost_reference(source).iloc[0]
        self.assertEqual(row.Customer_Delivery_Evidence_Review_Status,
                         "REVIEW_REQUIRED_SALES_DOCUMENTS_ONLY")

    def test_missing_document_column_is_unclassified(self):
        row = billing.build_route_cost_reference(transactions().drop(columns="Document_Type")).iloc[0]
        self.assertEqual(row.Other_Unclassified_Record_Count, row.Historical_Shipment_Count)
        self.assertTrue(pd.isna(row.Sales_Only_Median_Billing_Amount))

    def test_provenance_propagates_through_csv_and_preserves_existing_columns(self):
        reference = billing.build_route_cost_reference(transactions())
        output = route_master(reference)
        delivery = output[output.Movement_Type.eq("DELIVERY_FREIGHT")].reset_index(drop=True)
        for column in PROVENANCE_COLUMNS:
            pd.testing.assert_series_equal(delivery[column], reference[column],
                                           check_names=False, check_dtype=False)
        self.assertEqual(delivery.Typical_Cost.tolist(), [350., 100.])
        self.assertEqual(delivery.Historical_Shipment_Count.tolist(), [6, 1])
        self.assertTrue(delivery.Cost_Ready_Flag.all())
        stock = output[output.Movement_Type.eq("TRANSFER_REPLENISHMENT")].iloc[0]
        self.assertEqual(stock.Typical_Cost, 800.)
        self.assertEqual(stock.Lead_Time_Days, 7.)
        self.assertTrue(pd.isna(stock.Sales_Only_Record_Count))

    def test_legacy_references_keep_prices_and_unknown_provenance(self):
        reference = billing.build_route_cost_reference(transactions()).drop(columns=list(PROVENANCE_COLUMNS))
        delivery = route_master(reference).query("Movement_Type == 'DELIVERY_FREIGHT'")
        self.assertEqual(delivery.Typical_Cost.tolist(), [350., 100.])
        self.assertTrue(delivery.Sales_Only_Record_Count.isna().all())
        self.assertTrue(delivery.Customer_Delivery_Evidence_Review_Status.eq("MISSING_DOCUMENT_PROVENANCE").all())


class CustomerCostSafeguardTests(unittest.TestCase):
    def setUp(self):
        self.routes = route_master(billing.build_route_cost_reference(transactions()))
        self.events = delivery_events()

    def test_both_flag_settings_preserve_proxy_arithmetic_and_never_approve(self):
        for flag in [False, True]:
            with self.subTest(flag=flag):
                strict, diagnostic, status, detail, blockers = proxy(self.events, self.routes, flag)
                self.assertIsNone(strict)
                self.assertAlmostEqual(diagnostic, 2 * (350. * 6 + 100.) / 7)
                self.assertTrue(status.startswith("PROVISIONAL"))
                self.assertIn("Shipment conversion", " ".join(blockers))
                self.assertEqual(detail[0]["Logical_Shipment_Count"], 2)
                self.assertEqual(detail[0]["Event_Count"], 3)
                self.assertEqual(detail[0]["Status"], "PROVISIONAL_MODEL_PROXY")

    def test_reference_audit_retains_provider_categories_and_subset_medians(self):
        detail = proxy(self.events, self.routes)[3][0]
        evidence = json.loads(detail["Historical_Document_Provenance_JSON"])
        self.assertEqual([row["Logistics_Provider"] for row in evidence], ["A", "B"])
        self.assertEqual(evidence[0]["Mixed_Document_Record_Count"], 1)
        self.assertEqual(evidence[0]["Sales_Only_Median_Billing_Amount"], 150.)
        self.assertIsNone(evidence[1]["Sales_Only_Median_Billing_Amount"])
        self.assertEqual(detail["Shipment_Conversion_Status"], "UNVALIDATED_LOGICAL_SHIPMENT_PROXY")

    def test_legacy_cost_consumer_still_quantifies_but_reports_missing_provenance(self):
        legacy = self.routes.drop(columns=list(PROVENANCE_COLUMNS))
        result = proxy(self.events, legacy, True)
        self.assertIsNotNone(result[1])
        self.assertEqual(result[3][0]["Customer_Delivery_Evidence_Review_Status"],
                         "MISSING_OR_INCOMPLETE_DOCUMENT_PROVENANCE")
        self.assertIsNone(result[0])

    def test_missing_reference_has_no_arbitrary_cost(self):
        result = proxy(self.events, self.routes.iloc[:0], True)
        self.assertIsNone(result[0])
        self.assertIsNone(result[1])
        self.assertTrue(result[2].startswith("NOT_READY"))

    def test_missing_sea_mapping_remains_blocked(self):
        result = proxy(self.events, self.routes, True, two_go_port_cluster_map=pd.DataFrame())
        self.assertIsNone(result[0])
        self.assertIsNone(result[1])
        self.assertTrue(result[2].startswith("NOT_READY"))

    def test_2go_fallback_arithmetic_and_weight_diagnostics_survive(self):
        fixture = two_go_fixtures.TwoGoCostingTests()
        fixture.setUp()
        events = delivery_events("LAND", "NCR")
        for flag in [False, True]:
            result = proxy(events, self.routes, flag, two_go_rates=fixture.rates,
                           two_go_land_map=fixture.mapping, shipping_weights=fixture.weights)
            self.assertIsNone(result[0])
            self.assertAlmostEqual(result[1], 2 * 245.28)
            self.assertTrue(result[2].startswith("PROVISIONAL"))
            self.assertTrue(all(row["Shipment_Conversion_Status"] == "UNVALIDATED_LOGICAL_SHIPMENT_PROXY"
                                for row in result[3]))
            self.assertTrue(all(not row["Status"].startswith("READY") for row in result[3]))

    def test_no_delivery_flag_cannot_approve(self):
        events = pd.DataFrame([dict(Event_Type="REPLENISHMENT_RECEIPT")])
        result = proxy(events, self.routes, True)
        self.assertIsNone(result[0])
        self.assertEqual(result[1], 0.)
        self.assertTrue(result[2].startswith("PROVISIONAL"))

    def test_strict_tlc_stays_blocked_even_when_all_other_layers_are_ready(self):
        with patch.object(costing, "_supplier_inbound_cost_status", return_value=(10., "READY", [], [])), \
                patch.object(costing, "_holding_cost", return_value=(10., 100., .1, "READY", [], [])), \
                patch.object(costing, "_facility_cost", return_value=(10., 10., "READY", [], [])):
            for flag in [False, True]:
                result = costing.build_cost_summary(
                    scenario="CENTRALIZED", events=self.events, route_master=self.routes,
                    inventory_snapshot=pd.DataFrame(), product_master=pd.DataFrame(),
                    operating_cost_reference=pd.DataFrame(), assumption_register=pd.DataFrame(),
                    two_go_port_cluster_map=pd.DataFrame([dict(
                        Project_Location_Alias="CEBU", Broad_Region="VISAYAS")]),
                    allow_provisional_customer_transport=flag,
                )
                row = result.summary.iloc[0]
                self.assertEqual(row.TLC_Status, "NOT_READY")
                self.assertTrue(pd.isna(row.Total_Logistics_Cost))
                self.assertFalse(row.Customer_Transport_Model_Approved_Flag)
                self.assertFalse(row.Customer_Transport_Proxy_Approved_Flag)
                self.assertIn("Shipment conversion", row.TLC_Blockers)


if __name__ == "__main__":
    unittest.main()
