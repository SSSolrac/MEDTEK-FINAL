"""
MedTek customer / region preparation.

Purpose
-------
Build the location layer needed for:
1. customer-region reference,
2. regional sales summaries,
3. product-region weekly history,
4. product-region share diagnostics for the later forecast-to-simulation interface.

Important methodological rules
------------------------------
- Uses the existing 2021-2025 Sales loader so this pipeline stays aligned
  with the forecasting backend.
- Uses finalCustID as the preferred customer identifier, with customer_id
  only as a fallback.
- Uses region_(sales) as the customer/service-region field.
- DOES NOT treat Location_Code as the customer's geographic location.
  Location_Code is retained only as a historical fulfillment/location reference.
- Does not silently impute missing or conflicting regions.
- INTERCO is preserved and flagged for review because it is not a normal
  geographic customer region.
- Uses Forecast_Eligible_Flag so the location layer follows the same
  eligible-sales logic used by forecasting.
"""

from pathlib import Path

import pandas as pd

from app.data_loader import load_multi_year_sales


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = (
    Path(__file__)
    .resolve()
    .parents[2]
)

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "location"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


CUSTOMER_MASTER_CSV = (
    OUTPUT_DIR
    / "CUSTOMER_LOCATION_MASTER.csv"
)

CUSTOMER_CONFLICTS_CSV = (
    OUTPUT_DIR
    / "CUSTOMER_LOCATION_CONFLICTS.csv"
)

REGION_SUMMARY_CSV = (
    OUTPUT_DIR
    / "REGION_SUMMARY.csv"
)

PRODUCT_REGION_WEEKLY_CSV = (
    OUTPUT_DIR
    / "PRODUCT_REGION_WEEKLY_HISTORY.csv"
)

PRODUCT_REGION_SHARES_CSV = (
    OUTPUT_DIR
    / "PRODUCT_REGION_SHARES.csv"
)

PRODUCT_REGION_COVERAGE_CSV = (
    OUTPUT_DIR
    / "PRODUCT_REGION_COVERAGE.csv"
)


# ============================================================
# EXPECTED SALES COLUMNS
# ============================================================

REQUIRED_COLUMNS = [
    "invoice_date",
    "customer_id",
    "finalCustID",
    "customer_name",
    "invoice_item_id",
    "invoice_item_quantity_uom_item_base",
    "Location_Code",
    "territory_(sales_new)",
    "region_(sales)",
    "Forecast_Eligible_Flag",
]


# ============================================================
# HELPERS
# ============================================================

def normalize_text(series):
    """
    Trim text, collapse repeated whitespace, and convert blank-like
    values to pandas NA.
    """

    output = (
        series
        .astype("string")
        .str.strip()
        .str.replace(
            r"\s+",
            " ",
            regex=True
        )
    )

    output = output.replace(
        {
            "": pd.NA,
            "nan": pd.NA,
            "None": pd.NA,
            "<NA>": pd.NA,
        }
    )

    return output


def normalize_upper_text(series):
    """
    Same as normalize_text, then uppercase.
    """

    output = normalize_text(
        series
    )

    return output.str.upper()


def forecast_eligible_mask(series):
    """
    Accept common boolean representations.
    """

    normalized = (
        series
        .astype("string")
        .str.strip()
        .str.upper()
    )

    return normalized.isin(
        {
            "TRUE",
            "1",
            "1.0",
            "YES",
            "Y",
        }
    )


def unique_values(series):
    """
    Return sorted unique non-null string values.
    """

    values = (
        series
        .dropna()
        .astype(str)
        .str.strip()
    )

    values = values[
        values.ne("")
    ]

    return sorted(
        values.unique().tolist()
    )


def join_unique_values(series):
    """
    Pipe-separated representation of unique values.
    """

    values = unique_values(
        series
    )

    if not values:
        return pd.NA

    return " | ".join(
        values
    )


def dominant_value(group, column):
    """
    Select the most frequently observed non-null value.

    Tie rule:
    use the value appearing in the most recent invoice record.

    This value is only a representative field. Conflicts remain
    explicitly flagged elsewhere.
    """

    valid = group[
        group[column].notna()
    ].copy()

    if valid.empty:
        return pd.NA

    counts = (
        valid[column]
        .value_counts()
    )

    max_count = counts.max()

    winners = set(
        counts[
            counts.eq(max_count)
        ].index.tolist()
    )

    if len(winners) == 1:
        return next(
            iter(winners)
        )

    tied = (
        valid[
            valid[column].isin(
                winners
            )
        ]
        .sort_values(
            "invoice_date"
        )
    )

    return tied.iloc[-1][
        column
    ]


