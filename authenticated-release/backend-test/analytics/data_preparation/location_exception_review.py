"""
MedTek location exception review.

This script does NOT modify Sales data or forecasting results.
It only reviews the exceptions created by customer_location.py.

Outputs
-------
data/outputs/location/LOCATION_EXCEPTION_REVIEW.xlsx
"""

from pathlib import Path
import pandas as pd


BACKEND_DIR = (
    Path(__file__)
    .resolve()
    .parents[2]
)

LOCATION_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "location"
)

CUSTOMER_MASTER = LOCATION_DIR / "CUSTOMER_LOCATION_MASTER.csv"
REGION_SUMMARY = LOCATION_DIR / "REGION_SUMMARY.csv"
PRODUCT_COVERAGE = LOCATION_DIR / "PRODUCT_REGION_COVERAGE.csv"
PRODUCT_SHARES = LOCATION_DIR / "PRODUCT_REGION_SHARES.csv"

OUTPUT_XLSX = LOCATION_DIR / "LOCATION_EXCEPTION_REVIEW.xlsx"


def require_file(path):
    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}\n"
            "Run customer_location.py first."
        )


def main():

    for path in [
        CUSTOMER_MASTER,
        REGION_SUMMARY,
        PRODUCT_COVERAGE,
        PRODUCT_SHARES,
    ]:
        require_file(path)

    customers = pd.read_csv(CUSTOMER_MASTER)
    regions = pd.read_csv(REGION_SUMMARY)
    coverage = pd.read_csv(PRODUCT_COVERAGE)
    shares = pd.read_csv(PRODUCT_SHARES)

    missing_customers = customers[
        customers["Location_Readiness"].eq(
            "REVIEW_MISSING_REGION"
        )
    ].copy()

    interco_customers = customers[
        customers["Location_Readiness"].eq(
            "REVIEW_NON_GEOGRAPHIC_REGION"
        )
    ].copy()

    partial_products = coverage[
        coverage["Region_Mapping_Status"].eq(
            "PARTIAL"
        )
    ].copy()

    no_mapped_products = coverage[
        coverage["Region_Mapping_Status"].eq(
            "NO_MAPPED_REGION"
        )
    ].copy()

    interco_products = shares[
        shares["Customer_Region"].eq(
            "INTERCO"
        )
    ].copy()

    if not interco_products.empty:
        interco_products = interco_products.sort_values(
            "Region_Qty",
            ascending=False
        )

    summary = pd.DataFrame(
        [
            {
                "Check": "Total customers",
                "Count": len(customers),
                "Interpretation": "All unique eligible-sales customers",
            },
            {
                "Check": "Customers missing region",
                "Count": len(missing_customers),
                "Interpretation": "Needs review; do not silently impute",
            },
            {
                "Check": "INTERCO customers",
                "Count": len(interco_customers),
                "Interpretation": (
                    "Non-geographic region; confirm treatment "
                    "before simulation allocation"
                ),
            },
            {
                "Check": "Products with partial region coverage",
                "Count": len(partial_products),
                "Interpretation": (
                    "Some eligible quantity lacks a mapped region"
                ),
            },
            {
                "Check": "Products with no mapped region",
                "Count": len(no_mapped_products),
                "Interpretation": (
                    "Cannot yet create geographic simulation demand"
                ),
            },
            {
                "Check": "Products with INTERCO quantity",
                "Count": interco_products["Product_ID"].nunique()
                if not interco_products.empty else 0,
                "Interpretation": (
                    "Inspect before deciding whether INTERCO stays "
                    "outside customer-region simulation"
                ),
            },
        ]
    )

    with pd.ExcelWriter(
        OUTPUT_XLSX,
        engine="openpyxl"
    ) as writer:

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        regions.to_excel(
            writer,
            sheet_name="Region_Summary",
            index=False
        )

        missing_customers.to_excel(
            writer,
            sheet_name="Missing_Region_Customers",
            index=False
        )

        interco_customers.to_excel(
            writer,
            sheet_name="Interco_Customers",
            index=False
        )

        partial_products.to_excel(
            writer,
            sheet_name="Partial_Products",
            index=False
        )

        no_mapped_products.to_excel(
            writer,
            sheet_name="No_Mapped_Region",
            index=False
        )

        interco_products.to_excel(
            writer,
            sheet_name="Interco_Product_Shares",
            index=False
        )

    print("=" * 80)
    print("MEDTEK LOCATION EXCEPTION REVIEW")
    print("=" * 80)
    print()
    print(summary.to_string(index=False))
    print()
    print("NO-MAPPED-REGION PRODUCTS")
    print("-" * 80)

    if no_mapped_products.empty:
        print("None")
    else:
        print(
            no_mapped_products.to_string(
                index=False
            )
        )

    print()
    print("PARTIAL-REGION PRODUCTS")
    print("-" * 80)

    if partial_products.empty:
        print("None")
    else:
        cols = [
            column
            for column in [
                "Product_ID",
                "Total_Product_Qty",
                "Mapped_Product_Qty",
                "Unmapped_Product_Qty",
                "Region_Mapping_Coverage",
                "Region_Mapping_Status",
            ]
            if column in partial_products.columns
        ]

        print(
            partial_products[
                cols
            ]
            .sort_values(
                "Region_Mapping_Coverage"
            )
            .to_string(
                index=False
            )
        )

    print()
    print("INTERCO CUSTOMERS")
    print("-" * 80)

    if interco_customers.empty:
        print("None")
    else:
        cols = [
            column
            for column in [
                "Customer_ID",
                "Customer_Name",
                "Customer_Region",
                "Territory",
                "Eligible_Sales_Rows",
                "First_Eligible_Sale_Date",
                "Last_Eligible_Sale_Date",
            ]
            if column in interco_customers.columns
        ]

        print(
            interco_customers[
                cols
            ].to_string(
                index=False
            )
        )

    print()
    print("Review workbook saved to:")
    print(OUTPUT_XLSX)
    print()
    print(
        "IMPORTANT: This script is diagnostic only. "
        "It does not remap, exclude, or alter any records."
    )


if __name__ == "__main__":
    main()
