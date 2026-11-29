import pandas as pd


def prepare_sales_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepare MedTek sales data for forecasting.
    """

    sales = df.copy()

    # Convert invoice date
    sales["invoice_date"] = pd.to_datetime(
        sales["invoice_date"],
        errors="coerce"
    )

    # Ensure quantity is numeric
    sales["invoice_item_quantity_uom_item_base"] = pd.to_numeric(
        sales["invoice_item_quantity_uom_item_base"],
        errors="coerce"
    )

    # Keep only forecast-eligible records
    sales = sales[
        sales["Forecast_Eligible_Flag"] == True
    ].copy()

    # Remove rows unusable for time-series construction
    sales = sales.dropna(
        subset=[
            "invoice_date",
            "invoice_item_id",
            "invoice_item_quantity_uom_item_base"
        ]
    )

    return sales

def create_weekly_sales_series(
    df: pd.DataFrame,
    product_id: str | None = None
) -> pd.DataFrame:
    """
    Create a weekly sales series using base-UOM quantity.

    Week frequency:
    W-SUN = weeks ending Sunday.
    """

    sales = prepare_sales_data(df)

    # Optional single-product filtering
    if product_id is not None:
        sales = sales[
            sales["invoice_item_id"] == product_id
        ].copy()

    weekly = (
        sales
        .set_index("invoice_date")
        .resample("W-SUN")[
            "invoice_item_quantity_uom_item_base"
        ]
        .sum()
        .reset_index()
        .rename(
            columns={
                "invoice_item_quantity_uom_item_base":
                "weekly_sales_qty"
            }
        )
    )

    return weekly

def create_product_weekly_panel(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create a complete weekly sales panel for every eligible product.

    - Uses base-UOM sales quantity
    - Adds zero-sales weeks
    - Removes the partial first and last weeks of the 2025 dataset
    """

    sales = prepare_sales_data(df)

    # Aggregate by product and week
    weekly = (
        sales
        .groupby(
            [
                "invoice_item_id",
                pd.Grouper(
                    key="invoice_date",
                    freq="W-SUN"
                )
            ]
        )["invoice_item_quantity_uom_item_base"]
        .sum()
        .reset_index()
        .rename(
            columns={
                "invoice_item_quantity_uom_item_base":
                "weekly_sales_qty"
            }
        )
    )

    # Only complete weeks for the 2025 dataset
    first_full_week = pd.Timestamp("2025-01-12")
    last_full_week = pd.Timestamp("2025-12-28")

    weekly = weekly[
        weekly["invoice_date"].between(
            first_full_week,
            last_full_week
        )
    ].copy()

    # Complete weekly calendar
    full_weeks = pd.date_range(
        start=first_full_week,
        end=last_full_week,
        freq="W-SUN"
    )

    products = weekly["invoice_item_id"].unique()

    complete_index = pd.MultiIndex.from_product(
        [products, full_weeks],
        names=[
            "invoice_item_id",
            "invoice_date"
        ]
    )

    weekly = (
        weekly
        .set_index(
            ["invoice_item_id", "invoice_date"]
        )
        .reindex(
            complete_index,
            fill_value=0
        )
        .reset_index()
    )

    return weekly

def create_product_history_summary(
    weekly_panel: pd.DataFrame
) -> pd.DataFrame:
    """
    Summarize forecasting history available for each product.
    """

    summary = (
        weekly_panel
        .groupby("invoice_item_id")
        .agg(
            Total_Weeks=(
                "weekly_sales_qty",
                "size"
            ),
            Active_Weeks=(
                "weekly_sales_qty",
                lambda x: (x > 0).sum()
            ),
            Zero_Sales_Weeks=(
                "weekly_sales_qty",
                lambda x: (x == 0).sum()
            ),
            Total_Sales_Qty=(
                "weekly_sales_qty",
                "sum"
            ),
            Mean_Weekly_Sales=(
                "weekly_sales_qty",
                "mean"
            )
        )
        .reset_index()
    )

    summary["Active_Week_Rate"] = (
        summary["Active_Weeks"] /
        summary["Total_Weeks"]
    )

    return summary

def classify_product_history(
    summary: pd.DataFrame
) -> pd.DataFrame:
    """
    Classify products according to the amount of usable
    weekly sales history available.

    Development/diagnostic classification only.
    """

    result = summary.copy()

    def classify(active_weeks):
        if active_weeks >= 40:
            return "DENSE"
        elif active_weeks >= 26:
            return "MODERATE"
        elif active_weeks >= 10:
            return "INTERMITTENT"
        else:
            return "VERY_SPARSE"

    result["History_Class"] = (
        result["Active_Weeks"].apply(classify)
    )

    return result

def create_multi_year_weekly_panel(
    df: pd.DataFrame
) -> pd.DataFrame:
    """
    Create a multi-year weekly product sales panel.

    Rules:
    - Forecast-eligible records only
    - Uses base-UOM quantity
    - Uses W-SUN weekly frequency
    - Excludes partial boundary weeks
    - Adds zero-sales weeks only AFTER a product
      first appears in the usable history
    """

    sales = prepare_sales_data(df)

    # Keep only the complete global weekly window
    first_full_week = pd.Timestamp("2021-01-10")
    last_full_week = pd.Timestamp("2025-12-28")

    # Aggregate transactions to product-week
    weekly = (
        sales
        .groupby(
            [
                "invoice_item_id",
                pd.Grouper(
                    key="invoice_date",
                    freq="W-SUN"
                )
            ]
        )[
            "invoice_item_quantity_uom_item_base"
        ]
        .sum()
        .reset_index()
        .rename(
            columns={
                "invoice_item_quantity_uom_item_base":
                "weekly_sales_qty"
            }
        )
    )

    # Remove partial weeks outside usable calendar
    weekly = weekly[
        weekly["invoice_date"].between(
            first_full_week,
            last_full_week
        )
    ].copy()

    completed_products = []

    for product_id, product_data in weekly.groupby(
        "invoice_item_id"
    ):

        product_data = (
            product_data
            .sort_values("invoice_date")
            .copy()
        )

        # Do not invent zeros before the first
        # observed usable sales week.
        product_start = product_data[
            "invoice_date"
        ].min()

        product_calendar = pd.date_range(
            start=product_start,
            end=last_full_week,
            freq="W-SUN"
        )

        product_series = (
            product_data
            .set_index("invoice_date")[
                "weekly_sales_qty"
            ]
            .reindex(
                product_calendar,
                fill_value=0
            )
            .rename("weekly_sales_qty")
            .reset_index()
            .rename(
                columns={
                    "index": "invoice_date"
                }
            )
        )

        product_series[
            "invoice_item_id"
        ] = product_id

        completed_products.append(
            product_series
        )

    panel = pd.concat(
        completed_products,
        ignore_index=True
    )

    return panel[
        [
            "invoice_item_id",
            "invoice_date",
            "weekly_sales_qty"
        ]
    ]