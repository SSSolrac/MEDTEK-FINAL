from __future__ import annotations

from pathlib import Path
import re
import numpy as np
import pandas as pd

try:
    from analytics.data_preparation.billing_provenance import (
        DOCUMENT_COUNT_COLUMNS, classify_document_type,
    )
except ModuleNotFoundError:  # Support the existing direct-script entry point.
    from billing_provenance import DOCUMENT_COUNT_COLUMNS, classify_document_type


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

INPUT_CANDIDATES = [
    BACKEND_DIR / "data" / "model_ready" / "3pl" / "Consolidated_3PL_Billing_Historical.xlsx",
    BACKEND_DIR / "data" / "model_ready" / "3pl" / "Consolidated_3PL_Billing_2025_FINAL_MODEL_READY_FINAL.xlsx",
    BACKEND_DIR / "data" / "model_ready" / "3pl" / "Consolidated_3PL_Billing_2025_FINAL_MODEL_READY_FINAL(1)(1).xlsx",
]

OUTPUT_DIR = BACKEND_DIR / "data" / "outputs" / "3pl"

TRANSACTION_CLEAN_CSV = OUTPUT_DIR / "3PL_TRANSACTION_CLEAN.csv"
ROUTE_COST_REFERENCE_CSV = OUTPUT_DIR / "3PL_ROUTE_COST_REFERENCE.csv"
SUMMARY_CSV = OUTPUT_DIR / "3PL_PREPARATION_SUMMARY.csv"

YEARS = [2021, 2022, 2023, 2024, 2025]


# ============================================================
# HELPERS
# ============================================================

def find_input_file() -> Path:
    for path in INPUT_CANDIDATES:
        if path.exists():
            return path

    folder = BACKEND_DIR / "data" / "model_ready" / "3pl"
    if folder.exists():
        candidates = sorted(folder.glob("*.xlsx"))
        if candidates:
            return candidates[0]

    raise FileNotFoundError(
        "3PL workbook not found. Put the workbook under:\n"
        "data/model_ready/3pl/"
    )


def clean_text(series: pd.Series) -> pd.Series:
    output = (
        series.astype("string")
        .str.strip()
        .replace({
            "": pd.NA,
            "-": pd.NA,
            "*": pd.NA,
            "N/A": pd.NA,
            "NA": pd.NA,
            "nan": pd.NA,
            "None": pd.NA,
        })
    )
    return output


def normalize_location(value):
    if pd.isna(value):
        return pd.NA

    text = str(value).strip().upper()

    aliases = {
        "MNL": "MANILA",
        "CEB": "CEBU",
        "DVO": "DAVAO",
        "ILO": "ILOILO",
        "BCD": "BACOLOD",
        "KLO": "KALIBO",
        "TAC": "TACLOBAN",
        "PPS": "PALAWAN",
        "CGY": "CDO",
    }

    return aliases.get(text, text)


def normalize_mode(value):
    if pd.isna(value):
        return pd.NA

    text = str(value).strip().upper()

    if text in {"AIR", "AF"}:
        return "AIR"

    if text in {"SEA", "SF"}:
        return "SEA"

    return text


def normalize_provider(value):
    if pd.isna(value):
        return pd.NA

    text = str(value).strip().upper()

    aliases = {
        "INFINITY": "INFINITY",
        "LOGICORE": "LOGICORE",
        "2GO": "2GO",
        "HELLO CARGO": "HELLO CARGO",
    }

    return aliases.get(text, text)


def parse_excel_date(value):
    if pd.isna(value):
        return pd.NaT

    if isinstance(value, (pd.Timestamp,)):
        return value

    # Excel serial date.
    if isinstance(value, (int, float, np.integer, np.floating)):
        if 30000 <= float(value) <= 60000:
            return pd.Timestamp("1899-12-30") + pd.to_timedelta(
                float(value), unit="D"
            )

    return pd.to_datetime(value, errors="coerce")


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype("string")
        .str.replace(",", "", regex=False)
        .str.replace("₱", "", regex=False)
        .replace({
            "": pd.NA,
            "-": pd.NA,
            "*": pd.NA,
            "N/A": pd.NA,
            "NA": pd.NA,
        }),
        errors="coerce",
    )


