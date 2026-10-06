import math
import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.es_selection import (
    select_best_es_configuration
)

from analytics.forecasting.optimized_sarima_selection import (
    select_best_sarima_optimized
)

from analytics.forecasting.model_selection import (
    select_forecast_model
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
# FORECASTABILITY / HISTORY CLASSIFICATION
#
# NOTE:
# This is a diagnostic flag only.
# It does NOT override SARIMA or ES selection.
# ============================================================

def classify_forecastability(
    total_weeks,
    active_weeks
):

    if total_weeks == 0:

        return {
            "Active_Rate": 0,
            "History_Pattern": "NO_HISTORY",
            "Forecastability_Flag": "NOT_READY"
        }


    active_rate = (
        active_weeks
        /
        total_weeks
    )


    # Current backtesting requires:
    # 104 training weeks + 13 testing weeks

    if total_weeks < 117:

        return {
            "Active_Rate": active_rate,
            "History_Pattern":
                "INSUFFICIENT_HISTORY",
            "Forecastability_Flag":
                "NOT_READY"
        }


    if active_rate >= 0.75:

        history_pattern = (
            "HIGH_ACTIVITY"
        )

        forecastability = (
            "STRONGER_HISTORY"
        )


    elif active_rate >= 0.40:

        history_pattern = (
            "MODERATE_ACTIVITY"
        )

        forecastability = (
            "MODERATE_HISTORY"
        )


    elif active_rate >= 0.15:

        history_pattern = (
            "INTERMITTENT"
        )

        forecastability = (
            "CAUTION"
        )


    else:

        history_pattern = (
            "VERY_SPARSE"
        )

        forecastability = (
            "HIGH_CAUTION"
        )


    return {
        "Active_Rate": active_rate,
        "History_Pattern":
            history_pattern,
        "Forecastability_Flag":
            forecastability
    }


# ============================================================
# HELPER — METRIC WINNER
# ============================================================

def metric_winner(
    es_value,
    sarima_value,
    absolute=False
):

    if es_value is None or sarima_value is None:
        return "NA"


    try:

        es_value = float(
            es_value
        )

        sarima_value = float(
            sarima_value
        )

    except (TypeError, ValueError):

        return "NA"


    if (
        math.isnan(es_value)
        or
        math.isnan(sarima_value)
    ):

        return "NA"


    if absolute:

        es_value = abs(
            es_value
        )

        sarima_value = abs(
            sarima_value
        )


    if math.isclose(
        es_value,
        sarima_value,
        rel_tol=1e-9,
        abs_tol=1e-9
    ):

        return "TIE"


    if sarima_value < es_value:

        return "SARIMA"


    return "EXPONENTIAL_SMOOTHING"


# ============================================================
# LOAD SALES DATA
# ============================================================

print(
    "\nLOADING SALES DATA..."
)

sales = load_multi_year_sales()


print(
    "CREATING MULTI-YEAR WEEKLY PANEL..."
)

panel = create_multi_year_weekly_panel(
    sales
)


all_results = []


# ============================================================
# TEST EACH REPRESENTATIVE PRODUCT
# ============================================================

print(
    "\n"
    + "=" * 100
)

print(
    "OPTIMIZED REPRESENTATIVE SKU TEST"
)

print(
    "=" * 100
)


for product_number, product_id in enumerate(
    PRODUCTS,
    start=1
):

    print(
        f"\n\nPRODUCT "
        f"{product_number}/"
        f"{len(PRODUCTS)}"
    )

    print(
        "=" * 100
    )

    print(
        product_id
    )


    # --------------------------------------------------------
    # GET PRODUCT HISTORY
    # --------------------------------------------------------

    product_data = (
        panel[
            panel[
                "invoice_item_id"
            ]
            ==
            product_id
        ]
        .sort_values(
            "invoice_date"
        )
    )


    if product_data.empty:

        print(
            "Product not found."
        )

        all_results.append({
            "Product_ID":
                product_id,

            "Selected_Model":
                "PRODUCT_NOT_FOUND"
        })

        continue


    series = (
        product_data
        .set_index(
            "invoice_date"
        )[
            "weekly_sales_qty"
        ]
        .asfreq(
            "W-SUN"
        )
        .fillna(
            0.0
        )
    )


    # ========================================================
    # HISTORY / FORECASTABILITY INFORMATION
    # ========================================================

    total_weeks = len(
        series
    )


    active_weeks = int(
        (
            series > 0
        ).sum()
    )


    zero_weeks = int(
        (
            series == 0
        ).sum()
    )


    history = (
        classify_forecastability(
            total_weeks=
                total_weeks,

            active_weeks=
                active_weeks
        )
    )


    active_rate = (
        history[
            "Active_Rate"
        ]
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

    print(
        "History pattern:",
        history[
            "History_Pattern"
        ]
    )

    print(
        "Forecastability:",
        history[
            "Forecastability_Flag"
        ]
    )


    # ========================================================
    # INSUFFICIENT HISTORY
    # ========================================================

    if total_weeks < 117:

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

            "History_Pattern":
                history[
                    "History_Pattern"
                ],

            "Forecastability_Flag":
                history[
                    "Forecastability_Flag"
                ],

            "Selected_Model":
                "INSUFFICIENT_HISTORY"
        })

        continue


    # ========================================================
    # BEST EXPONENTIAL SMOOTHING
    # ========================================================

    print(
        "\nSelecting best ES..."
    )


    try:

        es_results, best_es = (
            select_best_es_configuration(
                series=series,
                seasonal_periods=52,
                initial_train_weeks=104,
                horizon=13,
                step=13
            )
        )

    except Exception as error:

        print(
            "ES selection failed:",
            error
        )

        best_es = None


    # ========================================================
    # BEST OPTIMIZED SARIMA
    # ========================================================

    print(
        "\nSelecting optimized SARIMA..."
    )


    try:

        (
            screening_results,
            rolling_results,
            best_sarima
        ) = (
            select_best_sarima_optimized(
                series=series,
                initial_train_weeks=104,
                horizon=13,
                step=13,
                screening_horizon=13,
                top_k_per_metric=3
            )
        )

    except Exception as error:

        print(
            "SARIMA selection failed:",
            error
        )

        best_sarima = None


    # ========================================================
    # COMMON ES METRICS
    # ========================================================

    if best_es is not None:

        es_metrics = {

            "MAE":
                best_es[
                    "MAE"
                ],

            "RMSE":
                best_es[
                    "RMSE"
                ],

            "MAPE":
                best_es[
                    "MAPE"
                ],

            "Forecast_Bias":
                best_es[
                    "Forecast_Bias"
                ]
        }

    else:

        es_metrics = None


    # ========================================================
    # COMMON SARIMA METRICS
    # ========================================================

    if best_sarima is not None:

        sarima_metrics = {

            "MAE":
                best_sarima[
                    "MAE"
                ],

            "RMSE":
                best_sarima[
                    "RMSE"
                ],

            "MAPE":
                best_sarima[
                    "MAPE"
                ],

            "Forecast_Bias":
                best_sarima[
                    "Forecast_Bias"
                ]
        }

    else:

        sarima_metrics = None


    # ========================================================
    # FINAL ES VS SARIMA SELECTION
    # ========================================================

    final_selection = (
        select_forecast_model(
            es_metrics=
                es_metrics,

            sarima_metrics=
                sarima_metrics
        )
    )


    # ========================================================
    # METRIC WINNERS
    # ========================================================

    if (
        best_es is not None
        and
        best_sarima is not None
    ):

        mae_winner = metric_winner(
            best_es[
                "MAE"
            ],
            best_sarima[
                "MAE"
            ]
        )


        rmse_winner = metric_winner(
            best_es[
                "RMSE"
            ],
            best_sarima[
                "RMSE"
            ]
        )


        bias_winner = metric_winner(
            best_es[
                "Forecast_Bias"
            ],
            best_sarima[
                "Forecast_Bias"
            ],
            absolute=True
        )


        mape_winner = metric_winner(
            best_es[
                "MAPE"
            ],
            best_sarima[
                "MAPE"
            ]
        )

    else:

        mae_winner = "NA"
        rmse_winner = "NA"
        bias_winner = "NA"
        mape_winner = "NA"


    # ========================================================
    # SAVE PRODUCT RESULT
    # ========================================================

    all_results.append({

        "Product_ID":
            product_id,

        # History
        "Total_Weeks":
            total_weeks,

        "Active_Weeks":
            active_weeks,

        "Zero_Weeks":
            zero_weeks,

        "Active_Rate":
            active_rate,

        "History_Pattern":
            history[
                "History_Pattern"
            ],

        "Forecastability_Flag":
            history[
                "Forecastability_Flag"
            ],


        # Best ES
        "Best_ES":
            (
                best_es[
                    "Configuration"
                ]
                if best_es
                else None
            ),

        "ES_MAE":
            (
                best_es["MAE"]
                if best_es
                else None
            ),

        "ES_RMSE":
            (
                best_es["RMSE"]
                if best_es
                else None
            ),

        "ES_MAPE":
            (
                best_es["MAPE"]
                if best_es
                else None
            ),

        "ES_Bias":
            (
                best_es[
                    "Forecast_Bias"
                ]
                if best_es
                else None
            ),


        # Best SARIMA
        "Best_SARIMA_Order":
            (
                str(
                    best_sarima[
                        "Order"
                    ]
                )
                if best_sarima
                else None
            ),

        "Best_SARIMA_Seasonal":
            (
                str(
                    best_sarima[
                        "Seasonal_Order"
                    ]
                )
                if best_sarima
                else None
            ),

        "SARIMA_MAE":
            (
                best_sarima["MAE"]
                if best_sarima
                else None
            ),

        "SARIMA_RMSE":
            (
                best_sarima["RMSE"]
                if best_sarima
                else None
            ),

        "SARIMA_MAPE":
            (
                best_sarima["MAPE"]
                if best_sarima
                else None
            ),

        "SARIMA_Bias":
            (
                best_sarima[
                    "Forecast_Bias"
                ]
                if best_sarima
                else None
            ),


        # Metric winners
        "MAE_Winner":
            mae_winner,

        "RMSE_Winner":
            rmse_winner,

        "Bias_Winner":
            bias_winner,

        "MAPE_Winner":
            mape_winner,


        # Final model
        "ES_Wins":
            final_selection[
                "ES_Wins"
            ],

        "SARIMA_Wins":
            final_selection[
                "SARIMA_Wins"
            ],

        "Selected_Model":
            final_selection[
                "Selected_Model"
            ],

        "Selection_Reason":
            final_selection[
                "Selection_Reason"
            ]
    })


