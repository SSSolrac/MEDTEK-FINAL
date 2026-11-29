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
    BACKEND_DIR
    / "data"
    / "model_ready"
    / "forwarder_brokerage"
    / "Forwarder_Brokerage_Landed_Costs_2021_2025.xlsx",
]

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "forwarder_brokerage"
)

INBOUND_HISTORY_CLEAN_CSV = (
    OUTPUT_DIR / "INBOUND_COST_HISTORY_CLEAN.csv"
)

INBOUND_COST_REFERENCE_CSV = (
    OUTPUT_DIR / "INBOUND_COST_REFERENCE.csv"
)

SUMMARY_CSV = (
    OUTPUT_DIR / "FORWARDER_BROKERAGE_PREPARATION_SUMMARY.csv"
)

MASTER_SHEET = "Master_5Year_Brokerage"

VISIBLE_COST_COMPONENTS = [
    "Air_Ocean_Freight",
    "Terminal_Handling_THC",
    "Customs_Clearance_Origin",
    "Forwarder_Admin_Fee",
    "Brokerage_Fee",
    "Local_Trucking_Fee",
    "Storage_Fee",
    "Misc_Lodgement_Expedite",
]


# ============================================================
# HELPERS
# ============================================================

def find_input_file() -> Path:
    for path in INPUT_CANDIDATES:
        if path.exists():
            return path

    folder = (
        BACKEND_DIR
        / "data"
        / "model_ready"
        / "forwarder_brokerage"
    )

    if folder.exists():
        candidates = sorted(folder.glob("*.xlsx"))
        if candidates:
            return candidates[0]

    raise FileNotFoundError(
        "Forwarder/Brokerage workbook not found.\n"
        "Put the workbook under:\n"
        "data/model_ready/forwarder_brokerage/"
    )


