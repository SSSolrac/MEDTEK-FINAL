"""
MedTek Product Master preparation.

Purpose
-------
1. Build a conservative simulation-ready Product Master reference.
2. Classify the 37 Sales SKUs that did not match Product Master.
3. Auto-map ONLY high-confidence code variants.
4. Keep pack-size variants, mixed generic codes, services, and missing
   physical master records explicitly flagged instead of guessing.

Recommended location
--------------------
backend/analytics/data_preparation/product_master_preparation.py

Expected Product Master
-----------------------
Place ProductMaster_MODEL_READY_FINAL.xlsx in one of:
- backend/data/model_ready/product/
- backend/data/model_ready/
- backend/data/
- backend/

Outputs
-------
backend/data/outputs/product/
    PRODUCT_SIMULATION_MASTER.csv
    UNMATCHED_SALES_SKU_CLASSIFICATION.csv
    PRODUCT_PREPARATION_SUMMARY.csv
"""

from pathlib import Path
import pandas as pd
import numpy as np


BACKEND_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = BACKEND_DIR / "data" / "outputs" / "product"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FILE_NAME = "ProductMaster_MODEL_READY_FINAL.xlsx"

SEARCH_PATHS = [
    BACKEND_DIR / "data" / "model_ready" / "product" / FILE_NAME,
    BACKEND_DIR / "data" / "model_ready" / FILE_NAME,
    BACKEND_DIR / "data" / FILE_NAME,
    BACKEND_DIR / FILE_NAME,
]


def find_product_master():
    for path in SEARCH_PATHS:
        if path.exists():
            return path
    raise FileNotFoundError(
        "Could not find ProductMaster_MODEL_READY_FINAL.xlsx.\n"
        "Recommended path:\n"
        f"{BACKEND_DIR / 'data' / 'model_ready' / 'product' / FILE_NAME}"
    )


