from __future__ import annotations

from pathlib import Path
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
    / "2go"
    / "2Go Rate Calculator - Man Pharma rev 2 as of July 29, 2024.xlsx",
]

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "2go"
)

RATE_REFERENCE_CSV = (
    OUTPUT_DIR
    / "2GO_RATE_REFERENCE.csv"
)

PORT_CLUSTER_MAP_CSV = (
    OUTPUT_DIR
    / "2GO_PORT_CLUSTER_MAP.csv"
)

SUMMARY_CSV = (
    OUTPUT_DIR
    / "2GO_PREPARATION_SUMMARY.csv"
)

WORKBOOK_AS_OF_DATE = "2024-07-29"
PRICING_STANDARD_DATE = "2024-06-06"


# ============================================================
# PROJECT NORMALIZATION
# ============================================================

# These aliases are not taken from the workbook's blank Port Name
# column. They are project-side normalization rules for network
# nodes already used in the MedTek logistics datasets.
PROJECT_LOCATION_ALIASES = {
    "MNL": "MANILA",
    "BCD": "BACOLOD",
    "CEB": "CEBU",
    "ILO": "ILOILO",
    "PPS": "PALAWAN",
    "DGT": "DUMAGUETE",
    "KLO": "KALIBO",
    "TAC": "TACLOBAN",
    "TAG": "TAGBILARAN",
    "BXU": "BUTUAN",
    "CGY": "CDO",
    "DVO": "DAVAO",
    "GES": "GENERAL SANTOS",
    "GSC": "GENERAL SANTOS",
    "ZAM": "ZAMBOANGA",
}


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
        / "2go"
    )

    if folder.exists():
        candidates = sorted(folder.glob("*.xlsx"))
        if candidates:
            return candidates[0]

    raise FileNotFoundError(
        "2GO rate workbook not found.\n"
        "Put the workbook under:\n"
        "data/model_ready/2go/"
    )


def clean_text(value):
    if pd.isna(value):
        return pd.NA

    text = str(value).strip()

    if text in {"", "-", "*", "N/A", "NA"}:
        return pd.NA

    return text


def numeric_value(value):
    if pd.isna(value):
        return np.nan

    if isinstance(value, str):
        text = (
            value
            .replace(",", "")
            .replace("₱", "")
            .strip()
        )

        if text in {"", "-", "*", "N/A", "NA"}:
            return np.nan

        value = text

    return pd.to_numeric(
        value,
        errors="coerce",
    )


