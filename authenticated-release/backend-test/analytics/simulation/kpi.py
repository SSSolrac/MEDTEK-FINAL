from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


# ============================================================
# RESULT CONTRACT
# ============================================================

@dataclass
class KPIResult:
    kpi: str
    value: float | None
    unit: str
    status: str
    definition: str
    notes: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "KPI": self.kpi,
            "Value": self.value,
            "Unit": self.unit,
            "Status": self.status,
            "Definition": self.definition,
            "Notes": self.notes,
        }


# ============================================================
# HELPERS
# ============================================================

TRUE_VALUES = {
    "TRUE",
    "T",
    "YES",
    "Y",
    "1",
    "1.0",
    "READY",
}


def _numeric(
    series: pd.Series,
) -> pd.Series:
    return pd.to_numeric(
        series,
        errors="coerce",
    )


def _truthy(
    series: pd.Series,
) -> pd.Series:
    numeric = pd.to_numeric(
        series,
        errors="coerce",
    )

    text = (
        series.astype("string")
        .str.strip()
        .str.upper()
    )

    return (
        numeric.eq(1)
        | text.isin(TRUE_VALUES)
    ).fillna(False).astype(bool)


def _safe_percent(
    numerator: float,
    denominator: float,
) -> float | None:
    if denominator <= 0:
        return None

    return (
        100.0
        * float(numerator)
        / float(denominator)
    )


def _ready(
    kpi: str,
    value: float | None,
    unit: str,
    definition: str,
    notes: str = "",
) -> KPIResult:
    if value is not None and (not np.isfinite(float(value)) or float(value) < 0 or (unit == "%" and float(value) > 100 + 1e-9)):
        return _not_ready(kpi, unit, definition, "Nonfinite or out-of-domain metric evidence.")
    return KPIResult(
        kpi=kpi,
        value=(
            None
            if value is None
            else float(value)
        ),
        unit=unit,
        status="READY",
        definition=definition,
        notes=notes,
    )


def _not_ready(
    kpi: str,
    unit: str,
    definition: str,
    notes: str,
) -> KPIResult:
    return KPIResult(
        kpi=kpi,
        value=None,
        unit=unit,
        status="NOT_READY",
        definition=definition,
        notes=notes,
    )


def _customer_fulfillment(
    events: pd.DataFrame,
) -> pd.DataFrame:
    if (
        events.empty
        or "Event_Type" not in events.columns
    ):
        return pd.DataFrame()

    return events[
        events[
            "Event_Type"
        ]
        .astype("string")
        .eq("FULFILLMENT")
    ].copy()


def _quantity_epsilon(events):
    """Explicit isolated accounting mode; historical event semantics stay intact."""
    return (0.0 if not events.empty and 'Quantity_Accounting' in events
            and events.Quantity_Accounting.eq('ALL_POSITIVE_V1').all() else 1e-9)


