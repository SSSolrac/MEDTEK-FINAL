import pandas as pd

from analytics.forecasting.backtesting import (
    backtest_exponential_smoothing,
    pool_backtest_predictions
)


# ============================================================
# APPROVED EXPONENTIAL SMOOTHING CONFIGURATIONS
# ============================================================

ES_CONFIGURATIONS = [
    {
        "Configuration": "Seasonal Only",
        "trend": None,
        "damped_trend": False
    },
    {
        "Configuration": "Additive Trend",
        "trend": "add",
        "damped_trend": False
    },
    {
        "Configuration": "Damped Trend",
        "trend": "add",
        "damped_trend": True
    }
]


def select_best_es_configuration(
    series,
    seasonal_periods=52,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Evaluate approved Exponential Smoothing configurations
    using rolling-origin backtesting.

    Primary selection metrics:
    - MAE
    - RMSE
    - Absolute Forecast Bias

    MAPE is retained for reporting only.

    Returns:
        results_df
        best_configuration
    """

    results = []


    # ========================================================
    # TEST EACH ES CONFIGURATION
    # ========================================================

    for config in ES_CONFIGURATIONS:

        configuration_name = (
            config["Configuration"]
        )

        print(
            f"Testing ES configuration: "
            f"{configuration_name}"
        )

        try:

            fold_results, predictions = (
                backtest_exponential_smoothing(
                    series=series,
                    trend=config["trend"],
                    damped_trend=config[
                        "damped_trend"
                    ],
                    seasonal_periods=seasonal_periods,
                    initial_train_weeks=(
                        initial_train_weeks
                    ),
                    horizon=horizon,
                    step=step
                )
            )


            pooled = (
                pool_backtest_predictions(
                    predictions,
                    configuration_name
                )
            )


            # ----------------------------------------
            # Make sure valid forecasts were produced
            # ----------------------------------------

            if (
                pooled["Observations"] == 0
                or
                pooled["MAE"] is None
                or
                pooled["RMSE"] is None
                or
                pooled["Forecast_Bias"] is None
            ):

                print(
                    f"{configuration_name} "
                    f"produced no valid forecasts."
                )

                continue


            results.append({

                "Configuration":
                    configuration_name,

                "Trend":
                    config["trend"],

                "Damped_Trend":
                    config["damped_trend"],

                "Observations":
                    pooled["Observations"],

                "MAE":
                    pooled["MAE"],

                "RMSE":
                    pooled["RMSE"],

                "MAPE":
                    pooled["MAPE"],

                "Forecast_Bias":
                    pooled["Forecast_Bias"]
            })


        except Exception as error:

            print(
                f"{configuration_name} failed:",
                error
            )


    # ========================================================
    # HANDLE NO VALID CONFIGURATION
    # ========================================================

    if len(results) == 0:

        return (
            pd.DataFrame(),
            None
        )


    # ========================================================
    # CREATE RESULTS TABLE
    # ========================================================

    results_df = pd.DataFrame(
        results
    )


    # ========================================================
    # ABSOLUTE FORECAST BIAS
    # ========================================================

    results_df[
        "Abs_Forecast_Bias"
    ] = (
        results_df[
            "Forecast_Bias"
        ]
        .abs()
    )


    # ========================================================
    # RANK EACH CONFIGURATION
    #
    # Lower rank = better
    # ========================================================

    results_df[
        "MAE_Rank"
    ] = (
        results_df[
            "MAE"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )


    results_df[
        "RMSE_Rank"
    ] = (
        results_df[
            "RMSE"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )


    results_df[
        "Bias_Rank"
    ] = (
        results_df[
            "Abs_Forecast_Bias"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )


    # ========================================================
    # COMBINED SELECTION SCORE
    #
    # Lower score = stronger overall performance
    # ========================================================

    results_df[
        "Selection_Score"
    ] = (
        results_df["MAE_Rank"]
        +
        results_df["RMSE_Rank"]
        +
        results_df["Bias_Rank"]
    )


    # ========================================================
    # SORT
    #
    # Primary:
    # Selection Score
    #
    # Tie breakers:
    # RMSE
    # MAE
    # ========================================================

    results_df = (
        results_df
        .sort_values(
            by=[
                "Selection_Score",
                "RMSE",
                "MAE"
            ],
            ascending=[
                True,
                True,
                True
            ]
        )
        .reset_index(
            drop=True
        )
    )


    # ========================================================
    # MARK WINNER
    # ========================================================

    results_df[
        "Selected"
    ] = False

    results_df.loc[
        0,
        "Selected"
    ] = True


    # ========================================================
    # BEST CONFIGURATION
    # ========================================================

    best_row = (
        results_df
        .iloc[0]
    )


    best_configuration = {

        "Configuration":
            best_row[
                "Configuration"
            ],

        "Trend":
            best_row[
                "Trend"
            ],

        "Damped_Trend":
            bool(
                best_row[
                    "Damped_Trend"
                ]
            ),

        "MAE":
            float(
                best_row[
                    "MAE"
                ]
            ),

        "RMSE":
            float(
                best_row[
                    "RMSE"
                ]
            ),

        "MAPE":
            (
                float(
                    best_row[
                        "MAPE"
                    ]
                )
                if pd.notna(
                    best_row[
                        "MAPE"
                    ]
                )
                else None
            ),

        "Forecast_Bias":
            float(
                best_row[
                    "Forecast_Bias"
                ]
            ),

        "Selection_Score":
            float(
                best_row[
                    "Selection_Score"
                ]
            )
    }


    return (
        results_df,
        best_configuration
    )