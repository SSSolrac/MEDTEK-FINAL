from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from analytics.data_preparation.billing_provenance import PROVENANCE_COLUMNS


SHIPMENT_PROXY_BASIS = "Order_ID x Product_ID x Region x Hub_ID x Transport_Mode"
CUSTOMER_COST_REVIEW_BLOCKER = (
    "Customer-delivery costing uses one historical or 2GO charge per logical "
    "shipment proxy (" + SHIPMENT_PROXY_BASIS + "). Weekly forecast-demand "
    "records are not validated billable shipments. Shipment conversion and "
    "historical reference suitability require documented MedTek/adviser review; "
    "the provisional-cost flag does not establish approval."
)


def _delivery_reference_provenance(match: pd.DataFrame) -> dict[str, Any]:
    """Retain individual route/provider evidence without pooling subset medians."""
    columns = [c for c in (
        "Route_ID", "Origin", "Destination", "Logistics_Provider",
        "Historical_Shipment_Count", *PROVENANCE_COLUMNS,
    ) if c in match]
    complete = all(c in match for c in PROVENANCE_COLUMNS)
    if complete:
        complete = bool(match[list(PROVENANCE_COLUMNS[:4])].notna().all().all())
    return {
        "Historical_Document_Provenance_JSON": match[columns].to_json(orient="records"),
        "Customer_Delivery_Evidence_Review_Status": (
            "REVIEW_REQUIRED_DOCUMENT_PROVENANCE" if complete
            else "MISSING_OR_INCOMPLETE_DOCUMENT_PROVENANCE"
        ),
        "Shipment_Proxy_Basis": SHIPMENT_PROXY_BASIS,
        "Shipment_Conversion_Status": "UNVALIDATED_LOGICAL_SHIPMENT_PROXY",
    }


CENTRALIZED = "CENTRALIZED"
DECENTRALIZED = "DECENTRALIZED"

CENTRAL_HUB = "MANILA"

SCENARIO_HUBS = {
    CENTRALIZED: {"MANILA"},
    DECENTRALIZED: {
        "MANILA",
        "CEBU",
        "CDO",
        "DAVAO",
    },
}

HUB_ALIASES = {
    "MANILA": {
        "MANILA",
        "MANILA HQ",
        "PARANAQUE",
        "PARAÑAQUE",
        "PARANAQUE HQ",
        "PARAÑAQUE HQ",
    },
    "CEBU": {
        "CEBU",
        "CEBU CITY",
    },
    "CDO": {
        "CDO",
        "CAGAYAN DE ORO",
        "CAGAYAN DE ORO CITY",
    },
    "DAVAO": {
        "DAVAO",
        "DAVAO CITY",
    },
}

QTY_EPS = 1e-9


@dataclass
class CostBuildResult:
    summary: pd.DataFrame
    detail: pd.DataFrame


def _clean(value: Any) -> str:
    if pd.isna(value):
        return ""

    return (
        str(value)
        .strip()
        .upper()
        .replace("Ñ", "N")
    )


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
        | text.isin(
            {
                "TRUE",
                "T",
                "YES",
                "Y",
                "1",
                "1.0",
                "READY",
                "APPROVED",
            }
        )
    ).fillna(False).astype(bool)


def _hub_aliases(
    hub: str,
) -> set[str]:
    key = _clean(hub)

    values = (
        HUB_ALIASES.get(
            key,
            {key},
        )
    )

    return {
        _clean(value)
        for value in values
    }


def _weighted_reference_cost(
    frame: pd.DataFrame,
) -> tuple[float | None, str, int]:
    """
    Combine historical route-cost rows into one representative shipment cost.

    Priority of weights:
    1. Historical_Shipment_Count
    2. Cost_Sample_Count
    3. Equal row weights

    Typical_Cost is already a historical route/provider reference produced by
    the simulation input builder. This function does not invent a missing cost.
    """

    if frame.empty:
        return (
            None,
            "NO_COST_REFERENCE",
            0,
        )

    local = frame.copy()

    cost = _numeric(
        local[
            "Typical_Cost"
        ]
    )

    valid = (
        cost.notna()
        & (cost > 0)
    )

    local = local.loc[
        valid
    ].copy()

    if local.empty:
        return (
            None,
            "NO_POSITIVE_COST_REFERENCE",
            0,
        )

    local["_Cost"] = _numeric(
        local[
            "Typical_Cost"
        ]
    )

    for weight_col in [
        "Historical_Shipment_Count",
        "Cost_Sample_Count",
    ]:
        if weight_col not in local.columns:
            continue

        weights = (
            _numeric(
                local[
                    weight_col
                ]
            )
            .fillna(0.0)
            .clip(lower=0.0)
        )

        if float(
            weights.sum()
        ) > 0:
            value = float(
                np.average(
                    local["_Cost"],
                    weights=weights,
                )
            )

            return (
                value,
                f"WEIGHTED_BY_{weight_col.upper()}",
                int(
                    len(local)
                ),
            )

    return (
        float(
            local[
                "_Cost"
            ].mean()
        ),
        "EQUAL_ROUTE_ROW_WEIGHT",
        int(
            len(local)
        ),
    )