def clean_text(series: pd.Series) -> pd.Series:
    return (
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


def numeric(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype("string")
        .str.replace(",", "", regex=False)
        .str.replace("₱", "", regex=False)
        .str.strip()
        .replace({
            "": pd.NA,
            "-": pd.NA,
            "*": pd.NA,
            "N/A": pd.NA,
            "NA": pd.NA,
        })
    )

    return pd.to_numeric(
        cleaned,
        errors="coerce",
    )


def normalize_mode(value):
    if pd.isna(value):
        return pd.NA

    text = str(value).strip().upper()

    aliases = {
        "AIR": "AIR",
        "AF": "AIR",
        "SEA": "SEA",
        "SF": "SEA",
        "OCEAN": "SEA",
    }

    return aliases.get(text, text)


def normalize_forwarder(value):
    if pd.isna(value):
        return pd.NA

    text = re.sub(
        r"\s+",
        " ",
        str(value).strip(),
    )

    aliases = {
        "2GO FREIGHT": "2GO FREIGHT",
        "DHL GLOBAL FORWARDING": "DHL GLOBAL FORWARDING",
        "FIL-WORLD INT FORWARDING": "FIL-WORLD INT FORWARDING",
        "KUEHNE + NAGEL": "KUEHNE + NAGEL",
    }

    return aliases.get(
        text.upper(),
        text.upper(),
    )


def normalize_cargo(value):
    if pd.isna(value):
        return pd.NA

    return re.sub(
        r"\s+",
        " ",
        str(value).strip().upper(),
    )


def safe_median(series: pd.Series):
    values = (
        pd.to_numeric(
            series,
            errors="coerce",
        )
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )

    if values.empty:
        return np.nan

    return float(values.median())


def safe_mean(series: pd.Series):
    values = (
        pd.to_numeric(
            series,
            errors="coerce",
        )
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )

    if values.empty:
        return np.nan

    return float(values.mean())


# ============================================================
# LOAD + CLEAN
# ============================================================

def load_and_clean(workbook: Path) -> pd.DataFrame:
    xls = pd.ExcelFile(workbook)

    if MASTER_SHEET not in xls.sheet_names:
        raise ValueError(
            f"Required sheet '{MASTER_SHEET}' was not found.\n"
            f"Available sheets: {xls.sheet_names}"
        )

    # IMPORTANT:
    # Read only the master sheet. The yearly sheets contain
    # the same historical records and must not be concatenated
    # with the master, or shipments would be duplicated.
    df = pd.read_excel(
        workbook,
        sheet_name=MASTER_SHEET,
    )

    required_columns = [
        "Date",
        "Year",
        "Month",
        "Year_Month",
        "Quarter",
        "HAWB",
        "Ref_No",
        "Forwarder_Broker",
        "Transport_Mode",
        "Cargo_Description",
        "Packages_Qty",
        "Weight_KG",
        "Air_Ocean_Freight",
        "Terminal_Handling_THC",
        "Customs_Clearance_Origin",
        "Forwarder_Admin_Fee",
        "Brokerage_Fee",
        "Local_Trucking_Fee",
        "Storage_Fee",
        "Misc_Lodgement_Expedite",
        "Total_Landed_Cost_PHP",
        "Landed_Cost_Per_KG",
    ]

    missing_columns = [
        col
        for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            "Missing required columns:\n"
            + "\n".join(missing_columns)
        )

    df = df[required_columns].copy()

    # --------------------------------------------------------
    # Text fields
    # --------------------------------------------------------

    text_cols = [
        "HAWB",
        "Ref_No",
        "Forwarder_Broker",
        "Transport_Mode",
        "Cargo_Description",
        "Year_Month",
        "Quarter",
    ]

    for col in text_cols:
        df[col] = clean_text(df[col])

    # --------------------------------------------------------
    # Date / calendar fields
    # --------------------------------------------------------

    df["Date"] = pd.to_datetime(
        df["Date"],
        errors="coerce",
    )

    for col in [
        "Year",
        "Month",
    ]:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce",
        ).astype("Int64")

    df["Date_Year"] = (
        df["Date"]
        .dt.year
        .astype("Int64")
    )

    df["Date_Month"] = (
        df["Date"]
        .dt.month
        .astype("Int64")
    )

    df["Date_Year_Mismatch_Flag"] = (
        df["Date"].notna()
        & df["Year"].notna()
        & (df["Date_Year"] != df["Year"])
    )

    df["Date_Month_Mismatch_Flag"] = (
        df["Date"].notna()
        & df["Month"].notna()
        & (df["Date_Month"] != df["Month"])
    )

    # --------------------------------------------------------
    # Numeric fields
    # --------------------------------------------------------

    numeric_cols = [
        "Packages_Qty",
        "Weight_KG",
        *VISIBLE_COST_COMPONENTS,
        "Total_Landed_Cost_PHP",
        "Landed_Cost_Per_KG",
    ]

    for col in numeric_cols:
        df[col] = numeric(df[col])

    # --------------------------------------------------------
    # Standardized categories
    # --------------------------------------------------------

    df["Forwarder_Broker_Normalized"] = (
        df["Forwarder_Broker"]
        .map(normalize_forwarder)
    )

    df["Transport_Mode_Normalized"] = (
        df["Transport_Mode"]
        .map(normalize_mode)
    )

    df["Cargo_Description_Normalized"] = (
        df["Cargo_Description"]
        .map(normalize_cargo)
    )

    # --------------------------------------------------------
    # Data-quality flags
    # --------------------------------------------------------

    df["Duplicate_HAWB_Flag"] = (
        df["HAWB"].notna()
        & df["HAWB"].duplicated(
            keep=False
        )
    )

    df["Weight_Issue_Flag"] = (
        df["Weight_KG"].isna()
        | (df["Weight_KG"] <= 0)
    )

    df["Package_Qty_Issue_Flag"] = (
        df["Packages_Qty"].isna()
        | (df["Packages_Qty"] <= 0)
    )

    cost_issue = pd.Series(
        False,
        index=df.index,
    )

    for col in [
        *VISIBLE_COST_COMPONENTS,
        "Total_Landed_Cost_PHP",
        "Landed_Cost_Per_KG",
    ]:
        cost_issue = (
            cost_issue
            | df[col].isna()
            | (df[col] < 0)
        )

    df["Cost_Data_Issue_Flag"] = (
        cost_issue
        | (df["Total_Landed_Cost_PHP"] <= 0)
        | (df["Landed_Cost_Per_KG"] <= 0)
    )

    df["Reference_Ready_Flag"] = (
        df["HAWB"].notna()
        & df["Forwarder_Broker_Normalized"].notna()
        & df["Transport_Mode_Normalized"].notna()
        & df["Cargo_Description_Normalized"].notna()
        & ~df["Weight_Issue_Flag"]
        & ~df["Package_Qty_Issue_Flag"]
        & ~df["Cost_Data_Issue_Flag"]
    )

    # --------------------------------------------------------
    # Reconciliation
    #
    # The workbook's Total_Landed_Cost_PHP is NOT simply the
    # sum of the eight visible component columns. Preserve the
    # supplied total as authoritative source data and calculate
    # the difference only as an unitemized residual.
    # --------------------------------------------------------

    df["Visible_Component_Sum_PHP"] = (
        df[VISIBLE_COST_COMPONENTS]
        .sum(
            axis=1,
            min_count=len(
                VISIBLE_COST_COMPONENTS
            ),
        )
    )

    df["Unitemized_Cost_Residual_PHP"] = (
        df["Total_Landed_Cost_PHP"]
        - df["Visible_Component_Sum_PHP"]
    )

    df["Visible_Component_Reconciliation_Status"] = np.where(
        df["Unitemized_Cost_Residual_PHP"]
        .abs()
        <= 1.00,
        "RECONCILED",
        "RESIDUAL_PRESENT",
    )

    df["Recomputed_Landed_Cost_Per_KG"] = np.where(
        (
            df["Weight_KG"].notna()
            & (df["Weight_KG"] > 0)
            & df["Total_Landed_Cost_PHP"].notna()
        ),
        (
            df["Total_Landed_Cost_PHP"]
            / df["Weight_KG"]
        ),
        np.nan,
    )

    df["Landed_Cost_Per_KG_Abs_Diff"] = (
        df["Landed_Cost_Per_KG"]
        - df["Recomputed_Landed_Cost_Per_KG"]
    ).abs()

    df["Landed_Cost_Per_KG_Reconciles_Flag"] = (
        df["Landed_Cost_Per_KG_Abs_Diff"]
        <= 0.02
    )

    # --------------------------------------------------------
    # Usage controls
    #
    # This dataset is supporting inbound/import logistics-cost
    # evidence. It must not be added directly to TLC until the
    # team confirms that doing so will not duplicate costs
    # already embedded in Product Master landed cost.
    # --------------------------------------------------------

    df["Simulation_Use_Class"] = (
        "SUPPORTING_INBOUND_COST_REFERENCE"
    )

    df["Direct_TLC_Use_Flag"] = False

    df["Double_Counting_Check_Required"] = True

    return df