def _logical_demand_events(
    events: pd.DataFrame,
) -> pd.DataFrame:
    """
    Reconstruct logical customer demand events from FULFILLMENT rows.

    Why this is necessary:
    ----------------------
    In the decentralized scenario, one Mindanao Product x Region x Week
    demand row can be split between CDO and Davao. Counting raw fulfillment
    or stockout rows would therefore give the decentralized scenario more
    "events" than the centralized scenario.

    The current demand input is unique at Product x Region x Forecast_Week.
    Engine fulfillment rows retain Product_ID, Region, and Simulation_Day,
    so split hub allocations can be recombined into the original logical
    demand event before event-based KPIs are calculated.
    """

    fulfillment = _customer_fulfillment(
        events
    )

    required = {
        "Simulation_Day",
        "Product_ID",
        "Region",
        "Requested_Qty",
        "Fulfilled_Qty",
    }

    if (
        fulfillment.empty
        or not required.issubset(
            fulfillment.columns
        )
    ):
        return pd.DataFrame()

    frame = fulfillment.copy()

    frame["Requested_Qty"] = _numeric(
        frame["Requested_Qty"]
    )

    frame["Fulfilled_Qty"] = _numeric(
        frame["Fulfilled_Qty"]
    )

    if "Unfulfilled_Qty" in frame.columns:
        frame["Unfulfilled_Qty"] = (
            _numeric(
                frame["Unfulfilled_Qty"]
            )
            .fillna(0.0)
        )
    else:
        frame["Unfulfilled_Qty"] = (
            frame["Requested_Qty"]
            - frame["Fulfilled_Qty"]
        ).clip(lower=0.0)

    frame = frame[
        frame["Requested_Qty"].notna()
        & frame["Fulfilled_Qty"].notna()
        & (
            frame[
                "Requested_Qty"
            ] > 0
        )
    ].copy()

    if frame.empty:
        return pd.DataFrame()

    group_cols = [
        "Simulation_Day",
        "Product_ID",
        "Region",
    ]

    logical = (
        frame.groupby(
            group_cols,
            dropna=False,
            as_index=False,
        )
        .agg(
            Requested_Qty=(
                "Requested_Qty",
                "sum",
            ),
            Fulfilled_Qty=(
                "Fulfilled_Qty",
                "sum",
            ),
            Unfulfilled_Qty=(
                "Unfulfilled_Qty",
                "sum",
            ),
            Allocation_Rows=(
                "Hub_ID",
                "size",
            )
            if "Hub_ID" in frame.columns
            else (
                "Product_ID",
                "size",
            ),
        )
    )

    logical[
        "Fully_Fulfilled_Flag"
    ] = np.isclose(
        logical[
            "Fulfilled_Qty"
        ].astype(float),
        logical[
            "Requested_Qty"
        ].astype(float),
        rtol=0.0,
        atol=_quantity_epsilon(events),
    )

    logical[
        "Stockout_Flag"
    ] = (
        logical[
            "Fulfilled_Qty"
        ]
        < (
            logical[
                "Requested_Qty"
            ]
            - _quantity_epsilon(events)
        )
    )

    return logical


# ============================================================
# 1) ORDER FULFILLMENT RATE
# ============================================================

def calculate_order_fulfillment_rate(
    events: pd.DataFrame,
) -> KPIResult:
    """
    Immediate quantity fulfillment rate.

    Later backorder recovery is intentionally excluded from the numerator
    because it must not erase the original service failure.
    """

    definition = (
        "Immediately fulfilled customer quantity / "
        "requested customer quantity x 100."
    )

    logical = _logical_demand_events(
        events
    )

    if logical.empty:
        return _not_ready(
            "Order Fulfillment Rate",
            "%",
            definition,
            (
                "Customer FULFILLMENT events with "
                "Simulation_Day, Product_ID, Region, "
                "Requested_Qty, and Fulfilled_Qty are required."
            ),
        )

    requested = float(
        logical[
            "Requested_Qty"
        ].sum()
    )

    fulfilled = float(
        logical[
            "Fulfilled_Qty"
        ].sum()
    )

    value = _safe_percent(
        fulfilled,
        requested,
    )

    if value is None:
        return _not_ready(
            "Order Fulfillment Rate",
            "%",
            definition,
            "Total requested customer quantity is zero.",
        )

    return _ready(
        "Order Fulfillment Rate",
        value,
        "%",
        definition,
        (
            "Immediate quantity fill rate. Later "
            "BACKORDER_FULFILLMENT events do not increase "
            "the original order's immediate fulfillment."
        ),
    )


# ============================================================
# 2) STOCKOUT OCCURRENCE
# ============================================================

def calculate_stockout_occurrence(
    events: pd.DataFrame,
) -> tuple[KPIResult, KPIResult]:
    """
    Returns:
    - Stockout Occurrence: logical demand events with a shortage.
    - Stockout Event Rate: stockout logical demand events / all logical
      demand events x 100.

    Mindanao CDO/Davao split rows are recombined first so the decentralized
    scenario is not penalized simply for having two allocation rows.
    """

    definition_count = (
        "Count of logical customer demand events where "
        "immediately available inventory was less than "
        "requested demand."
    )

    definition_rate = (
        "Logical customer demand events with a stockout / "
        "total logical customer demand events x 100."
    )

    logical = _logical_demand_events(
        events
    )

    if logical.empty:
        return (
            _not_ready(
                "Stockout Occurrence",
                "events",
                definition_count,
                "Logical customer demand events cannot be reconstructed.",
            ),
            _not_ready(
                "Stockout Event Rate",
                "%",
                definition_rate,
                "Logical customer demand events cannot be reconstructed.",
            ),
        )

    stockout_count = int(
        logical[
            "Stockout_Flag"
        ].sum()
    )

    total_demand_events = int(
        len(logical)
    )

    rate = _safe_percent(
        stockout_count,
        total_demand_events,
    )

    return (
        _ready(
            "Stockout Occurrence",
            float(
                stockout_count
            ),
            "events",
            definition_count,
            (
                "Count is based on original logical demand events, "
                "not raw allocation rows. A later replenishment "
                "does not erase the original stockout."
            ),
        ),
        _ready(
            "Stockout Event Rate",
            rate,
            "%",
            definition_rate,
            (
                "Supporting diagnostic metric; lower is better. "
                "CDO/Davao split allocations are recombined before counting."
            ),
        ),
    )


