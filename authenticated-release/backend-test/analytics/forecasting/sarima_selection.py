import pandas as pd

from analytics.forecasting.backtesting import (
    backtest_sarima,
    pool_backtest_predictions,
    create_rolling_origins
)


# ============================================================
# CONTROLLED SARIMA CANDIDATE GRID
# ============================================================

SARIMA_ORDERS = [
    (1, 0, 0),
    (0, 0, 1),
    (1, 0, 1),
    (2, 0, 0),
    (0, 0, 2),
    (2, 0, 1),
    (1, 0, 2),
    (2, 0, 2)
]


SEASONAL_ORDERS = [
    (0, 0, 0, 52),
    (0, 1, 0, 52),
    (1, 0, 0, 52),
    (0, 0, 1, 52),
    (1, 1, 0, 52),
    (0, 1, 1, 52)
]


def select_best_sarima_configuration(
    series,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Automatically select the best SARIMA configuration
    using rolling-origin backtesting.

    Primary selection metrics:
    - MAE
    - RMSE
    - Absolute Forecast Bias

    MAPE is retained for reporting only.

    Only candidates that successfully produce forecasts
    for ALL expected rolling test observations are eligible.
    """

    results = []


    # ========================================================
    # EXPECTED NUMBER OF BACKTEST OBSERVATIONS
    # ========================================================

    folds = create_rolling_origins(
        series=series,
        initial_train_weeks=initial_train_weeks,
        horizon=horizon,
        step=step
    )

    expected_observations = sum(
        len(
            fold["Test"]
        )
        for fold in folds
    )


    print(
        "\nExpected rolling observations:",
        expected_observations
    )


    # ========================================================
    # TEST EACH SARIMA CONFIGURATION
    # ========================================================

    candidate_number = 1

    total_candidates = (
        len(SARIMA_ORDERS)
        *
        len(SEASONAL_ORDERS)
    )


    for order in SARIMA_ORDERS:

        for seasonal_order in SEASONAL_ORDERS:

            print(
                f"\nCandidate "
                f"{candidate_number}/"
                f"{total_candidates}"
            )

            print(
                f"SARIMA{order}"
                f"{seasonal_order}"
            )

            candidate_number += 1


            try:

                fold_results, predictions = (
                    backtest_sarima(
                        series=series,
                        order=order,
                        seasonal_order=seasonal_order,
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
                        (
                            f"SARIMA{order}"
                            f"{seasonal_order}"
                        )
                    )
                )


                # ============================================
                # REQUIRE COMPLETE BACKTEST COVERAGE
                # ============================================

                if (
                    pooled["Observations"]
                    !=
                    expected_observations
                ):

                    print(
                        "Skipped: incomplete "
                        "rolling forecasts."
                    )

                    continue


                if (
                    pooled["MAE"] is None
                    or
                    pooled["RMSE"] is None
                    or
                    pooled["Forecast_Bias"] is None
                ):

                    print(
                        "Skipped: invalid metrics."
                    )

                    continue


                results.append({

                    "Order":
                        order,

                    "Seasonal_Order":
                        seasonal_order,

                    "Observations":
                        pooled[
                            "Observations"
                        ],

                    "MAE":
                        pooled["MAE"],

                    "RMSE":
                        pooled["RMSE"],

                    "MAPE":
                        pooled["MAPE"],

                    "Forecast_Bias":
                        pooled[
                            "Forecast_Bias"
                        ]
                })


            except Exception as error:

                print(
                    "Candidate failed:",
                    error
                )


    # ========================================================
    # NO VALID MODEL
    # ========================================================

    if len(results) == 0:

        return (
            pd.DataFrame(),
            None
        )


    # ========================================================
    # RESULTS DATAFRAME
    # ========================================================

    results_df = pd.DataFrame(
        results
    )


    # ========================================================
    # ABSOLUTE BIAS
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
    # RANKING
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
    # COMBINED SCORE
    # ========================================================

    results_df[
        "Selection_Score"
    ] = (
        results_df[
            "MAE_Rank"
        ]
        +
        results_df[
            "RMSE_Rank"
        ]
        +
        results_df[
            "Bias_Rank"
        ]
    )


    # ========================================================
    # SORT
    #
    # Lower score is better.
    # RMSE then MAE are tie-breakers.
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
    # WINNER
    # ========================================================

    results_df[
        "Selected"
    ] = False

    results_df.loc[
        0,
        "Selected"
    ] = True


    best_row = (
        results_df.iloc[0]
    )


    best_configuration = {

        "Order":
            best_row[
                "Order"
            ],

        "Seasonal_Order":
            best_row[
                "Seasonal_Order"
            ],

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