def lookup_label_value(
    frame: pd.DataFrame,
    label_col: int,
    value_col: int,
    label: str,
):
    labels = (
        frame.iloc[:, label_col]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    target = label.strip().upper()

    matches = frame.loc[
        labels.eq(target)
    ]

    if matches.empty:
        return np.nan

    return numeric_value(
        matches.iloc[0, value_col]
    )


def broad_region_from_cluster(cluster):
    if pd.isna(cluster):
        return pd.NA

    text = str(cluster).strip().upper()

    if text == "NCR":
        return "NCR"

    if text.startswith("LUZON"):
        return "LUZON"

    if text.startswith("VISAYAS"):
        return "VISAYAS"

    if text.startswith("MINDANAO"):
        return "MINDANAO"

    return pd.NA


# ============================================================
# PORT / CLUSTER MAP
# ============================================================

def build_port_cluster_map(
    workbook: Path,
) -> pd.DataFrame:

    database = pd.read_excel(
        workbook,
        sheet_name="Database",
        header=None,
    )

    # Workbook layout:
    # I = Port Code
    # J = Port Name
    # K = Cluster
    raw = database.iloc[
        1:,
        [8, 9, 10],
    ].copy()

    raw.columns = [
        "Port_Code",
        "Port_Name_Source",
        "Service_Cluster",
    ]

    raw["Port_Code"] = (
        raw["Port_Code"]
        .map(clean_text)
        .astype("string")
        .str.upper()
    )

    raw["Port_Name_Source"] = (
        raw["Port_Name_Source"]
        .map(clean_text)
    )

    raw["Service_Cluster"] = (
        raw["Service_Cluster"]
        .map(clean_text)
    )

    raw = raw[
        raw["Port_Code"].notna()
        & raw["Service_Cluster"].notna()
    ].copy()

    raw["Broad_Region"] = (
        raw["Service_Cluster"]
        .map(broad_region_from_cluster)
    )

    raw["Project_Location_Alias"] = (
        raw["Port_Code"]
        .map(PROJECT_LOCATION_ALIASES)
    )

    raw["Alias_Source"] = np.where(
        raw["Project_Location_Alias"].notna(),
        "PROJECT_NORMALIZATION_RULE",
        pd.NA,
    )

    raw["Rate_Source"] = (
        "2GO_RATE_CALCULATOR_2024"
    )

    raw["Workbook_As_Of_Date"] = (
        WORKBOOK_AS_OF_DATE
    )

    return (
        raw.drop_duplicates(
            subset=["Port_Code"],
            keep="first",
        )
        .sort_values(
            [
                "Broad_Region",
                "Service_Cluster",
                "Port_Code",
            ],
            na_position="last",
        )
        .reset_index(drop=True)
    )


# ============================================================
# LAND / AIR RATE CARD
# ============================================================

def build_land_air_rates(
    workbook: Path,
) -> pd.DataFrame:

    frame = pd.read_excel(
        workbook,
        sheet_name="Land & Air",
        header=None,
    )

    threshold_kg = numeric_value(
        frame.iloc[3, 2]
    )

    # C:G in the workbook.
    group_cols = list(
        range(2, 7)
    )

    valuation_rate = lookup_label_value(
        frame, 8, 9, "Valuation Rate"
    )

    collection_rate = lookup_label_value(
        frame, 8, 9, "Collection Rate"
    )

    perishable_rate = lookup_label_value(
        frame, 8, 9, "Perishable Rate"
    )

    peak_surcharge = lookup_label_value(
        frame, 8, 9, "Peak Surcharge (per kg)"
    )

    bsa_rate = lookup_label_value(
        frame, 8, 9, "BSA Rate"
    )

    vat_rate = lookup_label_value(
        frame, 8, 9, "VAT Rate"
    )

    document_stamp = lookup_label_value(
        frame, 8, 9, "Document Stamp"
    )

    rows = []

    for col in group_cols:
        rate_group = clean_text(
            frame.iloc[6, col]
        )

        if pd.isna(rate_group):
            continue

        first_threshold_rate = numeric_value(
            frame.iloc[7, col]
        )

        excess_rate = numeric_value(
            frame.iloc[8, col]
        )

        rate_ready = (
            pd.notna(first_threshold_rate)
            and first_threshold_rate > 0
            and pd.notna(excess_rate)
            and excess_rate >= 0
        )

        rows.append({
            "Rate_Card": "LAND_AIR_WEIGHT",
            "Applicable_Mode": "AIR_OR_LAND",
            "Service_Cluster": pd.NA,
            "Rate_Group": str(
                rate_group
            ).strip().upper(),
            "Rate_Basis": "WEIGHT_KG",
            "Weight_Threshold_KG": threshold_kg,
            "Base_Rate_First_Threshold_PHP": (
                first_threshold_rate
            ),
            "Excess_Rate_Per_KG_PHP": (
                excess_rate
            ),
            "Rate_Per_1_CBM_PHP": np.nan,
            "Minimum_CBM": np.nan,
            "Minimum_CBM_Rate_PHP": np.nan,
            "Pickup_Fee_PHP": np.nan,
            "Delivery_Fee_PHP": np.nan,
            "Security_Fee_PHP": np.nan,
            "Valuation_Rate": valuation_rate,
            "Collection_Rate": collection_rate,
            "Perishable_Rate": perishable_rate,
            "Peak_Surcharge_Per_KG_PHP": (
                peak_surcharge
            ),
            "BSA_Rate": bsa_rate,
            "Breakbulk_BB001_Rate": np.nan,
            "Breakbulk_BB002_Addon_PHP": np.nan,
            "VAT_Rate": vat_rate,
            "Document_Stamp_PHP": document_stamp,
            "Rate_Ready_Flag": rate_ready,
            "Rate_Source": "2GO_RATE_CALCULATOR_2024",
            "Pricing_Standard_Date": (
                PRICING_STANDARD_DATE
            ),
            "Workbook_As_Of_Date": (
                WORKBOOK_AS_OF_DATE
            ),
            "Simulation_Use_Class": (
                "DOMESTIC_RATE_CARD_FALLBACK"
            ),
            "Historical_Cost_Flag": False,
            "Fallback_Only_Flag": True,
        })

    return pd.DataFrame(rows)


# ============================================================
# SEA LCL RATE CARD
# ============================================================

def build_sea_rates(
    workbook: Path,
) -> pd.DataFrame:

    frame = pd.read_excel(
        workbook,
        sheet_name="Sea",
        header=None,
    )

    pickup_fee = lookup_label_value(
        frame, 13, 14, "Pickup Fee"
    )

    delivery_fee = lookup_label_value(
        frame, 13, 14, "Delivery Fee"
    )

    valuation_rate = lookup_label_value(
        frame, 13, 14, "Valuation Rate"
    )

    security_fee = lookup_label_value(
        frame, 13, 14, "Security Fee"
    )

    breakbulk_1 = lookup_label_value(
        frame, 13, 14, "Breakbulk (BB001)"
    )

    breakbulk_2 = lookup_label_value(
        frame,
        13,
        14,
        "Breakbulk (BB002) - add to BB001",
    )

    vat_rate = lookup_label_value(
        frame, 13, 14, "VAT Rate"
    )

    # C:L in the workbook.
    cluster_cols = list(
        range(2, 12)
    )

    rows = []

    for col in cluster_cols:
        cluster = clean_text(
            frame.iloc[4, col]
        )

        if pd.isna(cluster):
            continue

        one_cbm_rate = numeric_value(
            frame.iloc[5, col]
        )

        min_half_cbm_rate = numeric_value(
            frame.iloc[6, col]
        )

        rate_ready = (
            pd.notna(one_cbm_rate)
            and one_cbm_rate > 0
            and pd.notna(min_half_cbm_rate)
            and min_half_cbm_rate > 0
        )

        rows.append({
            "Rate_Card": "SEA_LCL_CBM",
            "Applicable_Mode": "SEA",
            "Service_Cluster": str(
                cluster
            ).strip(),
            "Rate_Group": pd.NA,
            "Rate_Basis": "CBM",
            "Weight_Threshold_KG": np.nan,
            "Base_Rate_First_Threshold_PHP": np.nan,
            "Excess_Rate_Per_KG_PHP": np.nan,
            "Rate_Per_1_CBM_PHP": one_cbm_rate,
            "Minimum_CBM": 0.5,
            "Minimum_CBM_Rate_PHP": (
                min_half_cbm_rate
            ),
            "Pickup_Fee_PHP": pickup_fee,
            "Delivery_Fee_PHP": delivery_fee,
            "Security_Fee_PHP": security_fee,
            "Valuation_Rate": valuation_rate,
            "Collection_Rate": np.nan,
            "Perishable_Rate": np.nan,
            "Peak_Surcharge_Per_KG_PHP": np.nan,
            "BSA_Rate": np.nan,
            "Breakbulk_BB001_Rate": breakbulk_1,
            "Breakbulk_BB002_Addon_PHP": (
                breakbulk_2
            ),
            "VAT_Rate": vat_rate,
            "Document_Stamp_PHP": np.nan,
            "Rate_Ready_Flag": rate_ready,
            "Rate_Source": "2GO_RATE_CALCULATOR_2024",
            "Pricing_Standard_Date": (
                PRICING_STANDARD_DATE
            ),
            "Workbook_As_Of_Date": (
                WORKBOOK_AS_OF_DATE
            ),
            "Simulation_Use_Class": (
                "DOMESTIC_RATE_CARD_FALLBACK"
            ),
            "Historical_Cost_Flag": False,
            "Fallback_Only_Flag": True,
        })

    return pd.DataFrame(rows)


# ============================================================
# SUMMARY
# ============================================================

def build_summary(
    rates: pd.DataFrame,
    port_map: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    def add(metric, value):
        rows.append({
            "Metric": metric,
            "Value": value,
        })

    add(
        "Port_Cluster_Map_Rows",
        len(port_map),
    )

    add(
        "Distinct_Service_Clusters",
        port_map[
            "Service_Cluster"
        ].nunique(
            dropna=True
        ),
    )

    add(
        "Rate_Reference_Rows",
        len(rates),
    )

    add(
        "Rate_Ready_Rows",
        int(
            rates[
                "Rate_Ready_Flag"
            ].fillna(False).sum()
        ),
    )

    add(
        "Land_Air_Rate_Rows",
        int(
            rates[
                "Rate_Card"
            ].eq(
                "LAND_AIR_WEIGHT"
            ).sum()
        ),
    )

    add(
        "Sea_LCL_Rate_Rows",
        int(
            rates[
                "Rate_Card"
            ].eq(
                "SEA_LCL_CBM"
            ).sum()
        ),
    )

    add(
        "Sea_LCL_Rate_Ready_Rows",
        int(
            (
                rates[
                    "Rate_Card"
                ].eq(
                    "SEA_LCL_CBM"
                )
                & rates[
                    "Rate_Ready_Flag"
                ].fillna(False)
            ).sum()
        ),
    )

    add(
        "Project_Location_Alias_Rows",
        int(
            port_map[
                "Project_Location_Alias"
            ].notna().sum()
        ),
    )

    return pd.DataFrame(rows)


# ============================================================
# MAIN
# ============================================================

def main():
    workbook = find_input_file()

    print("=" * 72)
    print("MEDTEK 2GO RATE REFERENCE PREPARATION")
    print("=" * 72)
    print(f"Input: {workbook}")

    port_map = build_port_cluster_map(
        workbook
    )

    land_air = build_land_air_rates(
        workbook
    )

    sea = build_sea_rates(
        workbook
    )

    rates = pd.concat(
        [
            land_air,
            sea,
        ],
        ignore_index=True,
    )

    summary = build_summary(
        rates,
        port_map,
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    rates.to_csv(
        RATE_REFERENCE_CSV,
        index=False,
    )

    port_map.to_csv(
        PORT_CLUSTER_MAP_CSV,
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
    print(RATE_REFERENCE_CSV)
    print(PORT_CLUSTER_MAP_CSV)
    print(SUMMARY_CSV)

    print()
    print("IMPORTANT")
    print(
        "- 2GO is a supporting rate-card fallback, not historical "
        "shipment cost and not a third logistics scenario."
    )
    print(
        "- Historical Stock Transfer / 3PL cost evidence should be "
        "preferred before 2GO rate-card fallback."
    )
    print(
        "- SEA rates remain cluster-based; the script does not invent "
        "city-specific rates where the workbook provides none."
    )
    print(
        "- LAND/AIR rates remain broad Intra/Luzon/Visayas/Mindanao/OTD "
        "groups; they are not converted into fake route-level rates."
    )
    print(
        "- Blank or '-' rate cells remain NOT READY rather than being "
        "filled with assumptions."
    )
    print(
        "- The workbook's Database Port Name column is mostly blank. "
        "Project_Location_Alias is therefore explicitly labeled as a "
        "project normalization rule, not workbook-supplied data."
    )


if __name__ == "__main__":
    main()