def make_route_id(row: pd.Series) -> str:
    fields = [
        row.get("Origin_Normalized"),
        row.get("Destination_Normalized"),
        row.get("Transport_Mode_Normalized"),
        row.get("Logistics_Provider_Normalized"),
    ]

    parts = []
    for value in fields:
        if pd.isna(value):
            text = "UNKNOWN"
        else:
            text = str(value).strip().upper()

        text = re.sub(r"[^A-Z0-9]+", "_", text).strip("_")
        parts.append(text or "UNKNOWN")

    return "__".join(parts)


# ============================================================
# LOAD + STANDARDIZE
# ============================================================

def load_historical_3pl(workbook: Path) -> pd.DataFrame:
    frames = []

    for year in YEARS:
        sheet = str(year)

        df = pd.read_excel(
            workbook,
            sheet_name=sheet,
        )

        df["Source_Year"] = year
        frames.append(df)

    df = pd.concat(
        frames,
        ignore_index=True,
    )

    rename_map = {
        "Date": "Shipment_Date",
        "HAWB": "HAWB",
        "Origin": "Origin_Raw",
        "DEST": "Destination_Raw",
        "COURIER": "Logistics_Provider_Raw",
        "MODE": "Transport_Mode_Raw",
        "Consignee": "Consignee",
        "Quantity": "Shipment_Quantity",
        "Actual Weight": "Actual_Weight",
        "Volumetric Weight / CBM": "Volumetric_Weight_or_CBM",
        "3PL Billing Amount": "Billing_Amount",
        "Document": "Document_Type",
        "Reference": "Document_Reference",
        "Total Invoice Amount": "Total_Invoice_Amount",
        "5% of Total Invoice": "Five_Percent_Invoice",
        "Remarks": "Remarks",
        "Billing No.": "Billing_No",
        "Charge to": "Charge_To",
    }

    df = df.rename(columns=rename_map)

    # --------------------------------------------------------
    # Remove Excel grand-total / summary rows.
    #
    # 2025 contains a final row where shipment identity fields
    # are blank but numeric totals are populated.
    # --------------------------------------------------------

    summary_row_flag = (
        df["Shipment_Date"].isna()
        & df["HAWB"].isna()
        & df["Origin_Raw"].isna()
        & df["Destination_Raw"].isna()
        & df["Logistics_Provider_Raw"].isna()
    )

    df = df.loc[~summary_row_flag].copy()

    # --------------------------------------------------------
    # Clean strings
    # --------------------------------------------------------

    text_cols = [
        "HAWB",
        "Origin_Raw",
        "Destination_Raw",
        "Logistics_Provider_Raw",
        "Transport_Mode_Raw",
        "Consignee",
        "Document_Type",
        "Document_Reference",
        "Remarks",
        "Billing_No",
        "Charge_To",
    ]

    for col in text_cols:
        df[col] = clean_text(df[col])

    # --------------------------------------------------------
    # Dates
    # --------------------------------------------------------

    df["Shipment_Date"] = df["Shipment_Date"].map(
        parse_excel_date
    )

    df["Shipment_Year"] = (
        df["Shipment_Date"]
        .dt.year
        .astype("Int64")
    )

    df["Date_Year_Mismatch_Flag"] = (
        df["Shipment_Date"].notna()
        & (df["Shipment_Year"] != df["Source_Year"])
    )

    # --------------------------------------------------------
    # Numerics
    # --------------------------------------------------------

    numeric_cols = [
        "Shipment_Quantity",
        "Actual_Weight",
        "Volumetric_Weight_or_CBM",
        "Billing_Amount",
        "Total_Invoice_Amount",
        "Five_Percent_Invoice",
    ]

    for col in numeric_cols:
        df[col] = numeric(df[col])

    # --------------------------------------------------------
    # Normalization
    # --------------------------------------------------------

    df["Origin_Normalized"] = (
        df["Origin_Raw"]
        .map(normalize_location)
    )

    df["Destination_Normalized"] = (
        df["Destination_Raw"]
        .map(normalize_location)
    )

    df["Transport_Mode_Normalized"] = (
        df["Transport_Mode_Raw"]
        .map(normalize_mode)
    )

    df["Logistics_Provider_Normalized"] = (
        df["Logistics_Provider_Raw"]
        .map(normalize_provider)
    )

    df["Route_ID"] = df.apply(
        make_route_id,
        axis=1,
    )

    # --------------------------------------------------------
    # Readiness
    # --------------------------------------------------------

    df["Route_Ready_Flag"] = (
        df["Origin_Normalized"].notna()
        & df["Destination_Normalized"].notna()
        & df["Transport_Mode_Normalized"].notna()
        & df["Logistics_Provider_Normalized"].notna()
    )

    df["Cost_Ready_Flag"] = (
        df["Billing_Amount"].notna()
        & (df["Billing_Amount"] > 0)
    )

    # --------------------------------------------------------
    # Probable duplicates
    #
    # Some 2025 HAWBs appear twice with the same normalized
    # route, amount, and remarks. We FLAG rather than delete.
    # They are excluded only from cost-reference aggregation
    # so duplicated entries do not bias route medians.
    # --------------------------------------------------------

    normalized_remarks = (
        df["Remarks"]
        .astype("string")
        .str.upper()
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    duplicate_key = pd.DataFrame({
        "Source_Year": df["Source_Year"],
        "HAWB": df["HAWB"],
        "Origin": df["Origin_Normalized"],
        "Destination": df["Destination_Normalized"],
        "Mode": df["Transport_Mode_Normalized"],
        "Provider": df["Logistics_Provider_Normalized"],
        "Billing": df["Billing_Amount"].round(2),
        "Remarks": normalized_remarks,
    })

    valid_duplicate_key = (
        duplicate_key["HAWB"].notna()
        & duplicate_key["Billing"].notna()
    )

    duplicate_flag = pd.Series(
        False,
        index=df.index,
    )

    duplicate_flag.loc[valid_duplicate_key] = (
        duplicate_key.loc[valid_duplicate_key]
        .duplicated(
            subset=[
                "Source_Year",
                "HAWB",
                "Origin",
                "Destination",
                "Mode",
                "Provider",
                "Billing",
                "Remarks",
            ],
            keep=False,
        )
    )

    df["Probable_Duplicate_Flag"] = duplicate_flag

    df["Cost_Reference_Use_Flag"] = (
        df["Route_Ready_Flag"]
        & df["Cost_Ready_Flag"]
        & ~df["Probable_Duplicate_Flag"]
    )

    # --------------------------------------------------------
    # Air-only chargeable-weight supporting reference
    #
    # The source column means Volumetric Weight for AIR but may
    # mean CBM for SEA, so never apply max(actual, volumetric)
    # to SEA shipments.
    # --------------------------------------------------------

    df["Air_Chargeable_Weight_Reference"] = np.nan

    air_weight_ready = (
        (df["Transport_Mode_Normalized"] == "AIR")
        & df["Actual_Weight"].notna()
        & df["Volumetric_Weight_or_CBM"].notna()
        & (df["Actual_Weight"] >= 0)
        & (df["Volumetric_Weight_or_CBM"] >= 0)
    )

    df.loc[
        air_weight_ready,
        "Air_Chargeable_Weight_Reference",
    ] = np.maximum(
        df.loc[air_weight_ready, "Actual_Weight"],
        df.loc[
            air_weight_ready,
            "Volumetric_Weight_or_CBM",
        ],
    )

    df["Air_Cost_Per_Chargeable_Weight"] = np.nan

    air_cost_ready = (
        df["Cost_Reference_Use_Flag"]
        & df["Air_Chargeable_Weight_Reference"].notna()
        & (df["Air_Chargeable_Weight_Reference"] > 0)
    )

    df.loc[
        air_cost_ready,
        "Air_Cost_Per_Chargeable_Weight",
    ] = (
        df.loc[air_cost_ready, "Billing_Amount"]
        / df.loc[
            air_cost_ready,
            "Air_Chargeable_Weight_Reference",
        ]
    )

    df["Document_Classification"] = df["Document_Type"].map(classify_document_type)
    return df


# ============================================================
# ROUTE COST REFERENCE
# ============================================================

def build_route_cost_reference(
    transactions: pd.DataFrame,
) -> pd.DataFrame:

    eligible = transactions[
        transactions["Cost_Reference_Use_Flag"]
    ].copy()

    # Recompute from source descriptions rather than trust a stale category.
    eligible["Document_Classification"] = eligible.get(
        "Document_Type", pd.Series(pd.NA, index=eligible.index)
    ).map(classify_document_type)

    group_cols = [
        "Route_ID",
        "Origin_Normalized",
        "Destination_Normalized",
        "Transport_Mode_Normalized",
        "Logistics_Provider_Normalized",
    ]

    rows = []

    for keys, group in eligible.groupby(
        group_cols,
        dropna=False,
    ):
        key = dict(zip(group_cols, keys))

        costs = group["Billing_Amount"].dropna()
        qty = group["Shipment_Quantity"].dropna()
        actual_weight = group["Actual_Weight"].dropna()
        vol = group["Volumetric_Weight_or_CBM"].dropna()

        air_chargeable = (
            group["Air_Chargeable_Weight_Reference"]
            .dropna()
        )

        air_cost_per_weight = (
            group["Air_Cost_Per_Chargeable_Weight"]
            .replace([np.inf, -np.inf], np.nan)
            .dropna()
        )

        row = {
            **key,

            "Historical_Shipment_Count": int(len(group)),
            "First_Observed_Date": group["Shipment_Date"].min(),
            "Last_Observed_Date": group["Shipment_Date"].max(),

            "Cost_Sample_Count": int(costs.shape[0]),
            "Median_3PL_Billing_Amount": (
                float(costs.median())
                if not costs.empty
                else np.nan
            ),
            "Mean_3PL_Billing_Amount": (
                float(costs.mean())
                if not costs.empty
                else np.nan
            ),
            "Min_3PL_Billing_Amount": (
                float(costs.min())
                if not costs.empty
                else np.nan
            ),
            "Max_3PL_Billing_Amount": (
                float(costs.max())
                if not costs.empty
                else np.nan
            ),

            "Quantity_Sample_Count": int(qty.shape[0]),
            "Median_Shipment_Quantity": (
                float(qty.median())
                if not qty.empty
                else np.nan
            ),

            "Actual_Weight_Sample_Count": int(
                actual_weight.shape[0]
            ),
            "Median_Actual_Weight": (
                float(actual_weight.median())
                if not actual_weight.empty
                else np.nan
            ),

            "Volumetric_or_CBM_Sample_Count": int(
                vol.shape[0]
            ),
            "Median_Volumetric_Weight_or_CBM": (
                float(vol.median())
                if not vol.empty
                else np.nan
            ),

            "Air_Chargeable_Weight_Sample_Count": int(
                air_chargeable.shape[0]
            ),
            "Median_Air_Chargeable_Weight_Reference": (
                float(air_chargeable.median())
                if not air_chargeable.empty
                else np.nan
            ),

            "Air_Cost_Per_Weight_Sample_Count": int(
                air_cost_per_weight.shape[0]
            ),
            "Median_Air_Cost_Per_Chargeable_Weight": (
                float(air_cost_per_weight.median())
                if not air_cost_per_weight.empty
                else np.nan
            ),

            "Cost_Source": "HISTORICAL_3PL_BILLING",
        }

        counts = group["Document_Classification"].value_counts()
        row.update({column: int(counts.get(category, 0))
                    for category, column in DOCUMENT_COUNT_COLUMNS.items()})
        sales_costs = group.loc[
            group["Document_Classification"].eq("SALES_ONLY"), "Billing_Amount"
        ].dropna()
        row["Sales_Only_Median_Billing_Amount"] = (
            float(sales_costs.median()) if not sales_costs.empty else np.nan
        )
        if counts.get("TRANSFER_ONLY", 0) or counts.get("MIXED_SALES_TRANSFER", 0):
            review = "REVIEW_REQUIRED_TRANSFER_OR_MIXED_DOCUMENTS"
        elif counts.get("OTHER_OR_UNCLASSIFIED", 0):
            review = "REVIEW_REQUIRED_UNCLASSIFIED_DOCUMENTS"
        else:
            review = "REVIEW_REQUIRED_SALES_DOCUMENTS_ONLY"
        row["Customer_Delivery_Evidence_Review_Status"] = review

        rows.append(row)

    result = pd.DataFrame(rows)

    if not result.empty:
        result = result.sort_values(
            [
                "Origin_Normalized",
                "Destination_Normalized",
                "Transport_Mode_Normalized",
                "Logistics_Provider_Normalized",
            ],
            na_position="last",
        ).reset_index(drop=True)

    return result


# ============================================================
# SUMMARY
# ============================================================

def build_summary(
    transactions: pd.DataFrame,
    route_reference: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    def add(metric, value):
        rows.append({
            "Metric": metric,
            "Value": value,
        })

    add(
        "Transaction_Rows",
        len(transactions),
    )

    add(
        "Unique_HAWB_Values",
        transactions["HAWB"].nunique(
            dropna=True
        ),
    )

    add(
        "Route_Ready_Rows",
        int(
            transactions[
                "Route_Ready_Flag"
            ].sum()
        ),
    )

    add(
        "Cost_Ready_Rows",
        int(
            transactions[
                "Cost_Ready_Flag"
            ].sum()
        ),
    )

    add(
        "Probable_Duplicate_Rows",
        int(
            transactions[
                "Probable_Duplicate_Flag"
            ].sum()
        ),
    )

    add(
        "Cost_Reference_Eligible_Rows",
        int(
            transactions[
                "Cost_Reference_Use_Flag"
            ].sum()
        ),
    )

    add(
        "Date_Year_Mismatch_Rows",
        int(
            transactions[
                "Date_Year_Mismatch_Flag"
            ].sum()
        ),
    )

    add(
        "Air_Rows",
        int(
            (
                transactions[
                    "Transport_Mode_Normalized"
                ]
                == "AIR"
            ).sum()
        ),
    )

    add(
        "Sea_Rows",
        int(
            (
                transactions[
                    "Transport_Mode_Normalized"
                ]
                == "SEA"
            ).sum()
        ),
    )

    add(
        "Missing_Quantity_Rows",
        int(
            transactions[
                "Shipment_Quantity"
            ].isna().sum()
        ),
    )

    add(
        "Missing_Actual_Weight_Rows",
        int(
            transactions[
                "Actual_Weight"
            ].isna().sum()
        ),
    )

    add(
        "Missing_Volumetric_or_CBM_Rows",
        int(
            transactions[
                "Volumetric_Weight_or_CBM"
            ].isna().sum()
        ),
    )

    add(
        "Distinct_Route_Provider_Mode_Combinations",
        len(route_reference),
    )

    return pd.DataFrame(rows)


# ============================================================
# SAVE
# ============================================================

def save_outputs(
    transactions: pd.DataFrame,
    route_reference: pd.DataFrame,
    summary: pd.DataFrame,
):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_transactions = (
        transactions.copy()
    )

    output_transactions[
        "Shipment_Date"
    ] = (
        output_transactions[
            "Shipment_Date"
        ]
        .dt.strftime("%Y-%m-%d")
    )

    route_output = route_reference.copy()

    for col in [
        "First_Observed_Date",
        "Last_Observed_Date",
    ]:
        if col in route_output.columns:
            route_output[col] = (
                pd.to_datetime(
                    route_output[col],
                    errors="coerce",
                )
                .dt.strftime("%Y-%m-%d")
            )

    output_transactions.to_csv(
        TRANSACTION_CLEAN_CSV,
        index=False,
    )

    route_output.to_csv(
        ROUTE_COST_REFERENCE_CSV,
        index=False,
    )

    summary.to_csv(
        SUMMARY_CSV,
        index=False,
    )


# ============================================================
# MAIN
# ============================================================

def main():

    workbook = find_input_file()

    print("=" * 72)
    print("MEDTEK 3PL BILLING PREPARATION")
    print("=" * 72)
    print(f"Input: {workbook}")

    transactions = (
        load_historical_3pl(
            workbook
        )
    )

    route_reference = (
        build_route_cost_reference(
            transactions
        )
    )

    summary = build_summary(
        transactions,
        route_reference,
    )

    save_outputs(
        transactions,
        route_reference,
        summary,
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
    print(TRANSACTION_CLEAN_CSV)
    print(ROUTE_COST_REFERENCE_CSV)
    print(SUMMARY_CSV)

    print()
    print("IMPORTANT")
    print(
        "- 3PL Billing is a supporting logistics cost reference, "
        "not a third simulation scenario."
    )
    print(
        "- It provides historical route/provider/mode billing evidence."
    )
    print(
        "- It does not contain product-level inventory balances "
        "or complete delivery lead-time history."
    )
    print(
        "- AIR/AF and SEA/SF are normalized for route matching, "
        "while raw source values are retained."
    )
    print(
        "- Probable duplicate rows are flagged and retained in the "
        "clean transaction output, but excluded from route cost aggregation."
    )


if __name__ == "__main__":
    main()
