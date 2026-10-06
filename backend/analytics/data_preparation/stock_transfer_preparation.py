from __future__ import annotations

from pathlib import Path
import re
import numpy as np
import pandas as pd


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]

INPUT_CANDIDATES = [
    BACKEND_DIR / "data" / "model_ready" / "stock_transfer" / "STOCKTRANSFER_MODEL_READY_FINAL.xlsx",
    BACKEND_DIR / "data" / "model_ready" / "stock_transfer" / "STOCKTRANSFER_MODEL_READY_FINAL (1) (1).xlsx",
]

OUTPUT_DIR = BACKEND_DIR / "data" / "outputs" / "stock_transfer"

TRANSFER_HISTORY_CSV = OUTPUT_DIR / "TRANSFER_HISTORY.csv"
ROUTE_PARAMETER_MASTER_CSV = OUTPUT_DIR / "ROUTE_PARAMETER_MASTER.csv"
SEA_LEAD_TIME_REFERENCE_CSV = OUTPUT_DIR / "SEA_LEAD_TIME_REFERENCE.csv"
SUMMARY_CSV = OUTPUT_DIR / "STOCK_TRANSFER_PREPARATION_SUMMARY.csv"


YEARS = [2021, 2022, 2023, 2024, 2025]


def resolve_sheet_name(workbook: Path, expected: str) -> str:
    """Resolve accidental leading/trailing whitespace in Excel sheet names."""
    names = pd.ExcelFile(workbook).sheet_names
    if expected in names:
        return expected
    stripped = {name.strip(): name for name in names}
    if expected in stripped:
        return stripped[expected]
    raise ValueError(f"Worksheet '{expected}' not found. Available sheets: {names}")


# ============================================================
# HELPERS
# ============================================================

def find_input_file() -> Path:
    for path in INPUT_CANDIDATES:
        if path.exists():
            return path

    stock_dir = BACKEND_DIR / "data" / "model_ready" / "stock_transfer"
    if stock_dir.exists():
        candidates = sorted(stock_dir.glob("*.xlsx"))
        if candidates:
            return candidates[0]

    raise FileNotFoundError(
        "Stock Transfer workbook not found. Put the workbook under:\n"
        "data/model_ready/stock_transfer/"
    )


def clean_text(series: pd.Series) -> pd.Series:
    return (
        series.astype("string")
        .str.strip()
        .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    )


def make_route_id(row: pd.Series) -> str:
    parts = [
        row.get("Origin_Hub"),
        row.get("Destination_Hub"),
        row.get("Transport_Mode"),
        row.get("Logistics_Provider"),
    ]

    cleaned = []
    for value in parts:
        text = "UNKNOWN" if pd.isna(value) else str(value).strip().upper()
        text = re.sub(r"[^A-Z0-9]+", "_", text).strip("_")
        cleaned.append(text or "UNKNOWN")

    return "__".join(cleaned)


