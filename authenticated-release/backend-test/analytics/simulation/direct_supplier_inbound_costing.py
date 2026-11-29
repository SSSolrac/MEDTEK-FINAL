"""Isolated, evidence-bound supplier shipment costing; never strict TLC.

Supported arithmetic is deliberately limited to approved PHP flat-per-shipment
rules. Weight/tier/percentage/FX calculations are blocked, not approximated.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from analytics.simulation.direct_supplier_hub_contract import (
    BOUNDARIES, SCENARIO_ID, TOPOLOGY, _ids, _text, validate_direct_supplier_hub_contract,
)
from analytics.simulation.direct_supplier_hub_engine import (
    DirectHubInputError, _equal, _keys, _quantity, _require, _schema, _sum_finite,
)
from analytics.simulation.validation import ValidationCheck

SHIPMENT_COLUMNS = ("Shipment_ID", "Lane_ID", "Supplier_ID", "Supplier_Origin_ID", "Receiving_Hub",
                    "Transport_Mode", "Receipt_Day", "Freight_Charge_Reference", "Manifest_Evidence_Source",
                    "Approval_Status", "Approval_Reference", "Approved_By")
MANIFEST_COLUMNS = ("Shipment_ID", "Supplier_Order_ID", "Quantity")
RULE_COLUMNS = ("Lane_ID", "Freight_Calculation_Rule", "Boundary_Cost_Calculation_Rule", "Shipment_Count_Basis",
                "Cost_Source_Type", "Evidence_Source", "Lane_Rate_Evidence_Source", "Component_Currency", "Tax_Boundary", "Tax_Cost", "Tax_Evidence",
                "Product_Cost_Included_Components_JSON", "Landed_Cost_Review_Status", "Landed_Cost_Review_Reference",
                "Approval_Status", "Approval_Reference", "Approved_By")
EVENT_COLUMNS = ("Scenario", "Topology", "Event_Type", "Supplier_Order_ID", "Product_ID", "Lane_ID",
                 "Supplier_ID", "Supplier_Origin_ID", "Hub_ID", "Movement_Class", "Transport_Mode",
                 "Source", "Quantity", "Simulation_Day")


@dataclass(frozen=True)
class SupplierInboundCostResult:
    report: pd.DataFrame
    detail: pd.DataFrame
    amount_php: float | None

    @property
    def status(self):
        return "NOT_READY" if self.amount_php is None else "VALIDATED_ISOLATED_INBOUND_ESTIMATE"

    @property
    def summary(self):
        return pd.DataFrame([dict(Scenario=SCENARIO_ID, Topology_Status="INACTIVE",
            Supplier_Inbound_Transportation_Cost=self.amount_php, Supplier_Inbound_Status=self.status,
            Total_Logistics_Cost=float("nan"), TLC_Status="NOT_READY",
            Resource_Utilization_Status="NOT_READY", Final_Recommendation_Status="NOT_READY",
            TLC_Blockers="An isolated supplier estimate never establishes customer delivery, holding, facility or resource readiness.")])


def _approved(row, label):
    _require(row.Approval_Status == "APPROVED" and all(_text(row[field]) for field in ["Approval_Reference", "Approved_By"]),
             f"{label}_APPROVAL", "Explicit approval, reference and approver required.")


def _dedicated_source(value):
    key = _text(value).upper().replace("-", "_").replace(" ", "_")
    return bool(key) and not any(term in key for term in (
        "STOCK_TRANSFER", "STOCKTRANSFER", "ROUTE_PARAMETER_MASTER", "INBOUND_COST_REFERENCE",
        "FORWARDER_BROKERAGE_LANDED_COSTS", "3PL_ROUTE_COST_REFERENCE"))


def build_direct_supplier_inbound_cost(*, config, lanes, supplier_origins, product_master,
                                      events, shipments, manifest_lines, costing_rules,
                                      product_groups=None, assumption_register=None):
    """Price explicit manifests only. Any blocker withholds the entire amount.

    One charge per unique supplied shipment, regardless of how many supplier
    orders it consolidates. Split orders must reconcile exactly to receipt events
    at their recorded receipt time; no physical shipment count is inferred.
    """
    try:
        for label, frame in [("CONFIG", config), ("LANES", lanes), ("SUPPLIER_ORIGINS", supplier_origins),
                             ("PRODUCT_MASTER", product_master), ("INBOUND_EVENTS", events), ("SHIPMENTS", shipments),
                             ("MANIFEST", manifest_lines), ("COST_RULES", costing_rules)]:
            _require(isinstance(frame, pd.DataFrame), f"{label}_REQUIRED", "An explicit input table is required; no production fallback.")
            _require(frame.columns.is_unique, f"{label}_DUPLICATE_COLUMNS", "Column names must be unique.")
        contract = validate_direct_supplier_hub_contract(config, lanes, supplier_origins=supplier_origins,
            product_master=product_master, product_groups=product_groups, assumption_register=assumption_register)
        if contract.contract_status != "COMPLETE":
            raise DirectHubInputError(contract.report)
        for frame, columns, label in [(events, EVENT_COLUMNS, "INBOUND_EVENTS"), (shipments, SHIPMENT_COLUMNS, "SHIPMENTS"),
                                      (manifest_lines, MANIFEST_COLUMNS, "MANIFEST"), (costing_rules, RULE_COLUMNS, "COST_RULES")]:
            _schema(frame, columns, label)
        _keys(shipments, ["Shipment_ID"], "SHIPMENTS")
        _keys(shipments, ["Freight_Charge_Reference"], "FREIGHT_CHARGES")
        _keys(manifest_lines, ["Shipment_ID", "Supplier_Order_ID"], "MANIFEST")
        _keys(costing_rules, ["Lane_ID"], "COST_RULES")
        supply = events[events.Event_Type.isin(["REPLENISHMENT_ORDER", "REPLENISHMENT_RECEIPT"])].copy()
        _require(not supply.empty and supply.Scenario.eq(SCENARIO_ID).all() and supply.Topology.eq(TOPOLOGY).all(),
                 "INBOUND_EVENTS_REQUIRED", "Require explicit isolated direct-topology supplier events, not absent or relabeled histories.")
        _require(supply.Source.eq("SUPPLIER").all(), "SUPPLIER_EVENT_SOURCE", "Transfer/customer events cannot establish supplier inbound exposure.")
        _keys(supply, ["Supplier_Order_ID", "Event_Type"], "SUPPLIER_EVENTS")
        receipts = {}
        lane_map = {_text(row.Lane_ID): row.map(_text) for _, row in lanes.iterrows()}
        eligibility = {}
        for lane_id, lane in lane_map.items():
            products = set(_ids(lane.Eligible_Product_IDs_JSON))
            for group in _ids(lane.Eligible_Product_Groups_JSON):
                products.update(product_groups.loc[product_groups.Product_Group_ID.map(_text).eq(group), "Product_ID"].map(_text))
            eligibility[lane_id] = products
        _require(supply.Supplier_Order_ID.map(_text).ne("").all(), "SUPPLIER_ORDER_IDS", "Every supplier event needs its unique order identity.")
        for order_id, rows in supply.groupby("Supplier_Order_ID", sort=False):
            _require(len(rows) == 2 and set(rows.Event_Type) == {"REPLENISHMENT_ORDER", "REPLENISHMENT_RECEIPT"},
                     "DUPLICATE_SUPPLIER_EVENT", "Each supplier order needs exactly one order and receipt.")
            ordered = rows[rows.Event_Type.eq("REPLENISHMENT_ORDER")].iloc[0]
            received = rows[rows.Event_Type.eq("REPLENISHMENT_RECEIPT")].iloc[0]
            lane_id = _text(received.Lane_ID)
            _require(lane_id in lane_map, "INBOUND_LANE_REFERENCE", "Unknown supplier lane; no fallback.")
            lane = lane_map[lane_id]
            for field in ["Product_ID", "Lane_ID", "Supplier_ID", "Supplier_Origin_ID", "Hub_ID", "Movement_Class", "Transport_Mode"]:
                _require(_text(ordered[field]) == _text(received[field]), "SUPPLIER_EVENT_IDENTITY", "Order and receipt must have identical lane/product/destination identity.")
            expected_movement = "SUPPLIER_TO_MANILA" if lane.Receiving_Hub == "MANILA" else "SUPPLIER_TO_SATELLITE"
            _require(_text(received.Supplier_ID) == lane.Supplier_ID and _text(received.Supplier_Origin_ID) == lane.Supplier_Origin_ID
                     and _text(received.Hub_ID) == lane.Receiving_Hub and received.Transport_Mode == lane.Transport_Mode
                     and received.Product_ID in eligibility[lane_id] and received.Movement_Class == expected_movement,
                     "SUPPLIER_LANE_ELIGIBILITY", "Event supplier/product/mode/destination must match its validated inbound lane.")
            quantity = _quantity(received.Quantity, "RECEIPT_QUANTITY", positive=True)
            _require(_equal(quantity, _quantity(ordered.Quantity, "ORDER_QUANTITY", positive=True)), "RECEIPT_QUANTITY_MATCH", "Order and receipt quantity mismatch.")
            receipt_day = _quantity(received.Simulation_Day, "RECEIPT_DAY")
            order_day = _quantity(ordered.Simulation_Day, "ORDER_DAY")
            lead = _sum_finite((float(lane[field]) for field in ["Supplier_Processing_Days", "Transport_Days", "Customs_Days"]), "LANE_TIME_OVERFLOW")
            _require(_equal(receipt_day - order_day, lead), "RECEIPT_TIME_MATCH", "Receipt timing must agree with the selected lane's explicit lead time.")
            receipts[_text(order_id)] = dict(lane=lane_id, quantity=quantity, day=receipt_day)
        _require(not shipments.empty and not manifest_lines.empty, "MANIFEST_REQUIRED", "Supply physical/scenario shipment manifests; order or completion counts are not shipment counts.")
        shipment_map = {_text(row.Shipment_ID): row.map(_text) for _, row in shipments.iterrows()}
        rules = {_text(row.Lane_ID): row.map(_text) for _, row in costing_rules.iterrows()}
        _require(set(rules) == {row.Lane_ID for row in shipment_map.values()}, "COST_RULE_COVERAGE", "Exactly the used supplier lanes require explicit costing rules.")
        _require(set(manifest_lines.Shipment_ID.map(_text)) == set(shipment_map), "MANIFEST_SHIPMENT_REFERENCES", "No missing, empty or unknown shipment headers.")
        _require(set(manifest_lines.Supplier_Order_ID.map(_text)) == set(receipts), "MANIFEST_ORDER_REFERENCES", "Every and only validated supplier order must be covered by manifests.")
        manifests = manifest_lines.copy()
        for column in ["Shipment_ID", "Supplier_Order_ID"]:
            manifests[column] = manifests[column].map(_text)
        manifests["Quantity"] = manifests.Quantity.map(lambda value: _quantity(value, "MANIFEST_QUANTITY", positive=True))
        for order_id, group in manifests.groupby("Supplier_Order_ID"):
            _require(_equal(_sum_finite(group.Quantity, "MANIFEST_OVERFLOW"), receipts[order_id]["quantity"]),
                     "MANIFEST_QUANTITY_CONSERVATION", "No duplicated, missing or excess shipment quantity.")
        details = []
        for shipment_id, shipment in shipment_map.items():
            _approved(shipment, "SHIPMENT")
            _require(_dedicated_source(shipment.Manifest_Evidence_Source), "SHIPMENT_EVIDENCE", "Dedicated supplier shipment evidence required; supporting/transfer summaries are inadmissible.")
            _require(shipment.Lane_ID in lane_map, "SHIPMENT_LANE_REFERENCE", "Unknown supplier shipment lane.")
            lane, rule = lane_map[shipment.Lane_ID], rules[shipment.Lane_ID]
            for field in ["Supplier_ID", "Supplier_Origin_ID", "Receiving_Hub", "Transport_Mode"]:
                _require(shipment[field] == lane[field], "SHIPMENT_LANE_IDENTITY", "Shipment origin/destination/mode must match lane evidence.")
            for line in manifests[manifests.Shipment_ID.eq(shipment_id)].itertuples():
                receipt = receipts[line.Supplier_Order_ID]
                _require(receipt["lane"] == shipment.Lane_ID and _equal(receipt["day"], _quantity(shipment.Receipt_Day, "SHIPMENT_RECEIPT_DAY")),
                         "SHIPMENT_RECEIPT_IDENTITY", "Consolidated lines must share the exact validated lane and receipt day; differing arrivals need explicit event support.")
            _approved(rule, "COST_RULE")
            _require(rule.Cost_Source_Type in {"SUPPLIER_FREIGHT_INVOICE", "APPROVED_SUPPLIER_QUOTE"}
                     and _dedicated_source(rule.Evidence_Source), "SUPPLIER_COST_SOURCE", "Dedicated approved supplier freight evidence required, not 3PL/transfer or landed-cost aggregates.")
            _require(lane.Freight_Currency == "PHP", "UNSUPPORTED_CURRENCY", "FX costing is unimplemented; no exchange rate may be invented.")
            _require(rule.Component_Currency == lane.Freight_Currency, "COMPONENT_CURRENCY",
                     "Duties, brokerage, receiving and tax amounts must explicitly use the lane currency; no implicit FX conversion.")
            _require(rule.Lane_Rate_Evidence_Source == lane.Evidence_Source, "LANE_RATE_EVIDENCE",
                     "The calculation approval must identify this lane's exact freight-rate evidence.")
            _require(lane.Freight_Rate_Unit == "PER_SHIPMENT" and rule.Freight_Calculation_Rule == "FLAT_PER_SHIPMENT"
                     and rule.Boundary_Cost_Calculation_Rule == "FIXED_PER_SHIPMENT"
                     and rule.Shipment_Count_Basis == "EXPLICIT_MANIFEST_SHIPMENTS", "UNSUPPORTED_COST_RULE",
                     "Only explicitly approved flat-per-manifest-shipment PHP charges are implemented; no tier, weight, percentage or frequency proxy.")
            _require(rule.Landed_Cost_Review_Status == "APPROVED_NO_OVERLAP"
                     and bool(rule.Landed_Cost_Review_Reference)
                     and rule.Landed_Cost_Review_Reference == lane.Landed_Cost_Overlap_Review_Reference,
                     "LANDED_COST_REVIEW", "Approved review must resolve overlap against this exact lane's product-cost boundary.")
            included = _ids(rule.Product_Cost_Included_Components_JSON)
            components = {"FREIGHT", "DUTIES", "BROKERAGE", "RECEIVING", "TAX"}
            _require(included is not None and set(included).issubset(components), "PRODUCT_COST_BOUNDARIES", "Explicit product-cost component list required, including [] for none.")
            _require("FREIGHT" not in included, "LANDED_COST_DOUBLE_COUNTING", "Separate inbound freight overlaps the declared product-cost boundary.")
            amounts = {"FREIGHT": _quantity(lane.Freight_Rate, "FREIGHT_RATE", positive=True)}
            for component in ["Duties", "Brokerage", "Receiving", "Tax"]:
                owner = rule if component == "Tax" else lane
                boundary, value = owner[f"{component}_Boundary"], owner[f"{component}_Cost"]
                _require(boundary in BOUNDARIES and bool(owner[f"{component}_Evidence"]), "COST_BOUNDARY_EVIDENCE", "Each duty/tax/brokerage/receiving boundary requires its evidence.")
                _require((boundary == "INCLUDED_IN_PRODUCT_COST") == (component.upper() in included),
                         "LANDED_COST_DOUBLE_COUNTING", "Structured component boundaries disagree with the approved landed-product-cost declaration.")
                if boundary == "SEPARATE":
                    amounts[component.upper()] = _quantity(value, "SEPARATE_COMPONENT_COST")
                else:
                    _require(not value, "DUPLICATE_INCLUDED_COST", "Included/not-applicable components must not carry another numeric charge.")
                    amounts[component.upper()] = 0.  # justified by explicit reviewed inclusion, never a missing-value default
            total = _sum_finite(amounts.values(), "INBOUND_COST_OVERFLOW")
            details.append(dict(Scenario=SCENARIO_ID, Shipment_ID=shipment_id, Lane_ID=lane.Lane_ID,
                Supplier_ID=lane.Supplier_ID, Supplier_Origin_ID=lane.Supplier_Origin_ID, Receiving_Hub=lane.Receiving_Hub,
                Transport_Mode=lane.Transport_Mode, Cost_Layer="SUPPLIER_INBOUND_TRANSPORT", Currency="PHP",
                Cost_PHP=total, **{f"{key}_Cost_PHP": value for key, value in amounts.items()},
                Freight_Charge_Reference=shipment.Freight_Charge_Reference, Evidence_Source=rule.Evidence_Source,
                Approval_Reference=rule.Approval_Reference, Status="VALIDATED_ISOLATED_INBOUND_ESTIMATE"))
        amount = _sum_finite((detail["Cost_PHP"] for detail in details), "INBOUND_TOTAL_OVERFLOW")
        report = pd.DataFrame([ValidationCheck("ISOLATED_INBOUND_COMPONENT", "SUPPLIER_COSTING", "BLOCKER", "PASS",
            "Explicit shipment estimates validated; production activation and strict TLC remain NOT_READY.").as_dict()])
        return SupplierInboundCostResult(report, pd.DataFrame(details), amount)
    except DirectHubInputError as error:
        return SupplierInboundCostResult(error.report, pd.DataFrame(), None)