# ============================================================
# REFERENCE TABLE
# ============================================================

def aggregate_reference(
    df: pd.DataFrame,
    group_cols: list[str],
    reference_level: str,
) -> pd.DataFrame:

    eligible = df[
        df["Reference_Ready_Flag"]
        & ~df["Duplicate_HAWB_Flag"]
    ].copy()

    rows = []

    grouped = eligible.groupby(
        group_cols,
        dropna=False,
    )

    for keys, group in grouped:
        if not isinstance(keys, tuple):
            keys = (keys,)

        key_map = dict(
            zip(
                group_cols,
                keys,
            )
        )

        row = {
            "Reference_Level": reference_level,
            "Transport_Mode": key_map.get(
                "Transport_Mode_Normalized",
                pd.NA,
            ),
            "Forwarder_Broker": key_map.get(
                "Forwarder_Broker_Normalized",
                pd.NA,
            ),
            "Cargo_Description": key_map.get(
                "Cargo_Description_Normalized",
                pd.NA,
            ),
            "Historical_Shipment_Count": int(
                len(group)
            ),
            "First_Observed_Date": (
                group["Date"].min()
            ),
            "Last_Observed_Date": (
                group["Date"].max()
            ),
            "Median_Packages_Qty": safe_median(
                group["Packages_Qty"]
            ),
            "Median_Weight_KG": safe_median(
                group["Weight_KG"]
            ),
            "Mean_Weight_KG": safe_mean(
                group["Weight_KG"]
            ),
        }

        for col in VISIBLE_COST_COMPONENTS:
            row[
                f"Median_{col}"
            ] = safe_median(
                group[col]
            )

        row.update({
            "Median_Total_Landed_Cost_PHP": (
                safe_median(
                    group[
                        "Total_Landed_Cost_PHP"
                    ]
                )
            ),
            "Mean_Total_Landed_Cost_PHP": (
                safe_mean(
                    group[
                        "Total_Landed_Cost_PHP"
                    ]
                )
            ),
            "Median_Landed_Cost_Per_KG": (
                safe_median(
                    group[
                        "Landed_Cost_Per_KG"
                    ]
                )
            ),
            "Mean_Landed_Cost_Per_KG": (
                safe_mean(
                    group[
                        "Landed_Cost_Per_KG"
                    ]
                )
            ),
            "Median_Unitemized_Cost_Residual_PHP": (
                safe_median(
                    group[
                        "Unitemized_Cost_Residual_PHP"
                    ]
                )
            ),
            "Landed_Cost_Per_KG_Reconciled_Rows": int(
                group[
                    "Landed_Cost_Per_KG_Reconciles_Flag"
                ].sum()
            ),
            "Cost_Source": (
                "HISTORICAL_FORWARDER_BROKERAGE"
            ),
            "Simulation_Use_Class": (
                "SUPPORTING_INBOUND_COST_REFERENCE"
            ),
            "Direct_TLC_Use_Flag": False,
            "Double_Counting_Check_Required": True,
        })

        rows.append(row)

    return pd.DataFrame(rows)


