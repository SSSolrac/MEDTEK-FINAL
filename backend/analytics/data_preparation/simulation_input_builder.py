from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from app.data_loader import load_multi_year_sales
from services.governed_assumptions import read_existing_register, merge_governed_assumptions
from analytics.data_preparation.billing_provenance import PROVENANCE_COLUMNS


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

PRODUCT_MASTER_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "product"
    / "PRODUCT_SIMULATION_MASTER.csv"
)

PRODUCT_REGION_SHARES_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "location"
    / "PRODUCT_REGION_SHARES.csv"
)

PRODUCT_REGION_WEEKLY_HISTORY_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "location"
    / "PRODUCT_REGION_WEEKLY_HISTORY.csv"
)

STOCK_TRANSFER_ROUTE_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "stock_transfer"
    / "ROUTE_PARAMETER_MASTER.csv"
)

THREE_PL_ROUTE_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "3pl"
    / "3PL_ROUTE_COST_REFERENCE.csv"
)

INBOUND_COST_REFERENCE_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "forwarder_brokerage"
    / "INBOUND_COST_REFERENCE.csv"
)


TWO_GO_RATE_REFERENCE_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "2go"
    / "2GO_RATE_REFERENCE.csv"
)

TWO_GO_PORT_CLUSTER_MAP_CSV = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "2go"
    / "2GO_PORT_CLUSTER_MAP.csv"
)

SIM_MODEL_READY_DIR = (
    BACKEND_DIR
    / "data"
    / "model_ready"
    / "simulation"
)

APPROVED_HUB_REGION_MAP_CSV = (
    SIM_MODEL_READY_DIR
    / "SIM_HUB_REGION_MAP_APPROVED.csv"
)

APPROVED_ASSUMPTIONS_CSV = (
    SIM_MODEL_READY_DIR
    / "SIM_ASSUMPTIONS_APPROVED.csv"
)

APPROVED_SATELLITE_ELIGIBILITY_CSV = (
    SIM_MODEL_READY_DIR
    / "SATELLITE_ELIGIBILITY_APPROVED.csv"
)

OPERATING_COST_INPUT_CSV = (
    SIM_MODEL_READY_DIR
    / "SIM_OPERATING_COST_INPUT.csv"
)

# Actual 2025 Purchase Invoice used only as a secondary unit-cost
# reference when the prepared Product Master does not already have
# a ready positive cost.
PURCHASE_INVOICE_2025_XLSX = (
    BACKEND_DIR
    / "data"
    / "model_ready"
    / "purchase_invoice"
    / "PurchaseInvoice_MODEL_READY_FINAL.xlsx"
)

FORECAST_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "forecasting"
)

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "simulation_inputs"
)


# ============================================================
# FINAL OUTPUTS
# ============================================================

SIM_PRODUCT_MASTER_CSV = OUTPUT_DIR / "SIM_PRODUCT_MASTER.csv"
SIM_DEMAND_INPUT_CSV = OUTPUT_DIR / "SIM_DEMAND_INPUT.csv"
SIM_DEMAND_RECONCILIATION_CSV = OUTPUT_DIR / "SIM_DEMAND_RECONCILIATION.csv"
SIM_ROUTE_PARAMETER_MASTER_CSV = OUTPUT_DIR / "SIM_ROUTE_PARAMETER_MASTER.csv"
SIM_INBOUND_COST_REFERENCE_CSV = OUTPUT_DIR / "SIM_INBOUND_COST_REFERENCE.csv"
SIM_2GO_RATE_REFERENCE_CSV = OUTPUT_DIR / "SIM_2GO_RATE_REFERENCE.csv"
SIM_2GO_PORT_CLUSTER_MAP_CSV = OUTPUT_DIR / "SIM_2GO_PORT_CLUSTER_MAP.csv"
SIM_HUB_REGION_MAP_CSV = OUTPUT_DIR / "SIM_HUB_REGION_MAP.csv"
SIM_INVENTORY_POLICY_CSV = OUTPUT_DIR / "SIM_INVENTORY_POLICY.csv"
SIM_SCENARIO_CONFIG_CSV = OUTPUT_DIR / "SIM_SCENARIO_CONFIG.csv"
SIM_ASSUMPTION_REGISTER_CSV = OUTPUT_DIR / "SIM_ASSUMPTION_REGISTER.csv"
SIM_OPERATING_COST_REFERENCE_CSV = OUTPUT_DIR / "SIM_OPERATING_COST_REFERENCE.csv"
SIM_CLIENT_LEAD_TIME_RULES_CSV = OUTPUT_DIR / "SIM_CLIENT_LEAD_TIME_RULES.csv"
SIM_SATELLITE_PRODUCT_POLICY_CSV = OUTPUT_DIR / "SIM_SATELLITE_PRODUCT_POLICY.csv"
SIM_INPUT_BUILD_SUMMARY_CSV = OUTPUT_DIR / "SIM_INPUT_BUILD_SUMMARY.csv"
SIM_INPUT_VALIDATION_REPORT_CSV = OUTPUT_DIR / "SIM_INPUT_VALIDATION_REPORT.csv"


# ============================================================
# LOCKED / PROJECT RULES
# ============================================================

GEOGRAPHIC_REGIONS = [
    "NCR",
    "CENTRAL LUZON",
    "NORTH LUZON",
    "SOUTH LUZON",
    "NORTH VISAYAS",
    "SOUTH VISAYAS",
    "MINDANAO",
]

NON_GEOGRAPHIC_REGIONS = {
    "INTERCO",
    "<MISSING>",
    "MISSING",
    "UNMAPPED",
    "",
}

CENTRAL_HUB = "MANILA"

# ============================================================
# MEDTEK LOCATION STATUS
# ============================================================

# Locations allowed to hold inventory / fulfill demand
# in the modeled logistics network.
ACTIVE_LOGISTICS_HUBS = {
    "MANILA",
    "CEBU",
    "CDO",
    "DAVAO",
}

# Real MedTek locations retained for reference, but MedTek
# identified them as non-moving. They must not be used as
# stocking, fulfillment, or replenishment nodes.
NON_MOVING_HUBS = {
    "ILOILO",
    "PAMPANGA",
    "CAGAYAN",
}

ACTIVE_REGIONAL_HUBS = (
    ACTIVE_LOGISTICS_HUBS - {CENTRAL_HUB}
)

PROPOSED_SERVICE_LEVEL = 0.95
PROPOSED_Z_VALUE = 1.645

# ------------------------------------------------------------------
# Latest MedTek-provided operating rules
# ------------------------------------------------------------------
MEDTEK_SUPPLIER_TO_MANILA_DAYS = 60.0

MEDTEK_AIR_LAND_MIN_DAYS = 1.0
MEDTEK_AIR_LAND_MAX_DAYS = 2.0
MEDTEK_SEA_MIN_DAYS = 10.0
MEDTEK_SEA_MAX_DAYS = 15.0

MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS = 1.0
MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS = 2.0

WEEKS_PER_MONTH = 52.0 / 12.0
MEDTEK_SATELLITE_REVIEW_CYCLE_WEEKS = (
    MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS * WEEKS_PER_MONTH
)
MEDTEK_SATELLITE_TARGET_COVERAGE_WEEKS = (
    MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS * WEEKS_PER_MONTH
)

# MedTek supplied the business phrase "fast-moving consumables" but not
# a numeric fast-moving cutoff. The backend therefore uses a transparent,
# replaceable proxy based only on ACTUAL 2025 sales: a consumable must
# record positive eligible sales in at least 9 of 12 months.
ACTUAL_SALES_CLASSIFICATION_YEAR = 2025
DEFAULT_FAST_MOVING_MIN_ACTIVE_MONTHS = 9


# ============================================================
# GENERAL HELPERS
# ============================================================

def clean_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def resolve_col(
    df: pd.DataFrame,
    aliases: Iterable[str],
    *,
    required: bool = False,
    label: str | None = None,
) -> str | None:
    normalized = {
        clean_name(col): col
        for col in df.columns
    }

    for alias in aliases:
        key = clean_name(alias)
        if key in normalized:
            return normalized[key]

    if required:
        raise ValueError(
            f"Required column not found for {label or list(aliases)[0]}.\n"
            f"Tried aliases: {list(aliases)}\n"
            f"Available columns: {list(df.columns)}"
        )

    return None


def read_csv_required(path: Path, label: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"{label} not found:\n{path}"
        )
    return pd.read_csv(path)


def read_csv_optional(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path)


