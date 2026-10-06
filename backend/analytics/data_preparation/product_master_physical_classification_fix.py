from __future__ import annotations

from pathlib import Path
import shutil
import pandas as pd
import numpy as np


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

PRODUCT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "product"
)

INPUT_CSV = (
    PRODUCT_DIR
    / "PRODUCT_SIMULATION_MASTER.csv"
)

BACKUP_CSV = (
    PRODUCT_DIR
    / "PRODUCT_SIMULATION_MASTER_BEFORE_PHYSICAL_CLASSIFICATION.csv"
)

CLASSIFICATION_REPORT_CSV = (
    PRODUCT_DIR
    / "PRODUCT_PHYSICAL_CLASSIFICATION_REPORT.csv"
)

SUMMARY_CSV = (
    PRODUCT_DIR
    / "PRODUCT_PHYSICAL_CLASSIFICATION_SUMMARY.csv"
)


# ============================================================
# LOCKED RULES
# ============================================================

KNOWN_PHYSICAL_WAREHOUSE_PLACEMENTS = {
    "RACKS",
    "CHILLERS",
    "PALLET",
    "BINS",
}

KNOWN_PHYSICAL_STORAGE_CLASSES = {
    "GENERAL CARGO NON DG",
    "PERISHABLE 2-8",
    "PERISHABLE FROZEN",
    "GENERAL CARGO DG",
    "PERISHABLE DG",
}

KNOWN_PHYSICAL_GOODS_TYPES = {
    "NON-PERISHABLE",
    "STRICT TEMP CONTROL",
    "PERISHABLE",
}

SERVICE_EXCLUSION_VALUES = {
    "SERVICE_NON_STOCK",
    "EXCLUDE_PHYSICAL_SIM",
    "NON_PHYSICAL_NOT_REQUIRED",
}

# Conservative rule:
# A REVIEW row becomes physical only when at least TWO independent
# strong physical-evidence signals are present.
MIN_STRONG_SIGNALS_FOR_PHYSICAL = 2


# ============================================================
# HELPERS
# ============================================================

def clean_upper(series: pd.Series) -> pd.Series:
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
    )


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series,
        errors="coerce",
    )


def boolish(series: pd.Series) -> pd.Series:
    true_values = {
        "TRUE", "T", "YES", "Y", "1",
        "READY", "VALID",
    }

    false_values = {
        "FALSE", "F", "NO", "N", "0",
        "NOT_READY", "INVALID",
    }

    def parse(v):
        if pd.isna(v):
            return pd.NA

        if isinstance(v, (bool, np.bool_)):
            return bool(v)

        if isinstance(v, (int, float, np.integer, np.floating)):
            if v == 1:
                return True
            if v == 0:
                return False

        text = str(v).strip().upper()

        if text in true_values:
            return True

        if text in false_values:
            return False

        return pd.NA

    return series.map(parse).astype("boolean")


def nonblank(series: pd.Series) -> pd.Series:
    text = (
        series.astype("string")
        .str.strip()
    )

    return (
        text.notna()
        & ~text.isin(
            ["", "NAN", "NONE", "<NA>"]
        )
    )


# ============================================================
# CLASSIFICATION
# ============================================================

