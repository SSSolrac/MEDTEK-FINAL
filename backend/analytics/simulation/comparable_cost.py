"""Cross-scenario decision costs, separate from strict absolute TLC."""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd

from analytics.simulation.costing import CENTRALIZED, DECENTRALIZED, _truthy

SCENARIOS = {CENTRALIZED, DECENTRALIZED}
EXPOSURE_TOLERANCE = 1e-6


def _amount(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _same_exposure(left, right):
    return (left.index.equals(right.index)
            and (left - right).abs().le(EXPOSURE_TOLERANCE).all())


def _holding_symmetry(details):
    exposures = []
    for scenario in sorted(SCENARIOS):
        detail = details.get(scenario, pd.DataFrame())
        if not {"Cost_Layer", "Scenario"}.issubset(detail.columns):
            return False
        if not detail["Scenario"].eq(scenario).all():
            return False
        # A successfully built holding-value layer is required even when there
        # are no unresolved states; absent evidence is never an empty exposure.
        if not detail["Cost_Layer"].eq("INVENTORY_HOLDING").any():
            return False
        states = detail[detail["Cost_Layer"].eq("INVENTORY_HOLDING_UNRESOLVED")].copy()
        if states.empty:
            exposures.append(pd.Series(dtype=float))
            continue
        if not {"Product_ID", "Hub_ID", "Average_On_Hand"}.issubset(states.columns):
            return False
        quantities = pd.to_numeric(states["Average_On_Hand"], errors="coerce")
        if (states[["Product_ID", "Hub_ID"]].isna().any().any()
                or quantities.isna().any() or not quantities.map(math.isfinite).all()
                or not quantities.gt(0).all()):
            return False
        states["Average_On_Hand"] = quantities
        exposures.append(states.groupby("Product_ID")["Average_On_Hand"].sum().sort_index())
    return bool(_same_exposure(*exposures))


def _common_supplier_inbound(events):
    """Compare order and receipt workloads at the strongest existing event grain.

    Event count is included so merged/split shipment workloads cannot look equal
    merely because their quantities sum to the same total.
    """
    workloads = []
    keys = ["Event_Type", "Product_ID", "Simulation_Day", "Event_Date",
            "Hub_ID", "Primary_Hub", "Movement_Class", "Transport_Mode", "Source",
            "Lead_Time_Days"]
    for scenario in sorted(SCENARIOS):
        frame = events.get(scenario, pd.DataFrame())
        if not set(keys + ["Quantity", "Scenario"]).issubset(frame.columns) or frame.empty:
            return False
        if not frame["Scenario"].eq(scenario).all():
            return False
        replenishment = frame[frame["Event_Type"].isin(
            ["REPLENISHMENT_ORDER", "REPLENISHMENT_RECEIPT"])]
        if replenishment["Movement_Class"].isna().any():
            return False
        # A matching Manila subset cannot cancel other supplier destinations.
        # Reject direct-topology relabeling as a legacy scenario as well.
        if not replenishment["Movement_Class"].eq("SUPPLIER_TO_MANILA").all():
            return False
        if "Topology" in frame and frame["Topology"].eq("SUPPLIER_DIRECT_TO_HUB").any():
            return False
        workload = replenishment[replenishment["Movement_Class"].eq("SUPPLIER_TO_MANILA")].copy()
        # No qualifying events is not evidence of common inbound exposure.
        if workload.empty or workload[keys].isna().any().any():
            return False
        if not (workload["Hub_ID"].eq("MANILA") & workload["Primary_Hub"].eq("MANILA")
                & workload["Source"].eq("SUPPLIER")).all():
            return False
        workload["Quantity"] = pd.to_numeric(workload["Quantity"], errors="coerce")
        if (workload["Quantity"].isna().any()
                or not workload["Quantity"].map(math.isfinite).all()
                or not workload["Quantity"].gt(0).all()):
            return False
        grouped = workload.groupby(keys).agg(Quantity=("Quantity", "sum"),
                                             Event_Count=("Quantity", "size")).sort_index()
        workloads.append(grouped)
    left, right = workloads
    return bool(_same_exposure(left["Quantity"], right["Quantity"])
                and left["Event_Count"].equals(right["Event_Count"]))


def _comparison_rate(register):
    required = {"Parameter", "Value", "Unit", "Status", "Applied_Flag"}
    if not required.issubset(register.columns):
        return None, False
    matches = register[register["Parameter"].astype(str).str.strip().eq("Holding_Cost_Rate_Annual")]
    if matches.empty:
        return None, False
    row = matches.iloc[-1]
    rate = _amount(row["Value"])
    status = str(row["Status"]).strip().upper()
    applied = bool(_truthy(pd.Series([row["Applied_Flag"]])).iloc[0])
    approved = applied and status in {"APPROVED", "READY", "ADVISER_APPROVED"}
    proposed = status == "PROPOSED_PENDING_ADVISER_APPROVAL"
    if (rate is None or not 0 < rate <= 1
            or str(row["Unit"]).strip().upper() != "PROPORTION_PER_YEAR"
            or not (approved or proposed)):
        return None, False
    return rate, approved


def build_scenario_comparable_cost(
    cost_comparison: pd.DataFrame, *, cost_details: Mapping[str, pd.DataFrame],
    scenario_events: Mapping[str, pd.DataFrame], assumption_register: pd.DataFrame,
) -> pd.DataFrame:
    """Append traceable decision costs without changing any strict cost fields.

    Amounts cover known inventory value only. Symmetric unresolved inventory and
    verified common inbound exposure cancel in differences, but remain unknown
    absolute costs. Facility/payroll overhead is outside this decision boundary.
    """
    result = cost_comparison.copy()
    pair = (len(result) == 2 and "Scenario" in result
            and set(result["Scenario"]) == SCENARIOS)
    symmetric = pair and _holding_symmetry(cost_details)
    common = pair and _common_supplier_inbound(scenario_events)
    rate, approved = _comparison_rate(assumption_register)
    horizons = pd.to_numeric(result.get("Simulation_Horizon_Days", pd.Series(dtype=float)), errors="coerce")
    horizon_valid = (len(horizons) == len(result) and horizons.notna().all()
                     and horizons.map(math.isfinite).all() and horizons.gt(0).all()
                     and horizons.nunique() == 1)
    additions = []
    for _, row in result.iterrows():
        blockers, provisional = [], []
        notes = ["Facility/warehouse and general payroll overhead excluded; no incremental scenario basis established."]
        if not symmetric:
            blockers.append("Unresolved holding exposure is asymmetric or could not be verified from live holding detail (Product_ID totals across hubs; tolerance 1e-6).")
        else:
            notes.append("Unresolved Product_ID holding exposure is symmetric across hubs; unknown unit costs remain an absolute TLC limitation and are not replaced with zero.")
        if not common:
            blockers.append("Common Supplier->Manila inbound exposure could not be verified from both live order/receipt workloads.")
        else:
            notes.append("Supplier->Manila inbound excluded after matching product, order/receipt time/date, route, mode, lead time, quantity and event count.")
        if rate is None:
            blockers.append("No valid proposed or approved annual holding rate is available.")
        elif not approved:
            provisional.append("Holding rate pending adviser approval; Applied_Flag unchanged.")
        if not horizon_valid:
            blockers.append("Both scenario simulation horizons must be available, positive and equal.")
        inventory_value = _amount(row.get("Average_Inventory_Value"))
        holding = None
        if inventory_value is None:
            blockers.append("Comparable average inventory value is unavailable.")
        elif rate is not None and horizon_valid:
            holding = inventory_value * rate * float(row["Simulation_Horizon_Days"]) / 365

        delivery_status = str(row.get("Customer_Delivery_Transport_Status", ""))
        delivery = _amount(row.get("Customer_Delivery_Transportation_Cost"))
        if delivery is None or not delivery_status.startswith("READY") or "PROVISIONAL" in delivery_status:
            delivery = _amount(row.get("Customer_Delivery_Transportation_Cost_Provisional"))
            if delivery is not None and delivery_status.startswith(("READY", "PROVISIONAL")):
                provisional.append("Customer delivery uses the provisional logical-shipment cost model.")
            else:
                delivery = None
        if delivery is None:
            blockers.append("Customer delivery has no usable approved/provisional amount and status.")

        components = {}
        for label, amount_col, status_col in [
            ("Stock_Transfer", "Stock_Transfer_Transportation_Cost", "Stock_Transfer_Status"),
            ("Other", "Other_Approved_Logistics_Cost", "Other_Approved_Logistics_Status"),
        ]:
            value = _amount(row.get(amount_col))
            status = str(row.get(status_col, ""))
            if value is None or not status.startswith("READY") or "PROVISIONAL" in status:
                blockers.append(f"{label} cost is unavailable or lacks a supported ready status.")
                value = None
            components[label] = value
        amount = np.nan if blockers else sum([delivery, holding, *components.values()])
        additions.append({
            "Scenario_Comparable_Logistics_Cost": amount,
            "Scenario_Comparable_Status": "NOT_READY" if blockers else ("PROVISIONAL" if provisional else "READY"),
            "Scenario_Comparable_Blockers": " | ".join(blockers),
            "Scenario_Comparable_Notes": " | ".join(notes + provisional),
            "Scenario_Comparable_Customer_Delivery_Cost": delivery,
            "Scenario_Comparable_Stock_Transfer_Cost": components["Stock_Transfer"],
            "Scenario_Comparable_Holding_Cost": holding,
            "Scenario_Comparable_Other_Cost": components["Other"],
            "Scenario_Comparable_Holding_Rate": rate,
            "Unresolved_Holding_Exposure_Symmetric": bool(symmetric),
            "Common_Supplier_Inbound_Verified": bool(common),
        })
    for column in pd.DataFrame(additions):
        result[column] = [addition[column] for addition in additions]
    return result