def safe_median(series: pd.Series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    return float(values.median()) if not values.empty else np.nan


def safe_mean(series: pd.Series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    return float(values.mean()) if not values.empty else np.nan


def safe_min(series: pd.Series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    return float(values.min()) if not values.empty else np.nan


def safe_max(series: pd.Series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    return float(values.max()) if not values.empty else np.nan


# ============================================================
# LOAD SHIPMENT-LEVEL MODEL-READY SHEETS
# ============================================================

def load_shipment_history(workbook: Path) -> pd.DataFrame:
    frames = []

    for year in YEARS:
        sheet = f"{year}_ST_SHIPMENT_MODEL_READY"
        df = pd.read_excel(workbook, sheet_name=resolve_sheet_name(workbook, sheet))
        df["Source_Year"] = year
        frames.append(df)

    raw = pd.concat(frames, ignore_index=True)

    rename_map = {
        "Waybill Number": "Transfer_ID",
        "Invoice_TO_Count": "Invoice_TO_Count",
        "Customer_Count": "Customer_Count",
        "Earliest_Invoice_Date": "Earliest_Invoice_Date",
        "Latest_Invoice_Date": "Latest_Invoice_Date",
        "Courier_Picked_Up_Date": "Pickup_Date",
        "Origin": "Origin_Hub",
        "Destination": "Destination_Hub",
        "Three_PL": "Logistics_Provider",
        "Mode_of_Transport": "Transport_Mode",
        "Category": "Transfer_Category",
        "Billing_Amount": "Transfer_Cost",
        "Pickup_Delay_Days": "Pickup_Delay_Days",
        "BU_Count": "BU_Count",
        "BU_List": "BU_List",
        "BU_Multiple_Flag": "BU_Multiple_Flag",
        "Sea_ETD": "Sea_ETD",
        "Sea_ETA": "Sea_ETA",
        "Sea_Delivery_Date": "Sea_Delivery_Date",
        "Sea_Lead_Time_Days": "Sea_Lead_Time_Days",
        "Sea_Lead_Time_Available_Flag": "Sea_Lead_Time_Available_Flag",
        "Date_Issue_Flag": "Date_Issue_Flag",
        "Billing_Issue_Flag": "Billing_Issue_Flag",
        "Route_Ready_Flag": "Route_Ready_Flag",
        "Cost_Ready_Flag": "Cost_Ready_Flag",
        "Summary_Validation_Flag": "Summary_Validation_Flag",
    }

    df = raw.rename(columns=rename_map).copy()

    text_cols = [
        "Transfer_ID",
        "Origin_Hub",
        "Destination_Hub",
        "Logistics_Provider",
        "Transport_Mode",
        "Transfer_Category",
        "BU_List",
    ]
    for col in text_cols:
        if col in df.columns:
            df[col] = clean_text(df[col])

    date_cols = [
        "Earliest_Invoice_Date",
        "Latest_Invoice_Date",
        "Pickup_Date",
        "Sea_ETD",
        "Sea_ETA",
        "Sea_Delivery_Date",
    ]
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date

    numeric_cols = [
        "Invoice_TO_Count",
        "Customer_Count",
        "Transfer_Cost",
        "Pickup_Delay_Days",
        "BU_Count",
        "Sea_Lead_Time_Days",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    bool_cols = [
        "BU_Multiple_Flag",
        "Sea_Lead_Time_Available_Flag",
        "Date_Issue_Flag",
        "Billing_Issue_Flag",
        "Route_Ready_Flag",
        "Cost_Ready_Flag",
        "Summary_Validation_Flag",
    ]
    for col in bool_cols:
        if col in df.columns:
            df[col] = df[col].fillna(False).astype(bool)

    # The shipment model-ready sheets should be one row per waybill.
    df["Duplicate_Transfer_ID_Flag"] = df["Transfer_ID"].duplicated(keep=False)

    df["Route_ID"] = df.apply(make_route_id, axis=1)

    preferred_order = [
        "Transfer_ID",
        "Source_Year",
        "Earliest_Invoice_Date",
        "Latest_Invoice_Date",
        "Pickup_Date",
        "Origin_Hub",
        "Destination_Hub",
        "Logistics_Provider",
        "Transport_Mode",
        "Transfer_Category",
        "Transfer_Cost",
        "Pickup_Delay_Days",
        "Invoice_TO_Count",
        "Customer_Count",
        "BU_Count",
        "BU_List",
        "BU_Multiple_Flag",
        "Sea_ETD",
        "Sea_ETA",
        "Sea_Delivery_Date",
        "Sea_Lead_Time_Days",
        "Sea_Lead_Time_Available_Flag",
        "Route_Ready_Flag",
        "Cost_Ready_Flag",
        "Date_Issue_Flag",
        "Billing_Issue_Flag",
        "Summary_Validation_Flag",
        "Duplicate_Transfer_ID_Flag",
        "Route_ID",
    ]

    return df[[c for c in preferred_order if c in df.columns]]


# ============================================================
# LOAD ADDITIONAL SEA LEAD-TIME RECORDS
# ============================================================

def load_sea_additional(workbook: Path) -> pd.DataFrame:
    frames = []

    for year in YEARS:
        sheet = f"{year}_ST_VIA_SEA_ADDITIONAL"
        df = pd.read_excel(workbook, sheet_name=resolve_sheet_name(workbook, sheet))
        df["Source_Year"] = year
        frames.append(df)

    df = pd.concat(frames, ignore_index=True)

    rename_map = {
        "Invoice Number / TO #": "Reference_Document",
        "Invoice Date": "Invoice_Date",
        "JARC CUSTOMER DATABASE": "Customer_Name",
        "Origin": "Origin_Hub",
        "Destination": "Destination_Hub",
        "Courier Picked Up Date": "Pickup_Date",
        "3PL": "Logistics_Provider",
        "Waybill Number": "Waybill_No",
        "Mode of Transport": "Transport_Mode",
        "Category": "Transfer_Category",
        "Remarks": "Remarks",
        "3PL Billing Amount": "Transfer_Cost",
        "ETD": "ETD",
        "ETA": "ETA",
        "Delivery Date": "Delivery_Date",
        "No. of Days Delivered": "No_of_Days_Delivered",
        "Pickup_to_Delivery_Days": "Pickup_to_Delivery_Days",
        "ETD_to_Delivery_Days": "ETD_to_Delivery_Days",
        "ETD_to_ETA_Days": "ETD_to_ETA_Days",
        "ETA_to_Delivery_Days": "ETA_to_Delivery_Days",
        "Sea_Delivery_Lead_Time_Days": "Sea_Delivery_Lead_Time_Days",
        "Lead_Time_Issue_Flag": "Lead_Time_Issue_Flag",
        "DSS_Use_Class": "DSS_Use_Class",
        "Route_Issue_Flag": "Route_Issue_Flag",
        "Via_Sea_Only_Flag": "Via_Sea_Only_Flag",
    }

    df = df.rename(columns=rename_map).copy()

    for col in [
        "Reference_Document",
        "Customer_Name",
        "Origin_Hub",
        "Destination_Hub",
        "Logistics_Provider",
        "Waybill_No",
        "Transport_Mode",
        "Transfer_Category",
        "Remarks",
        "DSS_Use_Class",
    ]:
        if col in df.columns:
            df[col] = clean_text(df[col])

    for col in ["Invoice_Date", "Pickup_Date", "ETD", "ETA", "Delivery_Date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date

    for col in [
        "Transfer_Cost",
        "No_of_Days_Delivered",
        "Pickup_to_Delivery_Days",
        "ETD_to_Delivery_Days",
        "ETD_to_ETA_Days",
        "ETA_to_Delivery_Days",
        "Sea_Delivery_Lead_Time_Days",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in ["Lead_Time_Issue_Flag", "Route_Issue_Flag", "Via_Sea_Only_Flag"]:
        if col in df.columns:
            df[col] = df[col].fillna(False).astype(bool)

    # Do not invent missing origins.
    df["Route_ID"] = df.apply(make_route_id, axis=1)

    # Safe validity flag for lead-time analysis.
    df["Lead_Time_Reference_Ready_Flag"] = (
        df["Sea_Delivery_Lead_Time_Days"].notna()
        & ~df["Lead_Time_Issue_Flag"]
    )

    return df


# ============================================================
# ROUTE PARAMETER MASTER
# ============================================================

def build_route_parameter_master(history: pd.DataFrame) -> pd.DataFrame:
    route_ready = history[history["Route_Ready_Flag"]].copy()

    group_cols = [
        "Route_ID",
        "Origin_Hub",
        "Destination_Hub",
        "Transport_Mode",
        "Logistics_Provider",
    ]

    rows = []

    for keys, group in route_ready.groupby(group_cols, dropna=False):
        key_dict = dict(zip(group_cols, keys))

        cost_group = group[group["Cost_Ready_Flag"]].copy()
        lead_group = group[
            group["Sea_Lead_Time_Available_Flag"]
            & group["Sea_Lead_Time_Days"].notna()
        ].copy()

        pickup_delay = pd.to_numeric(
            group["Pickup_Delay_Days"], errors="coerce"
        ).dropna()

        row = {
            **key_dict,
            "Historical_Shipment_Count": int(len(group)),
            "First_Observed_Year": int(group["Source_Year"].min()),
            "Last_Observed_Year": int(group["Source_Year"].max()),

            "Cost_Sample_Count": int(cost_group["Transfer_Cost"].notna().sum()),
            "Typical_Transfer_Cost_Median": safe_median(cost_group["Transfer_Cost"]),
            "Mean_Transfer_Cost": safe_mean(cost_group["Transfer_Cost"]),
            "Min_Transfer_Cost": safe_min(cost_group["Transfer_Cost"]),
            "Max_Transfer_Cost": safe_max(cost_group["Transfer_Cost"]),

            "Pickup_Delay_Sample_Count": int(pickup_delay.shape[0]),
            "Typical_Pickup_Delay_Days_Median": (
                float(pickup_delay.median()) if not pickup_delay.empty else np.nan
            ),

            "Lead_Time_Sample_Count": int(lead_group["Sea_Lead_Time_Days"].notna().sum()),
            "Typical_Sea_Lead_Time_Days_Median": safe_median(
                lead_group["Sea_Lead_Time_Days"]
            ),
            "Mean_Sea_Lead_Time_Days": safe_mean(
                lead_group["Sea_Lead_Time_Days"]
            ),

            "Cost_Source": (
                "HISTORICAL_STOCK_TRANSFER"
                if len(cost_group) > 0
                else "COST_NOT_READY"
            ),
            "Lead_Time_Source": (
                "TRUE_SEA_DELIVERY_HISTORY"
                if len(lead_group) > 0
                else "NOT_AVAILABLE_IN_STOCK_TRANSFER"
            ),
        }

        rows.append(row)

    result = pd.DataFrame(rows)

    if not result.empty:
        result = result.sort_values(
            ["Origin_Hub", "Destination_Hub", "Transport_Mode", "Logistics_Provider"],
            na_position="last",
        ).reset_index(drop=True)

    return result


# ============================================================
# SUMMARY
# ============================================================

def build_summary(
    history: pd.DataFrame,
    route_master: pd.DataFrame,
    sea_reference: pd.DataFrame,
) -> pd.DataFrame:
    rows = []

    def add(metric, value):
        rows.append({"Metric": metric, "Value": value})

    add("Shipment_Rows", len(history))
    add("Unique_Transfer_IDs", history["Transfer_ID"].nunique(dropna=True))
    add("Duplicate_Transfer_ID_Rows", int(history["Duplicate_Transfer_ID_Flag"].sum()))
    add("Route_Ready_Rows", int(history["Route_Ready_Flag"].sum()))
    add("Cost_Ready_Rows", int(history["Cost_Ready_Flag"].sum()))
    add(
        "Sea_Lead_Time_Available_Rows",
        int(history["Sea_Lead_Time_Available_Flag"].sum()),
    )
    add("Date_Issue_Rows", int(history["Date_Issue_Flag"].sum()))
    add("Billing_Issue_Rows", int(history["Billing_Issue_Flag"].sum()))
    add("Distinct_Route_Provider_Mode_Combinations", len(route_master))
    add("Sea_Additional_Rows", len(sea_reference))
    add(
        "Sea_Additional_Lead_Time_Ready_Rows",
        int(sea_reference["Lead_Time_Reference_Ready_Flag"].sum()),
    )

    return pd.DataFrame(rows)


# ============================================================
# MAIN
# ============================================================

def main():
    workbook = find_input_file()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print("MEDTEK STOCK TRANSFER PREPARATION")
    print("=" * 72)
    print(f"Input: {workbook}")

    history = load_shipment_history(workbook)
    sea_reference = load_sea_additional(workbook)
    route_master = build_route_parameter_master(history)
    summary = build_summary(history, route_master, sea_reference)

    history.to_csv(TRANSFER_HISTORY_CSV, index=False)
    route_master.to_csv(ROUTE_PARAMETER_MASTER_CSV, index=False)
    sea_reference.to_csv(SEA_LEAD_TIME_REFERENCE_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)

    print()
    print("SUMMARY")
    print(summary.to_string(index=False))

    print()
    print("OUTPUTS")
    print(TRANSFER_HISTORY_CSV)
    print(ROUTE_PARAMETER_MASTER_CSV)
    print(SEA_LEAD_TIME_REFERENCE_CSV)
    print(SUMMARY_CSV)

    print()
    print("IMPORTANT")
    print(
        "- This workbook does not contain Product_ID or Transfer_Qty in the "
        "shipment-level model-ready sheets."
    )
    print(
        "- Therefore Stock Transfer is used for network movement, route, mode, "
        "provider, historical cost, pickup delay, and valid sea lead-time evidence."
    )
    print(
        "- It must not be used to invent product-level transfer quantities or "
        "historical hub inventory balances."
    )


if __name__ == "__main__":
    main()