def build_inbound_cost_reference(
    df: pd.DataFrame,
) -> pd.DataFrame:

    # Most-specific historical reference.
    specific = aggregate_reference(
        df,
        [
            "Transport_Mode_Normalized",
            "Forwarder_Broker_Normalized",
            "Cargo_Description_Normalized",
        ],
        "MODE_FORWARDER_CARGO",
    )

    # Fallback 1:
    # same transport mode and cargo class,
    # regardless of forwarder/broker.
    mode_cargo = aggregate_reference(
        df,
        [
            "Transport_Mode_Normalized",
            "Cargo_Description_Normalized",
        ],
        "MODE_CARGO",
    )

    # Fallback 2:
    # same transport mode and forwarder,
    # regardless of cargo class.
    mode_forwarder = aggregate_reference(
        df,
        [
            "Transport_Mode_Normalized",
            "Forwarder_Broker_Normalized",
        ],
        "MODE_FORWARDER",
    )

    # Broadest fallback:
    # transport mode only.
    mode = aggregate_reference(
        df,
        [
            "Transport_Mode_Normalized",
        ],
        "MODE",
    )

    reference = pd.concat(
        [
            specific,
            mode_cargo,
            mode_forwarder,
            mode,
        ],
        ignore_index=True,
    )

    level_order = {
        "MODE_FORWARDER_CARGO": 1,
        "MODE_CARGO": 2,
        "MODE_FORWARDER": 3,
        "MODE": 4,
    }

    reference["Fallback_Priority"] = (
        reference["Reference_Level"]
        .map(level_order)
        .astype("Int64")
    )

    reference = reference.sort_values(
        [
            "Fallback_Priority",
            "Transport_Mode",
            "Forwarder_Broker",
            "Cargo_Description",
        ],
        na_position="last",
    ).reset_index(
        drop=True
    )

    return reference


# ============================================================
# SUMMARY
# ============================================================

