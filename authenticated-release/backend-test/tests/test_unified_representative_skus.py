import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.unified_selector import (
    select_model_for_sku
)


# ============================================================
# REPRESENTATIVE SKUS
# ============================================================

PRODUCTS = [
    "809-ABB-G3T-001",
    "807-INT-HBS-005",
    "807-INT-DOA-001",
    "809-ABB-EG7-001",
    "500-JAR-PRE-001",
    "500-JAR-REP-001",
    "804-MDX-GLU-001",
    "502-BEC-DH6-001"
]


# ============================================================
# LOAD DATA
# ============================================================

print("\nLoading multi-year sales...")

sales = load_multi_year_sales()

print("Creating weekly product panel...")

panel = create_multi_year_weekly_panel(
    sales
)


# ============================================================
# RUN OFFICIAL UNIFIED SELECTOR
# ============================================================

results = []


for number, product_id in enumerate(
    PRODUCTS,
    start=1
):

    print(
        f"\n{'=' * 100}"
    )

    print(
        f"PRODUCT {number}/{len(PRODUCTS)}: "
        f"{product_id}"
    )

    print(
        "=" * 100
    )


    product_data = (
        panel[
            panel["invoice_item_id"]
            == product_id
        ]
        .sort_values(
            "invoice_date"
        )
    )


    # --------------------------------------------------------
    # PRODUCT NOT FOUND
    # --------------------------------------------------------

    if product_data.empty:

        print(
            "WARNING: Product not found."
        )

        results.append({
            "Product_ID":
                product_id,

            "Forecast_Status":
                "PRODUCT_NOT_FOUND",

            "Unexpected_Failure":
                True,

            "Failure_Reason":
                "Product not found in weekly panel."
        })

        continue


    series = (
        product_data
        .set_index(
            "invoice_date"
        )[
            "weekly_sales_qty"
        ]
    )


    # --------------------------------------------------------
    # RUN SELECTOR
    # --------------------------------------------------------

    try:

        result = select_model_for_sku(
            product_id=product_id,
            series=series
        )


        result[
            "Unexpected_Failure"
        ] = False

        result[
            "Failure_Reason"
        ] = None


        results.append(
            result
        )


        print(
            "Status:",
            result[
                "Forecast_Status"
            ]
        )

        print(
            "History:",
            result[
                "History_Pattern"
            ]
        )

        print(
            "Forecastability:",
            result[
                "Forecastability_Flag"
            ]
        )

        print(
            "Selected Model:",
            result[
                "Selected_Model"
            ]
        )

        print(
            "Selected Configuration:",
            result[
                "Selected_Configuration"
            ]
        )


    except Exception as error:

        print(
            "UNEXPECTED FAILURE:",
            error
        )


        results.append({

            "Product_ID":
                product_id,

            "Forecast_Status":
                "ERROR",

            "Unexpected_Failure":
                True,

            "Failure_Reason":
                str(error)
        })


# ============================================================
# RESULTS DATAFRAME
# ============================================================

results_df = pd.DataFrame(
    results
)


# ============================================================
# MAIN RESULTS
# ============================================================

print(
    "\n\n"
    + "=" * 180
)

print(
    "UNIFIED REPRESENTATIVE SKU RESULTS"
)

print(
    "=" * 180
)


display_columns = [
    "Product_ID",

    "Total_Weeks",
    "Active_Weeks",
    "Active_Rate",

    "History_Pattern",
    "Forecastability_Flag",
    "Forecast_Status",

    "Best_ES_Configuration",

    "Best_SARIMA_Order",
    "Best_SARIMA_Seasonal_Order",

    "Selected_Model",
    "Selected_Configuration",

    "Selected_MAE",
    "Selected_RMSE",
    "Selected_MAPE",
    "Selected_Forecast_Bias",

    "ES_Wins",
    "SARIMA_Wins",

    "Unexpected_Failure"
]


available_columns = [
    column
    for column in display_columns
    if column in results_df.columns
]


print(
    results_df[
        available_columns
    ]
    .to_string(
        index=False
    )
)


# ============================================================
# FORECAST STATUS COUNTS
# ============================================================

print(
    "\n\nFORECAST STATUS COUNTS"
)

print(
    "=" * 80
)

print(
    results_df[
        "Forecast_Status"
    ]
    .value_counts(
        dropna=False
    )
)


# ============================================================
# MODEL COUNTS
# ============================================================

print(
    "\n\nMODEL SELECTION COUNTS"
)

print(
    "=" * 80
)


if "Selected_Model" in results_df.columns:

    print(
        results_df[
            "Selected_Model"
        ]
        .value_counts(
            dropna=False
        )
    )


# ============================================================
# FORECASTABILITY COUNTS
# ============================================================

print(
    "\n\nFORECASTABILITY COUNTS"
)

print(
    "=" * 80
)


if "Forecastability_Flag" in results_df.columns:

    print(
        results_df[
            "Forecastability_Flag"
        ]
        .value_counts(
            dropna=False
        )
    )


# ============================================================
# CAUTION / SPARSE PRODUCTS
# ============================================================

print(
    "\n\nSPARSE OR CAUTION PRODUCTS"
)

print(
    "=" * 120
)


if "Forecastability_Flag" in results_df.columns:

    caution_products = (
        results_df[
            results_df[
                "Forecastability_Flag"
            ]
            .isin([
                "CAUTION",
                "HIGH_CAUTION",
                "NOT_READY"
            ])
        ]
    )


    if caution_products.empty:

        print(
            "None."
        )

    else:

        caution_columns = [
            "Product_ID",
            "Total_Weeks",
            "Active_Weeks",
            "Active_Rate",
            "History_Pattern",
            "Forecastability_Flag",
            "Forecast_Status",
            "Selected_Model"
        ]


        print(
            caution_products[
                caution_columns
            ]
            .to_string(
                index=False
            )
        )


# ============================================================
# FAILURES
# ============================================================

print(
    "\n\nUNEXPECTED FAILURES"
)

print(
    "=" * 120
)


failures = (
    results_df[
        results_df[
            "Unexpected_Failure"
        ]
        ==
        True
    ]
)


if failures.empty:

    print(
        "No unexpected failures."
    )

else:

    print(
        failures[
            [
                "Product_ID",
                "Forecast_Status",
                "Failure_Reason"
            ]
        ]
        .to_string(
            index=False
        )
    )


# ============================================================
# FINAL VALIDATION
# ============================================================

print(
    "\n\n"
    + "=" * 100
)

print(
    "VALIDATION SUMMARY"
)

print(
    "=" * 100
)


print(
    "Representative SKUs:",
    len(PRODUCTS)
)

print(
    "Results produced:",
    len(results_df)
)

print(
    "Unexpected failures:",
    len(failures)
)


ready_count = int(
    (
        results_df[
            "Forecast_Status"
        ]
        ==
        "READY"
    )
    .sum()
)


print(
    "READY:",
    ready_count
)


not_ready_count = int(
    (
        results_df[
            "Forecast_Status"
        ]
        ==
        "NOT_READY"
    )
    .sum()
)


print(
    "NOT_READY:",
    not_ready_count
)


no_valid_count = int(
    (
        results_df[
            "Forecast_Status"
        ]
        ==
        "NO_VALID_MODEL"
    )
    .sum()
)


print(
    "NO_VALID_MODEL:",
    no_valid_count
)


assert (
    len(results_df)
    ==
    len(PRODUCTS)
)


print(
    "\n"
    + "=" * 100
)

print(
    "UNIFIED REPRESENTATIVE SKU TEST COMPLETED"
)

print(
    "=" * 100
)