# ============================================================
# CREATE RESULTS DATAFRAME
# ============================================================

results_df = pd.DataFrame(
    all_results
)


# ============================================================
# MAIN COMPARISON TABLE
# ============================================================

print(
    "\n\n"
    + "=" * 180
)

print(
    "OPTIMIZED REPRESENTATIVE SKU RESULTS"
)

print(
    "=" * 180
)


main_columns = [
    "Product_ID",
    "Total_Weeks",
    "Active_Weeks",
    "Active_Rate",
    "History_Pattern",
    "Forecastability_Flag",
    "Best_ES",
    "Best_SARIMA_Order",
    "Best_SARIMA_Seasonal",
    "ES_MAE",
    "SARIMA_MAE",
    "ES_RMSE",
    "SARIMA_RMSE",
    "ES_Bias",
    "SARIMA_Bias",
    "Selected_Model"
]


available_main_columns = [
    column
    for column in main_columns
    if column in results_df.columns
]


print(
    results_df[
        available_main_columns
    ]
    .to_string(
        index=False
    )
)


# ============================================================
# MODEL SELECTION COUNTS
# ============================================================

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
# METRIC WINNER COUNTS
# ============================================================

print(
    "\n\nPRIMARY METRIC WINNER COUNTS"
)

print(
    "=" * 80
)