# ---------------------------------------------------------------------
# Conservative classification of the 37 unmatched Sales SKUs
# ---------------------------------------------------------------------
CLASSIFICATION = [
    # High-confidence code variants: exact/near-exact description + same UOM.
    ("600-BAN-UPS-01A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-BAN-UPS-01",
     "Physical", "AUTO_MAP",
     "Sales description is 650VA - UPS; Product Master contains the same item/UOM without suffix A."),
    ("600-BAN-UPS-02A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-BAN-UPS-02",
     "Physical", "AUTO_MAP",
     "Sales description is 1KVA - UPS; Product Master contains the same item/UOM without suffix A."),
    ("600-BAN-UPS-05A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-BAN-UPS-05",
     "Physical", "AUTO_MAP",
     "Sales description is 1KVA ONLINE INTERACTIVE - UPS; exact master description without suffix A."),
    ("600-BAN-UPS-08A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-BAN-UPS-08",
     "Physical", "AUTO_MAP",
     "Sales description is 6KVA ONLINE INTERACTIVE - UPS; exact master description without suffix A."),
    ("600-JNT-AVR-01A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-JNT-AVR-01",
     "Physical", "AUTO_MAP",
     "Sales description is 1KVA - AVR; exact master description without suffix A."),
    ("600-JNT-AVR-03A", "HIGH_CONFIDENCE_CODE_VARIANT", "600-JNT-AVR-03",
     "Physical", "AUTO_MAP",
     "Sales description is 10KVA - AVR; exact master description without suffix A."),
    ("603-IDE-ROU-001A", "HIGH_CONFIDENCE_CODE_VARIANT", "603-IDE-ROU-001",
     "Physical", "AUTO_MAP",
     "Sales and Product Master both describe NetGear Nighthawk R7000 Router with PC UOM."),
    ("709-ABB-IST-006A", "HIGH_CONFIDENCE_CODE_VARIANT", "709-ABB-IST-006",
     "Physical", "AUTO_MAP",
     "Sales and Product Master have the same INFO HQ Express software pack description and PC UOM."),
    ("802-BEC-DH5-006A", "HIGH_CONFIDENCE_CODE_VARIANT", "802-BEC-DH5-006",
     "Physical", "AUTO_MAP",
     "DxH 500 G-CAL matches DxH 500 Series G-CAL and uses the same BTL UOM."),

    # Service / non-stock / administrative records.
    ("500-JAR-EWA-001", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Comprehensive preventive maintenance service for XL 200; not a normal stocked physical SKU."),
    ("500-JAR-MET-001", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Engineering/job records reference machines, serial numbers, and customer sites rather than a stocked item."),
    ("500-JAR-PRE-002", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Preventive maintenance of microscope; service activity."),
    ("500-JAR-PRO-001", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Engineering/project job records tied to specific machines/sites; no stable physical item identity."),
    ("500-JAR-PRO-002", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Includes programming of reagents fee and machine/site job records; non-stock service."),
    ("500-JAR-SWA-001", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Machine/site swap or engineering job records; not a stable stocked product."),
    ("500-MAN-CON-001", "SERVICE_NON_STOCK", None,
     "Service", "EXCLUDE_PHYSICAL_SIM",
     "Mindray Machines Conversion Program; program/service record."),
    ("500-MED-CAN-001", "ADMINISTRATIVE_NON_STOCK", None,
     "Administrative", "EXCLUDE_PHYSICAL_SIM",
     "Sales description is INVOICE CANCELLATION; administrative record, not logistics inventory."),

    # One code represents multiple physical spare parts. Do not force one master mapping.
    ("500-JAR-INT-001", "GENERIC_MULTI_ITEM_CODE", None,
     "Mixed", "REVIEW_ROW_LEVEL_MAPPING",
     "Same Sales SKU is used for multiple distinct physical parts such as Ph, K, Cl and other electrodes. "
     "A single Product Master mapping would be incorrect."),

    # Potential legacy/pack-size mappings that require confirmation.
    ("603-ASA-MVE-016", "POTENTIAL_LEGACY_CODE", "703-ASA-PRO-001",
     "Physical", "REVIEW_BEFORE_MAP",
     "Exact product description exists in Product Master, but Product ID family and UOM differ (PC vs UNIT)."),
    ("801-MDX-ELE-024", "POTENTIAL_PACK_SIZE_VARIANT", "801-MDX-ELE-019",
     "Physical", "REVIEW_BEFORE_MAP",
     "Level 1 QC description is similar, but Sales specifies 10's; pack-size equivalence is not confirmed."),
    ("801-MDX-ELE-025", "POTENTIAL_PACK_SIZE_VARIANT", "801-MDX-ELE-020",
     "Physical", "REVIEW_BEFORE_MAP",
     "Level 2 QC description is similar, but Sales specifies 10's; pack-size equivalence is not confirmed."),
    ("801-MDX-ELE-026", "POTENTIAL_PACK_SIZE_VARIANT", "801-MDX-ELE-021",
     "Physical", "REVIEW_BEFORE_MAP",
     "Level 3 QC description is similar, but Sales specifies 10's; pack-size equivalence is not confirmed."),
    ("801-URI-UR3-010", "POTENTIAL_PACK_SIZE_VARIANT", "801-URI-UR3-009",
     "Physical", "REVIEW_BEFORE_MAP",
     "Sales is L/N/H 3x3ml while Product Master candidate is L/N/H 6x3ml; these are not assumed equivalent."),

    # Physical transaction SKUs with no safe Product Master equivalent.
    ("502-BEC-AU4-023", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Glucose Drink has no safe Product Master match."),
    ("601-DGN-COA-003", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Merkel Nutring for Syringe - Coag M has no safe master equivalent."),
    ("601-DGN-COA-004", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "L Syringe barrel - Coag M has no safe master equivalent."),
    ("601-ERB-XL2-075", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Assembly CRU Motor for XL 200 is a distinct spare part with no safe master match."),
    ("601-ERB-XL2-079", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "RGT duct fan assembly for XL 200 is a distinct spare part with no safe master match."),
    ("601-ERB-XL2-080", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "XL200 sapphire syringe assembly has no safe master match."),
    ("601-ERB-XL2-081", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "XL200 5V/5A power supply spare part has no safe master match."),
    ("601-ERB-XL2-083", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "XL200 SUNON mini fan assembly is not assumed equal to the different fan assembly in Product Master."),
    ("601-MDX-HE3-005", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "FPGA board for MDX Hemaline 300 is a spare part; do not confuse with 801-MDX-HE3-005 control kit."),
    ("602-BEC-AU4-122", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Feed Plate - AU 480 has no safe master match; same numeric suffix in another product family is unrelated."),
    ("602-BEC-DH5-046", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Shear valve Motor - DXH 560 is not assumed equal to the shear valve assembly."),
    ("603-MIN-VS3-002", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "Main Control Board for Generator - Vetix S300 has no safe master match."),
    ("803-MIN-BC6-004", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "BC-6D Single Pack control has no safe Product Master match."),
    ("803-MIN-BC6-005", "MISSING_PHYSICAL_MASTER_RECORD", None,
     "Physical", "MASTER_RECORD_NEEDED",
     "SC-CAL Plus Calibrator has no safe Product Master match."),
]


def normalize_text(value):
    if pd.isna(value):
        return ""
    return str(value).strip().upper()


def classify_master_item(row):
    text = " | ".join(
        normalize_text(row.get(col))
        for col in [
            "Name_Clean",
            "Categories",
            "Subcategory",
            "TYPE OF GOODS",
            "Business Unit",
            "Business Unit 2026",
            "Regular / Special",
        ]
    )

    administrative_terms = [
        "INVOICE CANCELLATION",
        "CANCELLATION",
    ]
    service_terms = [
        "SERVICE",
        "CALIBRATION",
        "MAINTENANCE",
        "PREVENTIVE",
        "REPAIR",
        "INSTALLATION",
        "DELIVERY CHARGE",
        "PROGRAMMING",
        "CONVERSION PROGRAM",
        "ENGINEERING SERVICES",
        "SOFTWARE UPDATE",
        "TRAINING",
    ]

    if any(term in text for term in administrative_terms):
        return "ADMINISTRATIVE_NON_STOCK", 0, "EXCLUDE_PHYSICAL_SIM"

    if any(term in text for term in service_terms):
        return "SERVICE_NON_STOCK", 0, "EXCLUDE_PHYSICAL_SIM"

    name = normalize_text(row.get("Name_Clean"))
    if not name:
        return "REVIEW_CLASSIFICATION", np.nan, "REVIEW"

    return "PHYSICAL_PRODUCT", 1, "INCLUDE_REFERENCE"


def main():
    product_file = find_product_master()

    print("=" * 88)
    print("MEDTEK PRODUCT MASTER PREPARATION")
    print("=" * 88)
    print(f"Input: {product_file}")
    print()

    master = pd.read_excel(
        product_file,
        sheet_name="PRODUCT_MASTER_MODEL_READY",
    )

    required = [
        "New Product Id",
        "UOM",
        "Name_Clean",
        "Product_UOM_Join_Ready_Flag",
        "Cost_Reference_Ready_Flag",
        "Weight_Issue_Flag",
        "Dimension_Issue_Flag",
    ]
    missing = [c for c in required if c not in master.columns]
    if missing:
        raise ValueError(f"Missing required Product Master columns: {missing}")

    out = master.copy()

    out = out.rename(
        columns={
            "New Product Id": "Product_ID",
            "Name_Clean": "Product_Name",
            "Cost_Reference_Ready_Flag": "Cost_Ready_Flag",
            "Product_UOM_Join_Ready_Flag": "UOM_Join_Ready_Flag",
        }
    )

    item_class = out.apply(classify_master_item, axis=1, result_type="expand")
    item_class.columns = [
        "Item_Type",
        "Physical_Item_Flag",
        "Simulation_Use",
    ]
    out = pd.concat([out, item_class], axis=1)

    out["Weight_Ready_Flag"] = (
        pd.to_numeric(out["Weight_Issue_Flag"], errors="coerce")
        .fillna(1)
        .eq(0)
        .astype(int)
    )

    out["Dimension_Ready_Flag"] = (
        pd.to_numeric(out["Dimension_Issue_Flag"], errors="coerce")
        .fillna(1)
        .eq(0)
        .astype(int)
    )

    # Do NOT treat the source "Volumetric Weight" as final shipping weight.
    # It is retained only as source dimensional-volume information.
    if "Volumetric Weight" in out.columns:
        out = out.rename(
            columns={"Volumetric Weight": "Source_Dimensional_Volume"}
        )

    def readiness(row):
        if row["Simulation_Use"] == "EXCLUDE_PHYSICAL_SIM":
            return "NON_PHYSICAL_NOT_REQUIRED"
        if row["Item_Type"] == "REVIEW_CLASSIFICATION":
            return "REVIEW_ITEM_CLASSIFICATION"
        if int(row["UOM_Join_Ready_Flag"] or 0) != 1:
            return "REVIEW_UOM"
        return "REFERENCE_READY"

    out["Product_Reference_Status"] = out.apply(readiness, axis=1)

    # Put key fields first while preserving all useful original fields afterward.
    first_cols = [
        "Product_ID",
        "UOM",
        "Product_Name",
        "Item_Type",
        "Physical_Item_Flag",
        "Simulation_Use",
        "Product_Reference_Status",
        "UOM_Join_Ready_Flag",
        "Cost_Ready_Flag",
        "Weight_Ready_Flag",
        "Dimension_Ready_Flag",
    ]

    remaining = [c for c in out.columns if c not in first_cols]
    out = out[first_cols + remaining]

    classification = pd.DataFrame(
        CLASSIFICATION,
        columns=[
            "Sales_Product_ID",
            "Classification",
            "Candidate_Canonical_Product_ID",
            "Item_Nature",
            "Recommended_Action",
            "Rationale",
        ],
    )

    counts = (
        classification["Classification"]
        .value_counts()
        .rename_axis("Classification")
        .reset_index(name="Count")
    )

    summary_rows = [
        ("Product Master rows", len(out)),
        ("Unique Product IDs", out["Product_ID"].nunique()),
        ("Product ID + UOM duplicate rows",
         int(out.duplicated(["Product_ID", "UOM"], keep=False).sum())),
        ("Unmatched Sales SKUs classified", len(classification)),
        ("High-confidence auto-map variants",
         int((classification["Recommended_Action"] == "AUTO_MAP").sum())),
        ("Service/admin SKUs excluded from physical simulation",
         int(classification["Recommended_Action"].eq("EXCLUDE_PHYSICAL_SIM").sum())),
        ("Generic multi-item codes requiring row-level review",
         int(classification["Recommended_Action"].eq("REVIEW_ROW_LEVEL_MAPPING").sum())),
        ("Potential legacy/pack variants requiring confirmation",
         int(classification["Recommended_Action"].eq("REVIEW_BEFORE_MAP").sum())),
        ("Missing physical master records",
         int(classification["Recommended_Action"].eq("MASTER_RECORD_NEEDED").sum())),
    ]

    summary = pd.DataFrame(summary_rows, columns=["Metric", "Value"])

    out.to_csv(
        OUTPUT_DIR / "PRODUCT_SIMULATION_MASTER.csv",
        index=False,
    )
    classification.to_csv(
        OUTPUT_DIR / "UNMATCHED_SALES_SKU_CLASSIFICATION.csv",
        index=False,
    )
    summary.to_csv(
        OUTPUT_DIR / "PRODUCT_PREPARATION_SUMMARY.csv",
        index=False,
    )

    print("UNMATCHED SALES SKU CLASSIFICATION")
    print("-" * 88)
    print(counts.to_string(index=False))
    print()

    print("ACTION SUMMARY")
    print("-" * 88)
    print(
        classification["Recommended_Action"]
        .value_counts()
        .rename_axis("Recommended_Action")
        .reset_index(name="Count")
        .to_string(index=False)
    )
    print()

    print("HIGH-CONFIDENCE AUTO-MAPS")
    print("-" * 88)
    auto = classification[
        classification["Recommended_Action"].eq("AUTO_MAP")
    ][
        ["Sales_Product_ID", "Candidate_Canonical_Product_ID"]
    ]
    print(auto.to_string(index=False))
    print()

    print("Outputs saved to:")
    print(OUTPUT_DIR)
    print()
    print("IMPORTANT:")
    print("- No Sales SKU is deleted.")
    print("- Only high-confidence code variants are recommended for automatic mapping.")
    print("- Services/admin records remain outside physical inventory/logistics simulation.")
    print("- Missing or pack-size-sensitive physical items stay flagged for review.")
    print("- Source dimensional volume is NOT treated as final chargeable/volumetric shipping weight.")


if __name__ == "__main__":
    main()
