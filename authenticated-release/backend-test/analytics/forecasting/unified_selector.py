import math
import pandas as pd

from analytics.forecasting.es_selection import (
    select_best_es_configuration
)

from analytics.forecasting.optimized_sarima_selection import (
    select_best_sarima_optimized
)

from analytics.forecasting.backtesting import (
    create_rolling_origins
)


# ============================================================
# FORECASTABILITY
# ============================================================

def classify_forecastability(
    total_weeks,
    active_weeks,
    minimum_history=117
):
    """
    Describe the amount and continuity of historical sales.

    This flag does NOT choose SARIMA or ES.
    """

    if total_weeks <= 0:

        return {
            "Active_Rate": 0.0,
            "History_Pattern": "INSUFFICIENT_HISTORY",
            "Forecastability_Flag": "NOT_READY"
        }


    active_rate = (
        active_weeks
        /
        total_weeks
    )


    if total_weeks < minimum_history:

        return {
            "Active_Rate": active_rate,
            "History_Pattern": "INSUFFICIENT_HISTORY",
            "Forecastability_Flag": "NOT_READY"
        }


    if active_rate >= 0.75:

        history_pattern = "HIGH_ACTIVITY"
        forecastability = "STRONGER_HISTORY"


    elif active_rate >= 0.40:

        history_pattern = "MODERATE_ACTIVITY"
        forecastability = "MODERATE_HISTORY"


    elif active_rate >= 0.15:

        history_pattern = "INTERMITTENT"
        forecastability = "CAUTION"


    else:

        history_pattern = "VERY_SPARSE"
        forecastability = "HIGH_CAUTION"


    return {
        "Active_Rate": active_rate,
        "History_Pattern": history_pattern,
        "Forecastability_Flag": forecastability
    }


# ============================================================
# METRIC HELPERS
# ============================================================

def valid_number(value):

    if value is None:
        return False

    try:
        value = float(value)
        return math.isfinite(value)

    except (TypeError, ValueError):
        return False


def compare_lower(
    es_value,
    sarima_value,
    use_absolute=False
):
    """
    Lower value wins.

    Returns:
    EXPONENTIAL_SMOOTHING
    SARIMA
    TIE
    NA
    """

    if (
        not valid_number(es_value)
        or
        not valid_number(sarima_value)
    ):
        return "NA"


    es_value = float(es_value)
    sarima_value = float(sarima_value)


    if use_absolute:

        es_value = abs(es_value)
        sarima_value = abs(sarima_value)


    if math.isclose(
        es_value,
        sarima_value,
        rel_tol=1e-9,
        abs_tol=1e-9
    ):

        return "TIE"


    if es_value < sarima_value:

        return "EXPONENTIAL_SMOOTHING"


    return "SARIMA"


# ============================================================
# EMPTY RESULT TEMPLATE
# ============================================================

def create_result_template(
    product_id
):

    return {

        # Identification
        "Product_ID": product_id,


        # History
        "Total_Weeks": None,
        "Active_Weeks": None,
        "Zero_Weeks": None,
        "Active_Rate": None,

        "History_Pattern": None,
        "Forecastability_Flag": None,

        "Forecast_Status": None,


        # Best ES
        "Best_ES_Configuration": None,
        "ES_Trend": None,
        "ES_Damped_Trend": None,

        "ES_MAE": None,
        "ES_RMSE": None,
        "ES_MAPE": None,

        "ES_Forecast_Bias": None,
        "ES_Abs_Bias": None,


        # Best SARIMA
        "Best_SARIMA_Order": None,
        "Best_SARIMA_Seasonal_Order": None,

        "SARIMA_MAE": None,
        "SARIMA_RMSE": None,
        "SARIMA_MAPE": None,

        "SARIMA_Forecast_Bias": None,
        "SARIMA_Abs_Bias": None,

        # SARIMA convergence audit
        "SARIMA_Converged": None,
        "SARIMA_Valid_Folds": None,
        "SARIMA_Selection_Rule": None,


        # Model comparison
        "MAE_Winner": None,
        "RMSE_Winner": None,
        "Bias_Winner": None,

        # Supporting metric only
        "MAPE_Winner": None,

        "ES_Wins": 0,
        "SARIMA_Wins": 0,


        # Final selection
        "Selected_Model": None,
        "Selected_Configuration": None,

        "Selected_MAE": None,
        "Selected_RMSE": None,
        "Selected_MAPE": None,

        "Selected_Forecast_Bias": None,

        "Selection_Reason": None,


        # Validation information
        "Backtest_Folds": 0,
        "Backtest_Observations": 0
    }


# ============================================================
# FINAL UNIFIED PER-SKU SELECTOR
# ============================================================