for metric in [
    "MAE_Winner",
    "RMSE_Winner",
    "Bias_Winner"
]:

    if metric in results_df.columns:

        print(
            f"\n{metric}"
        )

        print(
            results_df[
                metric
            ]
            .value_counts(
                dropna=False
            )
        )


# ============================================================
# MAPE WINNER
#
# Supporting only
# ============================================================

print(
    "\n\nMAPE WINNER COUNTS "
    "(SUPPORTING METRIC ONLY)"
)

print(
    "=" * 80
)


print(
    results_df[
        "MAPE_Winner"
    ]
    .value_counts(
        dropna=False
    )
)


# ============================================================
# FORECASTABILITY COUNTS
# ============================================================

print(
    "\n\nHISTORY PATTERN COUNTS"
)

print(
    "=" * 80
)


print(
    results_df[
        "History_Pattern"
    ]
    .value_counts(
        dropna=False
    )
)


print(
    "\n\nFORECASTABILITY FLAG COUNTS"
)

print(
    "=" * 80
)


print(
    results_df[
        "Forecastability_Flag"
    ]
    .value_counts(
        dropna=False
    )
)


# ============================================================
# MODEL VS FORECASTABILITY
# ============================================================

print(
    "\n\nMODEL SELECTION BY HISTORY PATTERN"
)

