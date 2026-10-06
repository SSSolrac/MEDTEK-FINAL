import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.backtesting import (
    backtest_exponential_smoothing,
    backtest_sarima,
    pool_backtest_predictions
)


# ============================================================
# REPRESENTATIVE PRODUCTS
# ============================================================

PRODUCTS = [
    "809-ABB-G3T-001",   # already validated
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

sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)


all_results = []


print("\nREPRESENTATIVE MULTI-PRODUCT TEST")
print("=" * 100)


# ============================================================
# TEST EACH PRODUCT
# ============================================================

for product_id in PRODUCTS:

    print(
        f"\nTesting product: {product_id}"
    )

    product_data = (
        panel[
            panel["invoice_item_id"]
            == product_id
        ]
        .sort_values("invoice_date")
    )

    if product_data.empty:

        print(
            "Product not found. Skipping."
        )

        continue


    series = (
        product_data
        .set_index("invoice_date")[
            "weekly_sales_qty"
        ]
        .asfreq("W-SUN")
    )


    # --------------------------------------------------------
    # HISTORY INFORMATION
    # --------------------------------------------------------

    total_weeks = len(series)

    active_weeks = int(
        (series > 0).sum()
    )

    zero_weeks = int(
        (series == 0).sum()
    )

    active_rate = (
        active_weeks /
        total_weeks
        if total_weeks > 0
        else 0
    )


    print(
        "Total weeks:",
        total_weeks
    )

    print(
        "Active weeks:",
        active_weeks
    )

    print(
        "Active rate:",
        round(
            active_rate,
            4
        )
    )


    # --------------------------------------------------------
    # MINIMUM HISTORY CHECK
    # --------------------------------------------------------

    if total_weeks < 117:

        print(
            "Insufficient history for current "
            "104-week + 13-week backtest."
        )

        all_results.append({
            "Product_ID": product_id,

            "Total_Weeks": total_weeks,

            "Active_Weeks": active_weeks,

            "Zero_Weeks": zero_weeks,

            "Active_Rate": active_rate,

            "Selected_Model": (
                "INSUFFICIENT_HISTORY"
            )
        })

        continue


    # ========================================================
    # EXPONENTIAL SMOOTHING
    # ========================================================

    try:

        es_results, es_predictions = (
            backtest_exponential_smoothing(
                series=series,

                trend="add",

                damped_trend=False,

                seasonal_periods=52,

                initial_train_weeks=104,

                horizon=13,

                step=13
            )
        )


        es_summary = (
            pool_backtest_predictions(
                es_predictions,
                "ES Additive Trend"
            )
        )

    except Exception as error:

        print(
            "ES failed:",
            error
        )

        es_summary = None


    # ========================================================
    # SARIMA
    # ========================================================

    try:

        sarima_results, sarima_predictions = (
            backtest_sarima(
                series=series,

                order=(
                    2,
                    0,
                    2
                ),

                seasonal_order=(
                    0,
                    1,
                    0,
                    52
                ),

                initial_train_weeks=104,

                horizon=13,

                step=13
            )
        )


        sarima_summary = (
            pool_backtest_predictions(
                sarima_predictions,

                "SARIMA(2,0,2)(0,1,0,52)"
            )
        )

    except Exception as error:

        print(
            "SARIMA failed:",
            error
        )

        sarima_summary = None


    # ========================================================
    # MODEL COMPARISON
    # ========================================================

    if (
        es_summary is None
        and
        sarima_summary is None
    ):

        selected_model = (
            "NO_VALID_MODEL"
        )

    elif es_summary is None:

        selected_model = (
            "SARIMA"
        )

    elif sarima_summary is None:

        selected_model = (
            "EXPONENTIAL_SMOOTHING"
        )

    else:

        # Primary comparison:
        # pooled RMSE
        #
        # MAE, MAPE and Bias are also
        # retained as supporting metrics.

        if (
            sarima_summary["RMSE"]
            <
            es_summary["RMSE"]
        ):

            selected_model = (
                "SARIMA"
            )

        else:

            selected_model = (
                "EXPONENTIAL_SMOOTHING"
            )


    # ========================================================
    # SAVE RESULTS
    # ========================================================

    all_results.append({

        "Product_ID":
            product_id,

        "Total_Weeks":
            total_weeks,

        "Active_Weeks":
            active_weeks,

        "Zero_Weeks":
            zero_weeks,

        "Active_Rate":
            active_rate,

        # ES
        "ES_MAE":
            (
                es_summary["MAE"]
                if es_summary
                else None
            ),

        "ES_RMSE":
            (
                es_summary["RMSE"]
                if es_summary
                else None
            ),

        "ES_MAPE":
            (
                es_summary["MAPE"]
                if es_summary
                else None
            ),

        "ES_Bias":
            (
                es_summary[
                    "Forecast_Bias"
                ]
                if es_summary
                else None
            ),

        # SARIMA
        "SARIMA_MAE":
            (
                sarima_summary["MAE"]
                if sarima_summary
                else None
            ),

        "SARIMA_RMSE":
            (
                sarima_summary["RMSE"]
                if sarima_summary
                else None
            ),

        "SARIMA_MAPE":
            (
                sarima_summary["MAPE"]
                if sarima_summary
                else None
            ),

        "SARIMA_Bias":
            (
                sarima_summary[
                    "Forecast_Bias"
                ]
                if sarima_summary
                else None
            ),

        "Selected_Model":
            selected_model
    })


# ============================================================
# FINAL TABLE
# ============================================================

results_df = pd.DataFrame(
    all_results
)


print(
    "\n\nREPRESENTATIVE PRODUCT RESULTS"
)

print(
    "=" * 160
)

print(
    results_df
    .to_string(
        index=False
    )
)


print(
    "\n\nMODEL SELECTION COUNTS"
)

print(
    "=" * 80
)

print(
    results_df[
        "Selected_Model"
    ]
    .value_counts(
        dropna=False
    )
)


# ============================================================
# COMPACT COMPARISON
# ============================================================

comparison_columns = [
    "Product_ID",
    "Total_Weeks",
    "Active_Weeks",
    "Active_Rate",
    "ES_RMSE",
    "SARIMA_RMSE",
    "Selected_Model"
]


print(
    "\n\nCOMPACT MODEL COMPARISON"
)

print(
    "=" * 120
)

print(
    results_df[
        comparison_columns
    ]
    .to_string(
        index=False
    )
)