def region_status(values):
    """
    Classify customer-region consistency.
    """

    count = len(
        values
    )

    if count == 0:
        return "MISSING_REGION"

    if count == 1:
        return "OK"

    return "REGION_CONFLICT"


def location_readiness(
    region_status_value,
    selected_region
):
    """
    Diagnostic flag for later simulation preparation.
    It does not silently exclude any records.
    """

    if region_status_value == "MISSING_REGION":
        return "REVIEW_MISSING_REGION"

    if region_status_value == "REGION_CONFLICT":
        return "REVIEW_REGION_CONFLICT"

    if (
        pd.notna(selected_region)
        and
        str(selected_region).upper() == "INTERCO"
    ):
        return "REVIEW_NON_GEOGRAPHIC_REGION"

    return "READY"


# ============================================================
# PREPARE SALES BASE
# ============================================================

def prepare_location_sales_base(
    sales=None
):
    """
    Load and standardize the sales fields needed for the
    customer/location and product-region layers.
    """

    if sales is None:
        sales = (
            load_multi_year_sales()
        )

    sales = sales.copy()

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in sales.columns
    ]

    if missing_columns:
        raise ValueError(
            "Sales data is missing required columns: "
            + ", ".join(
                missing_columns
            )
        )

    # --------------------------------------------------------
    # Keep only forecasting-eligible fulfilled sales.
    # --------------------------------------------------------

    eligible = forecast_eligible_mask(
        sales[
            "Forecast_Eligible_Flag"
        ]
    )

    sales = (
        sales[
            eligible
        ]
        .copy()
    )

    # --------------------------------------------------------
    # Dates
    # --------------------------------------------------------

    sales[
        "invoice_date"
    ] = pd.to_datetime(
        sales[
            "invoice_date"
        ],
        errors="coerce"
    )

    if sales[
        "invoice_date"
    ].isna().any():

        bad_date_rows = int(
            sales[
                "invoice_date"
            ]
            .isna()
            .sum()
        )

        raise ValueError(
            f"{bad_date_rows} eligible sales rows "
            "contain invalid invoice_date values."
        )

    # --------------------------------------------------------
    # Customer identifiers
    # --------------------------------------------------------

    sales[
        "finalCustID"
    ] = normalize_text(
        sales[
            "finalCustID"
        ]
    )

    sales[
        "customer_id"
    ] = normalize_text(
        sales[
            "customer_id"
        ]
    )

    sales[
        "Customer_ID"
    ] = (
        sales[
            "finalCustID"
        ]
        .fillna(
            sales[
                "customer_id"
            ]
        )
    )

    sales[
        "customer_name"
    ] = normalize_text(
        sales[
            "customer_name"
        ]
    )

    # --------------------------------------------------------
    # Geographic / location fields
    # --------------------------------------------------------

    sales[
        "Customer_Region"
    ] = normalize_upper_text(
        sales[
            "region_(sales)"
        ]
    )

    sales[
        "Territory"
    ] = normalize_upper_text(
        sales[
            "territory_(sales_new)"
        ]
    )

    sales[
        "Historical_Location_Code"
    ] = normalize_upper_text(
        sales[
            "Location_Code"
        ]
    )

    # --------------------------------------------------------
    # Product / quantity
    # --------------------------------------------------------

    sales[
        "Product_ID"
    ] = normalize_text(
        sales[
            "invoice_item_id"
        ]
    )

    sales[
        "Eligible_Qty"
    ] = pd.to_numeric(
        sales[
            "invoice_item_quantity_uom_item_base"
        ],
        errors="coerce"
    )

    if sales[
        "Eligible_Qty"
    ].isna().any():

        bad_qty_rows = int(
            sales[
                "Eligible_Qty"
            ]
            .isna()
            .sum()
        )

        raise ValueError(
            f"{bad_qty_rows} eligible sales rows "
            "contain invalid base quantities."
        )

    if (
        sales[
            "Eligible_Qty"
        ] < 0
    ).any():

        bad_qty_rows = int(
            (
                sales[
                    "Eligible_Qty"
                ] < 0
            )
            .sum()
        )

        raise ValueError(
            f"{bad_qty_rows} eligible sales rows "
            "contain negative base quantities."
        )

    return sales


# ============================================================
# CUSTOMER LOCATION MASTER
# ============================================================