def _prepared_route_master(
    route_master: pd.DataFrame,
) -> pd.DataFrame:
    required = {
        "Movement_Type",
        "Origin",
        "Destination",
        "Transport_Mode",
        "Typical_Cost",
        "Cost_Ready_Flag",
    }

    missing = (
        required
        - set(
            route_master.columns
        )
    )

    if missing:
        raise ValueError(
            "SIM_ROUTE_PARAMETER_MASTER is missing: "
            + ", ".join(
                sorted(
                    missing
                )
            )
        )

    local = route_master.copy()

    local[
        "Movement_Type"
    ] = (
        local[
            "Movement_Type"
        ]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    local[
        "Origin_Key"
    ] = local[
        "Origin"
    ].map(
        _clean
    )

    local[
        "Destination_Key"
    ] = local[
        "Destination"
    ].map(
        _clean
    )

    local[
        "Transport_Mode"
    ] = (
        local[
            "Transport_Mode"
        ]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    local[
        "_Cost_Ready"
    ] = _truthy(
        local[
            "Cost_Ready_Flag"
        ]
    )

    local[
        "Typical_Cost"
    ] = _numeric(
        local[
            "Typical_Cost"
        ]
    )

    return local


def _stock_transfer_cost(
    *,
    events: pd.DataFrame,
    route_master: pd.DataFrame,
    scenario: str,
) -> tuple[
    float | None,
    str,
    list[dict[str, Any]],
    list[str],
]:
    """
    Cost Manila -> satellite stock-transfer dispatch records.

    Transfer costs require an exact historical movement/origin/destination/mode
    reference. No pooled customer-delivery proxy is used here.
    """

    if scenario == CENTRALIZED:
        return (
            0.0,
            "READY_NOT_APPLICABLE",
            [
                {
                    "Scenario": scenario,
                    "Cost_Layer": "STOCK_TRANSFER_TRANSPORT",
                    "Movement": "MANILA_TO_SATELLITE",
                    "Status": "READY_NOT_APPLICABLE",
                    "Cost_PHP": 0.0,
                    "Notes": (
                        "Centralized scenario has no Manila-to-satellite "
                        "stock-transfer movement."
                    ),
                }
            ],
            [],
        )

    if (
        events.empty
        or "Event_Type"
        not in events.columns
    ):
        return (
            None,
            "NOT_READY_EVENT_LOG_MISSING",
            [],
            [
                "Stock-transfer event log is unavailable."
            ],
        )

    transfers = events[
        events[
            "Event_Type"
        ]
        .astype("string")
        .eq(
            "STOCK_TRANSFER_DISPATCH"
        )
    ].copy()

    if transfers.empty:
        return (
            0.0,
            "READY_NO_DISPATCHES",
            [
                {
                    "Scenario": scenario,
                    "Cost_Layer": "STOCK_TRANSFER_TRANSPORT",
                    "Movement": "MANILA_TO_SATELLITE",
                    "Status": "READY_NO_DISPATCHES",
                    "Cost_PHP": 0.0,
                    "Notes": (
                        "No stock-transfer dispatches occurred in the run."
                    ),
                }
            ],
            [],
        )

    needed = {
        "Hub_ID",
        "Primary_Hub",
        "Transport_Mode",
    }

    missing = (
        needed
        - set(
            transfers.columns
        )
    )

    if missing:
        return (
            None,
            "NOT_READY_TRANSFER_EVENT_FIELDS",
            [],
            [
                "Stock-transfer events are missing: "
                + ", ".join(
                    sorted(
                        missing
                    )
                )
            ],
        )

    routes = _prepared_route_master(
        route_master
    )

    routes = routes[
        routes[
            "Movement_Type"
        ].eq(
            "TRANSFER_REPLENISHMENT"
        )
        & routes[
            "_Cost_Ready"
        ]
    ].copy()

    detail: list[
        dict[str, Any]
    ] = []

    blockers: list[str] = []

    total = 0.0

    grouped = (
        transfers.groupby(
            [
                "Hub_ID",
                "Primary_Hub",
                "Transport_Mode",
            ],
            dropna=False,
        )
        .size()
        .reset_index(
            name="Event_Count"
        )
    )

    for _, row in grouped.iterrows():
        origin = _clean(
            row[
                "Hub_ID"
            ]
        )

        destination = _clean(
            row[
                "Primary_Hub"
            ]
        )

        mode = _clean(
            row[
                "Transport_Mode"
            ]
        )

        event_count = int(
            row[
                "Event_Count"
            ]
        )

        match = routes[
            routes[
                "Origin_Key"
            ].isin(
                _hub_aliases(
                    origin
                )
            )
            & routes[
                "Destination_Key"
            ].isin(
                _hub_aliases(
                    destination
                )
            )
            & routes[
                "Transport_Mode"
            ].eq(
                mode
            )
        ].copy()

        unit_cost, weighting, matched_rows = (
            _weighted_reference_cost(
                match
            )
        )

        if unit_cost is None:
            blockers.append(
                (
                    "No historical stock-transfer cost for "
                    f"{origin}->{destination} mode={mode}."
                )
            )

            detail.append(
                {
                    "Scenario": scenario,
                    "Cost_Layer": "STOCK_TRANSFER_TRANSPORT",
                    "Movement": (
                        f"{origin}->{destination}"
                    ),
                    "Transport_Mode": mode,
                    "Event_Count": event_count,
                    "Reference_Unit_Cost_PHP": np.nan,
                    "Cost_PHP": np.nan,
                    "Status": "NOT_READY_NO_EXACT_ROUTE_COST",
                    "Cost_Basis": (
                        "EXACT_HISTORICAL_ROUTE_MODE_REQUIRED"
                    ),
                    "Reference_Row_Count": matched_rows,
                    "Notes": (
                        "No cost is substituted with zero."
                    ),
                }
            )

            continue

        extended = (
            float(
                unit_cost
            )
            * event_count
        )

        total += extended

        detail.append(
            {
                "Scenario": scenario,
                "Cost_Layer": "STOCK_TRANSFER_TRANSPORT",
                "Movement": (
                    f"{origin}->{destination}"
                ),
                "Transport_Mode": mode,
                "Event_Count": event_count,
                "Reference_Unit_Cost_PHP": float(
                    unit_cost
                ),
                "Cost_PHP": float(
                    extended
                ),
                "Status": "READY_HISTORICAL_ROUTE_COST",
                "Cost_Basis": weighting,
                "Reference_Row_Count": matched_rows,
                "Notes": (
                    "Typical historical cost applied per simulated "
                    "stock-transfer dispatch."
                ),
            }
        )

    if blockers:
        return (
            None,
            "NOT_READY_INCOMPLETE_ROUTE_COVERAGE",
            detail,
            blockers,
        )

    return (
        float(
            total
        ),
        "READY_HISTORICAL_ROUTE_COST",
        detail,
        [],
    )



def _prepare_two_go_land_inputs(
    *,
    scenario: str,
    two_go_rates: pd.DataFrame,
    two_go_land_map: pd.DataFrame,
    shipping_weights: pd.DataFrame,
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    list[str],
]:
    """
    Normalize and validate the three prepared 2GO fallback inputs.

    Important boundary
    ------------------
    The rate-group map is scenario-specific. Matching only Hub_ID + Region can
    duplicate Manila rows because the same Manila geography appears in both
    CENTRALIZED and DECENTRALIZED scenario records.
    """
    blockers: list[str] = []

    if two_go_rates is None or two_go_rates.empty:
        blockers.append("2GO rate reference is unavailable or empty.")
        rates = pd.DataFrame()
    else:
        rates = two_go_rates.copy()

    if two_go_land_map is None or two_go_land_map.empty:
        blockers.append("2GO LAND rate-group map is unavailable or empty.")
        mapping = pd.DataFrame()
    else:
        mapping = two_go_land_map.copy()

    if shipping_weights is None or shipping_weights.empty:
        blockers.append("Shipping-weight normalization reference is unavailable or empty.")
        weights = pd.DataFrame()
    else:
        weights = shipping_weights.copy()

    if blockers:
        return rates, mapping, weights, blockers

    required_rate_cols = {
        "Rate_Card",
        "Rate_Group",
        "Weight_Threshold_KG",
        "Base_Rate_First_Threshold_PHP",
        "Excess_Rate_Per_KG_PHP",
    }
    missing_rate_cols = required_rate_cols - set(rates.columns)
    if missing_rate_cols:
        blockers.append(
            "2GO rate reference is missing: "
            + ", ".join(sorted(missing_rate_cols))
        )

    required_map_cols = {
        "Hub_ID",
        "Region",
        "Rate_Group",
    }
    missing_map_cols = required_map_cols - set(mapping.columns)
    if missing_map_cols:
        blockers.append(
            "2GO LAND map is missing: "
            + ", ".join(sorted(missing_map_cols))
        )

    required_weight_cols = {
        "Product_ID",
        "Shipping_Weight_KG",
    }
    missing_weight_cols = required_weight_cols - set(weights.columns)
    if missing_weight_cols:
        blockers.append(
            "Shipping-weight reference is missing: "
            + ", ".join(sorted(missing_weight_cols))
        )

    if blockers:
        return rates, mapping, weights, blockers

    rates["Rate_Card"] = (
        rates["Rate_Card"].astype("string").str.strip().str.upper()
    )
    rates["Rate_Group"] = (
        rates["Rate_Group"].astype("string").map(_clean)
    )
    rates = rates[rates["Rate_Card"].eq("LAND_AIR_WEIGHT")].copy()

    if "Rate_Ready_Flag" in rates.columns:
        rates = rates[_truthy(rates["Rate_Ready_Flag"])].copy()

    for col in [
        "Weight_Threshold_KG",
        "Base_Rate_First_Threshold_PHP",
        "Excess_Rate_Per_KG_PHP",
        "VAT_Rate",
    ]:
        if col not in rates.columns:
            rates[col] = 0.0 if col == "VAT_Rate" else np.nan
        rates[col] = _numeric(rates[col])

    rates["VAT_Rate"] = rates["VAT_Rate"].fillna(0.0)

    invalid_rate = (
        rates["Weight_Threshold_KG"].isna()
        | rates["Weight_Threshold_KG"].le(0)
        | rates["Base_Rate_First_Threshold_PHP"].isna()
        | rates["Base_Rate_First_Threshold_PHP"].lt(0)
        | rates["Excess_Rate_Per_KG_PHP"].isna()
        | rates["Excess_Rate_Per_KG_PHP"].lt(0)
    )
    if invalid_rate.any():
        blockers.append(
            "2GO LAND/AIR rate reference contains invalid threshold/base/excess values."
        )

    duplicate_rate_groups = (
        rates.groupby("Rate_Group", dropna=False)
        .size()
        .loc[lambda s: s.gt(1)]
    )
    if not duplicate_rate_groups.empty:
        blockers.append(
            "2GO LAND/AIR rate reference has duplicate ready Rate_Group rows: "
            + ", ".join(str(x) for x in duplicate_rate_groups.index.tolist())
        )

    mapping["Hub_ID"] = mapping["Hub_ID"].astype("string").map(_clean)
    mapping["Region"] = mapping["Region"].astype("string").map(_clean)
    mapping["Rate_Group"] = mapping["Rate_Group"].astype("string").map(_clean)

    scenario_key = _clean(scenario)
    if "Scenario" in mapping.columns:
        mapping["Scenario"] = mapping["Scenario"].astype("string").map(_clean)
        mapping = mapping[mapping["Scenario"].eq(scenario_key)].copy()

    if "Mapping_Ready_Flag" in mapping.columns:
        mapping = mapping[_truthy(mapping["Mapping_Ready_Flag"])].copy()

    map_key_cols = ["Hub_ID", "Region"]
    conflicting = (
        mapping.groupby(map_key_cols, dropna=False)["Rate_Group"]
        .nunique(dropna=False)
        .loc[lambda s: s.gt(1)]
    )
    if not conflicting.empty:
        keys = [f"{hub}->{region}" for hub, region in conflicting.index.tolist()]
        blockers.append(
            "2GO LAND map has conflicting Rate_Group values for: "
            + ", ".join(keys)
        )

    # Identical duplicate rows add no information and would duplicate event rows
    # in a merge, so collapse them after conflict checking.
    mapping = mapping.drop_duplicates(
        subset=["Hub_ID", "Region", "Rate_Group"],
        keep="first",
    )

    weights["Product_ID"] = weights["Product_ID"].astype("string").str.strip()
    weights["Shipping_Weight_KG"] = _numeric(weights["Shipping_Weight_KG"])

    if "2GO_Weight_Band_Status" not in weights.columns:
        weights["2GO_Weight_Band_Status"] = pd.NA

    duplicate_products = (
        weights.groupby("Product_ID", dropna=False).size().loc[lambda s: s.gt(1)]
    )
    if not duplicate_products.empty:
        blockers.append(
            "Shipping-weight reference has duplicate Product_ID rows: "
            + ", ".join(str(x) for x in duplicate_products.index.tolist()[:20])
        )

    return rates, mapping, weights, blockers


def _two_go_weight_charge(
    *,
    shipment_weight_kg: float,
    rate_row: pd.Series,
) -> float:
    """
    Calculate the prepared 2GO Land/Air weight charge.

    The source workbook applies a flat base charge through the first weight
    threshold (5 kg in the prepared 2024 card), then an excess rate per kg.
    VAT is applied to the freight subtotal. Optional transaction-specific
    charges (valuation, collection, crating, perishability, TFI, fuel, peak,
    BSA, document stamp) are intentionally excluded unless event-level inputs
    are later approved and supplied.
    """
    threshold = float(rate_row["Weight_Threshold_KG"])
    base = float(rate_row["Base_Rate_First_Threshold_PHP"])
    excess_rate = float(rate_row["Excess_Rate_Per_KG_PHP"])
    vat_rate = float(rate_row.get("VAT_Rate", 0.0) or 0.0)

    weight = max(float(shipment_weight_kg), 0.0)
    freight = base + max(weight - threshold, 0.0) * excess_rate
    return float(freight * (1.0 + vat_rate))


def _two_go_land_delivery_fallback(
    *,
    deliveries: pd.DataFrame,
    scenario: str,
    two_go_rates: pd.DataFrame,
    two_go_land_map: pd.DataFrame,
    shipping_weights: pd.DataFrame,
) -> tuple[
    float | None,
    list[dict[str, Any]],
    list[str],
]:
    """
    Cost LAND customer-delivery events when no historical origin+mode cost exists.

    Cost hierarchy:
    1. Historical customer-delivery origin+mode evidence (handled by caller).
    2. Prepared 2GO 2024 LAND/AIR weight rate card.
    3. No silent zero substitution.

    Residual products without a validated numeric weight use the first-5-kg base
    band as an explicit provisional lower-bound cost. Their exact weight is not
    fabricated and the output remains traceable through Weight_Status/Status.
    """
    detail: list[dict[str, Any]] = []
    blockers: list[str] = []

    if deliveries.empty:
        return 0.0, detail, blockers

    needed = {"Hub_ID", "Region", "Product_ID"}
    missing = needed - set(deliveries.columns)
    if missing:
        return (
            None,
            [],
            [
                "2GO fallback delivery events are missing: "
                + ", ".join(sorted(missing))
            ],
        )

    qty_col = next(
        (
            col
            for col in [
                "Quantity",
                "Delivered_Qty",
                "Fulfilled_Qty",
                "Requested_Qty",
            ]
            if col in deliveries.columns
        ),
        None,
    )
    if qty_col is None:
        return (
            None,
            [],
            ["2GO fallback cannot identify a delivery quantity field."],
        )

    rates, mapping, weights, prep_blockers = _prepare_two_go_land_inputs(
        scenario=scenario,
        two_go_rates=two_go_rates,
        two_go_land_map=two_go_land_map,
        shipping_weights=shipping_weights,
    )
    if prep_blockers:
        return None, [], prep_blockers

    local = deliveries.copy()
    local["Hub_ID"] = local["Hub_ID"].astype("string").map(_clean)
    local["Region"] = local["Region"].astype("string").map(_clean)
    local["Product_ID"] = local["Product_ID"].astype("string").str.strip()
    local["_Delivery_Qty"] = _numeric(local[qty_col])

    invalid_qty = local["_Delivery_Qty"].isna() | local["_Delivery_Qty"].lt(0)
    if invalid_qty.any():
        bad = int(invalid_qty.sum())
        blockers.append(f"2GO fallback has {bad} delivery events with invalid quantity.")
        local = local[~invalid_qty].copy()

    if local.empty:
        return None, [], blockers or ["2GO fallback has no valid delivery events."]

    local = local.merge(
        mapping[["Hub_ID", "Region", "Rate_Group"]],
        on=["Hub_ID", "Region"],
        how="left",
        validate="many_to_one",
    )

    missing_mapping = local["Rate_Group"].isna()
    if missing_mapping.any():
        missing_pairs = (
            local.loc[missing_mapping, ["Hub_ID", "Region"]]
            .drop_duplicates()
            .apply(lambda r: f"{r['Hub_ID']}->{r['Region']}", axis=1)
            .tolist()
        )
        blockers.append(
            "No ready 2GO LAND rate-group mapping for: "
            + ", ".join(missing_pairs)
        )

    rate_cols = [
        "Rate_Group",
        "Weight_Threshold_KG",
        "Base_Rate_First_Threshold_PHP",
        "Excess_Rate_Per_KG_PHP",
        "VAT_Rate",
    ]
    local = local.merge(
        rates[rate_cols],
        on="Rate_Group",
        how="left",
        validate="many_to_one",
    )

    missing_rate = local["Weight_Threshold_KG"].isna()
    if missing_rate.any():
        groups = (
            local.loc[missing_rate, "Rate_Group"]
            .dropna()
            .astype(str)
            .drop_duplicates()
            .tolist()
        )
        blockers.append(
            "No ready 2GO LAND/AIR rate row for group(s): "
            + ", ".join(groups)
        )

    weight_cols = [
        "Product_ID",
        "Shipping_Weight_KG",
        "2GO_Weight_Band_Status",
    ]
    local = local.merge(
        weights[weight_cols],
        on="Product_ID",
        how="left",
        validate="many_to_one",
    )

    numeric_weight = (
        local["Shipping_Weight_KG"].notna()
        & local["Shipping_Weight_KG"].gt(0)
    )
    first_band = (
        local["2GO_Weight_Band_Status"]
        .astype("string")
        .str.strip()
        .str.upper()
        .eq("FIRST_5KG_BAND_ONLY")
    )

    local["Weight_Status"] = "PROVISIONAL_UNRESOLVED_WEIGHT"
    local.loc[numeric_weight, "Weight_Status"] = "READY_NUMERIC_WEIGHT"
    local.loc[~numeric_weight & first_band, "Weight_Status"] = "READY_FIRST_5KG_BAND"

    local["_Shipment_Weight_For_Cost_KG"] = local["Weight_Threshold_KG"]
    local.loc[numeric_weight, "_Shipment_Weight_For_Cost_KG"] = (
        local.loc[numeric_weight, "Shipping_Weight_KG"]
        * local.loc[numeric_weight, "_Delivery_Qty"]
    )

    ready_to_cost = (
        local["Rate_Group"].notna()
        & local["Weight_Threshold_KG"].notna()
        & local["Base_Rate_First_Threshold_PHP"].notna()
        & local["Excess_Rate_Per_KG_PHP"].notna()
    )

    if not ready_to_cost.all():
        local = local[ready_to_cost].copy()

    if local.empty:
        return None, [], blockers or ["No 2GO fallback events are costable."]

    excess_weight = (
        local["_Shipment_Weight_For_Cost_KG"]
        - local["Weight_Threshold_KG"]
    ).clip(lower=0.0)

    local["_Freight_Before_VAT_PHP"] = (
        local["Base_Rate_First_Threshold_PHP"]
        + excess_weight * local["Excess_Rate_Per_KG_PHP"]
    )
    local["_Cost_PHP"] = (
        local["_Freight_Before_VAT_PHP"]
        * (1.0 + local["VAT_Rate"].fillna(0.0))
    )

    # Keep the exact event-level calculation but emit compact auditable detail.
    local["Status"] = "READY_2GO_FALLBACK"
    residual = local["Weight_Status"].eq("PROVISIONAL_UNRESOLVED_WEIGHT")
    local.loc[residual, "Status"] = (
        "PROVISIONAL_2GO_BASE_RATE_WEIGHT_UNRESOLVED"
    )
    local["_Ready_Shipment_Weight_KG"] = np.nan
    local.loc[numeric_weight, "_Ready_Shipment_Weight_KG"] = (
        local.loc[numeric_weight, "_Shipment_Weight_For_Cost_KG"]
    )

    group_cols = [
        "Hub_ID",
        "Region",
        "Product_ID",
        "Rate_Group",
        "Weight_Status",
        "Status",
    ]
    grouped = (
        local.groupby(group_cols, dropna=False)
        .agg(
            Event_Count=("Product_ID", "size"),
            Delivery_Qty=("_Delivery_Qty", "sum"),
            Shipment_Weight_KG=("_Ready_Shipment_Weight_KG", "sum"),
            Cost_PHP=("_Cost_PHP", "sum"),
        )
        .reset_index()
    )

    # Sum of all-NaN is 0 by default; exact shipment weight is reportable only
    # when a numeric unit weight was actually available. First-band-only and
    # residual unresolved rows deliberately keep exact kg unknown.
    non_numeric_group = ~grouped["Weight_Status"].eq("READY_NUMERIC_WEIGHT")
    grouped.loc[non_numeric_group, "Shipment_Weight_KG"] = np.nan

    for _, row in grouped.iterrows():
        detail.append(
            {
                "Scenario": _clean(scenario),
                "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                "Movement": f"{row['Hub_ID']}->CUSTOMER",
                "Hub_ID": row["Hub_ID"],
                "Region": row["Region"],
                "Product_ID": row["Product_ID"],
                "Transport_Mode": "LAND",
                "Event_Count": int(row["Event_Count"]),
                "Delivery_Qty": float(row["Delivery_Qty"]),
                "Shipment_Weight_KG": (
                    float(row["Shipment_Weight_KG"])
                    if pd.notna(row["Shipment_Weight_KG"])
                    else np.nan
                ),
                "Rate_Group": row["Rate_Group"],
                "Reference_Unit_Cost_PHP": np.nan,
                "Cost_PHP": float(row["Cost_PHP"]),
                "Status": row["Status"],
                "Cost_Basis": "2GO_RATE_CALCULATOR_2024",
                "Reference_Row_Count": 1,
                "Weight_Status": row["Weight_Status"],
                "Notes": (
                    "2GO fallback applied because no historical LAND "
                    "customer-delivery origin+mode cost is available. "
                    "Residual unresolved weights use only the first-5-kg "
                    "base band as a provisional lower-bound charge."
                ),
            }
        )

    total = float(local["_Cost_PHP"].sum())
    return total, detail, blockers

def _customer_delivery_cost_proxy(
    *,
    events: pd.DataFrame,
    route_master: pd.DataFrame,
    scenario: str,
    allow_provisional_proxy: bool,
    two_go_rates: pd.DataFrame,
    two_go_land_map: pd.DataFrame,
    shipping_weights: pd.DataFrame,
    two_go_port_cluster_map: pd.DataFrame | None = None,
) -> tuple[
    float | None,
    float | None,
    str,
    list[dict[str, Any]],
    list[str],
]:
    """
    Build the customer-delivery transportation cost proxy.

    DELIVERY_COMPLETED rows can contain partial-fulfillment fragments.
    Transportation cost is therefore applied after consolidation to a
    logical shipment proxy:

        Order_ID x Product_ID x Region x Hub_ID x Transport_Mode

    Historical SEA delivery cost is pooled by fulfillment origin,
    transport mode, and broad destination region. The existing
    SIM_2GO_PORT_CLUSTER_MAP is used only as the traceable geographic
    normalization for historical destinations.

    LAND movements without a historical origin+mode reference use the
    prepared 2GO rate card after logical-shipment consolidation.

    The result remains provisional. allow_provisional_proxy is retained for
    caller compatibility; it is not evidence of methodological approval.
    """

    if (
        events.empty
        or "Event_Type" not in events.columns
    ):
        return (
            None,
            None,
            "NOT_READY_EVENT_LOG_MISSING",
            [],
            ["Customer delivery event log is unavailable."],
        )

    deliveries = events[
        events["Event_Type"]
        .astype("string")
        .eq("DELIVERY_COMPLETED")
    ].copy()

    if deliveries.empty:
        return (
            None,
            0.0,
            "PROVISIONAL_NO_DELIVERIES",
            [],
            [CUSTOMER_COST_REVIEW_BLOCKER],
        )

    needed = {
        "Order_ID",
        "Product_ID",
        "Region",
        "Hub_ID",
        "Transport_Mode",
    }

    missing = needed - set(deliveries.columns)

    if missing:
        return (
            None,
            None,
            "NOT_READY_DELIVERY_EVENT_FIELDS",
            [],
            [
                "Customer delivery events are missing: "
                + ", ".join(sorted(missing))
            ],
        )

    qty_col = next(
        (
            col
            for col in [
                "Quantity",
                "Delivered_Qty",
                "Fulfilled_Qty",
                "Requested_Qty",
            ]
            if col in deliveries.columns
        ),
        None,
    )

    if qty_col is None:
        return (
            None,
            None,
            "NOT_READY_DELIVERY_EVENT_FIELDS",
            [],
            [
                "Customer delivery events do not contain a usable "
                "delivery quantity field."
            ],
        )

    detail: list[dict[str, Any]] = []
    blockers: list[str] = []
    provisional_total = 0.0

    local = deliveries.copy()

    local["Order_ID"] = (
        local["Order_ID"]
        .astype("string")
        .str.strip()
    )

    local["Product_ID"] = (
        local["Product_ID"]
        .astype("string")
        .str.strip()
    )

    local["Hub_ID"] = (
        local["Hub_ID"]
        .astype("string")
        .map(_clean)
    )

    local["Region"] = (
        local["Region"]
        .astype("string")
        .map(_clean)
    )

    local["Transport_Mode"] = (
        local["Transport_Mode"]
        .astype("string")
        .map(_clean)
    )

    local["_Delivery_Qty"] = _numeric(
        local[qty_col]
    )

    invalid_qty = (
        local["_Delivery_Qty"].isna()
        | local["_Delivery_Qty"].lt(0)
    )

    if invalid_qty.any():
        bad = int(invalid_qty.sum())

        blockers.append(
            "Customer delivery cost proxy has "
            f"{bad} DELIVERY_COMPLETED rows with invalid quantity."
        )

        local = local[
            ~invalid_qty
        ].copy()

    if local.empty:
        return (
            None,
            None,
            "NOT_READY_DELIVERY_EVENT_FIELDS",
            [],
            blockers
            or [
                "Customer delivery cost proxy has no valid "
                "delivery rows."
            ],
        )

    logical_deliveries = (
        local.groupby(
            [
                "Order_ID",
                "Product_ID",
                "Region",
                "Hub_ID",
                "Transport_Mode",
            ],
            dropna=False,
        )
        .agg(
            Quantity=("_Delivery_Qty", "sum"),
            Raw_Event_Count=("Order_ID", "size"),
        )
        .reset_index()
    )

    grouped = (
        logical_deliveries.groupby(
            [
                "Hub_ID",
                "Transport_Mode",
                "Region",
            ],
            dropna=False,
        )
        .agg(
            Logical_Shipment_Count=("Order_ID", "size"),
            Raw_Event_Count=("Raw_Event_Count", "sum"),
        )
        .reset_index()
    )

    routes = _prepared_route_master(
        route_master
    )

    routes = routes[
        routes["Movement_Type"].eq(
            "DELIVERY_FREIGHT"
        )
        & routes["_Cost_Ready"]
    ].copy()

    destination_region_map: dict[str, str] = {}
    port_map_error: str | None = None

    if (
        two_go_port_cluster_map is None
        or two_go_port_cluster_map.empty
    ):
        port_map_error = (
            "SIM_2GO_PORT_CLUSTER_MAP is unavailable."
        )
    else:
        required = {
            "Project_Location_Alias",
            "Broad_Region",
        }

        missing_cols = (
            required
            - set(two_go_port_cluster_map.columns)
        )

        if missing_cols:
            port_map_error = (
                "SIM_2GO_PORT_CLUSTER_MAP is missing: "
                + ", ".join(sorted(missing_cols))
            )
        else:
            pm = two_go_port_cluster_map[
                [
                    "Project_Location_Alias",
                    "Broad_Region",
                ]
            ].copy()

            pm["_Destination_Key"] = (
                pm["Project_Location_Alias"]
                .astype("string")
                .str.strip()
                .str.upper()
            )

            pm["_Broad_Region"] = (
                pm["Broad_Region"]
                .astype("string")
                .str.strip()
                .str.upper()
            )

            pm = pm[
                pm["_Destination_Key"].notna()
                & pm["_Broad_Region"].notna()
            ].copy()

            conflicts = (
                pm.groupby(
                    "_Destination_Key"
                )["_Broad_Region"]
                .nunique()
            )

            conflicts = conflicts[
                conflicts.gt(1)
            ]

            if not conflicts.empty:
                port_map_error = (
                    "SIM_2GO_PORT_CLUSTER_MAP has conflicting "
                    "regional mappings for: "
                    + ", ".join(
                        conflicts.index.astype(str).tolist()
                    )
                )
            else:
                destination_region_map = (
                    pm.drop_duplicates(
                        "_Destination_Key"
                    )
                    .set_index(
                        "_Destination_Key"
                    )["_Broad_Region"]
                    .to_dict()
                )

    def broad_region_for_simulation(
        region: str,
    ) -> str | None:
        value = _clean(region)

        if "VISAYAS" in value:
            return "VISAYAS"

        if "MINDANAO" in value:
            return "MINDANAO"

        return None

    for _, row in grouped.iterrows():
        hub = _clean(
            row["Hub_ID"]
        )

        mode = _clean(
            row["Transport_Mode"]
        )

        region = _clean(
            row["Region"]
        )

        shipment_count = int(
            row["Logical_Shipment_Count"]
        )

        raw_event_count = int(
            row["Raw_Event_Count"]
        )

        match = routes[
            routes["Origin_Key"].isin(
                _hub_aliases(hub)
            )
            & routes["Transport_Mode"].eq(
                mode
            )
        ].copy()

        cost_basis_scope = (
            "HISTORICAL_ORIGIN_MODE_POOL"
        )

        broad_region = None

        if mode == "SEA":
            broad_region = (
                broad_region_for_simulation(
                    region
                )
            )

            if port_map_error is not None:
                blockers.append(
                    port_map_error
                )

                detail.append(
                    {
                        "Scenario": scenario,
                        "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                        "Movement": f"{hub}->CUSTOMER",
                        "Region": region,
                        "Transport_Mode": mode,
                        "Event_Count": raw_event_count,
                        "Logical_Shipment_Count": shipment_count,
                        "Reference_Unit_Cost_PHP": np.nan,
                        "Cost_PHP": np.nan,
                        "Status": "NOT_READY_SEA_REGION_MAP",
                        "Cost_Basis": (
                            "HISTORICAL_ORIGIN_MODE_BROAD_REGION_POOL"
                        ),
                        "Reference_Row_Count": 0,
                        "Notes": port_map_error,
                    }
                )

                continue

            if broad_region is None:
                message = (
                    "No broad-region mapping for SEA simulation "
                    f"region={region}."
                )

                blockers.append(
                    message
                )

                detail.append(
                    {
                        "Scenario": scenario,
                        "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                        "Movement": f"{hub}->CUSTOMER",
                        "Region": region,
                        "Transport_Mode": mode,
                        "Event_Count": raw_event_count,
                        "Logical_Shipment_Count": shipment_count,
                        "Reference_Unit_Cost_PHP": np.nan,
                        "Cost_PHP": np.nan,
                        "Status": "NOT_READY_SEA_REGION_MAP",
                        "Cost_Basis": (
                            "HISTORICAL_ORIGIN_MODE_BROAD_REGION_POOL"
                        ),
                        "Reference_Row_Count": 0,
                        "Notes": message,
                    }
                )

                continue

            if "Destination_Key" in match.columns:
                match["_Destination_Key"] = (
                    match["Destination_Key"]
                    .astype("string")
                    .str.strip()
                    .str.upper()
                )
            elif "Destination" in match.columns:
                match["_Destination_Key"] = (
                    match["Destination"]
                    .astype("string")
                    .str.strip()
                    .str.upper()
                )
            else:
                message = (
                    "Historical route master has no destination "
                    "field for regional SEA costing."
                )

                blockers.append(
                    message
                )

                detail.append(
                    {
                        "Scenario": scenario,
                        "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                        "Movement": f"{hub}->CUSTOMER",
                        "Region": region,
                        "Transport_Mode": mode,
                        "Event_Count": raw_event_count,
                        "Logical_Shipment_Count": shipment_count,
                        "Reference_Unit_Cost_PHP": np.nan,
                        "Cost_PHP": np.nan,
                        "Status": "NOT_READY_SEA_REGION_MAP",
                        "Cost_Basis": (
                            "HISTORICAL_ORIGIN_MODE_BROAD_REGION_POOL"
                        ),
                        "Reference_Row_Count": 0,
                        "Notes": message,
                    }
                )

                continue

            match["_Broad_Region"] = (
                match["_Destination_Key"]
                .map(
                    destination_region_map
                )
            )

            match = match[
                match["_Broad_Region"].eq(
                    broad_region
                )
            ].copy()

            cost_basis_scope = (
                "HISTORICAL_ORIGIN_MODE_BROAD_REGION_POOL"
            )

        (
            unit_cost,
            weighting,
            matched_rows,
        ) = _weighted_reference_cost(
            match
        )

        if unit_cost is None:
            if mode == "LAND":
                land_shipments = (
                    logical_deliveries[
                        logical_deliveries["Hub_ID"].eq(
                            hub
                        )
                        & logical_deliveries[
                            "Transport_Mode"
                        ].eq("LAND")
                        & logical_deliveries["Region"].eq(
                            region
                        )
                    ]
                    .copy()
                )

                (
                    two_go_total,
                    two_go_detail,
                    two_go_blockers,
                ) = _two_go_land_delivery_fallback(
                    deliveries=land_shipments,
                    scenario=scenario,
                    two_go_rates=two_go_rates,
                    two_go_land_map=two_go_land_map,
                    shipping_weights=shipping_weights,
                )

                for item in two_go_detail:
                    item_hub = _clean(
                        item.get("Hub_ID", "")
                    )

                    item_region = _clean(
                        item.get("Region", "")
                    )

                    item_product = str(
                        item.get("Product_ID", "")
                    ).strip()

                    source_rows = (
                        land_shipments[
                            land_shipments[
                                "Hub_ID"
                            ].eq(item_hub)
                            & land_shipments[
                                "Region"
                            ].eq(item_region)
                            & land_shipments[
                                "Product_ID"
                            ].astype("string")
                            .str.strip()
                            .eq(item_product)
                        ]
                    )

                    logical_count = int(
                        len(source_rows)
                    )

                    raw_count = int(
                        source_rows[
                            "Raw_Event_Count"
                        ].sum()
                    )

                    item[
                        "Logical_Shipment_Count"
                    ] = logical_count

                    item[
                        "Event_Count"
                    ] = raw_count

                    previous_notes = str(
                        item.get(
                            "Notes",
                            "",
                        )
                    ).strip()

                    item["Notes"] = (
                        "DELIVERY_COMPLETED fragments were "
                        "consolidated to logical shipment proxies "
                        "before the 2GO charge was applied. "
                        + previous_notes
                    ).strip()
                    item["Shipment_Proxy_Basis"] = SHIPMENT_PROXY_BASIS
                    item["Shipment_Conversion_Status"] = "UNVALIDATED_LOGICAL_SHIPMENT_PROXY"
                    item["Customer_Delivery_Evidence_Review_Status"] = "NOT_APPLICABLE_2GO_RATE_CARD"
                    # Keep fallback arithmetic and weight diagnostics intact.
                    if str(item.get("Status", "")).startswith("READY"):
                        item["Status"] = "PROVISIONAL_2GO_SHIPMENT_PROXY"

                if two_go_total is not None:
                    provisional_total += float(
                        two_go_total
                    )

                detail.extend(
                    two_go_detail
                )

                blockers.extend(
                    two_go_blockers
                )

                if (
                    two_go_total is None
                    and not two_go_blockers
                ):
                    blockers.append(
                        "2GO LAND fallback could not produce a "
                        "customer-delivery cost for "
                        f"origin={hub}, region={region}."
                    )

                continue

            message = (
                "No historical customer-delivery cost proxy for "
                f"origin={hub}, mode={mode}, region={region}."
            )

            blockers.append(
                message
            )

            detail.append(
                {
                    "Scenario": scenario,
                    "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                    "Movement": f"{hub}->CUSTOMER",
                    "Region": region,
                    "Transport_Mode": mode,
                    "Event_Count": raw_event_count,
                    "Logical_Shipment_Count": shipment_count,
                    "Reference_Unit_Cost_PHP": np.nan,
                    "Cost_PHP": np.nan,
                    "Status": "NOT_READY_NO_ORIGIN_MODE_COST",
                    "Cost_Basis": cost_basis_scope,
                    "Reference_Row_Count": matched_rows,
                    "Notes": message,
                }
            )

            continue

        extended = (
            float(unit_cost)
            * shipment_count
        )

        provisional_total += (
            extended
        )

        if mode == "SEA":
            notes = (
                "Historical 3PL shipment costs are pooled by "
                "fulfillment origin, modeled transport mode, and "
                f"broad destination region ({broad_region}). "
                "Existing project port-cluster normalization maps "
                "historical destinations. Split fulfillment "
                "completions are consolidated before one "
                "representative shipment charge is applied."
            )
        else:
            notes = (
                "Historical 3PL shipment costs are pooled by "
                "fulfillment origin and modeled transport mode. "
                "Split fulfillment completions are consolidated "
                "before one representative shipment charge is "
                "applied."
            )

        detail.append(
            {
                "Scenario": scenario,
                "Cost_Layer": "CUSTOMER_DELIVERY_TRANSPORT",
                "Movement": f"{hub}->CUSTOMER",
                "Region": region,
                "Transport_Mode": mode,
                "Event_Count": raw_event_count,
                "Logical_Shipment_Count": shipment_count,
                "Reference_Unit_Cost_PHP": float(
                    unit_cost
                ),
                "Cost_PHP": float(
                    extended
                ),
                "Status": "PROVISIONAL_MODEL_PROXY",
                **_delivery_reference_provenance(match),
                "Cost_Basis": (
                    cost_basis_scope
                    + "__"
                    + weighting
                ),
                "Reference_Row_Count": matched_rows,
                "Notes": notes,
            }
        )

    if blockers:
        return (
            None,
            (
                float(provisional_total)
                if provisional_total > 0
                else None
            ),
            "NOT_READY_INCOMPLETE_CUSTOMER_COST_COVERAGE",
            detail,
            [*blockers, CUSTOMER_COST_REVIEW_BLOCKER],
        )

    return (
        None,
        float(provisional_total),
        "PROVISIONAL_CUSTOMER_COST_MODEL_NEEDS_APPROVAL",
        detail,
        [CUSTOMER_COST_REVIEW_BLOCKER],
    )

def _holding_cost(
    *,
    inventory_snapshot: pd.DataFrame,
    product_master: pd.DataFrame,
    assumption_register: pd.DataFrame,
    scenario: str,
    quantity_epsilon: float = QTY_EPS,
) -> tuple[
    float | None,
    float | None,
    float | None,
    str,
    list[dict[str, Any]],
    list[str],
]:
    """
    Calculate average inventory value and holding cost when an approved annual
    holding-cost rate exists.

    Average inventory is based on the engine's on-hand quantity-time integral,
    not final inventory.
    """

    required_snapshot = {
        "Product_ID",
        "Hub_ID",
        "Average_On_Hand",
        "Availability_Tracked_Days",
    }

    missing = (
        required_snapshot
        - set(
            inventory_snapshot.columns
        )
    )

    if missing:
        return (
            None,
            None,
            None,
            "NOT_READY_AVERAGE_INVENTORY_FIELDS",
            [],
            [
                "Inventory snapshot is missing: "
                + ", ".join(
                    sorted(
                        missing
                    )
                )
            ],
        )

    required_product = {
        "Product_ID",
        "Unit_Cost",
        "Cost_Ready_Flag",
    }

    missing_product = (
        required_product
        - set(
            product_master.columns
        )
    )

    if missing_product:
        return (
            None,
            None,
            None,
            "NOT_READY_PRODUCT_COST_FIELDS",
            [],
            [
                "SIM_PRODUCT_MASTER is missing: "
                + ", ".join(
                    sorted(
                        missing_product
                    )
                )
            ],
        )

    pm = product_master.copy()

    pm[
        "Product_ID"
    ] = (
        pm[
            "Product_ID"
        ]
        .astype("string")
        .str.strip()
    )

    pm[
        "Unit_Cost"
    ] = _numeric(
        pm[
            "Unit_Cost"
        ]
    )

    pm[
        "_Cost_Ready"
    ] = _truthy(
        pm[
            "Cost_Ready_Flag"
        ]
    )

    pm = pm[
        pm[
            "_Cost_Ready"
        ]
        & pm[
            "Unit_Cost"
        ].notna()
        & (
            pm[
                "Unit_Cost"
            ] > 0
        )
    ].copy()

    # If multiple source rows exist for one simulation Product_ID, retain a
    # transparent median cost and report ambiguous products in the detail.
    cost_map = (
        pm.groupby(
            "Product_ID",
            as_index=False,
        )
        .agg(
            Unit_Cost=(
                "Unit_Cost",
                "median",
            ),
            Unit_Cost_Min=(
                "Unit_Cost",
                "min",
            ),
            Unit_Cost_Max=(
                "Unit_Cost",
                "max",
            ),
            Cost_Source_Rows=(
                "Unit_Cost",
                "size",
            ),
        )
    )

    snapshot = (
        inventory_snapshot.copy()
    )

    snapshot[
        "Product_ID"
    ] = (
        snapshot[
            "Product_ID"
        ]
        .astype("string")
        .str.strip()
    )

    snapshot[
        "Hub_ID"
    ] = snapshot[
        "Hub_ID"
    ].map(
        _clean
    )

    snapshot[
        "Average_On_Hand"
    ] = _numeric(
        snapshot[
            "Average_On_Hand"
        ]
    )

    snapshot[
        "Availability_Tracked_Days"
    ] = _numeric(
        snapshot[
            "Availability_Tracked_Days"
        ]
    )

    snapshot = snapshot.merge(
        cost_map,
        on="Product_ID",
        how="left",
    )

    # A missing unit cost only affects holding cost when that state
    # actually carries positive average inventory during the horizon.
    positive_inventory_mask = (
        snapshot[
            "Average_On_Hand"
        ].fillna(0.0)
        > quantity_epsilon
    )

    missing_cost = snapshot[
        positive_inventory_mask
        & (
            snapshot[
                "Unit_Cost"
            ].isna()
            | (
                snapshot[
                    "Unit_Cost"
                ] <= 0
            )
        )
    ].copy()

    blockers: list[str] = []

    if not missing_cost.empty:
        unresolved_avg_qty = float(
            missing_cost[
                "Average_On_Hand"
            ].fillna(0.0).sum()
        )

        blockers.append(
            (
                f"{len(missing_cost):,} positive-average-inventory "
                "Product x Hub state(s) do not have a ready positive "
                f"unit cost; unresolved average on-hand quantity="
                f"{unresolved_avg_qty:,.6f}."
            )
        )

    snapshot[
        "Average_Inventory_Value"
    ] = (
        snapshot[
            "Average_On_Hand"
        ]
        * snapshot[
            "Unit_Cost"
        ]
    )

    valid_value = snapshot[
        "Average_Inventory_Value"
    ].dropna()

    average_inventory_value = (
        float(
            valid_value.sum()
        )
        if not valid_value.empty
        else None
    )

    horizon_values = snapshot[
        "Availability_Tracked_Days"
    ].dropna()

    horizon_days = (
        float(
            horizon_values.max()
        )
        if not horizon_values.empty
        else None
    )

    # Resolve Holding_Cost_Rate_Annual only when it is explicitly applied.
    rate = None
    rate_source = "NOT_APPROVED"

    if (
        not assumption_register.empty
        and "Parameter"
        in assumption_register.columns
    ):
        assumptions = (
            assumption_register.copy()
        )

        assumptions[
            "Parameter"
        ] = (
            assumptions[
                "Parameter"
            ]
            .astype("string")
            .str.strip()
        )

        match = assumptions[
            assumptions[
                "Parameter"
            ].eq(
                "Holding_Cost_Rate_Annual"
            )
        ].copy()

        if not match.empty:
            row = match.iloc[
                -1
            ]

            value = pd.to_numeric(
                pd.Series(
                    [
                        row.get(
                            "Value",
                            np.nan,
                        )
                    ]
                ),
                errors="coerce",
            ).iloc[0]

            applied = False

            if "Applied_Flag" in match.columns:
                applied = bool(
                    _truthy(
                        pd.Series(
                            [
                                row.get(
                                    "Applied_Flag",
                                    False,
                                )
                            ]
                        )
                    ).iloc[0]
                )

            if (
                pd.notna(
                    value
                )
                and float(
                    value
                ) > 0
                and float(
                    value
                ) <= 1
                and applied
            ):
                rate = float(
                    value
                )
                rate_source = str(
                    row.get(
                        "Source",
                        "APPROVED_ASSUMPTION",
                    )
                )
            else:
                blockers.append(
                    (
                        "Holding_Cost_Rate_Annual is not yet an approved "
                        "applied positive proportion."
                    )
                )
        else:
            blockers.append(
                (
                    "Holding_Cost_Rate_Annual is absent from "
                    "SIM_ASSUMPTION_REGISTER."
                )
            )

    else:
        blockers.append(
            "SIM_ASSUMPTION_REGISTER is unavailable."
        )

    detail: list[
        dict[str, Any]
    ] = []

    # Preserve unresolved quantity exposure for live cross-scenario validation.
    # These rows never assign a replacement unit cost or monetary amount.
    for _, state in missing_cost.iterrows():
        detail.append({
            "Scenario": scenario,
            "Cost_Layer": "INVENTORY_HOLDING_UNRESOLVED",
            "Product_ID": state["Product_ID"],
            "Hub_ID": state["Hub_ID"],
            "Average_On_Hand": float(state["Average_On_Hand"]),
            "Cost_PHP": np.nan,
            "Status": "NOT_READY_UNIT_COST",
            "Notes": "Positive average inventory lacks a ready positive unit cost; absolute holding cost remains unresolved.",
        })

    for hub, group in snapshot.groupby(
        "Hub_ID",
        dropna=False,
    ):
        value = _numeric(
            group[
                "Average_Inventory_Value"
            ]
        ).sum(
            min_count=1
        )

        detail.append(
            {
                "Scenario": scenario,
                "Cost_Layer": "INVENTORY_HOLDING",
                "Movement": (
                    f"AVERAGE_INVENTORY_VALUE@{hub}"
                ),
                "Hub_ID": hub,
                "Average_Inventory_Value_PHP": (
                    float(value)
                    if pd.notna(
                        value
                    )
                    else np.nan
                ),
                "Holding_Cost_Rate_Annual": (
                    rate
                    if rate is not None
                    else np.nan
                ),
                "Cost_PHP": np.nan,
                "Status": (
                    "READY_VALUE_ONLY_RATE_PENDING"
                    if rate is None
                    else "READY_RATE_AVAILABLE"
                ),
                "Cost_Basis": (
                    "AVERAGE_ON_HAND_X_UNIT_COST"
                ),
                "Notes": (
                    "Average on-hand is derived from the quantity-time "
                    "integral over the fixed simulation horizon."
                ),
            }
        )

    if (
        average_inventory_value is None
        or horizon_days is None
        or missing_cost.shape[0] > 0
        or rate is None
    ):
        return (
            None,
            average_inventory_value,
            rate,
            "NOT_READY",
            detail,
            blockers,
        )

    holding_cost = (
        float(
            average_inventory_value
        )
        * float(
            rate
        )
        * float(
            horizon_days
        )
        / 365.0
    )

    for row in detail:
        if pd.notna(
            row.get(
                "Average_Inventory_Value_PHP",
                np.nan,
            )
        ):
            row[
                "Cost_PHP"
            ] = (
                float(
                    row[
                        "Average_Inventory_Value_PHP"
                    ]
                )
                * float(
                    rate
                )
                * float(
                    horizon_days
                )
                / 365.0
            )

            row[
                "Status"
            ] = "READY"

            row[
                "Notes"
            ] = (
                str(
                    row[
                        "Notes"
                    ]
                )
                + f" Holding rate source: {rate_source}."
            )

    return (
        float(
            holding_cost
        ),
        float(
            average_inventory_value
        ),
        float(
            rate
        ),
        "READY",
        detail,
        blockers,
    )


def _facility_cost(
    *,
    operating_cost_reference: pd.DataFrame,
    inventory_snapshot: pd.DataFrame,
    scenario: str,
    active_hubs: set[str] | None = None,
) -> tuple[
    float | None,
    float | None,
    str,
    list[dict[str, Any]],
    list[str],
]:
    """
    Apply direct-use operating/facility rows over the simulation horizon.

    Existing source values remain provisional because MedTek supplied one
    reference month. Missing Manila employee cost is not silently zeroed.
    """

    required = {
        "Hub_ID",
        "Cost_Component",
        "TLC_Use_Status",
        "TLC_Weekly_Cost",
    }

    missing = (
        required
        - set(
            operating_cost_reference.columns
        )
    )

    if missing:
        return (
            None,
            None,
            "NOT_READY_OPERATING_COST_FIELDS",
            [],
            [
                "SIM_OPERATING_COST_REFERENCE is missing: "
                + ", ".join(
                    sorted(
                        missing
                    )
                )
            ],
        )

    scenario_hubs = SCENARIO_HUBS[scenario] if active_hubs is None else active_hubs

    local = (
        operating_cost_reference.copy()
    )

    local[
        "Hub_ID"
    ] = local[
        "Hub_ID"
    ].map(
        _clean
    )

    local[
        "TLC_Weekly_Cost"
    ] = _numeric(
        local[
            "TLC_Weekly_Cost"
        ]
    )

    local = local[
        local[
            "Hub_ID"
        ].isin(
            scenario_hubs
        )
        & local[
            "TLC_Use_Status"
        ].astype(
            "string"
        ).str.upper().eq(
            "INCLUDED_PROVISIONAL"
        )
    ].copy()

    horizon_days = None

    if (
        not inventory_snapshot.empty
        and "Availability_Tracked_Days"
        in inventory_snapshot.columns
    ):
        values = _numeric(
            inventory_snapshot[
                "Availability_Tracked_Days"
            ]
        ).dropna()

        if not values.empty:
            horizon_days = float(
                values.max()
            )

    if horizon_days is None:
        return (
            None,
            None,
            "NOT_READY_SIMULATION_HORIZON",
            [],
            [
                "Simulation horizon is unavailable for operating-cost scaling."
            ],
        )

    horizon_weeks = (
        float(
            horizon_days
        )
        / 7.0
    )

    detail: list[
        dict[str, Any]
    ] = []

    blockers: list[str] = []

    known_total = 0.0

    for hub in sorted(
        scenario_hubs
    ):
        hub_rows = local[
            local[
                "Hub_ID"
            ].eq(
                hub
            )
        ].copy()

        if hub_rows.empty:
            blockers.append(
                (
                    f"No direct-use operating cost rows exist for active "
                    f"scenario hub {hub}."
                )
            )

            detail.append(
                {
                    "Scenario": scenario,
                    "Cost_Layer": "FACILITY_WAREHOUSE",
                    "Hub_ID": hub,
                    "Movement": (
                        f"OPERATING_COST@{hub}"
                    ),
                    "Cost_PHP": np.nan,
                    "Status": "NOT_READY_NO_DIRECT_COST_ROWS",
                    "Cost_Basis": "ONE_MONTH_REFERENCE_SCALED_WEEKLY",
                    "Notes": (
                        "Missing facility cost is not replaced with zero."
                    ),
                }
            )

            continue

        weekly = float(
            hub_rows[
                "TLC_Weekly_Cost"
            ].sum(
                min_count=1
            )
        )

        extended = (
            weekly
            * horizon_weeks
        )

        known_total += extended

        detail.append(
            {
                "Scenario": scenario,
                "Cost_Layer": "FACILITY_WAREHOUSE",
                "Hub_ID": hub,
                "Movement": (
                    f"OPERATING_COST@{hub}"
                ),
                "Reference_Weekly_Cost_PHP": weekly,
                "Cost_PHP": extended,
                "Status": "PROVISIONAL_ONE_MONTH_BASELINE",
                "Cost_Basis": "ONE_MONTH_REFERENCE_X_12_DIV_52",
                "Notes": (
                    "Direct-use operating rows only. Gas and vehicle "
                    "maintenance remain excluded while transport double "
                    "counting is unresolved."
                ),
            }
        )

    # Known current data gap: Manila has utilities but no HQ employee-cost
    # baseline. Detect it rather than hard-code a peso zero.
    manila = local[
        local[
            "Hub_ID"
        ].eq(
            CENTRAL_HUB
        )
    ].copy()

    employee_text = (
        manila[
            "Cost_Component"
        ]
        .astype("string")
        .str.upper()
    )

    if "Cost_Category" in manila.columns:
        employee_text = (
            employee_text.fillna("")
            + " "
            + manila[
                "Cost_Category"
            ]
            .astype("string")
            .fillna("")
            .str.upper()
        )

    employee_pattern = (
        "SALARY|ALLOWANCE|STATUTORY|EMPLOYEE|PAYROLL|WAGE"
    )

    manila_employee_present = bool(
        employee_text.str.contains(
            employee_pattern,
            regex=True,
            na=False,
        ).any()
    )

    if not manila_employee_present:
        blockers.append(
            (
                "Manila/HQ employee operating cost is not present in the "
                "direct-use operating-cost baseline; it is not treated as zero."
            )
        )

    if blockers:
        return (
            None,
            float(
                known_total
            ),
            "PROVISIONAL_INCOMPLETE",
            detail,
            blockers,
        )

    return (
        float(
            known_total
        ),
        float(
            known_total
        ),
        "READY_PROVISIONAL_MONTHLY_BASELINE",
        detail,
        [],
    )


def _supplier_inbound_cost_status(
    inbound_cost_reference: pd.DataFrame,
    scenario: str,
) -> tuple[
    float | None,
    str,
    list[dict[str, Any]],
    list[str],
]:
    """
    Supplier -> Manila direct transport remains unresolved.

    Forwarder/brokerage rows are supporting-only in the current input builder
    until landed-cost overlap is resolved. This function intentionally does not
    convert those reference rows into final TLC.
    """

    direct_rows = 0

    if (
        inbound_cost_reference is not None
        and not inbound_cost_reference.empty
        and "Direct_TLC_Use_Flag"
        in inbound_cost_reference.columns
    ):
        direct_rows = int(
            _truthy(
                inbound_cost_reference[
                    "Direct_TLC_Use_Flag"
                ]
            ).sum()
        )

    notes = (
        "Supplier->Manila direct transport cost is not currently approved "
        "for TLC. Forwarder/brokerage remains supporting-only pending the "
        "landed-cost double-counting check."
    )

    if direct_rows > 0:
        notes += (
            f" {direct_rows} inbound reference row(s) are marked direct-use, "
            "but a shipment-level supplier import costing rule has not yet "
            "been approved."
        )

    detail = [
        {
            "Scenario": scenario,
            "Cost_Layer": "SUPPLIER_INBOUND_TRANSPORT",
            "Movement": "SUPPLIER->MANILA",
            "Cost_PHP": np.nan,
            "Status": "NOT_READY_SUPPORTING_ONLY",
            "Cost_Basis": "INBOUND_REFERENCE_NOT_DIRECTLY_APPLIED",
            "Reference_Row_Count": direct_rows,
            "Notes": notes,
        }
    ]

    return (
        None,
        "NOT_READY_SUPPORTING_ONLY",
        detail,
        [
            (
                "Supplier->Manila direct transportation cost is unresolved; "
                "supporting inbound charges cannot be silently inserted."
            )
        ],
    )


def build_cost_summary(
    *,
    scenario: str,
    events: pd.DataFrame,
    inventory_snapshot: pd.DataFrame,
    product_master: pd.DataFrame,
    route_master: pd.DataFrame,
    operating_cost_reference: pd.DataFrame,
    assumption_register: pd.DataFrame,
    inbound_cost_reference: pd.DataFrame | None = None,
    two_go_rates: pd.DataFrame | None = None,
    two_go_land_map: pd.DataFrame | None = None,
    two_go_port_cluster_map: pd.DataFrame | None = None,
    shipping_weights: pd.DataFrame | None = None,
    allow_provisional_customer_transport: bool = False,
    quantity_epsilon: float = QTY_EPS,
    active_hubs: set[str] | None = None,
) -> CostBuildResult:
    """
    Build scenario logistics-cost components without fabricating missing costs.

    Final TLC definition
    --------------------
    Replenishment transportation
    + customer delivery transportation
    + inventory holding
    + facility / warehouse
    + other approved logistics costs

    COGS itself is not included in TLC.

    The current implementation intentionally keeps final TLC NOT_READY when a
    required cost boundary is unresolved. It still reports a known/provisional
    subtotal so the team can see which cost layers are already quantified.
    """

    scenario = _clean(
        scenario
    )

    if scenario not in {
        CENTRALIZED,
        DECENTRALIZED,
    }:
        raise ValueError(
            f"Unsupported scenario: {scenario}"
        )

    detail: list[
        dict[str, Any]
    ] = []

    blockers: list[str] = []

    # --------------------------------------------------------
    # Replenishment transportation
    # --------------------------------------------------------

    (
        supplier_cost,
        supplier_status,
        supplier_detail,
        supplier_blockers,
    ) = _supplier_inbound_cost_status(
        inbound_cost_reference=(
            inbound_cost_reference
            if inbound_cost_reference
            is not None
            else pd.DataFrame()
        ),
        scenario=scenario,
    )

    detail.extend(
        supplier_detail
    )
    blockers.extend(
        supplier_blockers
    )

    (
        transfer_cost,
        transfer_status,
        transfer_detail,
        transfer_blockers,
    ) = _stock_transfer_cost(
        events=events,
        route_master=route_master,
        scenario=scenario,
    )

    detail.extend(
        transfer_detail
    )
    blockers.extend(
        transfer_blockers
    )

    replenishment_cost = None

    if (
        supplier_cost is not None
        and transfer_cost is not None
    ):
        replenishment_cost = (
            float(
                supplier_cost
            )
            + float(
                transfer_cost
            )
        )

    # --------------------------------------------------------
    # Customer delivery transportation
    # --------------------------------------------------------

    (
        customer_cost,
        customer_proxy,
        customer_status,
        customer_detail,
        customer_blockers,
    ) = _customer_delivery_cost_proxy(
        events=events,
        route_master=route_master,
        scenario=scenario,
        allow_provisional_proxy=(
            allow_provisional_customer_transport
        ),
        two_go_rates=(
            two_go_rates
            if two_go_rates is not None
            else pd.DataFrame()
        ),
        two_go_land_map=(
            two_go_land_map
            if two_go_land_map is not None
            else pd.DataFrame()
        ),
        two_go_port_cluster_map=(
            two_go_port_cluster_map
            if two_go_port_cluster_map is not None
            else pd.DataFrame()
        ),
        shipping_weights=(
            shipping_weights
            if shipping_weights is not None
            else pd.DataFrame()
        ),
    )

    detail.extend(
        customer_detail
    )
    blockers.extend(
        customer_blockers
    )

    customer_detail_frame = pd.DataFrame(customer_detail)
    two_go_fallback_cost = 0.0
    two_go_residual_cost = 0.0
    two_go_residual_events = 0
    two_go_residual_qty = 0.0

    if not customer_detail_frame.empty:
        two_go_mask = (
            customer_detail_frame.get(
                "Cost_Basis",
                pd.Series(index=customer_detail_frame.index, dtype="object"),
            )
            .astype("string")
            .eq("2GO_RATE_CALCULATOR_2024")
        )
        two_go_fallback_cost = float(
            _numeric(
                customer_detail_frame.loc[two_go_mask, "Cost_PHP"]
                if "Cost_PHP" in customer_detail_frame.columns
                else pd.Series(dtype=float)
            )
            .fillna(0.0)
            .sum()
        )

        residual_mask = (
            customer_detail_frame.get(
                "Status",
                pd.Series(index=customer_detail_frame.index, dtype="object"),
            )
            .astype("string")
            .eq("PROVISIONAL_2GO_BASE_RATE_WEIGHT_UNRESOLVED")
        )
        if residual_mask.any():
            two_go_residual_cost = float(
                _numeric(
                    customer_detail_frame.loc[residual_mask, "Cost_PHP"]
                ).fillna(0.0).sum()
            )
            two_go_residual_events = int(
                _numeric(
                    customer_detail_frame.loc[residual_mask, "Event_Count"]
                ).fillna(0.0).sum()
            )
            if "Delivery_Qty" in customer_detail_frame.columns:
                two_go_residual_qty = float(
                    _numeric(
                        customer_detail_frame.loc[residual_mask, "Delivery_Qty"]
                    ).fillna(0.0).sum()
                )

    # --------------------------------------------------------
    # Inventory holding
    # --------------------------------------------------------

    (
        holding_cost,
        average_inventory_value,
        holding_rate,
        holding_status,
        holding_detail,
        holding_blockers,
    ) = _holding_cost(
        inventory_snapshot=inventory_snapshot,
        product_master=product_master,
        assumption_register=assumption_register,
        scenario=scenario,
        quantity_epsilon=quantity_epsilon,
    )

    detail.extend(
        holding_detail
    )
    blockers.extend(
        holding_blockers
    )

    # --------------------------------------------------------
    # Facility / warehouse
    # --------------------------------------------------------

    (
        facility_cost,
        facility_known,
        facility_status,
        facility_detail,
        facility_blockers,
    ) = _facility_cost(
        operating_cost_reference=(
            operating_cost_reference
        ),
        inventory_snapshot=inventory_snapshot,
        scenario=scenario,
        active_hubs=active_hubs,
    )

    detail.extend(
        facility_detail
    )
    blockers.extend(
        facility_blockers
    )

    # No separate "other" cost has been approved for direct TLC in the
    # current boundary. Explicit zero here means "no approved component in
    # this category", not "missing source treated as zero".
    other_cost = 0.0
    other_status = (
        "READY_NO_OTHER_APPROVED_COMPONENT"
    )

    detail.append(
        {
            "Scenario": scenario,
            "Cost_Layer": "OTHER_APPROVED_LOGISTICS",
            "Movement": "OTHER_APPROVED",
            "Cost_PHP": 0.0,
            "Status": other_status,
            "Cost_Basis": "NO_SEPARATE_APPROVED_OTHER_COMPONENT",
            "Notes": (
                "Forwarder/brokerage and fleet-support items are not placed "
                "here while their double-counting boundaries remain unresolved."
            ),
        }
    )

    # --------------------------------------------------------
    # Known / provisional subtotal
    # --------------------------------------------------------

    known_parts = []

    if transfer_cost is not None:
        known_parts.append(
            float(
                transfer_cost
            )
        )

    if customer_proxy is not None:
        known_parts.append(
            float(
                customer_proxy
            )
        )

    if facility_known is not None:
        known_parts.append(
            float(
                facility_known
            )
        )

    if holding_cost is not None:
        known_parts.append(
            float(
                holding_cost
            )
        )

    known_parts.append(
        other_cost
    )

    known_subtotal = float(
        sum(
            known_parts
        )
    )

    final_components = {
        "Replenishment_Transportation_Cost":
            replenishment_cost,
        "Customer_Delivery_Transportation_Cost":
            customer_cost,
        "Inventory_Holding_Cost":
            holding_cost,
        "Facility_Warehouse_Cost":
            facility_cost,
        "Other_Approved_Logistics_Cost":
            other_cost,
    }

    def valid_cost(value):
        if pd.api.types.is_bool(value):
            return False
        try:
            return bool(np.isfinite(float(value)) and float(value) >= 0)
        except (ValueError, TypeError, OverflowError):
            return False

    invalid = [name for name, value in final_components.items() if not valid_cost(value)]
    if invalid:
        blockers.append("Finite nonnegative complete cost components required: " + ", ".join(invalid))
    statuses = [supplier_status, transfer_status, customer_status, holding_status, facility_status]
    supported_statuses = all(str(value).startswith("READY") and "PROVISIONAL" not in str(value) for value in statuses)
    if not supported_statuses:
        blockers.append("Every required cost layer must be ready and non-provisional.")
    total = sum(float(value) for value in final_components.values()) if not invalid else None
    if total is not None and not np.isfinite(total):
        blockers.append("Total logistics cost arithmetic overflow.")
    final_ready = not blockers and total is not None and np.isfinite(total)

    if final_ready:
        total_logistics_cost = total

        tlc_status = "READY"
        tlc_blockers = ""
    else:
        total_logistics_cost = np.nan
        tlc_status = "NOT_READY"

        # Preserve order while removing duplicate blocker text.
        deduped = list(
            dict.fromkeys(
                str(item)
                for item
                in blockers
                if str(
                    item
                ).strip()
            )
        )

        tlc_blockers = (
            " | ".join(
                deduped
            )
        )

    horizon_days = np.nan

    if (
        "Availability_Tracked_Days"
        in inventory_snapshot.columns
    ):
        horizon = _numeric(
            inventory_snapshot[
                "Availability_Tracked_Days"
            ]
        ).dropna()

        if not horizon.empty:
            horizon_days = float(
                horizon.max()
            )

    summary = pd.DataFrame(
        [
            {
                "Scenario": scenario,
                "Simulation_Horizon_Days":
                    horizon_days,
                "Supplier_Inbound_Transportation_Cost":
                    supplier_cost,
                "Supplier_Inbound_Status":
                    supplier_status,
                "Stock_Transfer_Transportation_Cost":
                    transfer_cost,
                "Stock_Transfer_Status":
                    transfer_status,
                "Replenishment_Transportation_Cost":
                    replenishment_cost,
                "Customer_Delivery_Transportation_Cost":
                    customer_cost,
                "Customer_Delivery_Transportation_Cost_Provisional":
                    customer_proxy,
                "Customer_Delivery_Transport_Status":
                    customer_status,
                "Customer_Delivery_2GO_Fallback_Cost":
                    two_go_fallback_cost,
                "Customer_Delivery_2GO_Residual_Provisional_Cost":
                    two_go_residual_cost,
                "Customer_Delivery_2GO_Residual_Event_Count":
                    two_go_residual_events,
                "Customer_Delivery_2GO_Residual_Quantity":
                    two_go_residual_qty,
                "Average_Inventory_Value":
                    average_inventory_value,
                "Holding_Cost_Rate_Annual":
                    holding_rate,
                "Inventory_Holding_Cost":
                    holding_cost,
                "Inventory_Holding_Status":
                    holding_status,
                "Facility_Warehouse_Cost":
                    facility_cost,
                "Facility_Warehouse_Cost_Provisional":
                    facility_known,
                "Facility_Warehouse_Status":
                    facility_status,
                "Other_Approved_Logistics_Cost":
                    other_cost,
                "Other_Approved_Logistics_Status":
                    other_status,
                "Known_Provisional_Logistics_Cost_Subtotal":
                    known_subtotal,
                "Total_Logistics_Cost":
                    total_logistics_cost,
                "TLC_Status":
                    tlc_status,
                "TLC_Blockers":
                    tlc_blockers,
                "Customer_Transport_Proxy_Approved_Flag":
                    False,
                "Customer_Transport_Model_Approved_Flag":
                    False,
                "Notes": (
                    "COGS itself is excluded from TLC. Historical customer-delivery "
                    "cost remains first priority; missing LAND origin+mode costs use the "
                    "prepared 2GO fallback. Residual unresolved weights use a traceable "
                    "first-5-kg lower-bound charge. Known/provisional subtotal is "
                    "diagnostic only while TLC_Status=NOT_READY."
                ),
            }
        ]
    )

    detail_frame = pd.DataFrame(
        detail
    )

    if not detail_frame.empty:
        sort_cols = [
            col
            for col
            in [
                "Cost_Layer",
                "Hub_ID",
                "Movement",
                "Transport_Mode",
            ]
            if col
            in detail_frame.columns
        ]

        if sort_cols:
            detail_frame = (
                detail_frame.sort_values(
                    sort_cols,
                    kind="stable",
                    na_position="last",
                )
                .reset_index(
                    drop=True
                )
            )

    return CostBuildResult(
        summary=summary,
        detail=detail_frame,
    )