def classify_products(df: pd.DataFrame) -> pd.DataFrame:
    required = [
        "Product_ID",
        "UOM",
        "Item_Type",
        "Physical_Item_Flag",
        "Simulation_Use",
        "Product_Reference_Status",
        "Weight_Ready_Flag",
        "Dimension_Ready_Flag",
        "Storage Classification",
        "TYPE OF GOODS",
        "Warehouse Placement",
        "Weight",
        "Length",
        "Width",
        "Height",
    ]

    missing = [
        col
        for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            "Missing required Product Master columns:\n"
            + "\n".join(missing)
        )

    out = df.copy()

    item_type = clean_upper(out["Item_Type"])
    sim_use = clean_upper(out["Simulation_Use"])
    ref_status = clean_upper(out["Product_Reference_Status"])

    warehouse = clean_upper(
        out["Warehouse Placement"]
    )

    storage = clean_upper(
        out["Storage Classification"]
    )

    goods_type = clean_upper(
        out["TYPE OF GOODS"]
    )

    weight = numeric(out["Weight"])
    length = numeric(out["Length"])
    width = numeric(out["Width"])
    height = numeric(out["Height"])

    weight_ready = boolish(
        out["Weight_Ready_Flag"]
    )

    dimension_ready = boolish(
        out["Dimension_Ready_Flag"]
    )

    # --------------------------------------------------------
    # Existing confirmed service / non-stock exclusions
    # are preserved exactly.
    # --------------------------------------------------------

    confirmed_service = (
        item_type.isin(
            SERVICE_EXCLUSION_VALUES
        )
        | sim_use.isin(
            SERVICE_EXCLUSION_VALUES
        )
        | ref_status.isin(
            SERVICE_EXCLUSION_VALUES
        )
    )

    # --------------------------------------------------------
    # Independent strong physical evidence
    # --------------------------------------------------------

    warehouse_signal = warehouse.isin(
        KNOWN_PHYSICAL_WAREHOUSE_PLACEMENTS
    )

    storage_signal = storage.isin(
        KNOWN_PHYSICAL_STORAGE_CLASSES
    )

    positive_weight_signal = (
        (weight > 0)
        & weight_ready.fillna(False)
    )

    complete_dimension_signal = (
        (length > 0)
        & (width > 0)
        & (height > 0)
        & dimension_ready.fillna(False)
    )

    # TYPE OF GOODS is useful supporting evidence, but it is not
    # counted as a strong signal by itself because blank/default
    # classifications may exist.
    goods_type_support = goods_type.isin(
        KNOWN_PHYSICAL_GOODS_TYPES
    )

    packaging_support = pd.Series(
        False,
        index=out.index,
    )

    for col in [
        "Packaging",
        "Actual Packaging",
    ]:
        if col in out.columns:
            packaging_support = (
                packaging_support
                | nonblank(out[col])
            )

    strong_signal_count = (
        warehouse_signal.astype(int)
        + storage_signal.astype(int)
        + positive_weight_signal.astype(int)
        + complete_dimension_signal.astype(int)
    )

    physical_by_attributes = (
        ~confirmed_service
        & (
            strong_signal_count
            >= MIN_STRONG_SIGNALS_FOR_PHYSICAL
        )
    )

    # --------------------------------------------------------
    # Final classification
    # --------------------------------------------------------

    out["Physical_Evidence_Warehouse_Flag"] = (
        warehouse_signal
    )

    out["Physical_Evidence_Storage_Flag"] = (
        storage_signal
    )

    out["Physical_Evidence_Weight_Flag"] = (
        positive_weight_signal
    )

    out["Physical_Evidence_Dimensions_Flag"] = (
        complete_dimension_signal
    )

    out["Physical_Evidence_Goods_Type_Support_Flag"] = (
        goods_type_support
    )

    out["Physical_Evidence_Packaging_Support_Flag"] = (
        packaging_support
    )

    out["Physical_Strong_Signal_Count"] = (
        strong_signal_count
    )

    # Preserve confirmed service exclusions.
    out.loc[
        confirmed_service,
        "Physical_Item_Flag",
    ] = 0

    out.loc[
        confirmed_service,
        "Item_Type",
    ] = "SERVICE_NON_STOCK"

    out.loc[
        confirmed_service,
        "Simulation_Use",
    ] = "EXCLUDE_PHYSICAL_SIM"

    out.loc[
        confirmed_service,
        "Product_Reference_Status",
    ] = "NON_PHYSICAL_NOT_REQUIRED"

    # Confirm physical rows only when conservative evidence rule passes.
    out.loc[
        physical_by_attributes,
        "Physical_Item_Flag",
    ] = 1

    out.loc[
        physical_by_attributes,
        "Item_Type",
    ] = "PHYSICAL_CONFIRMED_BY_ATTRIBUTES"

    out.loc[
        physical_by_attributes,
        "Simulation_Use",
    ] = "INCLUDE_PHYSICAL_SIM"

    out.loc[
        physical_by_attributes,
        "Product_Reference_Status",
    ] = "PHYSICAL_REFERENCE_READY"

    # Everything unresolved remains REVIEW.
    unresolved = (
        ~confirmed_service
        & ~physical_by_attributes
    )

    out.loc[
        unresolved,
        "Physical_Item_Flag",
    ] = pd.NA

    out.loc[
        unresolved,
        "Item_Type",
    ] = "REVIEW_CLASSIFICATION"

    out.loc[
        unresolved,
        "Simulation_Use",
    ] = "REVIEW"

    out.loc[
        unresolved,
        "Product_Reference_Status",
    ] = "REVIEW_ITEM_CLASSIFICATION"

    out["Physical_Classification_Status"] = np.select(
        [
            confirmed_service,
            physical_by_attributes,
            unresolved,
        ],
        [
            "CONFIRMED_NON_PHYSICAL_SERVICE",
            "CONFIRMED_PHYSICAL_BY_ATTRIBUTES",
            "MANUAL_REVIEW_REQUIRED",
        ],
        default="MANUAL_REVIEW_REQUIRED",
    )

    out["Physical_Classification_Rule"] = np.select(
        [
            confirmed_service,
            physical_by_attributes,
            unresolved,
        ],
        [
            "EXISTING_SERVICE_NON_STOCK_CLASSIFICATION",
            (
                f"AT_LEAST_{MIN_STRONG_SIGNALS_FOR_PHYSICAL}_OF_4_"
                "INDEPENDENT_PHYSICAL_SIGNALS"
            ),
            (
                f"FEWER_THAN_{MIN_STRONG_SIGNALS_FOR_PHYSICAL}_"
                "STRONG_PHYSICAL_SIGNALS"
            ),
        ],
        default="REVIEW",
    )

    return out


# ============================================================
# REPORTS
# ============================================================