def build_customer_location_master(
    sales
):
    """
    One row per Customer_ID.

    Region conflicts are retained and flagged instead of being
    silently overwritten.
    """

    valid_customers = (
        sales[
            sales[
                "Customer_ID"
            ].notna()
        ]
        .copy()
    )

    rows = []

    for (
        customer_id,
        group
    ) in valid_customers.groupby(
        "Customer_ID",
        sort=True
    ):

        region_values = unique_values(
            group[
                "Customer_Region"
            ]
        )

        territory_values = unique_values(
            group[
                "Territory"
            ]
        )

        location_values = unique_values(
            group[
                "Historical_Location_Code"
            ]
        )

        name_values = unique_values(
            group[
                "customer_name"
            ]
        )

        status = region_status(
            region_values
        )

        selected_region = dominant_value(
            group,
            "Customer_Region"
        )

        selected_territory = dominant_value(
            group,
            "Territory"
        )

        selected_location = dominant_value(
            group,
            "Historical_Location_Code"
        )

        selected_name = dominant_value(
            group,
            "customer_name"
        )

        rows.append(
            {
                "Customer_ID":
                    customer_id,

                "Customer_Name":
                    selected_name,

                "Customer_Region":
                    selected_region,

                "Territory":
                    selected_territory,

                # Historical internal fulfillment / location
                # reference only. Do not treat this as customer
                # geography.
                "Primary_Historical_Location_Code":
                    selected_location,

                "Region_Status":
                    status,

                "Location_Readiness":
                    location_readiness(
                        status,
                        selected_region
                    ),

                "Region_Value_Count":
                    len(
                        region_values
                    ),

                "Region_Options":
                    (
                        " | ".join(
                            region_values
                        )
                        if region_values
                        else pd.NA
                    ),

                "Territory_Value_Count":
                    len(
                        territory_values
                    ),

                "Territory_Options":
                    (
                        " | ".join(
                            territory_values
                        )
                        if territory_values
                        else pd.NA
                    ),

                "Location_Code_Count":
                    len(
                        location_values
                    ),

                "Historical_Location_Codes":
                    (
                        " | ".join(
                            location_values
                        )
                        if location_values
                        else pd.NA
                    ),

                "Customer_Name_Variant_Count":
                    len(
                        name_values
                    ),

                "Customer_Name_Options":
                    (
                        " | ".join(
                            name_values
                        )
                        if name_values
                        else pd.NA
                    ),

                "Eligible_Sales_Rows":
                    int(
                        len(
                            group
                        )
                    ),

                "First_Eligible_Sale_Date":
                    group[
                        "invoice_date"
                    ].min(),

                "Last_Eligible_Sale_Date":
                    group[
                        "invoice_date"
                    ].max(),
            }
        )

    master = pd.DataFrame(
        rows
    )

    if not master.empty:

        master = (
            master
            .sort_values(
                [
                    "Customer_Region",
                    "Customer_ID",
                ],
                na_position="last"
            )
            .reset_index(
                drop=True
            )
        )

    return master


# ============================================================
# REGION SUMMARY
# ============================================================

def build_region_summary(
    sales
):
    """
    Descriptive region-level coverage table.
    Missing regions are explicitly represented.
    """

    work = sales.copy()

    work[
        "Region_For_Summary"
    ] = (
        work[
            "Customer_Region"
        ]
        .fillna(
            "<MISSING>"
        )
    )

    summary = (
        work
        .groupby(
            "Region_For_Summary",
            dropna=False
        )
        .agg(
            Eligible_Sales_Rows=(
                "Product_ID",
                "size"
            ),
            Unique_Customers=(
                "Customer_ID",
                "nunique"
            ),
            Unique_Products=(
                "Product_ID",
                "nunique"
            ),
            Eligible_Qty=(
                "Eligible_Qty",
                "sum"
            ),
        )
        .reset_index()
        .rename(
            columns={
                "Region_For_Summary":
                    "Customer_Region"
            }
        )
    )

    summary[
        "Is_Geographic_Region"
    ] = (
        ~summary[
            "Customer_Region"
        ]
        .isin(
            [
                "<MISSING>",
                "INTERCO",
            ]
        )
    )

    total_rows = (
        summary[
            "Eligible_Sales_Rows"
        ]
        .sum()
    )

    total_qty = (
        summary[
            "Eligible_Qty"
        ]
        .sum()
    )

    summary[
        "Row_Share"
    ] = (
        summary[
            "Eligible_Sales_Rows"
        ]
        /
        total_rows
        if total_rows > 0
        else 0.0
    )

    summary[
        "Quantity_Share"
    ] = (
        summary[
            "Eligible_Qty"
        ]
        /
        total_qty
        if total_qty > 0
        else 0.0
    )

    return (
        summary
        .sort_values(
            "Eligible_Qty",
            ascending=False
        )
        .reset_index(
            drop=True
        )
    )