print(
    "=" * 100
)


model_history_table = pd.crosstab(
    results_df[
        "History_Pattern"
    ],
    results_df[
        "Selected_Model"
    ]
)


print(
    model_history_table
)


# ============================================================
# AGREEMENT / DISAGREEMENT OF PRIMARY METRICS
# ============================================================

valid_results = (
    results_df[
        results_df[
            "MAE_Winner"
        ]
        .isin([
            "SARIMA",
            "EXPONENTIAL_SMOOTHING"
        ])
        &
        results_df[
            "RMSE_Winner"
        ]
        .isin([
            "SARIMA",
            "EXPONENTIAL_SMOOTHING"
        ])
        &
        results_df[
            "Bias_Winner"
        ]
        .isin([
            "SARIMA",
            "EXPONENTIAL_SMOOTHING"
        ])
    ]
)


unanimous_count = int(
    (
        (
            valid_results[
                "MAE_Winner"
            ]
            ==
            valid_results[
                "RMSE_Winner"
            ]
        )
        &
        (
            valid_results[
                "RMSE_Winner"
            ]
            ==
            valid_results[
                "Bias_Winner"
            ]
        )
    )
    .sum()
)


split_count = (
    len(
        valid_results
    )
    -
    unanimous_count
)


# ============================================================
# SUMMARY
# ============================================================

print(
    "\n\n"
    + "=" * 100
)

print(
    "REPRESENTATIVE TEST SUMMARY"
)

print(
    "=" * 100
)


print(
    "Representative SKUs requested:",
    len(PRODUCTS)
)


print(
    "SKUs with complete metric comparison:",
    len(valid_results)
)


print(
    "Primary metrics unanimous:",
    unanimous_count
)


print(
    "Primary metrics split between models:",
    split_count
)


if len(valid_results) > 0:

    print(
        "Unanimous percentage:",
        round(
            (
                unanimous_count
                /
                len(valid_results)
            )
            *
            100,
            2
        ),
        "%"
    )


    print(
        "Split percentage:",
        round(
            (
                split_count
                /
                len(valid_results)
            )
            *
            100,
            2
        ),
        "%"
    )


# ============================================================
# COMPACT FINAL TABLE
# ============================================================

print(
    "\n\nCOMPACT FINAL COMPARISON"
)

print(
    "=" * 150
)


compact_columns = [
    "Product_ID",
    "Active_Rate",
    "History_Pattern",
    "Best_ES",
    "Best_SARIMA_Order",
    "Best_SARIMA_Seasonal",
    "MAE_Winner",
    "RMSE_Winner",
    "Bias_Winner",
    "MAPE_Winner",
    "ES_Wins",
    "SARIMA_Wins",
    "Selected_Model"
]


print(
    results_df[
        compact_columns
    ]
    .to_string(
        index=False
    )
)


print(
    "\n"
    + "=" * 100
)

print(
    "OPTIMIZED REPRESENTATIVE "
    "SELECTOR TEST COMPLETED"
)

print(
    "=" * 100
)