def build_summary(
    df: pd.DataFrame,
    reference: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    def add(metric, value):
        rows.append({
            "Metric": metric,
            "Value": value,
        })

    add(
        "Historical_Shipment_Rows",
        len(df),
    )

    add(
        "Unique_HAWB_Values",
        df["HAWB"].nunique(
            dropna=True
        ),
    )

    add(
        "Duplicate_HAWB_Rows",
        int(
            df[
                "Duplicate_HAWB_Flag"
            ].sum()
        ),
    )

    add(
        "Reference_Ready_Rows",
        int(
            df[
                "Reference_Ready_Flag"
            ].sum()
        ),
    )

    add(
        "Date_Year_Mismatch_Rows",
        int(
            df[
                "Date_Year_Mismatch_Flag"
            ].sum()
        ),
    )

    add(
        "Date_Month_Mismatch_Rows",
        int(
            df[
                "Date_Month_Mismatch_Flag"
            ].sum()
        ),
    )

    add(
        "Weight_Issue_Rows",
        int(
            df[
                "Weight_Issue_Flag"
            ].sum()
        ),
    )

    add(
        "Package_Qty_Issue_Rows",
        int(
            df[
                "Package_Qty_Issue_Flag"
            ].sum()
        ),
    )

    add(
        "Cost_Data_Issue_Rows",
        int(
            df[
                "Cost_Data_Issue_Flag"
            ].sum()
        ),
    )

    add(
        "Visible_Component_Residual_Rows",
        int(
            (
                df[
                    "Visible_Component_Reconciliation_Status"
                ]
                == "RESIDUAL_PRESENT"
            ).sum()
        ),
    )

    add(
        "Landed_Cost_Per_KG_Reconciled_Rows",
        int(
            df[
                "Landed_Cost_Per_KG_Reconciles_Flag"
            ].sum()
        ),
    )

    add(
        "Air_Rows",
        int(
            (
                df[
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
                df[
                    "Transport_Mode_Normalized"
                ]
                == "SEA"
            ).sum()
        ),
    )

    add(
        "Distinct_Forwarder_Brokers",
        df[
            "Forwarder_Broker_Normalized"
        ].nunique(
            dropna=True
        ),
    )

    add(
        "Distinct_Cargo_Descriptions",
        df[
            "Cargo_Description_Normalized"
        ].nunique(
            dropna=True
        ),
    )

    add(
        "Mode_Forwarder_Cargo_Reference_Rows",
        int(
            (
                reference[
                    "Reference_Level"
                ]
                == "MODE_FORWARDER_CARGO"
            ).sum()
        ),
    )

    add(
        "Total_Reference_Rows_With_Fallbacks",
        len(reference),
    )

    return pd.DataFrame(rows)


# ============================================================
# SAVE
# ============================================================

def save_outputs(
    clean_history: pd.DataFrame,
    reference: pd.DataFrame,
    summary: pd.DataFrame,
):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    history_out = clean_history.copy()

    history_out["Date"] = (
        history_out["Date"]
        .dt.strftime("%Y-%m-%d")
    )

    reference_out = reference.copy()

    for col in [
        "First_Observed_Date",
        "Last_Observed_Date",
    ]:
        reference_out[col] = (
            pd.to_datetime(
                reference_out[col],
                errors="coerce",
            )
            .dt.strftime("%Y-%m-%d")
        )

    history_out.to_csv(
        INBOUND_HISTORY_CLEAN_CSV,
        index=False,
    )

    reference_out.to_csv(
        INBOUND_COST_REFERENCE_CSV,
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
    print("MEDTEK FORWARDER / BROKERAGE PREPARATION")
    print("=" * 72)
    print(f"Input: {workbook}")

    clean_history = load_and_clean(
        workbook
    )

    reference = (
        build_inbound_cost_reference(
            clean_history
        )
    )

    summary = build_summary(
        clean_history,
        reference,
    )

    save_outputs(
        clean_history,
        reference,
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
    print(INBOUND_HISTORY_CLEAN_CSV)
    print(INBOUND_COST_REFERENCE_CSV)
    print(SUMMARY_CSV)

    print()
    print("IMPORTANT")
    print(
        "- The combined workbook is treated as supporting "
        "historical inbound/import logistics-cost evidence."
    )
    print(
        "- Only Master_5Year_Brokerage is read; the yearly "
        "sheets are not concatenated to avoid duplicate shipments."
    )
    print(
        "- Total_Landed_Cost_PHP is preserved from the source. "
        "The visible components do not fully reconstruct that total, "
        "so the difference is retained as "
        "Unitemized_Cost_Residual_PHP."
    )
    print(
        "- Landed_Cost_Per_KG is checked against "
        "Total_Landed_Cost_PHP / Weight_KG."
    )
    print(
        "- Direct_TLC_Use_Flag remains False because the project "
        "must first confirm that these inbound charges are not "
        "already embedded in Product Master landed cost."
    )
    print(
        "- Reference fallback order is: "
        "MODE_FORWARDER_CARGO -> MODE_CARGO -> "
        "MODE_FORWARDER -> MODE."
    )


if __name__ == "__main__":
    main()