# ============================================================
# PRODUCT-REGION WEEKLY HISTORY
# ============================================================

def build_product_region_weekly_history(
    sales
):
    """
    Weekly product-region history using the same base quantity
    concept as forecasting.

    Missing regions are kept as <MISSING> so that regional
    coverage loss is visible rather than silently discarded.
    """

    work = sales.copy()

    work[
        "Customer_Region"
    ] = (
        work[
            "Customer_Region"
        ]
        .fillna(
            "<MISSING>"
        )
    )

    work[
        "Week"
    ] = (
        work[
            "invoice_date"
        ]
        .dt.to_period(
            "W-SUN"
        )
        .dt.end_time
        .dt.normalize()
    )

    weekly = (
        work
        .groupby(
            [
                "Product_ID",
                "Customer_Region",
                "Week",
            ],
            dropna=False
        )[
            "Eligible_Qty"
        ]
        .sum()
        .reset_index()
        .rename(
            columns={
                "Eligible_Qty":
                    "Historical_Sales_Qty"
            }
        )
        .sort_values(
            [
                "Product_ID",
                "Customer_Region",
                "Week",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    return weekly


# ============================================================
# PRODUCT-REGION SHARES / COVERAGE
# ============================================================

def build_product_region_shares(
    sales
):
    """
    Build product-region share diagnostics.

    Observed_Regional_Share:
        region quantity / total eligible product quantity.
        This may sum to less than 1 across mapped regions if
        history contains missing region records.

    Mapped_Regional_Share:
        region quantity / quantity with a mapped region.
        This sums to 1 across mapped regions for each product,
        but should only be used later if the allocation method
        is formally approved.

    No future forecast is allocated in this step.
    """

    work = sales.copy()

    total_by_product = (
        work
        .groupby(
            "Product_ID",
            dropna=False
        )[
            "Eligible_Qty"
        ]
        .sum()
        .rename(
            "Total_Product_Qty"
        )
    )

    mapped = (
        work[
            work[
                "Customer_Region"
            ].notna()
        ]
        .copy()
    )

    mapped_by_product = (
        mapped
        .groupby(
            "Product_ID",
            dropna=False
        )[
            "Eligible_Qty"
        ]
        .sum()
        .rename(
            "Mapped_Product_Qty"
        )
    )

    region_qty = (
        mapped
        .groupby(
            [
                "Product_ID",
                "Customer_Region",
            ],
            dropna=False
        )[
            "Eligible_Qty"
        ]
        .sum()
        .rename(
            "Region_Qty"
        )
        .reset_index()
    )

    shares = (
        region_qty
        .merge(
            total_by_product,
            on="Product_ID",
            how="left"
        )
        .merge(
            mapped_by_product,
            on="Product_ID",
            how="left"
        )
    )

    shares[
        "Observed_Regional_Share"
    ] = (
        shares[
            "Region_Qty"
        ]
        /
        shares[
            "Total_Product_Qty"
        ]
    )

    shares[
        "Mapped_Regional_Share"
    ] = (
        shares[
            "Region_Qty"
        ]
        /
        shares[
            "Mapped_Product_Qty"
        ]
    )

    shares[
        "Is_Geographic_Region"
    ] = (
        shares[
            "Customer_Region"
        ]
        .ne(
            "INTERCO"
        )
    )

    shares = (
        shares
        .sort_values(
            [
                "Product_ID",
                "Region_Qty",
            ],
            ascending=[
                True,
                False,
            ]
        )
        .reset_index(
            drop=True
        )
    )

    # --------------------------------------------------------
    # Product-level region coverage diagnostic
    # --------------------------------------------------------

    coverage = (
        total_by_product
        .to_frame()
        .join(
            mapped_by_product,
            how="left"
        )
        .fillna(
            {
                "Mapped_Product_Qty":
                    0.0
            }
        )
        .reset_index()
    )

    coverage[
        "Unmapped_Product_Qty"
    ] = (
        coverage[
            "Total_Product_Qty"
        ]
        -
        coverage[
            "Mapped_Product_Qty"
        ]
    )

    coverage[
        "Region_Mapping_Coverage"
    ] = (
        coverage[
            "Mapped_Product_Qty"
        ]
        /
        coverage[
            "Total_Product_Qty"
        ]
    )

    coverage[
        "Region_Mapping_Status"
    ] = "COMPLETE"

    coverage.loc[
        coverage[
            "Region_Mapping_Coverage"
        ]
        .lt(
            1.0
        ),
        "Region_Mapping_Status"
    ] = "PARTIAL"

    coverage.loc[
        coverage[
            "Mapped_Product_Qty"
        ]
        .eq(
            0.0
        ),
        "Region_Mapping_Status"
    ] = "NO_MAPPED_REGION"

    return (
        shares,
        coverage
    )


# ============================================================
# MAIN PIPELINE
# ============================================================

def run_customer_location_preparation():
    """
    Run the complete customer / location preparation stage.
    """

    print(
        "=" * 80
    )

    print(
        "MEDTEK CUSTOMER / REGION PREPARATION"
    )

    print(
        "=" * 80
    )

    print(
        "Loading 2021-2025 sales data..."
    )

    sales = (
        prepare_location_sales_base()
    )

    print(
        f"Eligible sales rows: {len(sales):,}"
    )

    print(
        "Building customer-location master..."
    )

    customer_master = (
        build_customer_location_master(
            sales
        )
    )

    customer_master.to_csv(
        CUSTOMER_MASTER_CSV,
        index=False
    )

    conflicts = (
        customer_master[
            customer_master[
                "Region_Status"
            ]
            .ne(
                "OK"
            )
        ]
        .copy()
    )

    conflicts.to_csv(
        CUSTOMER_CONFLICTS_CSV,
        index=False
    )

    print(
        "Building region summary..."
    )

    region_summary = (
        build_region_summary(
            sales
        )
    )

    region_summary.to_csv(
        REGION_SUMMARY_CSV,
        index=False
    )

    print(
        "Building product-region weekly history..."
    )

    weekly = (
        build_product_region_weekly_history(
            sales
        )
    )

    weekly.to_csv(
        PRODUCT_REGION_WEEKLY_CSV,
        index=False
    )

    print(
        "Building product-region share diagnostics..."
    )

    (
        product_region_shares,
        product_region_coverage,
    ) = build_product_region_shares(
        sales
    )

    product_region_shares.to_csv(
        PRODUCT_REGION_SHARES_CSV,
        index=False
    )

    product_region_coverage.to_csv(
        PRODUCT_REGION_COVERAGE_CSV,
        index=False
    )

    # --------------------------------------------------------
    # Console validation summary
    # --------------------------------------------------------

    print()
    print(
        "CUSTOMER LOCATION SUMMARY"
    )
    print(
        "-" * 80
    )

    print(
        f"Unique customers: {len(customer_master):,}"
    )

    print(
        "Customer region status:"
    )

    print(
        customer_master[
            "Region_Status"
        ]
        .value_counts(
            dropna=False
        )
        .to_string()
    )

    print()
    print(
        "Location readiness:"
    )

    print(
        customer_master[
            "Location_Readiness"
        ]
        .value_counts(
            dropna=False
        )
        .to_string()
    )

    print()
    print(
        "REGION SUMMARY"
    )
    print(
        "-" * 80
    )

    print(
        region_summary.to_string(
            index=False
        )
    )

    print()
    print(
        "PRODUCT REGION COVERAGE"
    )
    print(
        "-" * 80
    )

    print(
        product_region_coverage[
            "Region_Mapping_Status"
        ]
        .value_counts(
            dropna=False
        )
        .to_string()
    )

    print()
    print(
        "Outputs saved to:"
    )

    print(
        OUTPUT_DIR
    )

    print()
    print(
        "IMPORTANT:"
    )

    print(
        "- Customer_Region is the geographic/service-region field."
    )

    print(
        "- Location_Code is retained only as a historical "
        "fulfillment/location reference."
    )

    print(
        "- INTERCO and missing/conflicting regions are flagged "
        "for review rather than silently remapped."
    )

    print(
        "- PRODUCT_REGION_SHARES.csv is diagnostic only at this stage. "
        "Do not allocate final forecasts by share until that interface "
        "rule is formally locked."
    )

    return {
        "sales":
            sales,
        "customer_master":
            customer_master,
        "customer_conflicts":
            conflicts,
        "region_summary":
            region_summary,
        "product_region_weekly":
            weekly,
        "product_region_shares":
            product_region_shares,
        "product_region_coverage":
            product_region_coverage,
    }


if __name__ == "__main__":

    run_customer_location_preparation()