def build_review_report(
    classified: pd.DataFrame,
) -> pd.DataFrame:

    cols = [
        "Product_ID",
        "UOM",
        "Product_Name",
        "Item_Type",
        "Physical_Item_Flag",
        "Simulation_Use",
        "Product_Reference_Status",
        "Physical_Classification_Status",
        "Physical_Classification_Rule",
        "Physical_Strong_Signal_Count",
        "Physical_Evidence_Warehouse_Flag",
        "Physical_Evidence_Storage_Flag",
        "Physical_Evidence_Weight_Flag",
        "Physical_Evidence_Dimensions_Flag",
        "Physical_Evidence_Goods_Type_Support_Flag",
        "Physical_Evidence_Packaging_Support_Flag",
        "Storage Classification",
        "TYPE OF GOODS",
        "Warehouse Placement",
        "Weight",
        "Length",
        "Width",
        "Height",
        "Packaging",
        "Actual Packaging",
    ]

    cols = [
        col
        for col in cols
        if col in classified.columns
    ]

    report = classified[
        classified[
            "Physical_Classification_Status"
        ].eq(
            "MANUAL_REVIEW_REQUIRED"
        )
    ][cols].copy()

    return report


def build_summary(
    classified: pd.DataFrame,
) -> pd.DataFrame:

    status_counts = (
        classified[
            "Physical_Classification_Status"
        ]
        .value_counts(
            dropna=False
        )
        .to_dict()
    )

    rows = [
        {
            "Metric": "Total_Product_UOM_Rows",
            "Value": len(classified),
        },
        {
            "Metric": "Confirmed_Physical_Rows",
            "Value": status_counts.get(
                "CONFIRMED_PHYSICAL_BY_ATTRIBUTES",
                0,
            ),
        },
        {
            "Metric": "Confirmed_Non_Physical_Service_Rows",
            "Value": status_counts.get(
                "CONFIRMED_NON_PHYSICAL_SERVICE",
                0,
            ),
        },
        {
            "Metric": "Manual_Review_Rows",
            "Value": status_counts.get(
                "MANUAL_REVIEW_REQUIRED",
                0,
            ),
        },
        {
            "Metric": "Simulation_Include_Rows",
            "Value": int(
                classified[
                    "Simulation_Use"
                ].eq(
                    "INCLUDE_PHYSICAL_SIM"
                ).sum()
            ),
        },
        {
            "Metric": "Simulation_Exclude_Rows",
            "Value": int(
                classified[
                    "Simulation_Use"
                ].eq(
                    "EXCLUDE_PHYSICAL_SIM"
                ).sum()
            ),
        },
        {
            "Metric": "Simulation_Review_Rows",
            "Value": int(
                classified[
                    "Simulation_Use"
                ].eq(
                    "REVIEW"
                ).sum()
            ),
        },
    ]

    return pd.DataFrame(rows)


# ============================================================
# MAIN
# ============================================================

def main():
    if not INPUT_CSV.exists():
        raise FileNotFoundError(
            f"Prepared Product Master not found:\n{INPUT_CSV}"
        )

    print("=" * 76)
    print("MEDTEK PRODUCT PHYSICAL CLASSIFICATION FIX")
    print("=" * 76)
    print(f"Input: {INPUT_CSV}")

    original = pd.read_csv(
        INPUT_CSV
    )

    classified = classify_products(
        original
    )

    report = build_review_report(
        classified
    )

    summary = build_summary(
        classified
    )

    # Back up the original once.
    if not BACKUP_CSV.exists():
        shutil.copy2(
            INPUT_CSV,
            BACKUP_CSV,
        )

    # Replace the simulation master with the classified version.
    # The backup remains available for rollback.
    classified.to_csv(
        INPUT_CSV,
        index=False,
    )

    report.to_csv(
        CLASSIFICATION_REPORT_CSV,
        index=False,
    )

    summary.to_csv(
        SUMMARY_CSV,
        index=False,
    )

    print()
    print("SUMMARY")
    print(
        summary.to_string(
            index=False
        )
    )

    print()
    print("OUTPUTS")
    print(INPUT_CSV)
    print(CLASSIFICATION_REPORT_CSV)
    print(SUMMARY_CSV)
    print(BACKUP_CSV)

    print()
    print("IMPORTANT")
    print(
        "- Existing SERVICE_NON_STOCK rows remain excluded."
    )
    print(
        "- REVIEW rows are classified as physical only when at least "
        f"{MIN_STRONG_SIGNALS_FOR_PHYSICAL} independent strong physical "
        "signals are present."
    )
    print(
        "- Strong signals are: known warehouse placement, known physical "
        "storage class, positive ready weight, and complete ready dimensions."
    )
    print(
        "- TYPE OF GOODS and packaging are recorded as supporting evidence "
        "but do not by themselves trigger physical classification."
    )
    print(
        "- Rows with insufficient evidence remain MANUAL_REVIEW_REQUIRED."
    )
    print(
        "- The original PRODUCT_SIMULATION_MASTER.csv is backed up before "
        "replacement."
    )


if __name__ == "__main__":
    main()
