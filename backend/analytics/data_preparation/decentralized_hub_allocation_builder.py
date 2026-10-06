from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.data_loader import load_multi_year_sales


BACKEND_DIR = Path(__file__).resolve().parents[2]

PRODUCT_MASTER_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "simulation_inputs"
    / "SIM_PRODUCT_MASTER.csv"
)

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "model_ready"
    / "simulation"
)

APPROVED_MAP_CSV = (
    OUTPUT_DIR
    / "SIM_HUB_REGION_MAP_APPROVED.csv"
)

EVIDENCE_CSV = (
    OUTPUT_DIR
    / "MINDANAO_HUB_ALLOCATION_EVIDENCE.csv"
)

DETAIL_CSV = (
    OUTPUT_DIR
    / "MINDANAO_HUB_ALLOCATION_BY_YEAR.csv"
)


LOCATION_TO_HUB = {
    "CDO01": "CDO",
    "DVO01": "DAVAO",
}


def truthy(series: pd.Series) -> pd.Series:
    # Handles booleans, numeric 1/0, and common string flags.
    numeric_values = pd.to_numeric(
        series,
        errors="coerce",
    )

    numeric_true = numeric_values.eq(1)

    string_values = (
        series.astype("string")
        .str.strip()
        .str.upper()
    )

    string_true = string_values.isin(
        {
            "TRUE",
            "T",
            "YES",
            "Y",
            "1",
            "1.0",
            "READY",
            "ELIGIBLE",
            "INCLUDE",
            "INCLUDED",
        }
    )

    return (
        numeric_true
        | string_true
    )