# ============================================================
# 3) PRODUCT AVAILABILITY
# ============================================================

def calculate_product_availability(
    inventory_snapshot: pd.DataFrame | None,
) -> KPIResult:
    """
    Time-based inventory availability.

    For every modeled Product x Hub inventory state, the engine tracks the
    duration for which OnHand > 0 during the fixed simulation horizon.

    Scenario Product Availability is:
        total available Product x Hub state-days
        / total tracked Product x Hub state-days
        x 100

    This makes Product Availability independent from Stockout Event Rate.
    """

    definition = (
        "Total Product x Hub inventory-state days with OnHand > 0 / "
        "total tracked Product x Hub inventory-state days x 100."
    )

    if (
        inventory_snapshot is None
        or inventory_snapshot.empty
    ):
        return _not_ready(
            "Product Availability",
            "%",
            definition,
            "Inventory snapshot with duration tracking is required.",
        )

    required = {
        "Available_Duration_Days",
        "Availability_Tracked_Days",
    }

    if not required.issubset(
        inventory_snapshot.columns
    ):
        return _not_ready(
            "Product Availability",
            "%",
            definition,
            (
                "Inventory snapshot is missing availability-duration "
                "fields. Use the updated simulation engine."
            ),
        )

    frame = inventory_snapshot.copy()

    if "Required_Policy_Flag" in frame.columns:
        frame = frame[
            _truthy(
                frame[
                    "Required_Policy_Flag"
                ]
            )
        ].copy()

    available = _numeric(
        frame[
            "Available_Duration_Days"
        ]
    )

    tracked = _numeric(
        frame[
            "Availability_Tracked_Days"
        ]
    )

    valid = (
        available.notna()
        & tracked.notna()
        & (tracked > 0)
        & (available >= 0)
        & (available <= tracked + 1e-9)
    )

    if frame.empty or not valid.any():
        return _not_ready(
            "Product Availability",
            "%",
            definition,
            "No valid tracked Product x Hub state-time is available.",
        )

    if not valid.all():
        return _not_ready(
            "Product Availability",
            "%",
            definition,
            (
                f"{int((~valid).sum())} inventory state(s) contain "
                "invalid availability-duration values."
            ),
        )

    total_available_days = float(
        available.sum()
    )
    total_tracked_days = float(
        tracked.sum()
    )

    value = _safe_percent(
        total_available_days,
        total_tracked_days,
    )

    if value is None:
        return _not_ready(
            "Product Availability",
            "%",
            definition,
            "Total tracked inventory-state time is zero.",
        )

    return _ready(
        "Product Availability",
        value,
        "%",
        definition,
        (
            f"Computed from {len(frame):,} modeled Product x Hub "
            f"inventory states across {total_tracked_days:,.2f} "
            "tracked state-days. This KPI is time-based, not "
            "100% minus Stockout Event Rate."
        ),
    )


# ============================================================
# 4) CUSTOMER DELIVERY LEAD TIME
# ============================================================