def read_excel_optional(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_excel(path)


def normalize_text(value):
    if pd.isna(value):
        return pd.NA
    text = re.sub(r"\s+", " ", str(value).strip())
    return text if text else pd.NA


def normalize_upper(value):
    value = normalize_text(value)
    if pd.isna(value):
        return pd.NA
    return str(value).upper()


def to_bool(value):
    if pd.isna(value):
        return pd.NA

    if isinstance(value, (bool, np.bool_)):
        return bool(value)

    if isinstance(value, (int, float, np.integer, np.floating)):
        if value == 1:
            return True
        if value == 0:
            return False

    text = str(value).strip().upper()

    true_values = {
        "TRUE", "T", "YES", "Y", "1",
        "READY", "ELIGIBLE", "INCLUDE", "INCLUDED",
    }
    false_values = {
        "FALSE", "F", "NO", "N", "0",
        "NOT_READY", "INELIGIBLE", "EXCLUDE", "EXCLUDED",
    }

    if text in true_values:
        return True
    if text in false_values:
        return False

    return pd.NA


def bool_series(
    series: pd.Series,
    default: bool | pd._libs.missing.NAType = pd.NA,
) -> pd.Series:
    result = series.map(to_bool).astype("boolean")
    if default is not pd.NA:
        result = result.fillna(default)
    return result


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def safe_float(value):
    try:
        if pd.isna(value):
            return np.nan
        return float(value)
    except Exception:
        return np.nan


def ensure_output_dir():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SIM_MODEL_READY_DIR.mkdir(parents=True, exist_ok=True)


def write_csv(df: pd.DataFrame, path: Path):
    df.to_csv(path, index=False)


def normalize_region(value):
    if pd.isna(value):
        return pd.NA
    text = re.sub(r"\s+", " ", str(value).strip().upper())
    aliases = {
        "NATIONAL CAPITAL REGION": "NCR",
        "METRO MANILA": "NCR",
        "N. LUZON": "NORTH LUZON",
        "S. LUZON": "SOUTH LUZON",
        "N. VISAYAS": "NORTH VISAYAS",
        "S. VISAYAS": "SOUTH VISAYAS",
        "MISSING REGION": "<MISSING>",
    }
    return aliases.get(text, text)


def canonical_mode(value):
    if pd.isna(value):
        return pd.NA
    text = str(value).strip().upper()
    if text in {"AIR", "AF"}:
        return "AIR"
    if text in {"SEA", "SF", "OCEAN"}:
        return "SEA"
    return text


# ============================================================
# FORECAST DISCOVERY
# ============================================================

def looks_like_forecast_file(path: Path) -> bool:
    try:
        sample = pd.read_csv(path, nrows=5)
    except Exception:
        return False

    product_col = resolve_col(
        sample,
        ["Product_ID", "invoice_item_id", "Item_No", "Item Code"],
    )
    week_col = resolve_col(
        sample,
        ["Forecast_Week", "Week", "Week_Start", "Forecast_Date"],
    )
    qty_col = resolve_col(
        sample,
        ["Forecast_Qty", "Forecast_Quantity", "Predicted_Qty", "yhat"],
    )

    return all([product_col, week_col, qty_col])


def find_forecast_file() -> Path | None:
    preferred = [
        FORECAST_DIR / "SALES_FORECAST_OUTPUT.csv",
        FORECAST_DIR / "FINAL_SALES_FORECAST.csv",
        FORECAST_DIR / "SALES_FORECAST_FINAL.csv",
        FORECAST_DIR / "FORECAST_OUTPUT.csv",
    ]

    for path in preferred:
        if path.exists() and looks_like_forecast_file(path):
            return path

    if not FORECAST_DIR.exists():
        return None

    candidates = sorted(
        FORECAST_DIR.glob("*.csv"),
        key=lambda p: p.name.lower(),
    )

    for path in candidates:
        if looks_like_forecast_file(path):
            return path

    return None


# ============================================================
# PRODUCT COST FALLBACK
# ============================================================

def apply_purchase_invoice_cost_fallback(
    product_master: pd.DataFrame,
) -> pd.DataFrame:
    """
    Apply a strict secondary cost hierarchy:

        1. Ready positive Product Master cost
        2. Median VALID positive 2025 Purchase Invoice Unit_Cost_LCY
           for the same Product_ID + UOM
        3. COST_NOT_READY

    Safeguards
    ----------
    - Only actual 2025 Purchase Invoice is used.
    - Only Cost_Status == VALID and Unit_Cost_LCY > 0 are eligible.
    - A product must have exactly one valid Purchase Invoice UOM.
    - Product Master UOM must match that Purchase Invoice UOM.
    - Existing ready Product Master cost is never overwritten.
    - ZERO_COST_WITH_HISTORY, ZERO_COST_NO_HISTORY, and FOC rows do not
      directly provide fallback values.
    - The local-currency identity is preserved as LCY rather than silently
      labeling the value PHP.
    """

    out = product_master.copy()

    out["Purchase_Cost_Fallback_Applied"] = False
    out["Purchase_Cost_Median_LCY"] = np.nan
    out["Purchase_Cost_Min_LCY"] = np.nan
    out["Purchase_Cost_Max_LCY"] = np.nan
    out["Purchase_Cost_Valid_Row_Count"] = np.nan
    out["Purchase_Cost_UOM"] = pd.NA
    out["Purchase_Cost_Fallback_Status"] = (
        "NOT_APPLICABLE_OR_NOT_AVAILABLE"
    )

    pi = read_excel_optional(
        PURCHASE_INVOICE_2025_XLSX
    )

    if pi is None or pi.empty:
        out["Purchase_Cost_Fallback_Status"] = (
            "SOURCE_FILE_NOT_AVAILABLE"
        )
        return out

    item_col = resolve_col(
        pi,
        [
            "Item_Code",
            "Product_ID",
            "Item No.",
            "invoice_item_id",
        ],
        required=True,
        label="Purchase Invoice Product_ID",
    )

    cost_col = resolve_col(
        pi,
        [
            "Unit_Cost_LCY",
            "Unit_Cost",
        ],
        required=True,
        label="Purchase Invoice Unit_Cost_LCY",
    )

    status_col = resolve_col(
        pi,
        ["Cost_Status"],
        required=True,
        label="Purchase Invoice Cost_Status",
    )

    uom_col = resolve_col(
        pi,
        [
            "Unit_of_Measure_Code",
            "UOM",
            "Unit_of_Measure",
        ],
        required=True,
        label="Purchase Invoice UOM",
    )

    local = pi[
        [
            item_col,
            cost_col,
            status_col,
            uom_col,
        ]
    ].copy()

    local.columns = [
        "Product_ID",
        "Unit_Cost_LCY",
        "Cost_Status",
        "Purchase_UOM",
    ]

    local["Product_ID"] = (
        local["Product_ID"]
        .astype("string")
        .str.strip()
    )

    local["Purchase_UOM"] = (
        local["Purchase_UOM"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    local["Unit_Cost_LCY"] = numeric(
        local["Unit_Cost_LCY"]
    )

    local["Cost_Status"] = (
        local["Cost_Status"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    valid = local[
        local["Cost_Status"].eq("VALID")
        & local["Unit_Cost_LCY"].notna()
        & (local["Unit_Cost_LCY"] > 0)
        & local["Product_ID"].notna()
        & local["Purchase_UOM"].notna()
    ].copy()

    if valid.empty:
        out["Purchase_Cost_Fallback_Status"] = (
            "NO_VALID_PURCHASE_COST_ROWS"
        )
        return out

    uom_counts = (
        valid.groupby(
            "Product_ID",
            as_index=False,
        )["Purchase_UOM"]
        .nunique()
        .rename(
            columns={
                "Purchase_UOM":
                    "Purchase_Valid_UOM_Count"
            }
        )
    )

    single_uom_products = set(
        uom_counts.loc[
            uom_counts[
                "Purchase_Valid_UOM_Count"
            ].eq(1),
            "Product_ID",
        ].astype(str)
    )

    valid = valid[
        valid["Product_ID"].isin(
            single_uom_products
        )
    ].copy()

    reference = (
        valid.groupby(
            [
                "Product_ID",
                "Purchase_UOM",
            ],
            as_index=False,
        )
        .agg(
            Purchase_Cost_Median_LCY=(
                "Unit_Cost_LCY",
                "median",
            ),
            Purchase_Cost_Min_LCY=(
                "Unit_Cost_LCY",
                "min",
            ),
            Purchase_Cost_Max_LCY=(
                "Unit_Cost_LCY",
                "max",
            ),
            Purchase_Cost_Valid_Row_Count=(
                "Unit_Cost_LCY",
                "size",
            ),
        )
    )

    out["_Product_UOM_Key"] = (
        out["UOM"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    out = out.merge(
        reference,
        left_on=[
            "Product_ID",
            "_Product_UOM_Key",
        ],
        right_on=[
            "Product_ID",
            "Purchase_UOM",
        ],
        how="left",
        suffixes=("", "_Purchase"),
    )

    for col in [
        "Purchase_Cost_Median_LCY",
        "Purchase_Cost_Min_LCY",
        "Purchase_Cost_Max_LCY",
        "Purchase_Cost_Valid_Row_Count",
    ]:
        purchase_col = (
            col + "_Purchase"
        )

        if purchase_col in out.columns:
            out[col] = out[
                purchase_col
            ].combine_first(
                out[col]
            )

            out = out.drop(
                columns=[
                    purchase_col
                ]
            )

    if "Purchase_UOM" in out.columns:
        out["Purchase_Cost_UOM"] = out[
            "Purchase_UOM"
        ].combine_first(
            out[
                "Purchase_Cost_UOM"
            ]
        )

    current_ready = (
        out[
            "Cost_Ready_Flag"
        ]
        .fillna(False)
        .astype(bool)
        & out[
            "Unit_Cost"
        ].notna()
        & (
            out[
                "Unit_Cost"
            ] > 0
        )
    )

    fallback_mask = (
        ~current_ready
        & out[
            "Purchase_Cost_Median_LCY"
        ].notna()
        & (
            out[
                "Purchase_Cost_Median_LCY"
            ] > 0
        )
    )

    out.loc[
        fallback_mask,
        "Unit_Cost",
    ] = out.loc[
        fallback_mask,
        "Purchase_Cost_Median_LCY",
    ]

    out.loc[
        fallback_mask,
        "Cost_Source",
    ] = (
        "PURCHASE_INVOICE_2025_MEDIAN_VALID_UNIT_COST_LCY"
    )

    out.loc[
        fallback_mask,
        "Cost_Ready_Flag",
    ] = True

    out.loc[
        fallback_mask,
        "Purchase_Cost_Fallback_Applied",
    ] = True

    out.loc[
        fallback_mask,
        "Purchase_Cost_Fallback_Status",
    ] = "APPLIED"

    matched_not_applied = (
        ~fallback_mask
        & out[
            "Purchase_Cost_Median_LCY"
        ].notna()
    )

    out.loc[
        matched_not_applied,
        "Purchase_Cost_Fallback_Status",
    ] = "MATCHED_BUT_EXISTING_COST_PRECEDENCE"

    unresolved = (
        ~out[
            "Cost_Ready_Flag"
        ].fillna(False)
        | out[
            "Unit_Cost"
        ].isna()
        | (
            out[
                "Unit_Cost"
            ] <= 0
        )
    )

    out.loc[
        unresolved
        & out[
            "Purchase_Cost_Median_LCY"
        ].isna(),
        "Purchase_Cost_Fallback_Status",
    ] = "NO_UOM_SAFE_VALID_2025_PURCHASE_COST"

    out = out.drop(
        columns=[
            "_Product_UOM_Key",
            "Purchase_UOM",
        ],
        errors="ignore",
    )

    return out


# ============================================================
# PRODUCT MASTER PURCHASE-PRICE COST FALLBACK
# ============================================================

def apply_product_master_purchase_price_fallback(
    product_master: pd.DataFrame,
) -> pd.DataFrame:
    """
    Recover a simulation LCY unit cost from the Product Master purchase-price
    fields only after the stronger cost sources are unavailable.

    Cost hierarchy handled by the builder
    -------------------------------------
    1. Positive Product Master landed/unit cost already carried as Unit_Cost
    2. Exact same-SKU + same-UOM 2025 Purchase Invoice median Unit_Cost_LCY
    3. Valid positive Product Master Purchase Price:
       - PHP: direct LCY value
       - USD/EUR: Purchase Price multiplied by the median implied 2025 FX
         observed from VALID Purchase Invoice rows for that currency
    4. COST_NOT_READY

    Foreign-currency conversion is a transparent project-model fallback. It is
    not represented as an exact historical SKU landed cost. The original
    currency, original purchase price, implied FX rate, and source status are
    retained in the simulation product master for auditability.
    """

    out = product_master.copy()

    out["Purchase_Price_Fallback_Applied"] = False
    out["Purchase_Price_Fallback_Status"] = "NOT_APPLICABLE_OR_NOT_AVAILABLE"
    out["Purchase_Price_FX_Rate_LCY_per_FCY"] = np.nan
    out["Purchase_Price_Converted_LCY"] = np.nan

    required = {
        "Source_Purchase_Price",
        "Source_Purchase_Currency",
        "Source_Purchase_Price_Status",
    }

    if not required.issubset(out.columns):
        out["Purchase_Price_Fallback_Status"] = "SOURCE_FIELDS_NOT_AVAILABLE"
        return out

    price = numeric(out["Source_Purchase_Price"])
    currency = (
        out["Source_Purchase_Currency"]
        .astype("string")
        .str.strip()
        .str.upper()
    )
    price_status = (
        out["Source_Purchase_Price_Status"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    current_cost_ready = (
        numeric(out["Unit_Cost"]).notna()
        & (numeric(out["Unit_Cost"]) > 0)
    )

    valid_price = (
        price.notna()
        & (price > 0)
        & price_status.eq("VALID")
    )

    # PHP prices need no FX model assumption.
    php_mask = (
        ~current_cost_ready
        & valid_price
        & currency.eq("PHP")
    )

    out.loc[php_mask, "Unit_Cost"] = price.loc[php_mask]
    out.loc[php_mask, "Cost_Source"] = "PRODUCT_MASTER_PURCHASE_PRICE_PHP"
    out.loc[php_mask, "Cost_Ready_Flag"] = True
    out.loc[php_mask, "Purchase_Price_Fallback_Applied"] = True
    out.loc[php_mask, "Purchase_Price_Fallback_Status"] = "APPLIED_DIRECT_PHP"
    out.loc[php_mask, "Purchase_Price_FX_Rate_LCY_per_FCY"] = 1.0
    out.loc[php_mask, "Purchase_Price_Converted_LCY"] = price.loc[php_mask]

    # Derive foreign-currency LCY conversion from actual VALID 2025 purchase
    # invoice rows. This avoids silently using a web/current FX rate.
    fx_reference: dict[str, float] = {}

    pi = read_excel_optional(PURCHASE_INVOICE_2025_XLSX)

    if pi is not None and not pi.empty:
        direct_col = resolve_col(
            pi,
            ["Direct_Unit_Cost", "Direct Unit Cost"],
        )
        lcy_col = resolve_col(
            pi,
            ["Unit_Cost_LCY", "Unit_Cost"],
        )
        currency_col = resolve_col(
            pi,
            ["Currency_Code", "Currency"],
        )
        status_col = resolve_col(
            pi,
            ["Cost_Status"],
        )

        if direct_col and lcy_col and currency_col:
            fx = pd.DataFrame(
                {
                    "Direct_Cost": numeric(pi[direct_col]),
                    "LCY_Cost": numeric(pi[lcy_col]),
                    "Currency": (
                        pi[currency_col]
                        .astype("string")
                        .str.strip()
                        .str.upper()
                    ),
                }
            )

            if status_col:
                fx["Cost_Status"] = (
                    pi[status_col]
                    .astype("string")
                    .str.strip()
                    .str.upper()
                )
                fx = fx[fx["Cost_Status"].eq("VALID")].copy()

            fx = fx[
                fx["Direct_Cost"].notna()
                & (fx["Direct_Cost"] > 0)
                & fx["LCY_Cost"].notna()
                & (fx["LCY_Cost"] > 0)
                & fx["Currency"].isin({"USD", "EUR"})
            ].copy()

            if not fx.empty:
                fx["Implied_FX"] = fx["LCY_Cost"] / fx["Direct_Cost"]

                medians = fx.groupby("Currency")["Implied_FX"].median()
                fx_reference = {
                    str(k): float(v)
                    for k, v in medians.items()
                    if pd.notna(v) and float(v) > 0
                }

    # Apply only currencies supported by the internal 2025 invoice evidence.
    for foreign_currency in ["USD", "EUR"]:
        fx_rate = fx_reference.get(foreign_currency)

        candidate = (
            ~(
                numeric(out["Unit_Cost"]).notna()
                & (numeric(out["Unit_Cost"]) > 0)
            )
            & valid_price
            & currency.eq(foreign_currency)
        )

        if fx_rate is None:
            out.loc[
                candidate,
                "Purchase_Price_Fallback_Status",
            ] = f"NO_2025_IMPLIED_FX_REFERENCE_{foreign_currency}"
            continue

        converted = price.loc[candidate] * float(fx_rate)

        out.loc[candidate, "Unit_Cost"] = converted
        out.loc[candidate, "Cost_Source"] = (
            "PRODUCT_MASTER_PURCHASE_PRICE_X_2025_MEDIAN_IMPLIED_FX_"
            + foreign_currency
        )
        out.loc[candidate, "Cost_Ready_Flag"] = True
        out.loc[candidate, "Purchase_Price_Fallback_Applied"] = True
        out.loc[candidate, "Purchase_Price_Fallback_Status"] = (
            "APPLIED_PROJECT_MODEL_FX_" + foreign_currency
        )
        out.loc[
            candidate,
            "Purchase_Price_FX_Rate_LCY_per_FCY",
        ] = float(fx_rate)
        out.loc[candidate, "Purchase_Price_Converted_LCY"] = converted

    final_cost_ready = (
        numeric(out["Unit_Cost"]).notna()
        & (numeric(out["Unit_Cost"]) > 0)
    )

    # Do not preserve a source-level ready flag when no LCY-safe positive cost
    # actually reached the simulation layer.
    out["Cost_Ready_Flag"] = final_cost_ready.astype(bool)

    unresolved_valid_price = (
        ~final_cost_ready
        & valid_price
    )

    missing_currency = (
        unresolved_valid_price
        & (
            currency.isna()
            | currency.eq("")
            | currency.eq("<NA>")
            | currency.eq("NAN")
        )
    )

    out.loc[
        missing_currency,
        "Purchase_Price_Fallback_Status",
    ] = "VALID_POSITIVE_PURCHASE_PRICE_MISSING_CURRENCY"

    unsupported_currency = (
        unresolved_valid_price
        & ~missing_currency
        & ~currency.isin({"PHP", "USD", "EUR"})
    )

    out.loc[
        unsupported_currency,
        "Purchase_Price_Fallback_Status",
    ] = "VALID_POSITIVE_PURCHASE_PRICE_UNSUPPORTED_CURRENCY"

    no_positive_price = (
        ~final_cost_ready
        & ~valid_price
    )

    out.loc[
        no_positive_price,
        "Purchase_Price_Fallback_Status",
    ] = "NO_VALID_POSITIVE_PRODUCT_MASTER_PURCHASE_PRICE"

    return out


# ============================================================
# PRODUCT MASTER
# ============================================================

def build_sim_product_master() -> pd.DataFrame:
    src = read_csv_required(
        PRODUCT_MASTER_CSV,
        "Prepared Product Master",
    )

    product_col = resolve_col(
        src,
        [
            "Product_ID",
            "New Product Id",
            "New_Product_ID",
            "invoice_item_id",
            "Item_Code",
            "Item No.",
        ],
        required=True,
        label="Product_ID",
    )

    desc_col = resolve_col(
        src,
        [
            "Product_Description",
            "Description",
            "Item_Description",
        ],
    )

    uom_col = resolve_col(
        src,
        [
            "UOM",
            "Unit_of_Measure",
            "Base_Unit_of_Measure",
        ],
    )

    sim_flag_col = resolve_col(
        src,
        [
            "Simulation_Eligible_Flag",
            "Simulation_Ready_Flag",
            "Physical_Simulation_Eligible",
        ],
    )

    physical_flag_col = resolve_col(
        src,
        [
            "Physical_Product_Flag",
            "Physical_Item_Flag",
            "Physical_Flag",
            "Is_Physical_Product",
        ],
    )

    sim_use_col = resolve_col(
        src,
        [
            "Simulation_Use",
            "Simulation_Use_Class",
            "Simulation_Class",
            "SKU_Classification",
        ],
    )

    cost_col = resolve_col(
        src,
        [
            "Unit_Cost",
            "Unit_Cost_LCY",
            "Product_Cost",
            "Landed_Cost",
            "Landed Cost",
        ],
    )

    cost_source_col = resolve_col(
        src,
        [
            "Cost_Source",
            "Unit_Cost_Source",
        ],
    )

    cost_ready_col = resolve_col(
        src,
        [
            "Cost_Ready_Flag",
            "Cost_Availability_Flag",
            "Cost_Ready",
        ],
    )

    purchase_price_col = resolve_col(
        src,
        [
            "Purchase Price",
            "Purchase_Price",
        ],
    )

    purchase_currency_col = resolve_col(
        src,
        [
            "Purchase Currency",
            "Purchase_Currency",
        ],
    )

    purchase_price_status_col = resolve_col(
        src,
        [
            "Purchase_Price_Status",
            "Purchase Price Status",
        ],
    )

    weight_col = resolve_col(
        src,
        [
            "Actual_Weight",
            "Weight",
            "Weight_KG",
            "Net_Weight",
            "Gross_Weight",
        ],
    )

    length_col = resolve_col(src, ["Length", "Length_CM"])
    width_col = resolve_col(src, ["Width", "Width_CM"])
    height_col = resolve_col(src, ["Height", "Height_CM"])

    mapping_status_col = resolve_col(
        src,
        [
            "SKU_Mapping_Status",
            "Mapping_Status",
            "Match_Status",
        ],
    )

    original_product_col = resolve_col(
        src,
        [
            "Original_Product_ID",
            "Original_Sales_SKU",
            "Sales_Product_ID",
        ],
    )

    out = pd.DataFrame(index=src.index)

    out["Product_ID"] = (
        src[product_col]
        .astype("string")
        .str.strip()
    )

    out["Original_Product_ID"] = (
        src[original_product_col]
        if original_product_col
        else out["Product_ID"]
    )

    out["Product_Description"] = (
        src[desc_col]
        if desc_col
        else pd.NA
    )

    out["UOM"] = (
        src[uom_col]
        if uom_col
        else pd.NA
    )

    # Physical / simulation eligibility:
    # Prefer the explicit prepared Product Master classifications.
    # REVIEW rows must remain unresolved and must NOT become eligible
    # simply because they are not service rows.
    if physical_flag_col:
        out["Physical_Product_Flag"] = bool_series(
            src[physical_flag_col]
        )
    else:
        out["Physical_Product_Flag"] = pd.Series(
            pd.NA,
            index=src.index,
            dtype="boolean",
        )

    if sim_flag_col:
        out["Simulation_Eligible_Flag"] = bool_series(
            src[sim_flag_col]
        )
    elif sim_use_col:
        sim_use_values = (
            src[sim_use_col]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        eligibility = pd.Series(
            pd.NA,
            index=src.index,
            dtype="boolean",
        )

        eligibility.loc[
            sim_use_values.eq("INCLUDE_PHYSICAL_SIM")
        ] = True

        eligibility.loc[
            sim_use_values.eq("EXCLUDE_PHYSICAL_SIM")
        ] = False

        # REVIEW / unknown stays <NA>, which is treated as
        # not simulation-ready downstream.
        out["Simulation_Eligible_Flag"] = eligibility
    else:
        out["Simulation_Eligible_Flag"] = pd.Series(
            pd.NA,
            index=src.index,
            dtype="boolean",
        )

    # Safety check: an explicitly non-physical item can never be
    # simulation-eligible even if a conflicting field says otherwise.
    non_physical_mask = (
        out["Physical_Product_Flag"].eq(False)
    )
    out.loc[
        non_physical_mask,
        "Simulation_Eligible_Flag",
    ] = False

    out["Unit_Cost"] = (
        numeric(src[cost_col])
        if cost_col
        else np.nan
    )

    out["Cost_Source"] = (
        src[cost_source_col]
        if cost_source_col
        else pd.NA
    )

    if cost_ready_col:
        out["Cost_Ready_Flag"] = bool_series(
            src[cost_ready_col]
        )
    else:
        out["Cost_Ready_Flag"] = (
            out["Unit_Cost"].notna()
            & (out["Unit_Cost"] > 0)
        )

    # Preserve Product Master purchase-price lineage separately from the
    # simulation LCY Unit_Cost. Foreign-currency prices are not silently
    # treated as LCY.
    out["Source_Purchase_Price"] = (
        numeric(src[purchase_price_col])
        if purchase_price_col
        else np.nan
    )

    out["Source_Purchase_Currency"] = (
        src[purchase_currency_col]
        if purchase_currency_col
        else pd.NA
    )

    out["Source_Purchase_Price_Status"] = (
        src[purchase_price_status_col]
        if purchase_price_status_col
        else pd.NA
    )

    out["Actual_Weight"] = (
        numeric(src[weight_col])
        if weight_col
        else np.nan
    )
    out["Length"] = (
        numeric(src[length_col])
        if length_col
        else np.nan
    )
    out["Width"] = (
        numeric(src[width_col])
        if width_col
        else np.nan
    )
    out["Height"] = (
        numeric(src[height_col])
        if height_col
        else np.nan
    )

    out["SKU_Mapping_Status"] = (
        src[mapping_status_col]
        if mapping_status_col
        else pd.NA
    )

    # Secondary procurement-cost fallback. Existing ready Product Master
    # cost always has precedence.
    out = apply_purchase_invoice_cost_fallback(
        out
    )

    # Tertiary Product Master purchase-price fallback. PHP is direct;
    # USD/EUR are converted to LCY using the median implied FX from actual
    # VALID 2025 Purchase Invoice rows and remain explicitly traceable as a
    # project-model cost fallback.
    out = apply_product_master_purchase_price_fallback(
        out
    )

    # Optional approved satellite stocking decision.
    eligibility = read_csv_optional(
        APPROVED_SATELLITE_ELIGIBILITY_CSV
    )

    if eligibility is not None:
        e_product = resolve_col(
            eligibility,
            ["Product_ID"],
            required=True,
            label="Satellite eligibility Product_ID",
        )
        e_flag = resolve_col(
            eligibility,
            ["Satellite_Eligible_Flag", "Eligible_Flag"],
            required=True,
            label="Satellite_Eligible_Flag",
        )

        e = eligibility[[e_product, e_flag]].copy()
        e.columns = [
            "Product_ID",
            "Satellite_Eligible_Flag",
        ]
        e["Product_ID"] = (
            e["Product_ID"]
            .astype("string")
            .str.strip()
        )
        e["Satellite_Eligible_Flag"] = bool_series(
            e["Satellite_Eligible_Flag"]
        )

        out = out.merge(
            e.drop_duplicates("Product_ID"),
            on="Product_ID",
            how="left",
        )
        out["Satellite_Eligibility_Status"] = np.where(
            out["Satellite_Eligible_Flag"].notna(),
            "APPROVED",
            "NOT_SPECIFIED",
        )
    else:
        out["Satellite_Eligible_Flag"] = pd.Series(
            pd.NA,
            index=out.index,
            dtype="boolean",
        )
        out["Satellite_Eligibility_Status"] = (
            "APPROVAL_REQUIRED"
        )

    out = (
        out.drop_duplicates(
            subset=["Product_ID", "UOM"],
            keep="first",
        )
        .reset_index(drop=True)
    )

    return out



# ============================================================
# CLIENT LEAD-TIME RULES
# ============================================================

def build_client_lead_time_rules() -> pd.DataFrame:
    """
    Build MedTek-provided lead-time rules without overwriting the
    historical route-parameter evidence.

    The screenshot / client clarification distinguishes:
      - Supplier -> Manila
      - Supplier -> Satellite (mentioned, not quantified)
      - Manila -> Satellite
      - Manila -> Customer
      - Satellite -> Customer

    AIR/LAND = 1-2 days and SEA = 10-15 days for the last
    three movements. Supplier -> Manila importation = 60 days.
    """

    rows = [
        {
            "Movement_Class": "SUPPLIER_TO_MANILA",
            "Transport_Mode": "IMPORT",
            "Min_Lead_Time_Days": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            "Max_Lead_Time_Days": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            "Expected_Lead_Time_Days": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            "Distribution": "FIXED",
            "Source": "MEDTEK_PROVIDED",
            "Direct_Model_Use_Flag": True,
            "Status": "CLIENT_PROVIDED",
            "Notes": "Supplier-to-Manila importation lead time.",
        },
        {
            "Movement_Class": "SUPPLIER_TO_SATELLITE",
            "Transport_Mode": "UNSPECIFIED",
            "Min_Lead_Time_Days": np.nan,
            "Max_Lead_Time_Days": np.nan,
            "Expected_Lead_Time_Days": np.nan,
            "Distribution": "UNQUANTIFIED",
            "Source": "MEDTEK_PROVIDED_PROCESS_REFERENCE",
            "Direct_Model_Use_Flag": False,
            "Status": "UNQUANTIFIED_SUPPORTING_ONLY",
            "Notes": (
                "Client material lists Supplier-to-Satellite but does not "
                "provide a numeric lead time. Do not invent or apply one."
            ),
        },
    ]

    for movement in [
        "MANILA_TO_SATELLITE",
        "MANILA_TO_CUSTOMER",
        "SATELLITE_TO_CUSTOMER",
    ]:
        for mode in ["AIR", "LAND"]:
            rows.append({
                "Movement_Class": movement,
                "Transport_Mode": mode,
                "Min_Lead_Time_Days": MEDTEK_AIR_LAND_MIN_DAYS,
                "Max_Lead_Time_Days": MEDTEK_AIR_LAND_MAX_DAYS,
                "Expected_Lead_Time_Days": (
                    MEDTEK_AIR_LAND_MIN_DAYS
                    + MEDTEK_AIR_LAND_MAX_DAYS
                ) / 2.0,
                "Distribution": "UNIFORM",
                "Source": "MEDTEK_PROVIDED",
                "Direct_Model_Use_Flag": True,
                "Status": "CLIENT_PROVIDED",
                "Notes": "Client-provided Air/Land lead-time range.",
            })

        rows.append({
            "Movement_Class": movement,
            "Transport_Mode": "SEA",
            "Min_Lead_Time_Days": MEDTEK_SEA_MIN_DAYS,
            "Max_Lead_Time_Days": MEDTEK_SEA_MAX_DAYS,
            "Expected_Lead_Time_Days": (
                MEDTEK_SEA_MIN_DAYS
                + MEDTEK_SEA_MAX_DAYS
            ) / 2.0,
            "Distribution": "UNIFORM",
            "Source": "MEDTEK_PROVIDED",
            "Direct_Model_Use_Flag": True,
            "Status": "CLIENT_PROVIDED",
            "Notes": "Client-provided Sea lead-time range.",
        })

    return pd.DataFrame(rows)


# ============================================================
# SATELLITE PRODUCT POLICY
# ============================================================

def _mode_or_na(series: pd.Series):
    values = (
        series.dropna()
        .astype("string")
        .str.strip()
    )
    values = values[values.ne("")]
    if values.empty:
        return pd.NA
    modes = values.mode()
    return modes.iloc[0] if not modes.empty else values.iloc[0]


def build_satellite_product_policy(
    product_master: pd.DataFrame,
    fast_moving_min_active_months: int,
) -> pd.DataFrame:
    """
    Translate MedTek's rule "all fast-moving consumable items" into
    a reproducible product-level stocking flag.

    MedTek supplied the business rule, but did not supply a numeric
    definition of fast-moving. Until an exact list/cutoff is provided,
    the backend uses a transparent model-design proxy based only on
    ACTUAL 2025 records:

      Consumable AND positive eligible sales in >= N distinct months.

    Default N = 9. Synthetic 2021-2024 records are intentionally not
    used to decide current satellite stocking eligibility.

    If SATELLITE_ELIGIBILITY_APPROVED.csv exists, its explicit product
    flags override the proxy.
    """

    if not (1 <= int(fast_moving_min_active_months) <= 12):
        raise ValueError(
            "Fast_Moving_Min_Active_Months must be between 1 and 12."
        )

    sales = load_multi_year_sales().copy()

    required = {
        "invoice_date",
        "invoice_item_id",
        "invoice_item_quantity_uom_item_base",
        "Forecast_Eligible_Flag",
        "subcategory",
    }

    missing = sorted(required - set(sales.columns))
    if missing:
        raise ValueError(
            "Sales data is missing fields required for the "
            "fast-moving consumable rule: "
            + ", ".join(missing)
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

    sales["Eligible_Qty"] = pd.to_numeric(
        sales["invoice_item_quantity_uom_item_base"],
        errors="coerce",
    )

    forecast_eligible = bool_series(
        sales["Forecast_Eligible_Flag"],
        default=False,
    ).astype(bool)

    sales = sales[
        sales["invoice_date"].dt.year.eq(
            ACTUAL_SALES_CLASSIFICATION_YEAR
        )
        & forecast_eligible
        & sales["Eligible_Qty"].notna()
        & sales["Eligible_Qty"].gt(0)
    ].copy()

    sales["Sales_Month"] = sales["invoice_date"].dt.month
    sales["Subcategory_Normalized"] = (
        sales["subcategory"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    # One row per product from the actual-year sales evidence.
    evidence = (
        sales.groupby(
            "Product_ID",
            dropna=False,
        )
        .agg(
            Product_Subcategory_2025=(
                "Subcategory_Normalized",
                _mode_or_na,
            ),
            Actual_2025_Base_Qty=(
                "Eligible_Qty",
                "sum",
            ),
            Active_Sales_Months_2025=(
                "Sales_Month",
                "nunique",
            ),
            Actual_2025_Sales_Rows=(
                "Eligible_Qty",
                "size",
            ),
        )
        .reset_index()
    )

    evidence["Avg_Monthly_Base_Qty_2025"] = (
        evidence["Actual_2025_Base_Qty"] / 12.0
    )

    products = (
        product_master[
            [
                "Product_ID",
                "Simulation_Eligible_Flag",
            ]
        ]
        .drop_duplicates("Product_ID")
        .copy()
    )

    out = products.merge(
        evidence,
        on="Product_ID",
        how="left",
    )

    out["Simulation_Eligible_Flag"] = bool_series(
        out["Simulation_Eligible_Flag"],
        default=False,
    )

    out["Active_Sales_Months_2025"] = (
        pd.to_numeric(
            out["Active_Sales_Months_2025"],
            errors="coerce",
        )
        .fillna(0)
        .astype(int)
    )

    out["Actual_2025_Base_Qty"] = pd.to_numeric(
        out["Actual_2025_Base_Qty"],
        errors="coerce",
    ).fillna(0.0)

    out["Actual_2025_Sales_Rows"] = pd.to_numeric(
        out["Actual_2025_Sales_Rows"],
        errors="coerce",
    ).fillna(0).astype(int)

    out["Avg_Monthly_Base_Qty_2025"] = pd.to_numeric(
        out["Avg_Monthly_Base_Qty_2025"],
        errors="coerce",
    ).fillna(0.0)

    # IMPORTANT:
    # pandas StringDtype comparisons can produce nullable BooleanArray
    # values containing <NA>. NumPy 2.x np.select requires every
    # condition to be a plain boolean ndarray/Series with no missing
    # values. Force all rule masks to concrete bool before np.select.
    consumable = (
        out["Product_Subcategory_2025"]
        .astype("string")
        .str.upper()
        .eq("CONSUMABLE")
        .fillna(False)
        .astype(bool)
    )

    recurring_sales = (
        out["Active_Sales_Months_2025"]
        .ge(int(fast_moving_min_active_months))
        .fillna(False)
        .astype(bool)
    )

    simulation_eligible = (
        out["Simulation_Eligible_Flag"]
        .fillna(False)
        .astype(bool)
    )

    out["Fast_Moving_Flag"] = (
        consumable
        & recurring_sales
        & simulation_eligible
    ).astype(bool)

    out["Satellite_Eligible_Flag"] = (
        out["Fast_Moving_Flag"]
        .astype("boolean")
    )

    out["Eligibility_Source"] = (
        "MEDTEK_RULE_FAST_MOVING_CONSUMABLE__"
        "MODEL_PROXY_ACTUAL_2025_ACTIVE_MONTHS"
    )

    satellite_eligible = (
        out["Satellite_Eligible_Flag"]
        .fillna(False)
        .astype(bool)
    )

    out["Eligibility_Status"] = np.select(
        [
            (~simulation_eligible).to_numpy(dtype=bool),
            (~consumable).to_numpy(dtype=bool),
            (consumable & ~recurring_sales).to_numpy(dtype=bool),
            satellite_eligible.to_numpy(dtype=bool),
        ],
        [
            "NOT_SIMULATION_ELIGIBLE",
            "NOT_CONSUMABLE",
            "CONSUMABLE_NOT_FAST_MOVING_BY_PROXY",
            "SATELLITE_STOCKED",
        ],
        default="REVIEW",
    )

    out["Fast_Moving_Min_Active_Months"] = int(
        fast_moving_min_active_months
    )

    out["Rule_Notes"] = (
        "MedTek stocks all fast-moving consumables in satellites. "
        "Fast-moving is operationalized as positive forecast-eligible "
        f"ACTUAL 2025 sales in at least {int(fast_moving_min_active_months)} "
        "distinct months until MedTek provides an exact item list or cutoff."
    )

    # Optional explicit product-level override.
    approved = read_csv_optional(
        APPROVED_SATELLITE_ELIGIBILITY_CSV
    )

    if approved is not None:
        p_col = resolve_col(
            approved,
            ["Product_ID"],
            required=True,
            label="Satellite eligibility Product_ID",
        )
        f_col = resolve_col(
            approved,
            ["Satellite_Eligible_Flag", "Eligible_Flag"],
            required=True,
            label="Satellite_Eligible_Flag",
        )

        override = approved[
            [p_col, f_col]
        ].copy()

        override.columns = [
            "Product_ID",
            "Override_Satellite_Eligible_Flag",
        ]

        override["Product_ID"] = (
            override["Product_ID"]
            .astype("string")
            .str.strip()
        )

        override[
            "Override_Satellite_Eligible_Flag"
        ] = bool_series(
            override[
                "Override_Satellite_Eligible_Flag"
            ]
        )

        out = out.merge(
            override.drop_duplicates("Product_ID"),
            on="Product_ID",
            how="left",
        )

        has_override = out[
            "Override_Satellite_Eligible_Flag"
        ].notna()

        out.loc[
            has_override,
            "Satellite_Eligible_Flag",
        ] = out.loc[
            has_override,
            "Override_Satellite_Eligible_Flag",
        ].astype("boolean")

        out.loc[
            has_override,
            "Eligibility_Source",
        ] = APPROVED_SATELLITE_ELIGIBILITY_CSV.name

        out.loc[
            has_override,
            "Eligibility_Status",
        ] = "EXPLICIT_OVERRIDE"

        out = out.drop(
            columns=[
                "Override_Satellite_Eligible_Flag",
            ]
        )

    return out.sort_values(
        "Product_ID"
    ).reset_index(drop=True)


def apply_satellite_policy_to_product_master(
    product_master: pd.DataFrame,
    satellite_policy: pd.DataFrame,
) -> pd.DataFrame:
    out = product_master.copy()

    # Remove legacy product-level placeholder/override columns so the
    # client-derived policy table becomes the single source of truth.
    for col in [
        "Satellite_Eligible_Flag",
        "Satellite_Eligibility_Status",
    ]:
        if col in out.columns:
            out = out.drop(columns=[col])

    policy_cols = satellite_policy[
        [
            "Product_ID",
            "Product_Subcategory_2025",
            "Active_Sales_Months_2025",
            "Fast_Moving_Flag",
            "Satellite_Eligible_Flag",
            "Eligibility_Source",
            "Eligibility_Status",
        ]
    ].drop_duplicates("Product_ID")

    out = out.merge(
        policy_cols,
        on="Product_ID",
        how="left",
    )

    out["Satellite_Eligible_Flag"] = bool_series(
        out["Satellite_Eligible_Flag"],
        default=False,
    )

    out["Fast_Moving_Flag"] = bool_series(
        out["Fast_Moving_Flag"],
        default=False,
    )

    out["Satellite_Eligibility_Status"] = (
        out["Eligibility_Status"]
    )

    return out

# ============================================================
# REGION SHARES
# ============================================================

def load_region_shares() -> pd.DataFrame:
    src = read_csv_required(
        PRODUCT_REGION_SHARES_CSV,
        "Product-region shares",
    )

    product_col = resolve_col(
        src,
        [
            "Product_ID",
            "invoice_item_id",
            "Item_Code",
        ],
        required=True,
        label="Region shares Product_ID",
    )

    region_col = resolve_col(
        src,
        [
            "Region",
            "Customer_Region",
            "Location_ID",
        ],
        required=True,
        label="Region",
    )

    share_col = resolve_col(
        src,
        [
            "Observed_Regional_Share",
            "Historical_Region_Share",
            "Region_Qty_Share",
            "Qty_Share",
            "Quantity_Share",
            "Product_Region_Qty_Share",
            "Share",
        ],
        required=True,
        label="Historical region share",
    )

    out = src[
        [product_col, region_col, share_col]
    ].copy()

    out.columns = [
        "Product_ID",
        "Region",
        "Historical_Region_Share",
    ]

    out["Product_ID"] = (
        out["Product_ID"]
        .astype("string")
        .str.strip()
    )

    out["Region"] = (
        out["Region"]
        .map(normalize_region)
    )

    out["Historical_Region_Share"] = numeric(
        out["Historical_Region_Share"]
    )

    # If the source stored 0-100 percentages, convert once.
    max_share = out["Historical_Region_Share"].max()

    if pd.notna(max_share) and 1.000001 < max_share <= 100:
        out["Historical_Region_Share"] = (
            out["Historical_Region_Share"] / 100.0
        )

    # --------------------------------------------------------
    # Preserve unmapped historical demand explicitly.
    #
    # Observed regional shares are based on total product
    # quantity. Some products have customers whose region
    # could not be mapped. We do NOT renormalize the known
    # geographic regions to 100%.
    #
    # Instead:
    #
    #   Unmapped_Share = 1 - sum(observed shares)
    #
    # The residual is retained as Region = NA so it remains
    # traceable in demand reconciliation but is excluded from
    # geographic physical simulation.
    # --------------------------------------------------------

    share_sum = (
        out.groupby(
            "Product_ID",
            dropna=False,
        )["Historical_Region_Share"]
        .sum(min_count=1)
    )

    tolerance = 1e-9

    overallocated = share_sum[
        share_sum > (1.0 + tolerance)
    ]

    if not overallocated.empty:
        raise ValueError(
            "Observed regional shares exceed 1.0 for "
            f"{len(overallocated)} product(s). "
            "Review PRODUCT_REGION_SHARES.csv before "
            "building simulation demand."
        )

    residual_share = (
        1.0 - share_sum
    )

    residual_share = residual_share[
        residual_share > tolerance
    ]

    if not residual_share.empty:

        residual_rows = pd.DataFrame({
            "Product_ID":
                residual_share.index.astype("string"),

            "Region":
                pd.NA,

            "Historical_Region_Share":
                residual_share.values,
        })

        out = pd.concat(
            [
                out,
                residual_rows,
            ],
            ignore_index=True,
        )

    return out


# ============================================================
# DEMAND INPUT
# ============================================================

def empty_demand_table() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "Product_ID",
            "Region",
            "Forecast_Week",
            "Product_Forecast_Qty",
            "Historical_Region_Share",
            "Regional_Forecast_Qty",
            "Selected_Model",
            "Forecastability_Flag",
            "Physical_Product_Flag",
            "Product_Simulation_Eligible_Flag",
            "Simulation_Eligible_Flag",
            "Exclusion_Reason",
            "Forecast_Source",
        ]
    )


def build_demand_input(
    product_master: pd.DataFrame,
    forecast_path: Path | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:

    if forecast_path is None:
        return (
            empty_demand_table(),
            pd.DataFrame(
                [{
                    "Status": "FORECAST_NOT_AVAILABLE",
                    "Message": (
                        "No future forecast file was found. "
                        "Rerun this builder after forecasting finishes."
                    ),
                }]
            ),
        )

    src = pd.read_csv(forecast_path, low_memory=False)

    product_col = resolve_col(
        src,
        [
            "Product_ID",
            "invoice_item_id",
            "Item_Code",
        ],
        required=True,
        label="Forecast Product_ID",
    )

    week_col = resolve_col(
        src,
        [
            "Forecast_Week",
            "Week",
            "Week_Start",
            "Forecast_Date",
        ],
        required=True,
        label="Forecast_Week",
    )

    qty_col = resolve_col(
        src,
        [
            "Forecast_Qty",
            "Forecast_Quantity",
            "Predicted_Qty",
            "yhat",
        ],
        required=True,
        label="Forecast_Qty",
    )

    region_col = resolve_col(
        src,
        [
            "Region",
            "Location_ID",
            "Customer_Region",
        ],
    )

    selected_model_col = resolve_col(
        src,
        [
            "Selected_Model",
            "Winning_Model",
            "Model",
        ],
    )

    forecastability_col = resolve_col(
        src,
        [
            "Forecastability_Flag",
            "Forecastability",
            "History_Flag",
        ],
    )

    base = pd.DataFrame({
        "Product_ID": (
            src[product_col]
            .astype("string")
            .str.strip()
        ),
        "Forecast_Week": pd.to_datetime(
            src[week_col],
            errors="coerce",
        ),
        "Forecast_Qty": numeric(
            src[qty_col]
        ),
        "Selected_Model": (
            src[selected_model_col]
            if selected_model_col
            else pd.NA
        ),
        "Forecastability_Flag": (
            src[forecastability_col]
            if forecastability_col
            else pd.NA
        ),
    })

    if region_col:
        base["Region"] = (
            src[region_col]
            .map(normalize_region)
        )
    else:
        base["Region"] = pd.NA

    base["Forecast_Qty"] = (
        base["Forecast_Qty"]
        .clip(lower=0)
    )

    # --------------------------------------------------------
    # Case A: already allocated Product x Region x Week
    # --------------------------------------------------------

    if region_col and base["Region"].notna().any():
        demand = pd.DataFrame({
            "Product_ID": base["Product_ID"],
            "Region": base["Region"],
            "Forecast_Week": base["Forecast_Week"],
            "Product_Forecast_Qty": np.nan,
            "Historical_Region_Share": np.nan,
            "Regional_Forecast_Qty": base["Forecast_Qty"],
            "Selected_Model": base["Selected_Model"],
            "Forecastability_Flag": base[
                "Forecastability_Flag"
            ],
            "Forecast_Source": forecast_path.name,
        })

        # Reconstruct weekly product total only for reconciliation.
        totals = (
            demand.groupby(
                ["Product_ID", "Forecast_Week"],
                dropna=False,
            )["Regional_Forecast_Qty"]
            .sum()
            .rename("Product_Forecast_Qty")
            .reset_index()
        )

        demand = demand.drop(
            columns=["Product_Forecast_Qty"]
        ).merge(
            totals,
            on=["Product_ID", "Forecast_Week"],
            how="left",
        )

        demand["Historical_Region_Share"] = np.where(
            demand["Product_Forecast_Qty"] > 0,
            (
                demand["Regional_Forecast_Qty"]
                / demand["Product_Forecast_Qty"]
            ),
            np.nan,
        )

    # --------------------------------------------------------
    # Case B: Product x Week forecast; allocate using historical
    # product-region quantity shares WITHOUT renormalizing the
    # geographic regions.
    # --------------------------------------------------------

    else:
        shares = load_region_shares()

        # ----------------------------------------------------
        # Products with no historical regional mapping
        #
        # A forecast-ready product may have no usable customer
        # region history at all. Do NOT assign or renormalize
        # such demand to a geographic region.
        #
        # Preserve 100% of its forecast as an unmapped residual
        # so reconciliation remains complete while the row stays
        # excluded from geographic physical simulation.
        # ----------------------------------------------------

        forecast_products = set(
            base["Product_ID"]
            .dropna()
            .astype("string")
            .str.strip()
        )

        share_products = set(
            shares["Product_ID"]
            .dropna()
            .astype("string")
            .str.strip()
        )

        no_region_history = sorted(
            forecast_products - share_products
        )

        if no_region_history:
            unmapped_only = pd.DataFrame({
                "Product_ID":
                    pd.Series(
                        no_region_history,
                        dtype="string",
                    ),

                "Region":
                    pd.NA,

                "Historical_Region_Share":
                    1.0,
            })

            shares = pd.concat(
                [
                    shares,
                    unmapped_only,
                ],
                ignore_index=True,
            )

        demand = base.drop(
            columns=["Region"]
        ).merge(
            shares,
            on="Product_ID",
            how="left",
        )

        demand = demand.rename(
            columns={
                "Forecast_Qty": "Product_Forecast_Qty",
            }
        )

        demand["Regional_Forecast_Qty"] = (
            demand["Product_Forecast_Qty"]
            * demand["Historical_Region_Share"]
        )

        demand["Forecast_Source"] = (
            forecast_path.name
        )

    # --------------------------------------------------------
    # Product eligibility
    # --------------------------------------------------------

    product_flags = (
        product_master[
            [
                "Product_ID",
                "Physical_Product_Flag",
                "Simulation_Eligible_Flag",
            ]
        ]
        .drop_duplicates("Product_ID")
    )

    demand = demand.merge(
        product_flags,
        on="Product_ID",
        how="left",
    )

    demand = demand.rename(
        columns={
            "Simulation_Eligible_Flag":
                "Product_Simulation_Eligible_Flag",
        }
    )

    geographic_flag = demand["Region"].isin(
        GEOGRAPHIC_REGIONS
    )

    product_flag = (
        demand["Product_Simulation_Eligible_Flag"]
        .fillna(False)
        .astype(bool)
    )

    qty_flag = (
        demand["Regional_Forecast_Qty"].notna()
        & (demand["Regional_Forecast_Qty"] > 1e-9)
    )

    demand["Simulation_Eligible_Flag"] = (
        geographic_flag
        & product_flag
        & qty_flag
    )

    reasons = np.select(
        [
            demand["Region"].isna(),
            demand["Region"].isin(
                NON_GEOGRAPHIC_REGIONS
            ),
            ~geographic_flag,
            ~product_flag,
            ~qty_flag,
        ],
        [
            "REGION_NOT_READY",
            "NON_GEOGRAPHIC_REGION",
            "REGION_NOT_APPROVED_FOR_SIMULATION",
            "PRODUCT_NOT_ELIGIBLE_FOR_PHYSICAL_SIMULATION",
            "FORECAST_QTY_NOT_READY",
        ],
        default="READY",
    )

    demand["Exclusion_Reason"] = reasons

    demand = demand[
        [
            "Product_ID",
            "Region",
            "Forecast_Week",
            "Product_Forecast_Qty",
            "Historical_Region_Share",
            "Regional_Forecast_Qty",
            "Selected_Model",
            "Forecastability_Flag",
            "Physical_Product_Flag",
            "Product_Simulation_Eligible_Flag",
            "Simulation_Eligible_Flag",
            "Exclusion_Reason",
            "Forecast_Source",
        ]
    ].copy()

    demand = demand.sort_values(
        [
            "Forecast_Week",
            "Product_ID",
            "Region",
        ],
        na_position="last",
    ).reset_index(drop=True)

    # --------------------------------------------------------
    # Reconciliation
    # Geographic + INTERCO + unmapped must reconcile back to
    # the product forecast. Do NOT renormalize geographic shares.
    # --------------------------------------------------------

    reconciliation = (
        demand.groupby(
            [
                "Product_ID",
                "Forecast_Week",
            ],
            dropna=False,
        )
        .agg(
            Product_Forecast_Qty=(
                "Product_Forecast_Qty",
                "first",
            ),
            Allocated_Forecast_Qty=(
                "Regional_Forecast_Qty",
                "sum",
            ),
            Region_Row_Count=(
                "Region",
                "size",
            ),
        )
        .reset_index()
    )

    reconciliation["Allocation_Difference"] = (
        reconciliation["Product_Forecast_Qty"]
        - reconciliation["Allocated_Forecast_Qty"]
    )

    reconciliation[
        "Allocation_Reconciles_Flag"
    ] = (
        reconciliation["Allocation_Difference"]
        .abs()
        <= 0.01
    )

    return demand, reconciliation


# ============================================================
# ROUTE PARAMETERS
# ============================================================

def build_route_parameter_master() -> pd.DataFrame:
    stock = read_csv_required(
        STOCK_TRANSFER_ROUTE_CSV,
        "Prepared Stock Transfer route parameters",
    )

    three_pl = read_csv_required(
        THREE_PL_ROUTE_CSV,
        "Prepared 3PL route cost reference",
    )

    # ---------------- STOCK TRANSFER ----------------

    st_origin = resolve_col(
        stock,
        ["Origin_Hub", "Origin"],
        required=True,
        label="Stock Transfer origin",
    )
    st_dest = resolve_col(
        stock,
        ["Destination_Hub", "Destination"],
        required=True,
        label="Stock Transfer destination",
    )
    st_mode = resolve_col(
        stock,
        ["Transport_Mode", "Mode_of_Transport"],
        required=True,
        label="Stock Transfer mode",
    )
    st_provider = resolve_col(
        stock,
        ["Logistics_Provider", "Three_PL", "3PL"],
        required=True,
        label="Stock Transfer provider",
    )

    st_ship_count = resolve_col(
        stock,
        ["Historical_Shipment_Count", "Shipment_Count"],
    )
    st_cost_count = resolve_col(
        stock,
        ["Cost_Sample_Count"],
    )
    st_cost = resolve_col(
        stock,
        [
            "Typical_Transfer_Cost_Median",
            "Median_Transfer_Cost",
        ],
    )
    st_lead_count = resolve_col(
        stock,
        ["Lead_Time_Sample_Count"],
    )
    st_lead = resolve_col(
        stock,
        [
            "Typical_Sea_Lead_Time_Days_Median",
            "Median_Sea_Lead_Time_Days",
        ],
    )

    st_out = pd.DataFrame({
        "Movement_Type": "TRANSFER_REPLENISHMENT",
        "Origin": stock[st_origin],
        "Destination": stock[st_dest],
        "Transport_Mode": stock[st_mode].map(canonical_mode),
        "Logistics_Provider": stock[st_provider],
        "Historical_Shipment_Count": (
            numeric(stock[st_ship_count])
            if st_ship_count
            else np.nan
        ),
        "Cost_Sample_Count": (
            numeric(stock[st_cost_count])
            if st_cost_count
            else np.nan
        ),
        "Typical_Cost": (
            numeric(stock[st_cost])
            if st_cost
            else np.nan
        ),
        "Lead_Time_Sample_Count": (
            numeric(stock[st_lead_count])
            if st_lead_count
            else np.nan
        ),
        "Lead_Time_Days": (
            numeric(stock[st_lead])
            if st_lead
            else np.nan
        ),
        "Cost_Source": "STOCK_TRANSFER_HISTORY",
        "Lead_Time_Source": np.where(
            (
                numeric(stock[st_lead])
                if st_lead
                else pd.Series(
                    np.nan,
                    index=stock.index,
                )
            ).notna(),
            "STOCK_TRANSFER_VALID_SEA_HISTORY",
            "NOT_AVAILABLE",
        ),
        "Parameter_Source": "STOCK_TRANSFER",
    })

    # ---------------- 3PL BILLING ----------------

    p_origin = resolve_col(
        three_pl,
        ["Origin_Normalized", "Origin"],
        required=True,
        label="3PL origin",
    )
    p_dest = resolve_col(
        three_pl,
        ["Destination_Normalized", "Destination"],
        required=True,
        label="3PL destination",
    )
    p_mode = resolve_col(
        three_pl,
        ["Transport_Mode_Normalized", "Transport_Mode"],
        required=True,
        label="3PL mode",
    )
    p_provider = resolve_col(
        three_pl,
        [
            "Logistics_Provider_Normalized",
            "Logistics_Provider",
        ],
        required=True,
        label="3PL provider",
    )

    p_ship_count = resolve_col(
        three_pl,
        ["Historical_Shipment_Count"],
    )
    p_cost_count = resolve_col(
        three_pl,
        ["Cost_Sample_Count"],
    )
    p_cost = resolve_col(
        three_pl,
        [
            "Median_3PL_Billing_Amount",
            "Median_Billing_Amount",
        ],
    )

    p_out = pd.DataFrame({
        "Movement_Type": "DELIVERY_FREIGHT",
        "Origin": three_pl[p_origin],
        "Destination": three_pl[p_dest],
        "Transport_Mode": three_pl[p_mode].map(canonical_mode),
        "Logistics_Provider": three_pl[p_provider],
        "Historical_Shipment_Count": (
            numeric(three_pl[p_ship_count])
            if p_ship_count
            else np.nan
        ),
        "Cost_Sample_Count": (
            numeric(three_pl[p_cost_count])
            if p_cost_count
            else np.nan
        ),
        "Typical_Cost": (
            numeric(three_pl[p_cost])
            if p_cost
            else np.nan
        ),
        "Lead_Time_Sample_Count": np.nan,
        "Lead_Time_Days": np.nan,
        "Cost_Source": "HISTORICAL_3PL_BILLING",
        "Lead_Time_Source": "NOT_AVAILABLE_IN_3PL_BILLING",
        "Parameter_Source": "3PL_BILLING",
    })

    # Availability of a positive cost remains separate from evidence suitability.
    # Legacy references lack provenance: unknown counts must not become zeros.
    for column in PROVENANCE_COLUMNS:
        p_out[column] = three_pl[column] if column in three_pl else (
            "MISSING_DOCUMENT_PROVENANCE"
            if column == "Customer_Delivery_Evidence_Review_Status" else np.nan
        )
    p_out["Customer_Delivery_Evidence_Review_Status"] = p_out[
        "Customer_Delivery_Evidence_Review_Status"
    ].fillna("MISSING_DOCUMENT_PROVENANCE")

    out = pd.concat(
        [st_out, p_out],
        ignore_index=True,
    )

    out["Origin"] = out["Origin"].map(normalize_upper)
    out["Destination"] = out["Destination"].map(normalize_upper)
    out["Logistics_Provider"] = (
        out["Logistics_Provider"]
        .map(normalize_upper)
    )

    out["Route_Ready_Flag"] = (
        out["Origin"].notna()
        & out["Destination"].notna()
        & out["Transport_Mode"].notna()
        & out["Logistics_Provider"].notna()
    )

    out["Cost_Ready_Flag"] = (
        out["Typical_Cost"].notna()
        & (out["Typical_Cost"] > 0)
    )

    out["Lead_Time_Ready_Flag"] = (
        out["Lead_Time_Days"].notna()
        & (out["Lead_Time_Days"] >= 0)
    )

    out["Route_ID"] = (
        out["Movement_Type"].astype("string")
        + "__"
        + out["Origin"].astype("string")
        + "__"
        + out["Destination"].astype("string")
        + "__"
        + out["Transport_Mode"].astype("string")
        + "__"
        + out["Logistics_Provider"].astype("string")
    )

    return out[
        [
            "Route_ID",
            "Movement_Type",
            "Origin",
            "Destination",
            "Transport_Mode",
            "Logistics_Provider",
            "Historical_Shipment_Count",
            "Cost_Sample_Count",
            "Typical_Cost",
            "Cost_Source",
            "Lead_Time_Sample_Count",
            "Lead_Time_Days",
            "Lead_Time_Source",
            "Parameter_Source",
            "Route_Ready_Flag",
            "Cost_Ready_Flag",
            "Lead_Time_Ready_Flag",
            *PROVENANCE_COLUMNS,
        ]
    ].sort_values(
        [
            "Movement_Type",
            "Origin",
            "Destination",
            "Transport_Mode",
            "Logistics_Provider",
        ],
        na_position="last",
    ).reset_index(drop=True)


# ============================================================
# FORWARDER + BROKERAGE
# ============================================================

def build_inbound_cost_reference() -> pd.DataFrame:
    src = read_csv_required(
        INBOUND_COST_REFERENCE_CSV,
        "Prepared Forwarder/Brokerage reference",
    ).copy()

    # Preserve the prepared reference exactly, then add its
    # simulation role explicitly.
    src["Simulation_Cost_Layer"] = (
        "INBOUND_IMPORT_SUPPORT"
    )

    if "Direct_TLC_Use_Flag" not in src.columns:
        src["Direct_TLC_Use_Flag"] = False

    if "Double_Counting_Check_Required" not in src.columns:
        src["Double_Counting_Check_Required"] = True

    return src


# ============================================================
# 2GO RATE-CARD FALLBACK
# ============================================================

def build_two_go_reference() -> tuple[pd.DataFrame, pd.DataFrame]:
    rates = read_csv_required(
        TWO_GO_RATE_REFERENCE_CSV,
        "Prepared 2GO rate reference",
    ).copy()

    port_map = read_csv_required(
        TWO_GO_PORT_CLUSTER_MAP_CSV,
        "Prepared 2GO port-cluster map",
    ).copy()

    rates["Simulation_Cost_Layer"] = (
        "DOMESTIC_RATE_CARD_FALLBACK"
    )

    rates["Cost_Hierarchy_Position"] = 2
    rates["Cost_Use_Status"] = "FALLBACK_ONLY"

    if "Historical_Cost_Flag" not in rates.columns:
        rates["Historical_Cost_Flag"] = False

    if "Fallback_Only_Flag" not in rates.columns:
        rates["Fallback_Only_Flag"] = True

    port_map["Simulation_Use_Class"] = (
        "2GO_SERVICE_CLUSTER_LOOKUP"
    )

    return rates, port_map


# ============================================================
# OPERATING / FACILITY COST REFERENCE
# ============================================================

def build_operating_cost_reference() -> pd.DataFrame:
    """
    Normalize the MedTek-provided one-month operating-cost reference.

    The source month is preserved as a monthly value. For the weekly
    simulation horizon, a weekly equivalent is derived as:

        Monthly_Cost * 12 / 52

    Gas and vehicle-maintenance rows remain supporting-only unless their
    TLC_Direct_Use_Flag is explicitly approved, which prevents accidental
    double counting with freight / 3PL transportation costs.
    """

    src = read_csv_required(
        OPERATING_COST_INPUT_CSV,
        "MedTek operating cost input",
    ).copy()

    hub_col = resolve_col(
        src,
        ["Hub_ID", "Hub", "Location"],
        required=True,
        label="Operating cost Hub_ID",
    )
    source_location_col = resolve_col(
        src,
        ["Source_Location_Name", "Source_Location", "Location_Name"],
    )
    component_col = resolve_col(
        src,
        ["Cost_Component", "Component", "Expense"],
        required=True,
        label="Operating cost component",
    )
    category_col = resolve_col(
        src,
        ["Cost_Category", "Category"],
    )
    monthly_col = resolve_col(
        src,
        ["Monthly_Cost", "Monthly_Amount", "Cost_Amount"],
        required=True,
        label="Operating cost Monthly_Cost",
    )
    direct_use_col = resolve_col(
        src,
        ["TLC_Direct_Use_Flag", "Direct_TLC_Use_Flag"],
    )
    basis_col = resolve_col(
        src,
        ["Cost_Basis", "Basis"],
    )
    source_col = resolve_col(
        src,
        ["Source"],
    )
    status_col = resolve_col(
        src,
        ["Status"],
    )
    notes_col = resolve_col(
        src,
        ["Notes"],
    )

    out = pd.DataFrame(index=src.index)

    out["Hub_ID"] = src[hub_col].map(normalize_upper)
    out["Source_Location_Name"] = (
        src[source_location_col]
        if source_location_col
        else out["Hub_ID"]
    )
    out["Cost_Component"] = src[component_col].map(normalize_text)
    out["Cost_Category"] = (
        src[category_col].map(normalize_upper)
        if category_col
        else pd.NA
    )
    out["Monthly_Cost"] = numeric(src[monthly_col])

    # Preserve the one-month source value and derive weekly / annualized
    # equivalents for the simulation. Do not claim these are observed
    # annual costs.
    out["Weekly_Equivalent"] = (
        out["Monthly_Cost"] * 12.0 / 52.0
    )
    out["Annualized_Reference"] = (
        out["Monthly_Cost"] * 12.0
    )

    out["Cost_Basis"] = (
        src[basis_col]
        if basis_col
        else "ONE_MONTH_REFERENCE"
    )
    out["Source"] = (
        src[source_col]
        if source_col
        else "MEDTEK_PROVIDED"
    )
    out["TLC_Direct_Use_Flag"] = (
        bool_series(src[direct_use_col], default=False)
        if direct_use_col
        else pd.Series(False, index=src.index, dtype="boolean")
    )
    out["Status"] = (
        src[status_col]
        if status_col
        else "PROVISIONAL_MONTHLY_BASELINE"
    )
    out["Notes"] = (
        src[notes_col]
        if notes_col
        else pd.NA
    )

    out["Simulation_Active_Flag"] = (
        out["Hub_ID"].isin(ACTIVE_LOGISTICS_HUBS)
        & ~out["Hub_ID"].isin(NON_MOVING_HUBS)
    )

    out["TLC_Use_Status"] = np.select(
        [
            out["Hub_ID"].isin(NON_MOVING_HUBS),
            ~out["Hub_ID"].isin(
                ACTIVE_LOGISTICS_HUBS | NON_MOVING_HUBS
            ),
            ~out["TLC_Direct_Use_Flag"].fillna(False),
            out["Monthly_Cost"].isna()
            | (out["Monthly_Cost"] < 0),
        ],
        [
            "EXCLUDED_NON_MOVING_HUB",
            "EXCLUDED_UNKNOWN_HUB",
            "SUPPORTING_ONLY_DOUBLE_COUNT_CHECK",
            "COST_NOT_READY",
        ],
        default="INCLUDED_PROVISIONAL",
    )

    out["TLC_Weekly_Cost"] = np.where(
        out["TLC_Use_Status"].eq("INCLUDED_PROVISIONAL"),
        out["Weekly_Equivalent"],
        np.nan,
    )

    return out[
        [
            "Hub_ID",
            "Source_Location_Name",
            "Cost_Component",
            "Cost_Category",
            "Monthly_Cost",
            "Weekly_Equivalent",
            "Annualized_Reference",
            "Cost_Basis",
            "Source",
            "TLC_Direct_Use_Flag",
            "Simulation_Active_Flag",
            "TLC_Use_Status",
            "TLC_Weekly_Cost",
            "Status",
            "Notes",
        ]
    ].sort_values(
        ["Hub_ID", "Cost_Category", "Cost_Component"],
        na_position="last",
    ).reset_index(drop=True)


# ============================================================
# HUB / REGION MAP
# ============================================================

def build_hub_region_map() -> pd.DataFrame:
    rows = []

    # Centralized scenario:
    # every geographic region is served by Manila HQ.
    for region in GEOGRAPHIC_REGIONS:
        rows.append({
            "Scenario": "CENTRALIZED",
            "Region": region,
            "Primary_Hub": CENTRAL_HUB,
            "Allocation_Share": 1.0,
            "Fallback_Hub": pd.NA,
            "Hub_Type": "HEADQUARTERS_CENTRAL",
            "Active_Flag": True,
            "Mapping_Status": "METHODOLOGY_LOCKED",
            "Mapping_Source": "CENTRALIZED_SCENARIO_DESIGN",
            "Allocation_Source": "CENTRALIZED_SCENARIO_DESIGN",
        })

    approved = read_csv_optional(
        APPROVED_HUB_REGION_MAP_CSV
    )

    if approved is not None:
        region_col = resolve_col(
            approved,
            ["Region"],
            required=True,
            label="Approved map Region",
        )

        primary_col = resolve_col(
            approved,
            ["Primary_Hub", "Hub_ID", "Hub"],
            required=True,
            label="Approved map Primary_Hub",
        )

        allocation_col = resolve_col(
            approved,
            [
                "Allocation_Share",
                "Hub_Allocation_Share",
                "Demand_Share",
            ],
        )

        fallback_col = resolve_col(
            approved,
            ["Fallback_Hub"],
        )

        active_col = resolve_col(
            approved,
            ["Active_Flag"],
        )

        allocation_source_col = resolve_col(
            approved,
            ["Allocation_Source"],
        )

        notes_col = resolve_col(
            approved,
            ["Notes"],
        )

        for _, row in approved.iterrows():
            region = normalize_region(
                row[region_col]
            )

            if region not in GEOGRAPHIC_REGIONS:
                continue

            primary_hub = normalize_upper(
                row[primary_col]
            )

            allocation_share = (
                safe_float(row[allocation_col])
                if allocation_col
                else 1.0
            )

            fallback_hub = (
                normalize_upper(
                    row[fallback_col]
                )
                if (
                    fallback_col
                    and pd.notna(row[fallback_col])
                )
                else CENTRAL_HUB
            )

            active_value = (
                to_bool(row[active_col])
                if active_col
                else True
            )

            requested_active = (
                bool(active_value)
                if pd.notna(active_value)
                else False
            )

            if pd.isna(primary_hub):
                active_flag = False
                mapping_status = "MISSING_PRIMARY_HUB"

            elif primary_hub in NON_MOVING_HUBS:
                active_flag = False
                mapping_status = "REJECTED_NON_MOVING_LOCATION"

            elif primary_hub not in ACTIVE_LOGISTICS_HUBS:
                active_flag = False
                mapping_status = "REJECTED_UNKNOWN_LOCATION"

            elif (
                pd.isna(allocation_share)
                or allocation_share <= 0
                or allocation_share > 1
            ):
                active_flag = False
                mapping_status = "INVALID_ALLOCATION_SHARE"

            else:
                active_flag = requested_active
                mapping_status = (
                    "APPROVED"
                    if active_flag
                    else "INACTIVE"
                )

            # Invalid/non-moving fallback is reset to Manila HQ.
            if (
                pd.isna(fallback_hub)
                or fallback_hub not in ACTIVE_LOGISTICS_HUBS
            ):
                fallback_hub = CENTRAL_HUB

            hub_type = (
                "HEADQUARTERS_CENTRAL"
                if (
                    pd.notna(primary_hub)
                    and primary_hub == CENTRAL_HUB
                )
                else "REGIONAL_LOCATION"
            )

            rows.append({
                "Scenario": "DECENTRALIZED",
                "Region": region,
                "Primary_Hub": primary_hub,
                "Allocation_Share": allocation_share,
                "Fallback_Hub": fallback_hub,
                "Hub_Type": hub_type,
                "Active_Flag": active_flag,
                "Mapping_Status": mapping_status,
                "Mapping_Source": (
                    APPROVED_HUB_REGION_MAP_CSV.name
                ),
                "Allocation_Source": (
                    row[allocation_source_col]
                    if (
                        allocation_source_col
                        and pd.notna(
                            row[allocation_source_col]
                        )
                    )
                    else APPROVED_HUB_REGION_MAP_CSV.name
                ),
                "Notes": (
                    row[notes_col]
                    if (
                        notes_col
                        and pd.notna(row[notes_col])
                    )
                    else pd.NA
                ),
            })
    else:
        # Do not invent the decentralized hub mapping.
        for region in GEOGRAPHIC_REGIONS:
            rows.append({
                "Scenario": "DECENTRALIZED",
                "Region": region,
                "Primary_Hub": pd.NA,
                "Allocation_Share": np.nan,
                "Fallback_Hub": CENTRAL_HUB,
                "Hub_Type": "REGIONAL_LOCATION",
                "Active_Flag": False,
                "Mapping_Status": "APPROVAL_REQUIRED",
                "Mapping_Source": pd.NA,
                "Allocation_Source": pd.NA,
                "Notes": pd.NA,
            })

    return pd.DataFrame(rows)


# ============================================================
# ASSUMPTIONS
# ============================================================

def build_assumption_register(
    allow_proposed_assumptions: bool,
    fast_moving_min_active_months: int,
) -> pd.DataFrame:

    rows = [
        {
            "Parameter": "Forecast_Frequency",
            "Value": "WEEKLY",
            "Unit": "TIME_GRAIN",
            "Source": "FORECASTING_METHOD",
            "Status": "LOCKED",
            "Applied_Flag": True,
            "Notes": "Forecast workload enters simulation weekly.",
        },
        {
            "Parameter": "Satellite_Review_Cycle_Months",
            "Value": MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS,
            "Unit": "MONTHS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "MedTek replenishes satellite stock monthly.",
        },
        {
            "Parameter": "Review_Cycle_Weeks",
            "Value": MEDTEK_SATELLITE_REVIEW_CYCLE_WEEKS,
            "Unit": "WEEKS",
            "Source": "DERIVED_FROM_MEDTEK_MONTHLY_REVIEW",
            "Status": "DERIVED_CLIENT_RULE",
            "Applied_Flag": True,
            "Notes": (
                "52/12 weeks. Used only where a weekly equivalent "
                "of the monthly satellite review cycle is required."
            ),
        },
        {
            "Parameter": "Satellite_Target_Coverage_Months",
            "Value": MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS,
            "Unit": "MONTHS_OF_EXPECTED_DEMAND",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": (
                "MedTek stated that fast-moving inventory is maintained "
                "at approximately two months of stock. This is treated as "
                "one target-coverage rule, not two months plus a second "
                "two-month safety-stock layer."
            ),
        },
        {
            "Parameter": "Fast_Moving_Min_Active_Months",
            "Value": int(fast_moving_min_active_months),
            "Unit": "ACTIVE_MONTHS_IN_ACTUAL_2025",
            "Source": "MODEL_DESIGN_PROXY",
            "Status": "MODEL_DESIGN_PROXY",
            "Applied_Flag": True,
            "Notes": (
                "MedTek provided the phrase fast-moving consumables but "
                "not a numeric cutoff. Current proxy: positive eligible "
                f"ACTUAL 2025 sales in at least {int(fast_moving_min_active_months)} "
                "distinct months. Replace with an explicit MedTek item "
                "list/cutoff if provided."
            ),
        },
        {
            "Parameter": "Central_Replenishment_Lead_Time_Days",
            "Value": MEDTEK_SUPPLIER_TO_MANILA_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Supplier-to-Manila importation lead time.",
        },
        {
            "Parameter": "Manila_to_Satellite_Air_Land_Min_Days",
            "Value": MEDTEK_AIR_LAND_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-satellite Air/Land range.",
        },
        {
            "Parameter": "Manila_to_Satellite_Air_Land_Max_Days",
            "Value": MEDTEK_AIR_LAND_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-satellite Air/Land range.",
        },
        {
            "Parameter": "Manila_to_Satellite_Sea_Min_Days",
            "Value": MEDTEK_SEA_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-satellite Sea range.",
        },
        {
            "Parameter": "Manila_to_Satellite_Sea_Max_Days",
            "Value": MEDTEK_SEA_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-satellite Sea range.",
        },
        {
            "Parameter": "Manila_to_Customer_Air_Land_Min_Days",
            "Value": MEDTEK_AIR_LAND_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-customer Air/Land range.",
        },
        {
            "Parameter": "Manila_to_Customer_Air_Land_Max_Days",
            "Value": MEDTEK_AIR_LAND_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-customer Air/Land range.",
        },
        {
            "Parameter": "Manila_to_Customer_Sea_Min_Days",
            "Value": MEDTEK_SEA_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-customer Sea range.",
        },
        {
            "Parameter": "Manila_to_Customer_Sea_Max_Days",
            "Value": MEDTEK_SEA_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided Manila-to-customer Sea range.",
        },
        {
            "Parameter": "Satellite_to_Customer_Air_Land_Min_Days",
            "Value": MEDTEK_AIR_LAND_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided satellite-to-customer Air/Land range.",
        },
        {
            "Parameter": "Satellite_to_Customer_Air_Land_Max_Days",
            "Value": MEDTEK_AIR_LAND_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided satellite-to-customer Air/Land range.",
        },
        {
            "Parameter": "Satellite_to_Customer_Sea_Min_Days",
            "Value": MEDTEK_SEA_MIN_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided satellite-to-customer Sea range.",
        },
        {
            "Parameter": "Satellite_to_Customer_Sea_Max_Days",
            "Value": MEDTEK_SEA_MAX_DAYS,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED",
            "Status": "CLIENT_PROVIDED",
            "Applied_Flag": True,
            "Notes": "Client-provided satellite-to-customer Sea range.",
        },
        {
            "Parameter": "Supplier_to_Satellite_Lead_Time_Days",
            "Value": np.nan,
            "Unit": "DAYS",
            "Source": "MEDTEK_PROVIDED_PROCESS_REFERENCE",
            "Status": "UNQUANTIFIED_SUPPORTING_ONLY",
            "Applied_Flag": False,
            "Notes": (
                "Client material lists Supplier-to-Satellite but does "
                "not provide a numeric value. It is retained for "
                "traceability and is not used in the current model."
            ),
        },
        {
            "Parameter": "Target_Service_Level",
            "Value": PROPOSED_SERVICE_LEVEL,
            "Unit": "PROPORTION",
            "Source": "PROPOSED_KPI_REFERENCE",
            "Status": "NOT_CONTROLLING_INVENTORY_POLICY",
            "Applied_Flag": bool(allow_proposed_assumptions),
            "Notes": (
                "95% remains a proposed KPI/service reference only. "
                "Satellite stock policy now follows MedTek's monthly "
                "two-month coverage rule rather than z-based safety stock."
            ),
        },
        {
            "Parameter": "Z_Value",
            "Value": PROPOSED_Z_VALUE,
            "Unit": "STANDARD_NORMAL",
            "Source": "DERIVED_FROM_PROPOSED_SERVICE_LEVEL",
            "Status": "NOT_CONTROLLING_INVENTORY_POLICY",
            "Applied_Flag": bool(allow_proposed_assumptions),
            "Notes": (
                "Retained for traceability only; no longer required "
                "to calculate the client-provided satellite policy."
            ),
        },
        {
            "Parameter": "Holding_Cost_Rate_Annual",
            "Value": np.nan,
            "Unit": "PROPORTION_PER_YEAR",
            "Source": "NOT_YET_APPROVED",
            "Status": "NEEDS_APPROVAL",
            "Applied_Flag": False,
            "Notes": (
                "Still required before final inventory holding-cost "
                "computation in Total Logistics Cost."
            ),
        },
        {
            "Parameter": "Default_Air_Lead_Time_Days",
            "Value": (
                MEDTEK_AIR_LAND_MIN_DAYS
                + MEDTEK_AIR_LAND_MAX_DAYS
            ) / 2.0,
            "Unit": "DAYS",
            "Source": "DERIVED_MEDTEK_RANGE_MIDPOINT",
            "Status": "DERIVED_CLIENT_RULE",
            "Applied_Flag": True,
            "Notes": (
                "1.5-day deterministic midpoint only where a single "
                "planning value is required. SimPy should sample 1-2 days."
            ),
        },
        {
            "Parameter": "Default_Sea_Lead_Time_Days",
            "Value": (
                MEDTEK_SEA_MIN_DAYS
                + MEDTEK_SEA_MAX_DAYS
            ) / 2.0,
            "Unit": "DAYS",
            "Source": "DERIVED_MEDTEK_RANGE_MIDPOINT",
            "Status": "DERIVED_CLIENT_RULE",
            "Applied_Flag": True,
            "Notes": (
                "12.5-day deterministic midpoint only where a single "
                "planning value is required. SimPy should sample 10-15 days."
            ),
        },
        {
            "Parameter": "Same_Forecast_Workload_Both_Scenarios",
            "Value": True,
            "Unit": "BOOLEAN",
            "Source": "METHODOLOGY",
            "Status": "LOCKED",
            "Applied_Flag": True,
            "Notes": (
                "Centralized and decentralized scenarios must "
                "receive the exact same forecast workload."
            ),
        },
        {
            "Parameter": "Forwarder_Brokerage_Direct_TLC_Use",
            "Value": False,
            "Unit": "BOOLEAN",
            "Source": "COST_BOUNDARY_CONTROL",
            "Status": "LOCKED_UNTIL_DOUBLE_COUNTING_CHECK",
            "Applied_Flag": True,
            "Notes": (
                "Inbound landed-cost charges stay supporting-only "
                "until Product Master landed-cost overlap is resolved."
            ),
        },
    ]

    out = pd.DataFrame(rows)

    approved = read_csv_optional(
        APPROVED_ASSUMPTIONS_CSV
    )

    if approved is not None:
        p_col = resolve_col(
            approved,
            ["Parameter"],
            required=True,
            label="Approved assumption Parameter",
        )
        v_col = resolve_col(
            approved,
            ["Value"],
            required=True,
            label="Approved assumption Value",
        )
        unit_col = resolve_col(
            approved,
            ["Unit"],
        )
        notes_col = resolve_col(
            approved,
            ["Notes"],
        )

        for _, row in approved.iterrows():
            parameter = str(
                row[p_col]
            ).strip()

            match = (
                out["Parameter"]
                .astype(str)
                .eq(parameter)
            )

            if match.any():
                out.loc[match, "Value"] = row[v_col]
                out.loc[match, "Source"] = (
                    APPROVED_ASSUMPTIONS_CSV.name
                )
                out.loc[match, "Status"] = "APPROVED_OVERRIDE"
                out.loc[match, "Applied_Flag"] = True

                if unit_col and pd.notna(
                    row[unit_col]
                ):
                    out.loc[match, "Unit"] = row[
                        unit_col
                    ]

                if notes_col and pd.notna(
                    row[notes_col]
                ):
                    out.loc[match, "Notes"] = row[
                        notes_col
                    ]
            else:
                out = pd.concat(
                    [
                        out,
                        pd.DataFrame(
                            [{
                                "Parameter": parameter,
                                "Value": row[v_col],
                                "Unit": (
                                    row[unit_col]
                                    if unit_col
                                    else pd.NA
                                ),
                                "Source": (
                                    APPROVED_ASSUMPTIONS_CSV.name
                                ),
                                "Status": "APPROVED_OVERRIDE",
                                "Applied_Flag": True,
                                "Notes": (
                                    row[notes_col]
                                    if notes_col
                                    else pd.NA
                                ),
                            }]
                        ),
                    ],
                    ignore_index=True,
                )

    return out


def get_applied_assumption(
    register: pd.DataFrame,
    parameter: str,
):
    rows = register[
        register["Parameter"].eq(parameter)
        & register["Applied_Flag"].eq(True)
    ]

    if rows.empty:
        return np.nan

    return rows.iloc[0]["Value"]


# ============================================================
# HISTORICAL DEMAND STATISTICS
# ============================================================

def load_weekly_history() -> pd.DataFrame | None:
    src = read_csv_optional(
        PRODUCT_REGION_WEEKLY_HISTORY_CSV
    )

    if src is None:
        return None

    product_col = resolve_col(
        src,
        [
            "Product_ID",
            "invoice_item_id",
            "Item_Code",
        ],
        required=True,
        label="Weekly history Product_ID",
    )

    region_col = resolve_col(
        src,
        [
            "Region",
            "Customer_Region",
            "Location_ID",
        ],
        required=True,
        label="Weekly history Region",
    )

    week_col = resolve_col(
        src,
        [
            "Week",
            "Week_Start",
            "Forecast_Week",
            "Week_Date",
        ],
        required=True,
        label="Weekly history week",
    )

    qty_col = resolve_col(
        src,
        [
            "Eligible_Qty",
            "eligible_base_qty",
            "Quantity",
            "Qty",
            "Sales_Qty",
            "Historical_Qty",
            "Historical_Sales_Qty",
        ],
        required=True,
        label="Weekly history quantity",
    )

    out = pd.DataFrame({
        "Product_ID": (
            src[product_col]
            .astype("string")
            .str.strip()
        ),
        "Region": src[region_col].map(
            normalize_region
        ),
        "Week": pd.to_datetime(
            src[week_col],
            errors="coerce",
        ),
        "Historical_Qty": numeric(
            src[qty_col]
        ).fillna(0),
    })

    return out


# ============================================================
# INVENTORY POLICY
# ============================================================

def _representative_satellite_transfer_lead_time(
    route_master: pd.DataFrame,
    hub: str,
):
    """
    Derive one planning lead-time value from the historical
    Manila->satellite transport-mode mix while using MedTek's
    CLIENT-PROVIDED lead-time ranges for each mode.

    This does not reuse historical transfer lead-time values.
    Historical data is used only to estimate the relative mode mix.
    """

    if route_master.empty:
        return np.nan, "NO_ROUTE_EVIDENCE", pd.NA

    local = route_master.copy()

    local["Origin_Key"] = (
        local["Origin"]
        .astype("string")
        .str.upper()
        .str.replace("Ñ", "N", regex=False)
        .str.strip()
    )

    local["Destination_Key"] = (
        local["Destination"]
        .astype("string")
        .str.upper()
        .str.replace("Ñ", "N", regex=False)
        .str.strip()
    )

    origin_aliases = {
        "MANILA",
        "PARANAQUE",
        "MANILA HQ",
    }

    destination_aliases = {
        "CEBU": {"CEBU", "CEBU CITY"},
        "CDO": {
            "CDO",
            "CAGAYAN DE ORO",
            "CAGAYAN DE ORO CITY",
        },
        "DAVAO": {"DAVAO", "DAVAO CITY"},
    }.get(hub, {hub})

    local = local[
        local["Movement_Type"].eq(
            "TRANSFER_REPLENISHMENT"
        )
        & local["Origin_Key"].isin(origin_aliases)
        & local["Destination_Key"].isin(
            destination_aliases
        )
        & local["Transport_Mode"].isin(
            ["AIR", "LAND", "SEA"]
        )
    ].copy()

    if local.empty:
        return (
            np.nan,
            "CLIENT_RANGE_AVAILABLE_MODE_MIX_NOT_FOUND",
            pd.NA,
        )

    weights = pd.to_numeric(
        local["Historical_Shipment_Count"],
        errors="coerce",
    )

    if weights.notna().any() and weights.fillna(0).sum() > 0:
        local["Mode_Weight"] = weights.fillna(0.0)
        weight_source = "HISTORICAL_SHIPMENT_COUNT"
    else:
        local["Mode_Weight"] = 1.0
        weight_source = "ROUTE_ROW_COUNT"

    mode_weights = (
        local.groupby(
            "Transport_Mode",
            dropna=False,
        )["Mode_Weight"]
        .sum()
    )

    total_weight = float(
        mode_weights.sum()
    )

    if total_weight <= 0:
        return (
            np.nan,
            "CLIENT_RANGE_AVAILABLE_MODE_MIX_NOT_FOUND",
            pd.NA,
        )

    mode_shares = (
        mode_weights / total_weight
    )

    expected_by_mode = {
        "AIR": (
            MEDTEK_AIR_LAND_MIN_DAYS
            + MEDTEK_AIR_LAND_MAX_DAYS
        ) / 2.0,
        "LAND": (
            MEDTEK_AIR_LAND_MIN_DAYS
            + MEDTEK_AIR_LAND_MAX_DAYS
        ) / 2.0,
        "SEA": (
            MEDTEK_SEA_MIN_DAYS
            + MEDTEK_SEA_MAX_DAYS
        ) / 2.0,
    }

    expected_days = float(
        sum(
            float(share)
            * expected_by_mode.get(mode, np.nan)
            for mode, share
            in mode_shares.items()
            if mode in expected_by_mode
        )
    )

    mix_text = ";".join(
        f"{mode}={float(share):.6f}"
        for mode, share
        in mode_shares.sort_index().items()
    )

    source = (
        "MEDTEK_LEAD_TIME_RANGE_WEIGHTED_BY_"
        + weight_source
    )

    return expected_days, source, mix_text


def _central_import_policy_row(
    scenario: str,
    product_id,
    mean_weekly_sales,
    std_weekly_sales,
    satellite_eligible,
):
    lead_time_days = MEDTEK_SUPPLIER_TO_MANILA_DAYS
    lead_time_weeks = lead_time_days / 7.0

    initial_inventory = (
        float(mean_weekly_sales)
        * lead_time_weeks
    )

    return {
        "Scenario": scenario,
        "Product_ID": product_id,
        "Hub_ID": CENTRAL_HUB,
        "Policy_Type": "FORECAST_DRIVEN_IMPORT_COVERAGE",
        "Policy_Notation": "FORECAST_PLAN",
        "Policy_Source": (
            "MEDTEK_60_DAY_IMPORT_LT_PLUS_MODEL_DESIGN"
        ),
        "Mean_Weekly_Sales": mean_weekly_sales,
        "Std_Weekly_Sales": std_weekly_sales,
        "Demand_Statistics_Source": (
            "PRODUCT_REGION_WEEKLY_HISTORY"
        ),
        "Replenishment_Source": "SUPPLIER",
        "Replenishment_Trigger": (
            "FORECAST_DRIVEN_60_DAY_IMPORT_PLAN"
        ),
        "Replenishment_Order_Logic": (
            "PLAN_SUPPLIER_INBOUND_60_DAYS_BEFORE_EXPECTED_NEED"
        ),
        "Replenishment_Lead_Time_Days": lead_time_days,
        "Lead_Time_Source": "MEDTEK_PROVIDED",
        "Lead_Time_Weeks": lead_time_weeks,
        "Transport_Mode_Basis": "IMPORT",
        "Review_Cycle_Months": np.nan,
        "Review_Cycle_Weeks": np.nan,
        "Target_Coverage_Months": (
            lead_time_weeks / WEEKS_PER_MONTH
        ),
        "Target_Coverage_Weeks": lead_time_weeks,
        "Target_Service_Level": np.nan,
        "Z_Value": np.nan,
        "Safety_Stock": 0.0,
        "Reorder_Point_s": np.nan,
        "Order_Up_To_S": np.nan,
        "Initial_Inventory": initial_inventory,
        "Initial_On_Order": 0.0,
        "Initial_Backorder": 0.0,
        "Satellite_Eligible_Flag": satellite_eligible,
        "Required_Policy_Flag": True,
        "Policy_Ready_Flag": True,
        "Policy_Status": "READY_CLIENT_IMPORT_LT",
        "Notes": (
            "Initial inventory is a forecast-driven lead-time coverage "
            "proxy for simulation initialization, not a claim about "
            "MedTek's observed physical starting inventory."
        ),
    }


def _satellite_coverage_policy_row(
    scenario: str,
    product_id,
    hub: str,
    mean_weekly_sales,
    std_weekly_sales,
    satellite_eligible,
    route_master: pd.DataFrame,
):
    lead_time_days, lead_source, mode_mix = (
        _representative_satellite_transfer_lead_time(
            route_master,
            hub,
        )
    )

    lead_weeks = (
        lead_time_days / 7.0
        if pd.notna(lead_time_days)
        else np.nan
    )

    if satellite_eligible is True:
        target_stock = (
            float(mean_weekly_sales)
            * MEDTEK_SATELLITE_TARGET_COVERAGE_WEEKS
        )

        # MedTek described the two-month maintained stock as the
        # safety-stock level. Apply it once; do NOT add a second
        # two-month buffer.
        safety_stock = target_stock
        order_up_to = target_stock
        initial_inventory = target_stock

        policy_ready = True
        required_policy = True
        policy_status = "READY_CLIENT_MONTHLY_TWO_MONTH_POLICY"

    else:
        target_stock = np.nan
        safety_stock = np.nan
        order_up_to = np.nan
        initial_inventory = np.nan

        policy_ready = False
        required_policy = False
        policy_status = (
            "MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE"
        )

    return {
        "Scenario": scenario,
        "Product_ID": product_id,
        "Hub_ID": hub,
        "Policy_Type": "PERIODIC_REVIEW_TARGET_COVERAGE",
        "Policy_Notation": "(R,S)",
        "Policy_Source": (
            "MEDTEK_MONTHLY_REVIEW_TWO_MONTH_COVERAGE"
        ),
        "Mean_Weekly_Sales": mean_weekly_sales,
        "Std_Weekly_Sales": std_weekly_sales,
        "Demand_Statistics_Source": (
            "PRODUCT_REGION_WEEKLY_HISTORY"
        ),
        "Replenishment_Source": "MANILA_STOCK_TRANSFER",
        "Replenishment_Trigger": "MONTHLY_REVIEW",
        "Replenishment_Order_Logic": (
            "MAX(0, TARGET_STOCK - INVENTORY_POSITION)"
        ),
        "Replenishment_Lead_Time_Days": lead_time_days,
        "Lead_Time_Source": lead_source,
        "Lead_Time_Weeks": lead_weeks,
        "Transport_Mode_Basis": mode_mix,
        "Review_Cycle_Months": (
            MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS
        ),
        "Review_Cycle_Weeks": (
            MEDTEK_SATELLITE_REVIEW_CYCLE_WEEKS
        ),
        "Target_Coverage_Months": (
            MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS
        ),
        "Target_Coverage_Weeks": (
            MEDTEK_SATELLITE_TARGET_COVERAGE_WEEKS
        ),
        "Target_Service_Level": np.nan,
        "Z_Value": np.nan,
        "Safety_Stock": safety_stock,
        "Reorder_Point_s": np.nan,
        "Order_Up_To_S": order_up_to,
        "Initial_Inventory": initial_inventory,
        "Initial_On_Order": 0.0,
        "Initial_Backorder": 0.0,
        "Satellite_Eligible_Flag": satellite_eligible,
        "Required_Policy_Flag": required_policy,
        "Policy_Ready_Flag": policy_ready,
        "Policy_Status": policy_status,
        "Notes": (
            "Fast-moving consumables are reviewed monthly and restored "
            "to approximately two months of expected demand coverage. "
            "Two-month maintained stock is applied once."
        ),
    }


def build_inventory_policy(
    product_master: pd.DataFrame,
    hub_map: pd.DataFrame,
    route_master: pd.DataFrame,
    assumptions: pd.DataFrame,
) -> pd.DataFrame:

    history = load_weekly_history()

    output_columns = [
        "Scenario",
        "Product_ID",
        "Hub_ID",
        "Policy_Type",
        "Policy_Notation",
        "Policy_Source",
        "Mean_Weekly_Sales",
        "Std_Weekly_Sales",
        "Demand_Statistics_Source",
        "Replenishment_Source",
        "Replenishment_Trigger",
        "Replenishment_Order_Logic",
        "Replenishment_Lead_Time_Days",
        "Lead_Time_Source",
        "Lead_Time_Weeks",
        "Transport_Mode_Basis",
        "Review_Cycle_Months",
        "Review_Cycle_Weeks",
        "Target_Coverage_Months",
        "Target_Coverage_Weeks",
        "Target_Service_Level",
        "Z_Value",
        "Safety_Stock",
        "Reorder_Point_s",
        "Order_Up_To_S",
        "Initial_Inventory",
        "Initial_On_Order",
        "Initial_Backorder",
        "Satellite_Eligible_Flag",
        "Required_Policy_Flag",
        "Policy_Ready_Flag",
        "Policy_Status",
        "Notes",
    ]

    if history is None:
        return pd.DataFrame(
            columns=output_columns
        )

    history = history[
        history["Region"].isin(
            GEOGRAPHIC_REGIONS
        )
    ].copy()

    product_flags = (
        product_master[
            [
                "Product_ID",
                "Simulation_Eligible_Flag",
                "Satellite_Eligible_Flag",
            ]
        ]
        .drop_duplicates("Product_ID")
    )

    rows = []

    # --------------------------------------------------------
    # CENTRALIZED
    #
    # Supplier -> Manila -> customers.
    # 60-day import lead time is client-provided.
    # --------------------------------------------------------

    central_weekly = (
        history.groupby(
            ["Product_ID", "Week"],
            dropna=False,
        )["Historical_Qty"]
        .sum()
        .reset_index()
    )

    central_stats = (
        central_weekly.groupby(
            "Product_ID",
            dropna=False,
        )["Historical_Qty"]
        .agg(
            Mean_Weekly_Sales="mean",
            Std_Weekly_Sales="std",
        )
        .reset_index()
    )

    central_stats["Std_Weekly_Sales"] = (
        central_stats["Std_Weekly_Sales"]
        .fillna(0)
    )

    central_stats = central_stats.merge(
        product_flags,
        on="Product_ID",
        how="left",
    )

    for _, row in central_stats.iterrows():
        sim_eligible = bool(
            row["Simulation_Eligible_Flag"]
            if pd.notna(
                row["Simulation_Eligible_Flag"]
            )
            else False
        )

        if not sim_eligible:
            continue

        sat_eligible = bool(
            row["Satellite_Eligible_Flag"]
            if pd.notna(
                row["Satellite_Eligible_Flag"]
            )
            else False
        )

        rows.append(
            _central_import_policy_row(
                "CENTRALIZED",
                row["Product_ID"],
                row["Mean_Weekly_Sales"],
                row["Std_Weekly_Sales"],
                sat_eligible,
            )
        )

    # --------------------------------------------------------
    # DECENTRALIZED
    #
    # Manila remains the upstream import hub.
    # Luzon demand is fulfilled from Manila.
    # Fast-moving consumables are stocked at Cebu/CDO/Davao
    # and replenished monthly via Manila stock transfer.
    # Non-stocked regional products fall back to Manila.
    # --------------------------------------------------------

    dec_map = hub_map[
        (hub_map["Scenario"] == "DECENTRALIZED")
        & hub_map["Active_Flag"].eq(True)
        & hub_map["Primary_Hub"].notna()
        & hub_map["Primary_Hub"].isin(
            ACTIVE_LOGISTICS_HUBS
        )
        & ~hub_map["Primary_Hub"].isin(
            NON_MOVING_HUBS
        )
        & hub_map["Allocation_Share"].notna()
        & (hub_map["Allocation_Share"] > 0)
    ][
        [
            "Region",
            "Primary_Hub",
            "Allocation_Share",
        ]
    ].drop_duplicates()

    if not dec_map.empty:
        local = history.merge(
            dec_map,
            on="Region",
            how="inner",
        )

        local["Allocated_Historical_Qty"] = (
            local["Historical_Qty"]
            * local["Allocation_Share"]
        )

        local_weekly = (
            local.groupby(
                [
                    "Product_ID",
                    "Primary_Hub",
                    "Week",
                ],
                dropna=False,
            )["Allocated_Historical_Qty"]
            .sum()
            .reset_index()
            .rename(
                columns={
                    "Allocated_Historical_Qty":
                        "Historical_Qty",
                }
            )
        )

        local_stats = (
            local_weekly.groupby(
                [
                    "Product_ID",
                    "Primary_Hub",
                ],
                dropna=False,
            )["Historical_Qty"]
            .agg(
                Mean_Weekly_Sales="mean",
                Std_Weekly_Sales="std",
            )
            .reset_index()
        )

        local_stats["Std_Weekly_Sales"] = (
            local_stats["Std_Weekly_Sales"]
            .fillna(0)
        )

        local_stats = local_stats.merge(
            product_flags,
            on="Product_ID",
            how="left",
        )

        for _, row in local_stats.iterrows():
            sim_eligible = bool(
                row["Simulation_Eligible_Flag"]
                if pd.notna(
                    row["Simulation_Eligible_Flag"]
                )
                else False
            )

            if not sim_eligible:
                continue

            hub = normalize_upper(
                row["Primary_Hub"]
            )

            if pd.isna(hub):
                continue

            if hub in NON_MOVING_HUBS:
                continue

            if hub not in ACTIVE_LOGISTICS_HUBS:
                continue

            sat_eligible = bool(
                row["Satellite_Eligible_Flag"]
                if pd.notna(
                    row["Satellite_Eligible_Flag"]
                )
                else False
            )

            if hub == CENTRAL_HUB:
                rows.append(
                    _central_import_policy_row(
                        "DECENTRALIZED",
                        row["Product_ID"],
                        row["Mean_Weekly_Sales"],
                        row["Std_Weekly_Sales"],
                        sat_eligible,
                    )
                )
            else:
                rows.append(
                    _satellite_coverage_policy_row(
                        "DECENTRALIZED",
                        row["Product_ID"],
                        hub,
                        row["Mean_Weekly_Sales"],
                        row["Std_Weekly_Sales"],
                        sat_eligible,
                        route_master,
                    )
                )

    if not rows:
        return pd.DataFrame(
            columns=output_columns
        )

    return (
        pd.DataFrame(rows)
        [output_columns]
        .sort_values(
            [
                "Scenario",
                "Hub_ID",
                "Product_ID",
            ]
        )
        .reset_index(drop=True)
    )


# ============================================================
# SCENARIO CONFIG
# ============================================================

def build_scenario_config() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Scenario": "CENTRALIZED",
                "Network_Flow": "SUPPLIER->MANILA->CUSTOMER",
                "Primary_Fulfillment_Logic": "MANILA",
                "Satellite_Stocking": False,
                "Manila_Fallback": False,
                "Inventory_Policy": "FORECAST_DRIVEN_IMPORT_COVERAGE",
                "Supplier_to_Manila_Lead_Time_Days": (
                    MEDTEK_SUPPLIER_TO_MANILA_DAYS
                ),
                "Satellite_Review_Cycle_Months": np.nan,
                "Satellite_Target_Coverage_Months": np.nan,
                "Satellite_Stocking_Rule": "NOT_APPLICABLE",
                "Customer_Lead_Time_Rule": (
                    "AIR/LAND=1-2_DAYS;SEA=10-15_DAYS"
                ),
                "Partial_Fulfillment": True,
                "Backorder_Allowed": True,
                "Same_Forecast_Input": True,
                "Holding_Cost_Enabled": True,
                "Stockout_Recorded_Immediately": True,
            },
            {
                "Scenario": "DECENTRALIZED",
                "Network_Flow": (
                    "SUPPLIER->MANILA->SATELLITE->CUSTOMER;"
                    "MANILA_FALLBACK_FOR_NON_STOCKED_PRODUCTS"
                ),
                "Primary_Fulfillment_Logic": "REGION_HUB_ALLOCATION",
                "Satellite_Stocking": True,
                "Manila_Fallback": True,
                "Inventory_Policy": (
                    "MONTHLY_REVIEW_TWO_MONTH_TARGET_COVERAGE"
                ),
                "Supplier_to_Manila_Lead_Time_Days": (
                    MEDTEK_SUPPLIER_TO_MANILA_DAYS
                ),
                "Satellite_Review_Cycle_Months": (
                    MEDTEK_SATELLITE_REVIEW_CYCLE_MONTHS
                ),
                "Satellite_Target_Coverage_Months": (
                    MEDTEK_SATELLITE_TARGET_COVERAGE_MONTHS
                ),
                "Satellite_Stocking_Rule": (
                    "FAST_MOVING_CONSUMABLES"
                ),
                "Customer_Lead_Time_Rule": (
                    "AIR/LAND=1-2_DAYS;SEA=10-15_DAYS"
                ),
                "Partial_Fulfillment": True,
                "Backorder_Allowed": True,
                "Same_Forecast_Input": True,
                "Holding_Cost_Enabled": True,
                "Stockout_Recorded_Immediately": True,
            },
        ]
    )


# ============================================================
# VALIDATION / SUMMARY
# ============================================================

def build_validation_report(
    product_master: pd.DataFrame,
    demand: pd.DataFrame,
    demand_recon: pd.DataFrame,
    route_master: pd.DataFrame,
    inbound_ref: pd.DataFrame,
    two_go_rates: pd.DataFrame,
    two_go_port_map: pd.DataFrame,
    operating_cost_ref: pd.DataFrame,
    client_lead_time_rules: pd.DataFrame,
    satellite_policy: pd.DataFrame,
    hub_map: pd.DataFrame,
    inventory_policy: pd.DataFrame,
    forecast_path: Path | None,
) -> pd.DataFrame:

    rows = []

    def add(
        check_name,
        status,
        value,
        notes,
    ):
        rows.append({
            "Check": check_name,
            "Status": status,
            "Value": value,
            "Notes": notes,
        })

    add(
        "Forecast_File",
        (
            "PASS"
            if forecast_path is not None
            else "BLOCKED"
        ),
        (
            forecast_path.name
            if forecast_path is not None
            else pd.NA
        ),
        (
            "Future demand can be built."
            if forecast_path is not None
            else "Forecasting output is not available yet."
        ),
    )

    eligible_products = int(
        product_master[
            "Simulation_Eligible_Flag"
        ].fillna(False).sum()
    )

    add(
        "Simulation_Eligible_Products",
        (
            "PASS"
            if eligible_products > 0
            else "REVIEW"
        ),
        eligible_products,
        "Physical-product eligibility comes from prepared Product Master.",
    )

    if demand.empty:
        add(
            "Demand_Input",
            "BLOCKED",
            0,
            "No forecast-based demand rows were created.",
        )
    else:
        add(
            "Demand_Input",
            "PASS",
            len(demand),
            "Product-region-week demand rows created.",
        )

    if (
        not demand_recon.empty
        and "Allocation_Reconciles_Flag"
        in demand_recon.columns
    ):
        bad = int(
            (
                ~demand_recon[
                    "Allocation_Reconciles_Flag"
                ].fillna(False)
            ).sum()
        )
        add(
            "Forecast_Allocation_Reconciliation",
            (
                "PASS"
                if bad == 0
                else "REVIEW"
            ),
            bad,
            (
                "Number of product-week rows whose "
                "allocated regional forecast does not "
                "reconcile within 0.01."
            ),
        )

    add(
        "Route_Ready_Rows",
        "PASS",
        int(
            route_master[
                "Route_Ready_Flag"
            ].sum()
        ),
        "Combined Stock Transfer + 3PL route references.",
    )

    add(
        "Cost_Ready_Route_Rows",
        "PASS",
        int(
            route_master[
                "Cost_Ready_Flag"
            ].sum()
        ),
        "Historical route cost evidence.",
    )

    add(
        "Lead_Time_Ready_Route_Rows",
        (
            "PASS"
            if int(
                route_master[
                    "Lead_Time_Ready_Flag"
                ].sum()
            ) > 0
            else "REVIEW"
        ),
        int(
            route_master[
                "Lead_Time_Ready_Flag"
            ].sum()
        ),
        (
            "Expected mainly from valid Stock Transfer sea history; "
            "air lead time is not fabricated."
        ),
    )

    add(
        "Inbound_Cost_Reference_Rows",
        "PASS",
        len(inbound_ref),
        (
            "Forwarder/Brokerage remains supporting-only "
            "until double-counting check is resolved."
        ),
    )


    two_go_ready = int(
        two_go_rates[
            "Rate_Ready_Flag"
        ].fillna(False).sum()
    )

    add(
        "2GO_Rate_Reference_Rows",
        (
            "PASS"
            if two_go_ready > 0
            else "REVIEW"
        ),
        len(two_go_rates),
        (
            f"{two_go_ready} rate-card rows are ready. "
            "2GO is fallback-only after historical route cost."
        ),
    )

    add(
        "2GO_Port_Cluster_Map_Rows",
        (
            "PASS"
            if len(two_go_port_map) > 0
            else "REVIEW"
        ),
        len(two_go_port_map),
        (
            "Port-code to 2GO service-cluster lookup for "
            "rate-card selection."
        ),
    )

    if operating_cost_ref.empty:
        add(
            "Operating_Cost_Reference",
            "BLOCKED",
            0,
            "No MedTek monthly operating-cost reference was loaded.",
        )
    else:
        included_cost_rows = operating_cost_ref[
            "TLC_Use_Status"
        ].eq("INCLUDED_PROVISIONAL")

        add(
            "Operating_Cost_Reference",
            (
                "PASS"
                if included_cost_rows.any()
                else "REVIEW"
            ),
            len(operating_cost_ref),
            (
                "MedTek one-month costs are retained as source values "
                "and converted to weekly equivalents for simulation."
            ),
        )

        covered_active_hubs = set(
            operating_cost_ref.loc[
                included_cost_rows,
                "Hub_ID",
            ].dropna().astype(str)
        )

        missing_active_cost_hubs = sorted(
            ACTIVE_LOGISTICS_HUBS - covered_active_hubs
        )

        add(
            "Active_Hub_Operating_Cost_Coverage",
            (
                "PASS"
                if not missing_active_cost_hubs
                else "REVIEW"
            ),
            len(missing_active_cost_hubs),
            (
                "All active hubs have at least one provisional direct "
                "operating-cost component."
                if not missing_active_cost_hubs
                else (
                    "Missing provisional direct operating-cost coverage: "
                    + ", ".join(missing_active_cost_hubs)
                )
            ),
        )

        non_moving_direct = operating_cost_ref[
            operating_cost_ref["Hub_ID"].isin(NON_MOVING_HUBS)
            & operating_cost_ref["TLC_Use_Status"].eq(
                "INCLUDED_PROVISIONAL"
            )
        ]

        add(
            "Non_Moving_Hub_Direct_Operating_Cost",
            (
                "PASS"
                if non_moving_direct.empty
                else "BLOCKED"
            ),
            len(non_moving_direct),
            (
                "Non-moving locations must contribute no direct "
                "operating cost to the active simulation network."
            ),
        )


    # --------------------------------------------------------
    # CLIENT-PROVIDED LEAD-TIME RULES
    # --------------------------------------------------------

    supplier_manila = client_lead_time_rules[
        client_lead_time_rules[
            "Movement_Class"
        ].eq("SUPPLIER_TO_MANILA")
        & client_lead_time_rules[
            "Direct_Model_Use_Flag"
        ].eq(True)
    ]

    supplier_manila_ready = (
        len(supplier_manila) == 1
        and float(
            supplier_manila.iloc[0][
                "Expected_Lead_Time_Days"
            ]
        ) == MEDTEK_SUPPLIER_TO_MANILA_DAYS
    )

    add(
        "Supplier_to_Manila_Lead_Time",
        (
            "PASS"
            if supplier_manila_ready
            else "BLOCKED"
        ),
        (
            MEDTEK_SUPPLIER_TO_MANILA_DAYS
            if supplier_manila_ready
            else "NOT_READY"
        ),
        (
            "MedTek-provided supplier-to-Manila importation "
            "lead time must be 60 days."
        ),
    )

    expected_client_movement_modes = {
        ("MANILA_TO_SATELLITE", "AIR"),
        ("MANILA_TO_SATELLITE", "LAND"),
        ("MANILA_TO_SATELLITE", "SEA"),
        ("MANILA_TO_CUSTOMER", "AIR"),
        ("MANILA_TO_CUSTOMER", "LAND"),
        ("MANILA_TO_CUSTOMER", "SEA"),
        ("SATELLITE_TO_CUSTOMER", "AIR"),
        ("SATELLITE_TO_CUSTOMER", "LAND"),
        ("SATELLITE_TO_CUSTOMER", "SEA"),
    }

    observed_client_movement_modes = set(
        zip(
            client_lead_time_rules.loc[
                client_lead_time_rules[
                    "Direct_Model_Use_Flag"
                ].eq(True),
                "Movement_Class",
            ],
            client_lead_time_rules.loc[
                client_lead_time_rules[
                    "Direct_Model_Use_Flag"
                ].eq(True),
                "Transport_Mode",
            ],
        )
    )

    client_range_ready = (
        expected_client_movement_modes
        .issubset(
            observed_client_movement_modes
        )
    )

    add(
        "Client_Delivery_Lead_Time_Rules",
        (
            "PASS"
            if client_range_ready
            else "BLOCKED"
        ),
        len(
            expected_client_movement_modes
            & observed_client_movement_modes
        ),
        (
            "Manila-to-satellite, Manila-to-customer, and "
            "satellite-to-customer must all support Air/Land "
            "1-2 days and Sea 10-15 days."
        ),
    )

    supplier_satellite = client_lead_time_rules[
        client_lead_time_rules[
            "Movement_Class"
        ].eq("SUPPLIER_TO_SATELLITE")
    ]

    add(
        "Supplier_to_Satellite_Unquantified",
        (
            "PASS"
            if (
                not supplier_satellite.empty
                and not supplier_satellite[
                    "Direct_Model_Use_Flag"
                ].fillna(False).any()
            )
            else "REVIEW"
        ),
        (
            "SUPPORTING_ONLY"
            if not supplier_satellite.empty
            else "MISSING"
        ),
        (
            "Client material lists Supplier-to-Satellite but "
            "provides no numeric lead time; it must remain "
            "non-applied unless MedTek supplies a value."
        ),
    )

    # --------------------------------------------------------
    # SATELLITE STOCKING RULE
    # --------------------------------------------------------

    satellite_eligible_count = int(
        satellite_policy[
            "Satellite_Eligible_Flag"
        ].fillna(False).sum()
    )

    non_consumable_stocked = satellite_policy[
        satellite_policy[
            "Satellite_Eligible_Flag"
        ].fillna(False)
        & ~satellite_policy[
            "Product_Subcategory_2025"
        ].astype("string").str.upper().eq(
            "CONSUMABLE"
        )
    ]

    add(
        "Fast_Moving_Consumable_Satellite_Rule",
        (
            "PASS"
            if (
                satellite_eligible_count > 0
                and non_consumable_stocked.empty
            )
            else "REVIEW"
        ),
        satellite_eligible_count,
        (
            "Satellite-stocked products must follow MedTek's "
            "fast-moving consumable rule. Fast-moving currently "
            "uses a transparent ACTUAL-2025 active-month proxy."
        ),
    )

    dec_approved = hub_map[
        (hub_map["Scenario"] == "DECENTRALIZED")
        & hub_map["Mapping_Status"].eq("APPROVED")
        & hub_map["Active_Flag"].eq(True)
    ].copy()

    approved_regions = set(
        dec_approved["Region"]
        .dropna()
        .astype(str)
    )

    missing_dec_regions = sorted(
        set(GEOGRAPHIC_REGIONS)
        - approved_regions
    )

    if dec_approved.empty:
        allocation_bad_regions = list(
            GEOGRAPHIC_REGIONS
        )
    else:
        allocation_sums = (
            dec_approved.groupby(
                "Region",
                dropna=False,
            )["Allocation_Share"]
            .sum(min_count=1)
        )

        allocation_bad_regions = sorted(
            str(region)
            for region, total
            in allocation_sums.items()
            if (
                pd.isna(total)
                or abs(float(total) - 1.0) > 1e-6
            )
        )

    mapping_ready = (
        len(missing_dec_regions) == 0
        and len(allocation_bad_regions) == 0
    )

    add(
        "Decentralized_Hub_Mapping",
        (
            "PASS"
            if mapping_ready
            else "BLOCKED"
        ),
        (
            f"{len(approved_regions)}/"
            f"{len(GEOGRAPHIC_REGIONS)} regions; "
            f"{len(dec_approved)} allocation rows"
        ),
        (
            "Every geographic region must have at least one "
            "approved active hub and its active hub allocation "
            "shares must sum to 1.0. "
            f"Missing regions: {missing_dec_regions or 'NONE'}. "
            f"Bad allocation sums: "
            f"{allocation_bad_regions or 'NONE'}."
        ),
    )

    mindanao_rows = dec_approved[
        dec_approved["Region"].eq("MINDANAO")
    ]

    mindanao_hubs = set(
        mindanao_rows["Primary_Hub"]
        .dropna()
        .astype(str)
    )

    mindanao_expected = {"CDO", "DAVAO"}

    mindanao_ready = (
        mindanao_hubs == mindanao_expected
        and len(mindanao_rows) == 2
        and abs(
            float(
                mindanao_rows[
                    "Allocation_Share"
                ].sum()
            ) - 1.0
        ) <= 1e-6
    )

    add(
        "Mindanao_Multi_Hub_Allocation",
        (
            "PASS"
            if mindanao_ready
            else "BLOCKED"
        ),
        (
            ", ".join(
                f"{row.Primary_Hub}="
                f"{row.Allocation_Share:.6f}"
                for row
                in mindanao_rows.itertuples()
            )
            if not mindanao_rows.empty
            else "NO_APPROVED_ROWS"
        ),
        (
            "Mindanao must be allocated across both CDO and "
            "Davao, with positive shares totaling 1.0."
        ),
    )

    invalid_active_hubs = hub_map[
        hub_map["Active_Flag"].eq(True)
        & hub_map["Primary_Hub"].notna()
        & ~hub_map["Primary_Hub"].isin(
            ACTIVE_LOGISTICS_HUBS
        )
    ]

    add(
        "Active_Hub_Eligibility",
        (
            "PASS"
            if invalid_active_hubs.empty
            else "BLOCKED"
        ),
        len(invalid_active_hubs),
        (
            "Active simulation mappings may use only "
            "Manila, Cebu, CDO, or Davao."
        ),
    )

    if inventory_policy.empty:
        inactive_policy_rows = 0
    else:
        inactive_policy_rows = int(
            inventory_policy[
                "Hub_ID"
            ].isin(
                NON_MOVING_HUBS
            ).sum()
        )

    add(
        "Non_Moving_Hub_Inventory_Policies",
        (
            "PASS"
            if inactive_policy_rows == 0
            else "BLOCKED"
        ),
        inactive_policy_rows,
        (
            "Iloilo, Pampanga, and Cagayan must have zero "
            "inventory-policy rows because MedTek identified "
            "them as non-moving locations."
        ),
    )

    if inventory_policy.empty:
        ready_policies = 0
        required_policies = 0
        required_not_ready = 0
    else:
        ready_mask = inventory_policy[
            "Policy_Ready_Flag"
        ].fillna(False).astype(bool)

        required_mask = inventory_policy[
            "Required_Policy_Flag"
        ].fillna(False).astype(bool)

        ready_policies = int(
            ready_mask.sum()
        )

        required_policies = int(
            required_mask.sum()
        )

        required_not_ready = int(
            (
                required_mask
                & ~ready_mask
            ).sum()
        )

    add(
        "Inventory_Policies_Ready",
        (
            "PASS"
            if (
                required_policies > 0
                and required_not_ready == 0
            )
            else "BLOCKED"
        ),
        (
            f"{required_policies - required_not_ready}/"
            f"{required_policies} required policies ready"
        ),
        (
            "Required policies now use MedTek's 60-day "
            "supplier-to-Manila import lead time and monthly "
            "two-month satellite coverage rule. Non-stocked "
            "satellite products use Manila fallback and do not "
            "count as missing satellite policies."
        ),
    )

    satellite_required = inventory_policy[
        inventory_policy[
            "Scenario"
        ].eq("DECENTRALIZED")
        & inventory_policy[
            "Hub_ID"
        ].isin(ACTIVE_REGIONAL_HUBS)
        & inventory_policy[
            "Required_Policy_Flag"
        ].fillna(False)
    ]

    satellite_not_ready = satellite_required[
        ~satellite_required[
            "Policy_Ready_Flag"
        ].fillna(False)
    ]

    add(
        "Satellite_Monthly_Two_Month_Policy",
        (
            "PASS"
            if (
                len(satellite_required) > 0
                and satellite_not_ready.empty
            )
            else "BLOCKED"
        ),
        len(satellite_required),
        (
            "Fast-moving consumables at Cebu, CDO, and Davao "
            "must use monthly review and two months of target "
            "inventory coverage."
        ),
    )

    return pd.DataFrame(rows)


def build_summary(
    product_master: pd.DataFrame,
    demand: pd.DataFrame,
    route_master: pd.DataFrame,
    inbound_ref: pd.DataFrame,
    two_go_rates: pd.DataFrame,
    two_go_port_map: pd.DataFrame,
    operating_cost_ref: pd.DataFrame,
    client_lead_time_rules: pd.DataFrame,
    satellite_policy: pd.DataFrame,
    hub_map: pd.DataFrame,
    inventory_policy: pd.DataFrame,
    forecast_path: Path | None,
) -> pd.DataFrame:

    rows = []

    def add(metric, value):
        rows.append({
            "Metric": metric,
            "Value": value,
        })

    add(
        "Product_Master_Rows",
        len(product_master),
    )

    if (
        "Purchase_Cost_Fallback_Applied"
        in product_master.columns
    ):
        purchase_fallback_mask = (
            product_master[
                "Purchase_Cost_Fallback_Applied"
            ]
            .fillna(False)
            .astype(bool)
        )

        add(
            "Purchase_Invoice_2025_Cost_Fallback_Rows",
            int(
                purchase_fallback_mask.sum()
            ),
        )

        add(
            "Purchase_Invoice_2025_Cost_Fallback_Products",
            int(
                product_master.loc[
                    purchase_fallback_mask,
                    "Product_ID",
                ].nunique()
            ),
        )
    else:
        add(
            "Purchase_Invoice_2025_Cost_Fallback_Rows",
            0,
        )
        add(
            "Purchase_Invoice_2025_Cost_Fallback_Products",
            0,
        )

    unresolved_cost_mask = (
        product_master[
            "Simulation_Eligible_Flag"
        ].fillna(False)
        & (
            ~product_master[
                "Cost_Ready_Flag"
            ].fillna(False)
            | product_master[
                "Unit_Cost"
            ].isna()
            | (
                product_master[
                    "Unit_Cost"
                ] <= 0
            )
        )
    )

    add(
        "Simulation_Eligible_Cost_Not_Ready_Product_Rows",
        int(
            unresolved_cost_mask.sum()
        ),
    )

    add(
        "Simulation_Eligible_Cost_Not_Ready_Products",
        int(
            product_master.loc[
                unresolved_cost_mask,
                "Product_ID",
            ].nunique()
        ),
    )

    add(
        "Simulation_Eligible_Product_Rows",
        int(
            product_master[
                "Simulation_Eligible_Flag"
            ].fillna(False).sum()
        ),
    )

    add(
        "Forecast_File_Found",
        forecast_path is not None,
    )

    add(
        "Demand_Rows",
        len(demand),
    )

    if not demand.empty:
        add(
            "Simulation_Eligible_Demand_Rows",
            int(
                demand[
                    "Simulation_Eligible_Flag"
                ].fillna(False).sum()
            ),
        )
    else:
        add(
            "Simulation_Eligible_Demand_Rows",
            0,
        )

    add(
        "Combined_Route_Reference_Rows",
        len(route_master),
    )

    add(
        "Route_Cost_Ready_Rows",
        int(
            route_master[
                "Cost_Ready_Flag"
            ].sum()
        ),
    )

    add(
        "Route_Lead_Time_Ready_Rows",
        int(
            route_master[
                "Lead_Time_Ready_Flag"
            ].sum()
        ),
    )

    add(
        "Inbound_Cost_Reference_Rows",
        len(inbound_ref),
    )


    add(
        "2GO_Rate_Reference_Rows",
        len(two_go_rates),
    )

    add(
        "2GO_Rate_Ready_Rows",
        int(
            two_go_rates[
                "Rate_Ready_Flag"
            ].fillna(False).sum()
        ),
    )

    add(
        "2GO_Port_Cluster_Map_Rows",
        len(two_go_port_map),
    )

    add(
        "Operating_Cost_Reference_Rows",
        len(operating_cost_ref),
    )

    if not operating_cost_ref.empty:
        add(
            "Direct_TLC_Operating_Cost_Rows",
            int(
                operating_cost_ref[
                    "TLC_Use_Status"
                ].eq("INCLUDED_PROVISIONAL").sum()
            ),
        )

        add(
            "Weekly_Direct_Operating_Cost_Reference",
            round(
                float(
                    operating_cost_ref[
                        "TLC_Weekly_Cost"
                    ].sum(min_count=1)
                ),
                2,
            ),
        )
    else:
        add(
            "Direct_TLC_Operating_Cost_Rows",
            0,
        )
        add(
            "Weekly_Direct_Operating_Cost_Reference",
            np.nan,
        )

    add(
        "Client_Lead_Time_Rule_Rows",
        len(client_lead_time_rules),
    )

    add(
        "Satellite_Product_Policy_Rows",
        len(satellite_policy),
    )

    if not satellite_policy.empty:
        add(
            "Fast_Moving_Consumable_Products",
            int(
                satellite_policy[
                    "Satellite_Eligible_Flag"
                ].fillna(False).sum()
            ),
        )
    else:
        add(
            "Fast_Moving_Consumable_Products",
            0,
        )

    add(
        "Hub_Region_Map_Rows",
        len(hub_map),
    )

    approved_dec_mask = (
        (hub_map["Scenario"] == "DECENTRALIZED")
        & (hub_map["Mapping_Status"] == "APPROVED")
        & hub_map["Active_Flag"].eq(True)
    )

    add(
        "Approved_Decentralized_Map_Rows",
        int(
            approved_dec_mask.sum()
        ),
    )

    add(
        "Approved_Decentralized_Regions",
        int(
            hub_map.loc[
                approved_dec_mask,
                "Region",
            ].nunique()
        ),
    )

    add(
        "Active_Logistics_Hub_Count",
        len(ACTIVE_LOGISTICS_HUBS),
    )

    add(
        "Non_Moving_Hub_Count",
        len(NON_MOVING_HUBS),
    )

    add(
        "Inventory_Policy_Rows",
        len(inventory_policy),
    )

    if not inventory_policy.empty:
        add(
            "Required_Inventory_Policy_Rows",
            int(
                inventory_policy[
                    "Required_Policy_Flag"
                ].fillna(False).sum()
            ),
        )
    else:
        add(
            "Required_Inventory_Policy_Rows",
            0,
        )

    if not inventory_policy.empty:
        add(
            "Inventory_Policy_Ready_Rows",
            int(
                inventory_policy[
                    "Policy_Ready_Flag"
                ].fillna(False).sum()
            ),
        )
    else:
        add(
            "Inventory_Policy_Ready_Rows",
            0,
        )

    return pd.DataFrame(rows)


# ============================================================
# MAIN
# ============================================================

def assess_saved_forecast(*, forecast: pd.DataFrame, references: dict):
    """Staging-only injection boundary. No path search, history load or writes.

    Keep all source quantities as static conditional evidence. This does not
    approve a scope, rebuild policies, or change existing numerical rules.
    """
    from services.staging_settings import StagingError
    from services.scenario_coverage import assess_products, allocation_ledger
    required = {"Product_ID", "Forecast_Week", "Forecast_Qty"}
    if not required.issubset(forecast.columns):
        raise StagingError("FORECAST_SCHEMA", "Saved forecast keys and quantity required.")
    qty = pd.to_numeric(forecast["Forecast_Qty"], errors="coerce")
    dates = pd.to_datetime(forecast["Forecast_Week"], errors="coerce")
    if (forecast.duplicated(["Product_ID", "Forecast_Week"]).any()
        or dates.isna().any() or not np.isfinite(qty).all() or not qty.ge(0).all()):
        raise StagingError("FORECAST_VALUES", "Invalid saved forecast; no clipping or repair allowed.")
    products = assess_products(forecast, references)
    ledger, residual = allocation_ledger(forecast, references.get("shares", pd.DataFrame()), products)
    return products, ledger, residual


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Build MedTek SimPy-ready input tables from "
            "prepared forecasting and logistics outputs."
        )
    )

    parser.add_argument(
        "--require-forecast",
        action="store_true",
        help=(
            "Fail if the final future forecast file is not "
            "available yet."
        ),
    )

    parser.add_argument(
        "--allow-proposed-assumptions",
        action="store_true",
        help=(
            "Allow the proposed 95% service-level reference to "
            "remain active for KPI/reference use. It no longer "
            "controls the MedTek satellite inventory policy."
        ),
    )

    parser.add_argument(
        "--fast-moving-min-months",
        type=int,
        default=DEFAULT_FAST_MOVING_MIN_ACTIVE_MONTHS,
        help=(
            "Model-design proxy for 'fast-moving': minimum number "
            "of distinct months with positive eligible ACTUAL 2025 "
            "sales. Default: 9. Replace/override if MedTek provides "
            "an exact item list or formal cutoff."
        ),
    )

    args = parser.parse_args()

    if not (1 <= args.fast_moving_min_months <= 12):
        raise ValueError(
            "--fast-moving-min-months must be between 1 and 12."
        )

    existing_assumptions = read_existing_register(SIM_ASSUMPTION_REGISTER_CSV)
    ensure_output_dir()

    print("=" * 76)
    print("MEDTEK SIMULATION INPUT BUILDER")
    print("=" * 76)

    forecast_path = find_forecast_file()

    if args.require_forecast and forecast_path is None:
        raise FileNotFoundError(
            "No final future forecast output was found under:\n"
            f"{FORECAST_DIR}\n"
            "Expected a CSV containing Product_ID, Forecast_Week, "
            "and Forecast_Qty."
        )

    print(
        "Forecast:",
        forecast_path if forecast_path else "NOT AVAILABLE YET",
    )

    print(
        "2025 Purchase Invoice cost fallback:",
        (
            PURCHASE_INVOICE_2025_XLSX
            if PURCHASE_INVOICE_2025_XLSX.exists()
            else "NOT AVAILABLE"
        ),
    )

    print()
    print("[1/12] Building SIM_PRODUCT_MASTER...")
    product_master = build_sim_product_master()

    print("[2/12] Building SIM_SATELLITE_PRODUCT_POLICY...")
    satellite_policy = build_satellite_product_policy(
        product_master,
        fast_moving_min_active_months=(
            args.fast_moving_min_months
        ),
    )

    product_master = apply_satellite_policy_to_product_master(
        product_master,
        satellite_policy,
    )

    print("[3/12] Building SIM_DEMAND_INPUT...")
    demand, demand_recon = build_demand_input(
        product_master,
        forecast_path,
    )

    print("[4/12] Building SIM_ROUTE_PARAMETER_MASTER...")
    route_master = build_route_parameter_master()

    print("[5/12] Building SIM_INBOUND_COST_REFERENCE...")
    inbound_ref = build_inbound_cost_reference()

    print("[6/12] Building SIM_2GO_RATE_REFERENCE...")
    two_go_rates, two_go_port_map = build_two_go_reference()

    print("[7/12] Building SIM_OPERATING_COST_REFERENCE...")
    operating_cost_ref = build_operating_cost_reference()

    print("[8/12] Building SIM_CLIENT_LEAD_TIME_RULES...")
    client_lead_time_rules = build_client_lead_time_rules()

    print("[9/12] Building SIM_HUB_REGION_MAP...")
    hub_map = build_hub_region_map()

    print("[10/12] Building SIM_ASSUMPTION_REGISTER...")
    assumptions = build_assumption_register(
        allow_proposed_assumptions=(
            args.allow_proposed_assumptions
        ),
        fast_moving_min_active_months=(
            args.fast_moving_min_months
        ),
    )

    assumptions = merge_governed_assumptions(existing_assumptions, assumptions)

    print("[11/12] Building SIM_INVENTORY_POLICY...")
    inventory_policy = build_inventory_policy(
        product_master,
        hub_map,
        route_master,
        assumptions,
    )

    print("[12/12] Building scenario config + validation...")
    scenario_config = build_scenario_config()

    validation = build_validation_report(
        product_master,
        demand,
        demand_recon,
        route_master,
        inbound_ref,
        two_go_rates,
        two_go_port_map,
        operating_cost_ref,
        client_lead_time_rules,
        satellite_policy,
        hub_map,
        inventory_policy,
        forecast_path,
    )

    summary = build_summary(
        product_master,
        demand,
        route_master,
        inbound_ref,
        two_go_rates,
        two_go_port_map,
        operating_cost_ref,
        client_lead_time_rules,
        satellite_policy,
        hub_map,
        inventory_policy,
        forecast_path,
    )

    # --------------------------------------------------------
    # SAVE
    # --------------------------------------------------------

    write_csv(
        product_master,
        SIM_PRODUCT_MASTER_CSV,
    )

    write_csv(
        satellite_policy,
        SIM_SATELLITE_PRODUCT_POLICY_CSV,
    )

    write_csv(
        demand,
        SIM_DEMAND_INPUT_CSV,
    )

    write_csv(
        demand_recon,
        SIM_DEMAND_RECONCILIATION_CSV,
    )

    write_csv(
        route_master,
        SIM_ROUTE_PARAMETER_MASTER_CSV,
    )

    write_csv(
        inbound_ref,
        SIM_INBOUND_COST_REFERENCE_CSV,
    )

    write_csv(
        two_go_rates,
        SIM_2GO_RATE_REFERENCE_CSV,
    )

    write_csv(
        two_go_port_map,
        SIM_2GO_PORT_CLUSTER_MAP_CSV,
    )

    write_csv(
        operating_cost_ref,
        SIM_OPERATING_COST_REFERENCE_CSV,
    )

    write_csv(
        client_lead_time_rules,
        SIM_CLIENT_LEAD_TIME_RULES_CSV,
    )

    write_csv(
        hub_map,
        SIM_HUB_REGION_MAP_CSV,
    )

    write_csv(
        inventory_policy,
        SIM_INVENTORY_POLICY_CSV,
    )

    write_csv(
        scenario_config,
        SIM_SCENARIO_CONFIG_CSV,
    )

    write_csv(
        assumptions,
        SIM_ASSUMPTION_REGISTER_CSV,
    )

    write_csv(
        summary,
        SIM_INPUT_BUILD_SUMMARY_CSV,
    )

    write_csv(
        validation,
        SIM_INPUT_VALIDATION_REPORT_CSV,
    )

    print()
    print("SUMMARY")
    print(
        summary.to_string(
            index=False
        )
    )

    print()
    print("VALIDATION")
    print(
        validation.to_string(
            index=False
        )
    )

    print()
    print("OUTPUT DIRECTORY")
    print(OUTPUT_DIR)

    print()
    print("IMPORTANT")
    print(
        "- The exact same forecast workload is used for "
        "Centralized and Decentralized scenarios."
    )
    print(
        "- Geographic region shares are NOT renormalized; "
        "INTERCO/unmapped portions remain traceable and are "
        "excluded from physical regional simulation."
    )
    print(
        "- Decentralized network: Luzon -> Manila, Visayas -> Cebu, "
        "Mindanao -> CDO + Davao using the approved historical shares."
    )
    print(
        "- MedTek-provided Supplier -> Manila importation lead time "
        "is 60 days."
    )
    print(
        "- MedTek-provided Manila -> Satellite, Manila -> Customer, "
        "and Satellite -> Customer lead times are Air/Land 1-2 days "
        "and Sea 10-15 days."
    )
    print(
        "- Supplier -> Satellite is retained as a client-mentioned "
        "movement but remains unquantified and is NOT directly used."
    )
    print(
        "- Satellites stock fast-moving consumables. Until MedTek "
        "provides an exact item list/cutoff, fast-moving is a transparent "
        f"model proxy using ACTUAL 2025 sales in at least "
        f"{args.fast_moving_min_months} distinct months."
    )
    print(
        "- Satellite replenishment is monthly from Manila and restores "
        "eligible products to approximately two months of expected "
        "demand coverage."
    )
    print(
        "- The client statement 'two months safety stock' is applied "
        "once as the two-month maintained target; the model does NOT "
        "add another two-month buffer."
    )
    print(
        "- Satellite policy is periodic review / order-up-to behavior "
        "(R,S), not a continuous z-based reorder-point policy."
    )
    print(
        "- 95% / z=1.645 is retained only as a proposed service/KPI "
        "reference and no longer controls satellite safety stock."
    )
    print(
        "- MedTek non-moving locations (ILOILO, PAMPANGA, CAGAYAN) "
        "remain traceable but are excluded from stocking, fulfillment, "
        "replenishment, and inventory-policy generation."
    )
    print(
        "- Stock Transfer and 3PL Billing remain historical route/cost "
        "evidence. Client-provided lead-time rules are stored separately "
        "so historical values are not overwritten."
    )
    print(
        "- Forwarder/Brokerage remains supporting-only until the "
        "landed-cost double-counting question is resolved."
    )
    print(
        "- 2GO rate cards remain fallback-only after historical route "
        "cost evidence."
    )
    print(
        "- MedTek operating costs use the provided one-month reference. "
        "Monthly values are preserved and converted to weekly equivalents "
        "using Monthly_Cost * 12 / 52."
    )
    print(
        "- Gas and vehicle-maintenance costs remain supporting-only until "
        "transport-cost double counting is resolved."
    )
    print(
        "- Holding_Cost_Rate_Annual is still unresolved for final TLC "
        "holding-cost computation; it does not block the client-provided "
        "inventory policy itself."
    )
    print(
        "- Rerun this builder after any approved change to the fast-moving "
        "cutoff, client lead times, product list, or final forecast."
    )


if __name__ == "__main__":
    main()