def select_model_for_sku(
    product_id,
    series,
    seasonal_periods=52,
    initial_train_weeks=104,
    horizon=13,
    step=13,
    screening_horizon=13,
    top_k_per_metric=2,
    max_shortlist_size=8
):
    """
    Official MedTek per-SKU forecasting selector.

    Workflow:

    1. Validate historical series
    2. Assign forecastability flag
    3. Select best Exponential Smoothing configuration
    4. Select optimized best SARIMA configuration
    5. Compare MAE, RMSE and absolute Forecast Bias
    6. Apply tie-breaking rules
    7. Return one standardized result row
    """

    result = create_result_template(
        product_id
    )


    # ========================================================
    # PREPARE SERIES
    # ========================================================

    if series is None:

        result[
            "Forecast_Status"
        ] = "NOT_READY"

        result[
            "History_Pattern"
        ] = "INSUFFICIENT_HISTORY"

        result[
            "Forecastability_Flag"
        ] = "NOT_READY"

        result[
            "Selection_Reason"
        ] = "No historical sales series was provided."

        return result


    series = (
        series
        .copy()
        .sort_index()
    )


    if series.index.has_duplicates:

        raise ValueError(
            f"{product_id}: duplicate weekly "
            f"dates found in forecasting series."
        )


    series = pd.to_numeric(
        series,
        errors="coerce"
    )


    if series.isna().any():

        raise ValueError(
            f"{product_id}: missing or non-numeric "
            f"values found in forecasting series."
        )


    # Preserve missing sales weeks as zero-sales weeks.

    series = (
        series
        .asfreq(
            "W-SUN",
            fill_value=0.0
        )
        .astype(float)
    )


    # ========================================================
    # HISTORY INFORMATION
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


    history = classify_forecastability(
        total_weeks=total_weeks,
        active_weeks=active_weeks,
        minimum_history=(
            initial_train_weeks
            +
            horizon
        )
    )


    result[
        "Total_Weeks"
    ] = total_weeks

    result[
        "Active_Weeks"
    ] = active_weeks

    result[
        "Zero_Weeks"
    ] = zero_weeks

    result[
        "Active_Rate"
    ] = history[
        "Active_Rate"
    ]

    result[
        "History_Pattern"
    ] = history[
        "History_Pattern"
    ]

    result[
        "Forecastability_Flag"
    ] = history[
        "Forecastability_Flag"
    ]


    # ========================================================
    # CHECK MINIMUM HISTORY
    # ========================================================

    minimum_history = (
        initial_train_weeks
        +
        horizon
    )


    if total_weeks < minimum_history:

        result[
            "Forecast_Status"
        ] = "NOT_READY"

        result[
            "Selection_Reason"
        ] = (
            f"Insufficient history. "
            f"Requires at least "
            f"{minimum_history} weeks "
            f"for the current rolling "
            f"validation design."
        )

        return result


    # ========================================================
    # BACKTEST INFORMATION
    # ========================================================

    folds = create_rolling_origins(
        series=series,
        initial_train_weeks=(
            initial_train_weeks
        ),
        horizon=horizon,
        step=step
    )


    result[
        "Backtest_Folds"
    ] = len(
        folds
    )


    result[
        "Backtest_Observations"
    ] = sum(
        len(
            fold["Test"]
        )
        for fold in folds
    )


    # ========================================================
    # BEST EXPONENTIAL SMOOTHING
    # ========================================================

    try:

        es_results, best_es = (
            select_best_es_configuration(
                series=series,
                seasonal_periods=(
                    seasonal_periods
                ),
                initial_train_weeks=(
                    initial_train_weeks
                ),
                horizon=horizon,
                step=step
            )
        )

    except Exception as error:

        print(
            f"{product_id}: ES failed:",
            error
        )

        best_es = None


    if best_es is not None:

        result[
            "Best_ES_Configuration"
        ] = best_es[
            "Configuration"
        ]

        result[
            "ES_Trend"
        ] = best_es[
            "Trend"
        ]

        result[
            "ES_Damped_Trend"
        ] = best_es[
            "Damped_Trend"
        ]

        result[
            "ES_MAE"
        ] = best_es[
            "MAE"
        ]

        result[
            "ES_RMSE"
        ] = best_es[
            "RMSE"
        ]

        result[
            "ES_MAPE"
        ] = best_es[
            "MAPE"
        ]

        result[
            "ES_Forecast_Bias"
        ] = best_es[
            "Forecast_Bias"
        ]

        result[
            "ES_Abs_Bias"
        ] = abs(
            best_es[
                "Forecast_Bias"
            ]
        )


    # ========================================================
    # OPTIMIZED SARIMA
    # ========================================================

    try:

        (
            sarima_screening,
            sarima_rolling,
            best_sarima
        ) = (
            select_best_sarima_optimized(
                series=series,
                initial_train_weeks=(
                    initial_train_weeks
                ),
                horizon=horizon,
                step=step,
                screening_horizon=(
                    screening_horizon
                ),
                top_k_per_metric=(
                    top_k_per_metric
                ),
                max_shortlist_size=(
                    max_shortlist_size
                )
            )
        )

    except Exception as error:

        print(
            f"{product_id}: SARIMA failed:",
            error
        )

        best_sarima = None


    if best_sarima is not None:

        result[
            "Best_SARIMA_Order"
        ] = best_sarima[
            "Order"
        ]

        result[
            "Best_SARIMA_Seasonal_Order"
        ] = best_sarima[
            "Seasonal_Order"
        ]

        result[
            "SARIMA_MAE"
        ] = best_sarima[
            "MAE"
        ]

        result[
            "SARIMA_RMSE"
        ] = best_sarima[
            "RMSE"
        ]

        result[
            "SARIMA_MAPE"
        ] = best_sarima[
            "MAPE"
        ]

        result[
            "SARIMA_Forecast_Bias"
        ] = best_sarima[
            "Forecast_Bias"
        ]

        result[
            "SARIMA_Abs_Bias"
        ] = abs(
            best_sarima[
                "Forecast_Bias"
            ]
        )

        result[
            "SARIMA_Converged"
        ] = best_sarima.get(
            "Converged",
            False
        )

        result[
            "SARIMA_Valid_Folds"
        ] = best_sarima.get(
            "Valid_Folds"
        )

        result[
            "SARIMA_Selection_Rule"
        ] = best_sarima.get(
            "Selection_Rule"
        )


    # ========================================================
    # NO VALID MODEL
    # ========================================================

    if (
        best_es is None
        and
        best_sarima is None
    ):

        result[
            "Forecast_Status"
        ] = "NO_VALID_MODEL"

        result[
            "Selection_Reason"
        ] = (
            "Sufficient history was available, "
            "but neither Exponential Smoothing "
            "nor a fully converged SARIMA model "
            "produced valid rolling forecasts."
        )

        return result


    # ========================================================
    # ONLY SARIMA VALID
    # ========================================================

    if (
        best_es is None
        and
        best_sarima is not None
    ):

        result[
            "Forecast_Status"
        ] = "READY"

        result[
            "Selected_Model"
        ] = "SARIMA"

        result[
            "Selected_Configuration"
        ] = (
            f"SARIMA"
            f"{best_sarima['Order']}"
            f"{best_sarima['Seasonal_Order']}"
        )

        result[
            "Selected_MAE"
        ] = best_sarima[
            "MAE"
        ]

        result[
            "Selected_RMSE"
        ] = best_sarima[
            "RMSE"
        ]

        result[
            "Selected_MAPE"
        ] = best_sarima[
            "MAPE"
        ]

        result[
            "Selected_Forecast_Bias"
        ] = best_sarima[
            "Forecast_Bias"
        ]

        result[
            "Selection_Reason"
        ] = (
            "Exponential Smoothing did not "
            "produce a valid model; SARIMA "
            "produced fully converged valid "
            "rolling forecasts."
        )

        return result


    # ========================================================
    # ONLY ES VALID
    # ========================================================

    if (
        best_sarima is None
        and
        best_es is not None
    ):

        result[
            "Forecast_Status"
        ] = "READY"

        result[
            "Selected_Model"
        ] = "EXPONENTIAL_SMOOTHING"

        result[
            "Selected_Configuration"
        ] = best_es[
            "Configuration"
        ]

        result[
            "Selected_MAE"
        ] = best_es[
            "MAE"
        ]

        result[
            "Selected_RMSE"
        ] = best_es[
            "RMSE"
        ]

        result[
            "Selected_MAPE"
        ] = best_es[
            "MAPE"
        ]

        result[
            "Selected_Forecast_Bias"
        ] = best_es[
            "Forecast_Bias"
        ]

        result[
            "Selection_Reason"
        ] = (
            "SARIMA did not produce a fully converged "
            "rolling model; Exponential Smoothing "
            "produced valid rolling forecasts."
        )

        return result


    # ========================================================
    # BOTH MODELS VALID
    # ========================================================

    mae_winner = compare_lower(
        best_es[
            "MAE"
        ],
        best_sarima[
            "MAE"
        ]
    )


    rmse_winner = compare_lower(
        best_es[
            "RMSE"
        ],
        best_sarima[
            "RMSE"
        ]
    )


    bias_winner = compare_lower(
        best_es[
            "Forecast_Bias"
        ],
        best_sarima[
            "Forecast_Bias"
        ],
        use_absolute=True
    )


    mape_winner = compare_lower(
        best_es[
            "MAPE"
        ],
        best_sarima[
            "MAPE"
        ]
    )


    result[
        "MAE_Winner"
    ] = mae_winner

    result[
        "RMSE_Winner"
    ] = rmse_winner

    result[
        "Bias_Winner"
    ] = bias_winner

    result[
        "MAPE_Winner"
    ] = mape_winner


    # ========================================================
    # COUNT PRIMARY METRIC WINS
    # ========================================================

    primary_winners = [
        mae_winner,
        rmse_winner,
        bias_winner
    ]


    es_wins = (
        primary_winners.count(
            "EXPONENTIAL_SMOOTHING"
        )
    )


    sarima_wins = (
        primary_winners.count(
            "SARIMA"
        )
    )


    result[
        "ES_Wins"
    ] = es_wins

    result[
        "SARIMA_Wins"
    ] = sarima_wins


    # ========================================================
    # MAJORITY SELECTION
    # ========================================================

    reason_parts = []


    if mae_winner == "SARIMA":

        reason_parts.append(
            "SARIMA lower MAE"
        )

    elif mae_winner == "EXPONENTIAL_SMOOTHING":

        reason_parts.append(
            "ES lower MAE"
        )


    if rmse_winner == "SARIMA":

        reason_parts.append(
            "SARIMA lower RMSE"
        )

    elif rmse_winner == "EXPONENTIAL_SMOOTHING":

        reason_parts.append(
            "ES lower RMSE"
        )


    if bias_winner == "SARIMA":

        reason_parts.append(
            "SARIMA lower absolute Forecast Bias"
        )

    elif bias_winner == "EXPONENTIAL_SMOOTHING":

        reason_parts.append(
            "ES lower absolute Forecast Bias"
        )


    if sarima_wins > es_wins:

        selected_model = "SARIMA"


    elif es_wins > sarima_wins:

        selected_model = (
            "EXPONENTIAL_SMOOTHING"
        )


    # ========================================================
    # FINAL TIE-BREAKING
    # ========================================================

    else:

        # 1. RMSE

        rmse_tie_winner = compare_lower(
            best_es[
                "RMSE"
            ],
            best_sarima[
                "RMSE"
            ]
        )


        if rmse_tie_winner != "TIE":

            selected_model = (
                rmse_tie_winner
            )

            reason_parts.append(
                "tie resolved using lower RMSE"
            )


        else:

            # 2. MAE

            mae_tie_winner = compare_lower(
                best_es[
                    "MAE"
                ],
                best_sarima[
                    "MAE"
                ]
            )


            if mae_tie_winner != "TIE":

                selected_model = (
                    mae_tie_winner
                )

                reason_parts.append(
                    "tie resolved using lower MAE"
                )


            else:

                # 3. Absolute Bias

                bias_tie_winner = compare_lower(
                    best_es[
                        "Forecast_Bias"
                    ],
                    best_sarima[
                        "Forecast_Bias"
                    ],
                    use_absolute=True
                )


                if bias_tie_winner != "TIE":

                    selected_model = (
                        bias_tie_winner
                    )

                    reason_parts.append(
                        "tie resolved using lower "
                        "absolute Forecast Bias"
                    )


                else:

                    # 4. Simpler model

                    selected_model = (
                        "EXPONENTIAL_SMOOTHING"
                    )

                    reason_parts.append(
                        "models were effectively tied; "
                        "ES selected as simpler model"
                    )


    # ========================================================
    # STORE FINAL WINNER
    # ========================================================

    result[
        "Forecast_Status"
    ] = "READY"

    result[
        "Selected_Model"
    ] = selected_model


    if selected_model == "SARIMA":

        result[
            "Selected_Configuration"
        ] = (
            f"SARIMA"
            f"{best_sarima['Order']}"
            f"{best_sarima['Seasonal_Order']}"
        )

        result[
            "Selected_MAE"
        ] = best_sarima[
            "MAE"
        ]

        result[
            "Selected_RMSE"
        ] = best_sarima[
            "RMSE"
        ]

        result[
            "Selected_MAPE"
        ] = best_sarima[
            "MAPE"
        ]

        result[
            "Selected_Forecast_Bias"
        ] = best_sarima[
            "Forecast_Bias"
        ]


    else:

        result[
            "Selected_Configuration"
        ] = best_es[
            "Configuration"
        ]

        result[
            "Selected_MAE"
        ] = best_es[
            "MAE"
        ]

        result[
            "Selected_RMSE"
        ] = best_es[
            "RMSE"
        ]

        result[
            "Selected_MAPE"
        ] = best_es[
            "MAPE"
        ]

        result[
            "Selected_Forecast_Bias"
        ] = best_es[
            "Forecast_Bias"
        ]


    result[
        "Selection_Reason"
    ] = "; ".join(
        reason_parts
    )


    return result