def _logical_customer_orders(
    events: pd.DataFrame,
) -> pd.DataFrame:
    """
    Reconstruct one logical customer order from potentially multiple
    fulfillment hubs and multiple delivery shipments.

    Order_ID is assigned before decentralized hub splitting, so CDO/Davao
    allocations belonging to one Mindanao forecast order remain one order.
    """
    if (
        events.empty
        or "Event_Type" not in events.columns
        or "Order_ID" not in events.columns
    ):
        return pd.DataFrame()

    demand = events[
        events[
            "Event_Type"
        ]
        .astype("string")
        .eq("DEMAND_ARRIVAL")
    ].copy()

    required_demand = {
        "Order_ID",
        "Requested_Qty",
        "Simulation_Day",
    }

    if (
        demand.empty
        or not required_demand.issubset(
            demand.columns
        )
    ):
        return pd.DataFrame()

    demand["Requested_Qty"] = _numeric(
        demand[
            "Requested_Qty"
        ]
    )

    demand["Simulation_Day"] = _numeric(
        demand[
            "Simulation_Day"
        ]
    )

    demand = demand[
        demand[
            "Order_ID"
        ].notna()
        & demand[
            "Requested_Qty"
        ].notna()
        & (
            demand[
                "Requested_Qty"
            ] > 0
        )
    ].copy()

    if demand.empty:
        return pd.DataFrame()

    orders = (
        demand.groupby(
            "Order_ID",
            as_index=False,
            dropna=False,
        )
        .agg(
            Requested_Qty=(
                "Requested_Qty",
                "sum",
            ),
            Demand_Day=(
                "Simulation_Day",
                "min",
            ),
        )
    )

    deliveries = events[
        events[
            "Event_Type"
        ]
        .astype("string")
        .eq(
            "DELIVERY_COMPLETED"
        )
    ].copy()

    if deliveries.empty:
        orders[
            "Delivered_Qty"
        ] = 0.0
        orders[
            "Completion_Lead_Time_Days"
        ] = np.nan
        orders[
            "All_Delivery_Shipments_On_Time"
        ] = False
        orders[
            "Delivery_Shipment_Count"
        ] = 0
    else:
        required_delivery = {
            "Order_ID",
            "Quantity",
            "Delivery_Lead_Time_Days",
            "On_Time_Flag",
        }

        if not required_delivery.issubset(
            deliveries.columns
        ):
            return pd.DataFrame()

        deliveries = deliveries[
            deliveries[
                "Order_ID"
            ].notna()
        ].copy()

        deliveries["Quantity"] = _numeric(
            deliveries[
                "Quantity"
            ]
        ).fillna(0.0)

        deliveries[
            "Delivery_Lead_Time_Days"
        ] = _numeric(
            deliveries[
                "Delivery_Lead_Time_Days"
            ]
        )

        deliveries[
            "_On_Time"
        ] = _truthy(
            deliveries[
                "On_Time_Flag"
            ]
        )

        delivery_summary = (
            deliveries.groupby(
                "Order_ID",
                as_index=False,
                dropna=False,
            )
            .agg(
                Delivered_Qty=(
                    "Quantity",
                    "sum",
                ),
                Completion_Lead_Time_Days=(
                    "Delivery_Lead_Time_Days",
                    "max",
                ),
                All_Delivery_Shipments_On_Time=(
                    "_On_Time",
                    "all",
                ),
                Delivery_Shipment_Count=(
                    "Quantity",
                    "size",
                ),
            )
        )

        orders = orders.merge(
            delivery_summary,
            on="Order_ID",
            how="left",
        )

        orders[
            "Delivered_Qty"
        ] = (
            orders[
                "Delivered_Qty"
            ]
            .fillna(0.0)
        )

        orders[
            "Delivery_Shipment_Count"
        ] = (
            orders[
                "Delivery_Shipment_Count"
            ]
            .fillna(0)
            .astype(int)
        )

        orders[
            "All_Delivery_Shipments_On_Time"
        ] = (
            orders[
                "All_Delivery_Shipments_On_Time"
            ]
            .astype("boolean")
            .fillna(False)
            .astype(bool)
        )

    orders[
        "In_Full_Flag"
    ] = (
        orders[
            "Delivered_Qty"
        ]
        >= (
            orders[
                "Requested_Qty"
            ]
            - _quantity_epsilon(events)
        )
    )

    orders[
        "On_Time_Flag"
    ] = (
        orders[
            "In_Full_Flag"
        ]
        & orders[
            "All_Delivery_Shipments_On_Time"
        ]
    )

    orders[
        "OTIF_Flag"
    ] = (
        orders[
            "In_Full_Flag"
        ]
        & orders[
            "On_Time_Flag"
        ]
    )

    return orders