def main():
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 76)
    print("MEDTEK DECENTRALIZED HUB ALLOCATION BUILDER")
    print("=" * 76)

    sales = load_multi_year_sales().copy()

    required_sales = {
        "invoice_date",
        "invoice_item_id",
        "invoice_item_quantity_uom_item_base",
        "Location_Code",
        "region_(sales)",
        "Forecast_Eligible_Flag",
    }

    missing_sales = sorted(
        required_sales - set(sales.columns)
    )

    if missing_sales:
        raise ValueError(
            "Sales data is missing required columns: "
            + ", ".join(missing_sales)
        )

    print(
        "Product eligibility source:",
        PRODUCT_MASTER_CSV,
    )

    product_master = pd.read_csv(
        PRODUCT_MASTER_CSV,
        low_memory=False,
    )

    if (
        "Product_ID" not in product_master.columns
        or "Simulation_Eligible_Flag"
        not in product_master.columns
    ):
        raise ValueError(
            "SIM_PRODUCT_MASTER.csv must contain "
            "Product_ID and Simulation_Eligible_Flag. "
            "Run simulation_input_builder first."
        )

    product_flags = (
        product_master[
            [
                "Product_ID",
                "Simulation_Eligible_Flag",
            ]
        ]
        .drop_duplicates("Product_ID")
        .copy()
    )

    product_flags["Product_ID"] = (
        product_flags["Product_ID"]
        .astype("string")
        .str.strip()
    )

    product_flags[
        "Simulation_Eligible_Flag"
    ] = truthy(
        product_flags[
            "Simulation_Eligible_Flag"
        ]
    )

    sales["invoice_date"] = pd.to_datetime(
        sales["invoice_date"],
        errors="coerce",
    )

    sales["Product_ID"] = (
        sales["invoice_item_id"]
        .astype("string")
        .str.strip()
    )

    sales["Region"] = (
        sales["region_(sales)"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    sales["Location_Code_Normalized"] = (
        sales["Location_Code"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    sales["Eligible_Qty"] = pd.to_numeric(
        sales[
            "invoice_item_quantity_uom_item_base"
        ],
        errors="coerce",
    )

    sales["Forecast_Eligible"] = truthy(
        sales["Forecast_Eligible_Flag"]
    )

    sales = sales.merge(
        product_flags,
        on="Product_ID",
        how="left",
    )

    sales[
        "Simulation_Eligible_Flag"
    ] = sales[
        "Simulation_Eligible_Flag"
    ].fillna(False)

    evidence = sales[
        sales["Forecast_Eligible"].eq(True)
        & sales[
            "Simulation_Eligible_Flag"
        ].eq(True)
        & sales["Region"].eq("MINDANAO")
        & sales[
            "Location_Code_Normalized"
        ].isin(
            LOCATION_TO_HUB.keys()
        )
        & sales["Eligible_Qty"].notna()
        & (sales["Eligible_Qty"] > 0)
    ].copy()

    if evidence.empty:
        raise ValueError(
            "No eligible physical Mindanao sales were found "
            "for CDO01 or DVO01. Do not use an arbitrary split."
        )

    evidence["Hub_ID"] = (
        evidence[
            "Location_Code_Normalized"
        ].map(LOCATION_TO_HUB)
    )

    evidence["Year"] = (
        evidence["invoice_date"].dt.year
    )

    by_year = (
        evidence.groupby(
            [
                "Year",
                "Hub_ID",
            ],
            dropna=False,
        )
        .agg(
            Eligible_Base_Qty=(
                "Eligible_Qty",
                "sum",
            ),
            Eligible_Row_Count=(
                "Eligible_Qty",
                "size",
            ),
        )
        .reset_index()
        .sort_values(
            [
                "Year",
                "Hub_ID",
            ]
        )
    )

    totals = (
        evidence.groupby(
            "Hub_ID",
            dropna=False,
        )
        .agg(
            Historical_Eligible_Base_Qty=(
                "Eligible_Qty",
                "sum",
            ),
            Historical_Eligible_Row_Count=(
                "Eligible_Qty",
                "size",
            ),
            First_Date=(
                "invoice_date",
                "min",
            ),
            Last_Date=(
                "invoice_date",
                "max",
            ),
        )
        .reset_index()
    )

    required_hubs = {"CDO", "DAVAO"}
    observed_hubs = set(
        totals["Hub_ID"].astype(str)
    )

    if observed_hubs != required_hubs:
        raise ValueError(
            "Both CDO and DAVAO need usable historical evidence. "
            f"Observed hubs: {sorted(observed_hubs)}"
        )

    total_qty = float(
        totals[
            "Historical_Eligible_Base_Qty"
        ].sum()
    )

    if total_qty <= 0:
        raise ValueError(
            "Mindanao historical allocation quantity is not positive."
        )

    totals["Allocation_Share"] = (
        totals[
            "Historical_Eligible_Base_Qty"
        ]
        / total_qty
    )

    if not np.isclose(
        totals["Allocation_Share"].sum(),
        1.0,
        atol=1e-9,
    ):
        raise ValueError(
            "Derived CDO/Davao allocation shares do not sum to 1."
        )

    shares = dict(
        zip(
            totals["Hub_ID"],
            totals["Allocation_Share"],
        )
    )

    mapping_rows = [
        {
            "Region": "NCR",
            "Primary_Hub": "MANILA",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Luzon demand served from Manila HQ.",
        },
        {
            "Region": "CENTRAL LUZON",
            "Primary_Hub": "MANILA",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Luzon demand served from Manila HQ.",
        },
        {
            "Region": "NORTH LUZON",
            "Primary_Hub": "MANILA",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Luzon demand served from Manila HQ.",
        },
        {
            "Region": "SOUTH LUZON",
            "Primary_Hub": "MANILA",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Luzon demand served from Manila HQ.",
        },
        {
            "Region": "NORTH VISAYAS",
            "Primary_Hub": "CEBU",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Visayas demand served from Cebu.",
        },
        {
            "Region": "SOUTH VISAYAS",
            "Primary_Hub": "CEBU",
            "Allocation_Share": 1.0,
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": "DECENTRALIZED_NETWORK_DESIGN",
            "Notes": "Visayas demand served from Cebu.",
        },
        {
            "Region": "MINDANAO",
            "Primary_Hub": "CDO",
            "Allocation_Share": float(
                shares["CDO"]
            ),
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": (
                "HISTORICAL_SIMULATION_ELIGIBLE_BASE_QTY"
            ),
            "Notes": (
                "Mindanao split derived from historical "
                "forecast-eligible physical sales associated "
                "with CDO01 versus DVO01."
            ),
        },
        {
            "Region": "MINDANAO",
            "Primary_Hub": "DAVAO",
            "Allocation_Share": float(
                shares["DAVAO"]
            ),
            "Fallback_Hub": "MANILA",
            "Active_Flag": True,
            "Allocation_Source": (
                "HISTORICAL_SIMULATION_ELIGIBLE_BASE_QTY"
            ),
            "Notes": (
                "Mindanao split derived from historical "
                "forecast-eligible physical sales associated "
                "with CDO01 versus DVO01."
            ),
        },
    ]

    mapping = pd.DataFrame(
        mapping_rows
    )

    mapping.to_csv(
        APPROVED_MAP_CSV,
        index=False,
    )

    totals.to_csv(
        EVIDENCE_CSV,
        index=False,
    )

    by_year.to_csv(
        DETAIL_CSV,
        index=False,
    )

    print()
    print("MINDANAO HISTORICAL EVIDENCE")
    print(
        totals.to_string(
            index=False
        )
    )

    print()
    print("APPROVED DECENTRALIZED MAP")
    print(
        mapping.to_string(
            index=False
        )
    )

    print()
    print("SAVED")
    print(APPROVED_MAP_CSV)
    print(EVIDENCE_CSV)
    print(DETAIL_CSV)

    print()
    print("METHOD")
    print(
        "- Luzon -> Manila (100%)."
    )
    print(
        "- Visayas -> Cebu (100%)."
    )
    print(
        "- Mindanao -> CDO + Davao."
    )
    print(
        "- CDO/Davao shares are derived from 2021-2025 "
        "forecast-eligible, simulation-eligible base-UOM "
        "sales tied to CDO01 and DVO01."
    )
    print(
        "- Manila-served Mindanao history is not used to set "
        "the CDO-vs-Davao relative split because the modeled "
        "decentralized network assigns Mindanao to those two "
        "active regional locations."
    )


if __name__ == "__main__":
    main()