def calculate_lead_time(
    events: pd.DataFrame,
) -> KPIResult:
    definition = (
        "Average logical-order customer lead time from original demand "
        "arrival to final completed delivery for orders delivered in full."
    )

    orders = _logical_customer_orders(
        events
    )

    if orders.empty:
        return _not_ready(
            "Lead Time",
            "days",
            definition,
            (
                "Logical customer orders and DELIVERY_COMPLETED events "
                "with Order_ID are required."
            ),
        )

    completed = orders[
        orders[
            "In_Full_Flag"
        ]
        & orders[
            "Completion_Lead_Time_Days"
        ].notna()
    ].copy()

    if completed.empty:
        return _not_ready(
            "Lead Time",
            "days",
            definition,
            "No logical customer orders were delivered in full.",
        )

    lead = _numeric(
        completed[
            "Completion_Lead_Time_Days"
        ]
    )

    lead = lead[
        lead.notna()
        & (lead >= 0)
    ]

    if lead.empty:
        return _not_ready(
            "Lead Time",
            "days",
            definition,
            "No valid completed-order customer lead times are available.",
        )

    return _ready(
        "Lead Time",
        float(
            lead.mean()
        ),
        "days",
        definition,
        (
            f"{len(completed):,} of {len(orders):,} logical customer "
            "orders were delivered in full and therefore contribute "
            "a final completion lead time. The measure includes any "
            "backorder waiting time plus customer transit time."
        ),
    )


# ============================================================
# 5) DELIVERY SERVICE LEVEL / OTIF
# ============================================================

def calculate_otif(
    events: pd.DataFrame,
) -> KPIResult:
    definition = (
        "Logical customer orders delivered both on-time and in-full / "
        "total logical customer orders x 100."
    )

    orders = _logical_customer_orders(
        events
    )

    if orders.empty:
        return _not_ready(
            "Delivery Service Level / OTIF",
            "%",
            definition,
            (
                "Logical customer orders and modeled customer delivery "
                "events are required."
            ),
        )

    total_orders = int(
        len(orders)
    )

    if total_orders <= 0:
        return _not_ready(
            "Delivery Service Level / OTIF",
            "%",
            definition,
            "No positive-quantity logical customer orders exist.",
        )

    otif_orders = int(
        orders[
            "OTIF_Flag"
        ].sum()
    )

    value = (
        100.0
        * float(
            otif_orders
        )
        / total_orders
    )

    in_full_count = int(
        orders[
            "In_Full_Flag"
        ].sum()
    )

    on_time_count = int(
        orders[
            "On_Time_Flag"
        ].sum()
    )

    return _ready(
        "Delivery Service Level / OTIF",
        value,
        "%",
        definition,
        (
            f"{otif_orders:,}/{total_orders:,} logical orders are OTIF. "
            f"In-full={in_full_count:,}; on-time-and-in-full="
            f"{on_time_count:,}. On-time is measured from original "
            "demand arrival to each shipment completion against the "
            "upper bound of the selected MedTek lead-time range. "
            "Customer mode selection uses MODEL_DESIGN geography proxy "
            "v1 and is not represented as a client-provided per-order rule."
        ),
    )


# ============================================================
# 6) TOTAL LOGISTICS COST
# ============================================================

def _complete_component_total(
    cost_summary: pd.DataFrame,
    columns: list[str],
) -> float | None:
    if not set(
        columns
    ).issubset(
        cost_summary.columns
    ):
        return None

    components = cost_summary[
        columns
    ].apply(
        pd.to_numeric,
        errors="coerce",
    )

    if components.isna().any().any() or not np.isfinite(components.to_numpy()).all() or (components < 0).any().any():
        return None

    return float(
        components.sum().sum()
    )


def calculate_tlc(
    cost_summary: pd.DataFrame | None,
) -> KPIResult:
    definition = (
        "Replenishment transportation + customer delivery "
        "transportation + inventory holding + facility/warehouse "
        "+ other approved logistics costs."
    )

    if (
        cost_summary is None
        or cost_summary.empty
    ):
        return _not_ready(
            "Total Logistics Cost",
            "PHP",
            definition,
            (
                "Scenario cost summary is unavailable. Missing costs "
                "must not default to zero."
            ),
        )

    # Preferred contract from analytics.simulation.costing.
    if "TLC_Status" in cost_summary.columns:
        row = cost_summary.iloc[0]

        status = str(
            row.get(
                "TLC_Status",
                "NOT_READY",
            )
        ).strip().upper()

        total = pd.to_numeric(
            pd.Series(
                [
                    row.get(
                        "Total_Logistics_Cost",
                        np.nan,
                    )
                ]
            ),
            errors="coerce",
        ).iloc[0]

        if (
            status == "READY"
            and pd.notna(
                total
            )
        ):
            return _ready(
                "Total Logistics Cost",
                float(
                    total
                ),
                "PHP",
                definition,
                (
                    "All required TLC components are resolved. "
                    "COGS itself is excluded."
                ),
            )

        blockers = str(
            row.get(
                "TLC_Blockers",
                "",
            )
        ).strip()

        known = pd.to_numeric(
            pd.Series(
                [
                    row.get(
                        "Known_Provisional_Logistics_Cost_Subtotal",
                        np.nan,
                    )
                ]
            ),
            errors="coerce",
        ).iloc[0]

        notes = (
            "Final TLC is intentionally NOT_READY because at least one "
            "required cost component is unresolved."
        )

        if blockers:
            notes += (
                " Blockers: "
                + blockers
            )

        if pd.notna(
            known
        ):
            notes += (
                f" Known/provisional subtotal = PHP {float(known):,.2f}; "
                "this subtotal is diagnostic only and is not final TLC."
            )

        return _not_ready(
            "Total Logistics Cost",
            "PHP",
            definition,
            notes,
        )

    # Backward-compatible fallback for a complete external cost summary.
    if (
        "Total_Logistics_Cost"
        in cost_summary.columns
    ):
        values = _numeric(
            cost_summary[
                "Total_Logistics_Cost"
            ]
        )

        if (
            values.notna().all()
            and len(
                values
            ) > 0
        ):
            return _ready(
                "Total Logistics Cost",
                float(
                    values.sum()
                ),
                "PHP",
                definition,
                (
                    "Uses a complete externally supplied "
                    "Total_Logistics_Cost field."
                ),
            )

    preferred_components = [
        "Replenishment_Transportation_Cost",
        "Customer_Delivery_Transportation_Cost",
        "Inventory_Holding_Cost",
        "Facility_Warehouse_Cost",
        "Other_Approved_Logistics_Cost",
    ]

    preferred_total = _complete_component_total(
        cost_summary,
        preferred_components,
    )

    if preferred_total is not None:
        return _ready(
            "Total Logistics Cost",
            preferred_total,
            "PHP",
            definition,
            (
                "All required component fields are complete; missing "
                "values were not replaced with zero."
            ),
        )

    return _not_ready(
        "Total Logistics Cost",
        "PHP",
        definition,
        (
            "Final TLC components are incomplete. Required costs must "
            "be fully resolved before scenario TLC is reported."
        ),
    )


# ============================================================
# 7) RESOURCE UTILIZATION
# ============================================================

def calculate_resource_utilization(
    resource_summary: pd.DataFrame | None,
) -> KPIResult:
    definition = (
        "Busy resource capacity-time / available resource "
        "capacity-time x 100."
    )

    if (
        resource_summary is None
        or resource_summary.empty
    ):
        return _not_ready(
            "Resource Utilization",
            "%",
            definition,
            (
                "The current engine does not yet model a defensible "
                "warehouse/vehicle/resource capacity denominator. "
                "Resource capacity must not be invented."
            ),
        )

    candidate_pairs = [
        (
            "Busy_Time",
            "Available_Time",
        ),
        (
            "Busy_Resource_Time",
            "Available_Resource_Time",
        ),
    ]

    selected = None

    for busy_col, available_col in candidate_pairs:
        if {
            busy_col,
            available_col,
        }.issubset(
            resource_summary.columns
        ):
            selected = (
                busy_col,
                available_col,
            )
            break

    if selected is None:
        return _not_ready(
            "Resource Utilization",
            "%",
            definition,
            (
                "Resource summary requires a supported busy-time "
                "and available-capacity-time pair."
            ),
        )

    busy_col, available_col = selected

    busy_values = _numeric(
        resource_summary[
            busy_col
        ]
    )

    available_values = _numeric(
        resource_summary[
            available_col
        ]
    )

    if (
        busy_values.isna().any()
        or available_values.isna().any()
        or not np.isfinite(busy_values.to_numpy()).all()
        or not np.isfinite(available_values.to_numpy()).all()
        or (busy_values < 0).any()
        or (available_values < 0).any()
        or (busy_values > available_values + 1e-9).any()
    ):
        return _not_ready(
            "Resource Utilization",
            "%",
            definition,
            (
                "Resource busy/available values contain missing "
                "or non-numeric entries."
            ),
        )

    busy = float(
        busy_values.sum()
    )

    available = float(
        available_values.sum()
    )

    value = _safe_percent(
        busy,
        available,
    )

    if value is None:
        return _not_ready(
            "Resource Utilization",
            "%",
            definition,
            "Available resource capacity-time is zero.",
        )

    if value > 100.0 + 1e-9:
        return _not_ready(
            "Resource Utilization",
            "%",
            definition,
            (
                "Busy resource time exceeds available resource "
                "capacity-time; review the resource summary."
            ),
        )

    return _ready(
        "Resource Utilization",
        value,
        "%",
        definition,
    )


# ============================================================
# KPI SUMMARY
# ============================================================

def build_kpi_summary(
    events: pd.DataFrame,
    *,
    scenario: str,
    inventory_snapshot: pd.DataFrame | None = None,
    cost_summary: pd.DataFrame | None = None,
    resource_summary: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Build the seven capstone KPI rows plus one supporting
    stockout-rate diagnostic.

    Current runtime readiness
    -------------------------
    READY from simulation outputs:
    - Stockout Occurrence
    - Order Fulfillment Rate
    - Product Availability (inventory-state duration)
    - Customer Delivery Lead Time
    - Delivery Service Level / OTIF
    - supporting Stockout Event Rate

    NOT_READY until additional modeled inputs exist:
    - Total Logistics Cost
    - Resource Utilization

    The function never substitutes supplier or stock-transfer lead time
    for customer delivery lead time, and never replaces missing cost or
    capacity values with zero.
    """

    results: list[KPIResult] = []

    results.append(
        calculate_tlc(
            cost_summary
        )
    )

    results.append(
        calculate_lead_time(
            events
        )
    )

    results.append(
        calculate_otif(
            events
        )
    )

    (
        stockout_count,
        stockout_rate,
    ) = calculate_stockout_occurrence(
        events
    )

    results.append(
        stockout_count
    )

    results.append(
        calculate_order_fulfillment_rate(
            events
        )
    )

    results.append(
        calculate_product_availability(
            inventory_snapshot
        )
    )

    results.append(
        calculate_resource_utilization(
            resource_summary
        )
    )

    results.append(
        stockout_rate
    )

    frame = pd.DataFrame(
        [
            result.as_dict()
            for result in results
        ]
    )

    frame.insert(
        0,
        "Scenario",
        str(
            scenario
        ).strip().upper(),
    )

    return frame


def kpi_readiness(
    kpi_summary: pd.DataFrame,
) -> pd.DataFrame:
    if kpi_summary.empty:
        return pd.DataFrame(
            columns=[
                "Scenario",
                "KPI",
                "Status",
                "Notes",
            ]
        )

    cols = [
        col
        for col in [
            "Scenario",
            "KPI",
            "Status",
            "Notes",
        ]
        if col
        in kpi_summary.columns
    ]

    return kpi_summary[
        cols
    ].copy()


def ready_kpis(
    kpi_summary: pd.DataFrame,
) -> pd.DataFrame:
    if (
        kpi_summary.empty
        or "Status"
        not in kpi_summary.columns
    ):
        return pd.DataFrame()

    return kpi_summary[
        kpi_summary[
            "Status"
        ].eq("READY")
    ].copy()


def not_ready_kpis(
    kpi_summary: pd.DataFrame,
) -> pd.DataFrame:
    if (
        kpi_summary.empty
        or "Status"
        not in kpi_summary.columns
    ):
        return pd.DataFrame()

    return kpi_summary[
        kpi_summary[
            "Status"
        ].eq("NOT_READY")
    ].copy()
