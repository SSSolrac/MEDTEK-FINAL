import warnings

import pandas as pd

from statsmodels.tools.sm_exceptions import (
    ConvergenceWarning
)

from analytics.forecasting.sarima_selection import (
    SARIMA_ORDERS,
    SEASONAL_ORDERS
)

from analytics.forecasting.sarima import (
    fit_sarima
)

from analytics.forecasting.metrics import (
    calculate_all_metrics
)

from analytics.forecasting.backtesting import (
    create_rolling_origins
)


# ============================================================
# CONVERGENCE HELPERS
# ============================================================

def get_sarima_convergence_status(
    fitted
):
    """
    Read the convergence result reported by statsmodels.

    A SARIMA fit is valid only when statsmodels explicitly
    reports mle_retvals["converged"] == True.
    """

    mle_retvals = getattr(
        fitted,
        "mle_retvals",
        None
    )

    if not isinstance(
        mle_retvals,
        dict
    ):

        return (
            False,
            "missing mle_retvals; convergence could not be verified"
        )

    converged = bool(
        mle_retvals.get(
            "converged",
            False
        )
    )

    if converged:

        return (
            True,
            "converged"
        )

    warnflag = mle_retvals.get(
        "warnflag"
    )

    iterations = mle_retvals.get(
        "iterations"
    )

    details = []

    if warnflag is not None:

        details.append(
            f"warnflag={warnflag}"
        )

    if iterations is not None:

        details.append(
            f"iterations={iterations}"
        )

    detail_text = (
        ", ".join(
            details
        )
        if details
        else
        "statsmodels reported converged=False"
    )

    return (
        False,
        detail_text
    )


def fit_sarima_if_converged(
    train,
    order,
    seasonal_order,
    context=""
):
    """
    Fit SARIMA and return it only when convergence is verified.

    ConvergenceWarning is suppressed because convergence is
    checked explicitly from mle_retvals and logged clearly.
    Other warnings remain visible.
    """

    with warnings.catch_warnings():

        warnings.simplefilter(
            "ignore",
            ConvergenceWarning
        )

        fitted = fit_sarima(
            train=train,
            order=order,
            seasonal_order=seasonal_order
        )

    converged, reason = (
        get_sarima_convergence_status(
            fitted
        )
    )

    if not converged:

        prefix = (
            f"{context} | "
            if context
            else
            ""
        )

        print(
            f"{prefix}"
            f"EXCLUDED NON-CONVERGED: "
            f"SARIMA{order}{seasonal_order} "
            f"({reason})"
        )

        return None

    return fitted


# ============================================================
# STAGE 1 — FAST SCREENING
# ============================================================

def screen_sarima_candidates(
    series,
    screening_horizon=13,
    top_k_per_metric=2,
    max_shortlist_size=8
):
    """
    Quickly screen all approved SARIMA candidates.

    Only candidates whose maximum-likelihood optimization
    converges are eligible for the screening results and
    shortlist.
    """

    if len(
        series
    ) <= screening_horizon:

        print(
            "SARIMA screening skipped: "
            "insufficient history for holdout."
        )

        return (
            pd.DataFrame(),
            pd.DataFrame()
        )

    train = series.iloc[
        :-screening_horizon
    ]

    test = series.iloc[
        -screening_horizon:
    ]

    results = []

    total_candidates = (
        len(
            SARIMA_ORDERS
        )
        *
        len(
            SEASONAL_ORDERS
        )
    )

    converged_count = 0
    nonconverged_count = 0
    failed_count = 0

    candidate_number = 1

    print(
        "\nSARIMA FAST SCREENING"
    )

    print(
        "=" * 80
    )

    for order in SARIMA_ORDERS:

        for seasonal_order in SEASONAL_ORDERS:

            print(
                f"Candidate "
                f"{candidate_number}/"
                f"{total_candidates}: "
                f"SARIMA{order}"
                f"{seasonal_order}"
            )

            candidate_number += 1

            try:

                fitted = (
                    fit_sarima_if_converged(
                        train=train,
                        order=order,
                        seasonal_order=seasonal_order,
                        context="SCREENING"
                    )
                )

                if fitted is None:

                    nonconverged_count += 1
                    continue

                forecast = fitted.forecast(
                    steps=len(
                        test
                    )
                )

                forecast.index = test.index

                forecast_series = pd.Series(
                    forecast,
                    index=test.index,
                    dtype=float
                )

                if (
                    forecast_series.isna().any()
                    or
                    not forecast_series.map(
                        lambda value:
                            pd.notna(value)
                            and
                            float("-inf")
                            <
                            float(value)
                            <
                            float("inf")
                    ).all()
                ):

                    failed_count += 1

                    print(
                        "SCREENING | EXCLUDED: "
                        f"SARIMA{order}{seasonal_order} "
                        "produced invalid forecast values."
                    )

                    continue

                metrics = (
                    calculate_all_metrics(
                        actual=test.values,
                        forecast=forecast_series.values
                    )
                )

                results.append({

                    "Order":
                        order,

                    "Seasonal_Order":
                        seasonal_order,

                    "Converged":
                        True,

                    "MAE":
                        float(
                            metrics[
                                "MAE"
                            ]
                        ),

                    "RMSE":
                        float(
                            metrics[
                                "RMSE"
                            ]
                        ),

                    "MAPE":
                        (
                            float(
                                metrics[
                                    "MAPE"
                                ]
                            )
                            if pd.notna(
                                metrics[
                                    "MAPE"
                                ]
                            )
                            else None
                        ),

                    "Forecast_Bias":
                        float(
                            metrics[
                                "Forecast_Bias"
                            ]
                        ),

                    "AIC":
                        float(
                            fitted.aic
                        )
                })

                converged_count += 1

            except Exception as error:

                failed_count += 1

                print(
                    "SCREENING | Candidate failed: "
                    f"SARIMA{order}{seasonal_order} "
                    f"| {error}"
                )

    print(
        "\nSARIMA SCREENING SUMMARY"
    )

    print(
        "-" * 80
    )

    print(
        "Total candidates:",
        total_candidates
    )

    print(
        "Valid converged:",
        converged_count
    )

    print(
        "Non-converged excluded:",
        nonconverged_count
    )

    print(
        "Other failures excluded:",
        failed_count
    )

    # ========================================================
    # NO VALID CONVERGED CANDIDATES
    # ========================================================

    if len(
        results
    ) == 0:

        print(
            "No converged SARIMA candidates survived "
            "screening. SARIMA is unavailable for this SKU."
        )

        return (
            pd.DataFrame(),
            pd.DataFrame()
        )

    results_df = pd.DataFrame(
        results
    )

    # ========================================================
    # ABSOLUTE BIAS + SCREENING RANKS
    # ========================================================

    results_df[
        "Abs_Forecast_Bias"
    ] = (
        results_df[
            "Forecast_Bias"
        ]
        .abs()
    )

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

    results_df[
        "AIC_Rank"
    ] = (
        results_df[
            "AIC"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )

    results_df[
        "Screening_Score"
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
    # CREATE SHORTLIST
    # ========================================================

    selected_indices = set()

    shortlist_metrics = [
        "MAE",
        "RMSE",
        "Abs_Forecast_Bias",
        "AIC"
    ]

    for metric in shortlist_metrics:

        best_indices = (
            results_df[
                metric
            ]
            .nsmallest(
                top_k_per_metric
            )
            .index
        )

        selected_indices.update(
            best_indices
        )

    shortlist = (
        results_df
        .loc[
            sorted(
                selected_indices
            )
        ]
        .copy()
    )

    shortlist = (
        shortlist
        .sort_values(
            by=[
                "Screening_Score",
                "RMSE",
                "MAE"
            ]
        )
        .head(
            max_shortlist_size
        )
        .reset_index(
            drop=True
        )
    )

    results_df = (
        results_df
        .sort_values(
            by=[
                "Screening_Score",
                "RMSE",
                "MAE"
            ]
        )
        .reset_index(
            drop=True
        )
    )

    print(
        "SHORTLIST SIZE:",
        len(
            shortlist
        )
    )

    return (
        results_df,
        shortlist
    )


# ============================================================
# STAGE 2 — FULL ROLLING VALIDATION OF SHORTLIST
# ============================================================

def select_best_sarima_optimized(
    series,
    initial_train_weeks=104,
    horizon=13,
    step=13,
    screening_horizon=13,
    top_k_per_metric=2,
    max_shortlist_size=8
):
    """
    Two-stage SARIMA selection with strict convergence control.

    A shortlisted SARIMA is eligible for final selection only
    if every rolling-origin fit converges and complete rolling
    coverage is produced.

    Final SARIMA winner:
    1. Lowest pooled RMSE
    2. If effectively tied, lowest MAE
    3. If still tied, lowest absolute Forecast Bias
    4. If still tied, lower p + q + P + Q complexity
    """

    screening_results, shortlist = (
        screen_sarima_candidates(
            series=series,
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

    if shortlist.empty:

        print(
            "SARIMA fallback: no valid converged "
            "screening shortlist."
        )

        return (
            screening_results,
            pd.DataFrame(),
            None
        )

    folds = create_rolling_origins(
        series=series,
        initial_train_weeks=(
            initial_train_weeks
        ),
        horizon=horizon,
        step=step
    )

    expected_observations = sum(
        len(
            fold[
                "Test"
            ]
        )
        for fold in folds
    )

    print(
        "\nSARIMA ROLLING VALIDATION"
    )

    print(
        "=" * 80
    )

    print(
        "Shortlist size:",
        len(
            shortlist
        )
    )

    print(
        "Rolling folds:",
        len(
            folds
        )
    )

    print(
        "Expected rolling observations:",
        expected_observations
    )

    rolling_results = []

    excluded_nonconverged = 0
    excluded_other = 0

    for _, candidate in shortlist.iterrows():

        order = candidate[
            "Order"
        ]

        seasonal_order = candidate[
            "Seasonal_Order"
        ]

        print(
            "\nRolling validation:"
        )

        print(
            f"SARIMA{order}"
            f"{seasonal_order}"
        )

        actual_values = []
        forecast_values = []

        candidate_valid = True
        valid_folds = 0

        try:

            for fold_number, fold in enumerate(
                folds,
                start=1
            ):

                train = fold[
                    "Train"
                ]

                test = fold[
                    "Test"
                ]

                fitted = (
                    fit_sarima_if_converged(
                        train=train,
                        order=order,
                        seasonal_order=seasonal_order,
                        context=(
                            f"ROLLING FOLD "
                            f"{fold_number}/"
                            f"{len(folds)}"
                        )
                    )
                )

                if fitted is None:

                    candidate_valid = False
                    excluded_nonconverged += 1

                    print(
                        "CANDIDATE EXCLUDED: "
                        f"SARIMA{order}{seasonal_order} "
                        f"because fold {fold_number}/"
                        f"{len(folds)} did not converge."
                    )

                    break

                forecast = fitted.forecast(
                    steps=len(
                        test
                    )
                )

                forecast.index = test.index

                forecast_series = pd.Series(
                    forecast,
                    index=test.index,
                    dtype=float
                )

                if (
                    forecast_series.isna().any()
                    or
                    not forecast_series.map(
                        lambda value:
                            pd.notna(value)
                            and
                            float("-inf")
                            <
                            float(value)
                            <
                            float("inf")
                    ).all()
                ):

                    candidate_valid = False
                    excluded_other += 1

                    print(
                        "CANDIDATE EXCLUDED: "
                        f"SARIMA{order}{seasonal_order} "
                        f"produced invalid forecast values "
                        f"at fold {fold_number}/"
                        f"{len(folds)}."
                    )

                    break

                actual_values.extend(
                    test.values.tolist()
                )

                forecast_values.extend(
                    forecast_series.values.tolist()
                )

                valid_folds += 1

            if not candidate_valid:

                continue

            observations = len(
                actual_values
            )

            if (
                observations
                !=
                expected_observations
            ):

                excluded_other += 1

                print(
                    "CANDIDATE EXCLUDED: "
                    f"SARIMA{order}{seasonal_order} "
                    "has incomplete rolling coverage "
                    f"({observations}/"
                    f"{expected_observations})."
                )

                continue

            metrics = calculate_all_metrics(
                actual=actual_values,
                forecast=forecast_values
            )

            rolling_results.append({

                "Order":
                    order,

                "Seasonal_Order":
                    seasonal_order,

                "Converged":
                    True,

                "Valid_Folds":
                    valid_folds,

                "Observations":
                    observations,

                "MAE":
                    float(
                        metrics[
                            "MAE"
                        ]
                    ),

                "RMSE":
                    float(
                        metrics[
                            "RMSE"
                        ]
                    ),

                "MAPE":
                    (
                        float(
                            metrics[
                                "MAPE"
                            ]
                        )
                        if pd.notna(
                            metrics[
                                "MAPE"
                            ]
                        )
                        else None
                    ),

                "Forecast_Bias":
                    float(
                        metrics[
                            "Forecast_Bias"
                        ]
                    )
            })

            print(
                "VALID CANDIDATE: "
                f"SARIMA{order}{seasonal_order} "
                f"| folds={valid_folds}/"
                f"{len(folds)} "
                "| all fits converged"
            )

        except Exception as error:

            excluded_other += 1

            print(
                "CANDIDATE EXCLUDED: "
                f"SARIMA{order}{seasonal_order} "
                f"| rolling validation error: "
                f"{error}"
            )

    print(
        "\nSARIMA ROLLING SUMMARY"
    )

    print(
        "-" * 80
    )

    print(
        "Shortlisted candidates:",
        len(
            shortlist
        )
    )

    print(
        "Fully converged valid candidates:",
        len(
            rolling_results
        )
    )

    print(
        "Candidates excluded for "
        "non-converged fold:",
        excluded_nonconverged
    )

    print(
        "Candidates excluded for "
        "other validation issues:",
        excluded_other
    )

    if len(
        rolling_results
    ) == 0:

        print(
            "SARIMA fallback: no shortlisted candidate "
            "completed every rolling fold with convergence. "
            "SARIMA is unavailable for final comparison."
        )

        return (
            screening_results,
            pd.DataFrame(),
            None
        )

    rolling_df = pd.DataFrame(
        rolling_results
    )

    rolling_df[
        "Abs_Forecast_Bias"
    ] = (
        rolling_df[
            "Forecast_Bias"
        ]
        .abs()
    )

    # ========================================================
    # REPORTING RANKS ONLY
    # ========================================================

    rolling_df[
        "MAE_Rank"
    ] = (
        rolling_df[
            "MAE"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )

    rolling_df[
        "RMSE_Rank"
    ] = (
        rolling_df[
            "RMSE"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )

    rolling_df[
        "Bias_Rank"
    ] = (
        rolling_df[
            "Abs_Forecast_Bias"
        ]
        .rank(
            method="min",
            ascending=True
        )
    )

    rolling_df[
        "Selection_Score"
    ] = (
        rolling_df[
            "MAE_Rank"
        ]
        +
        rolling_df[
            "RMSE_Rank"
        ]
        +
        rolling_df[
            "Bias_Rank"
        ]
    )

    rolling_df[
        "Model_Complexity"
    ] = rolling_df.apply(
        lambda row:
            int(
                row[
                    "Order"
                ][0]
                +
                row[
                    "Order"
                ][2]
                +
                row[
                    "Seasonal_Order"
                ][0]
                +
                row[
                    "Seasonal_Order"
                ][2]
            ),
        axis=1
    )

    # ========================================================
    # METRIC-STABLE FINAL SARIMA SELECTION
    # ========================================================

    relative_tolerance = 1e-6
    absolute_tolerance = 1e-9

    def keep_effective_ties(
        dataframe,
        metric
    ):

        best_value = float(
            dataframe[
                metric
            ].min()
        )

        tolerance = max(
            absolute_tolerance,
            abs(
                best_value
            )
            *
            relative_tolerance
        )

        return (
            dataframe[
                dataframe[
                    metric
                ]
                <=
                (
                    best_value
                    +
                    tolerance
                )
            ]
            .copy()
        )

    finalists = rolling_df.copy()

    # 1. RMSE
    finalists = keep_effective_ties(
        finalists,
        "RMSE"
    )

    # 2. MAE
    if len(
        finalists
    ) > 1:

        finalists = keep_effective_ties(
            finalists,
            "MAE"
        )

    # 3. Absolute Forecast Bias
    if len(
        finalists
    ) > 1:

        finalists = keep_effective_ties(
            finalists,
            "Abs_Forecast_Bias"
        )

    # 4. Lower complexity
    if len(
        finalists
    ) > 1:

        minimum_complexity = (
            finalists[
                "Model_Complexity"
            ]
            .min()
        )

        finalists = (
            finalists[
                finalists[
                    "Model_Complexity"
                ]
                ==
                minimum_complexity
            ]
            .copy()
        )

    finalists = (
        finalists
        .sort_values(
            by=[
                "RMSE",
                "MAE",
                "Abs_Forecast_Bias",
                "Model_Complexity"
            ],
            ascending=[
                True,
                True,
                True,
                True
            ]
        )
    )

    best_index = (
        finalists
        .index[0]
    )

    rolling_df[
        "Selected"
    ] = False

    rolling_df.loc[
        best_index,
        "Selected"
    ] = True

    rolling_df = (
        rolling_df
        .sort_values(
            by=[
                "Selected",
                "RMSE",
                "MAE",
                "Abs_Forecast_Bias",
                "Model_Complexity"
            ],
            ascending=[
                False,
                True,
                True,
                True,
                True
            ]
        )
        .reset_index(
            drop=True
        )
    )

    best = (
        rolling_df[
            rolling_df[
                "Selected"
            ]
            ==
            True
        ]
        .iloc[0]
    )

    best_configuration = {

        "Order":
            best[
                "Order"
            ],

        "Seasonal_Order":
            best[
                "Seasonal_Order"
            ],

        "Converged":
            True,

        "Valid_Folds":
            int(
                best[
                    "Valid_Folds"
                ]
            ),

        "Observations":
            int(
                best[
                    "Observations"
                ]
            ),

        "MAE":
            float(
                best[
                    "MAE"
                ]
            ),

        "RMSE":
            float(
                best[
                    "RMSE"
                ]
            ),

        "MAPE":
            (
                float(
                    best[
                        "MAPE"
                    ]
                )
                if pd.notna(
                    best[
                        "MAPE"
                    ]
                )
                else None
            ),

        "Forecast_Bias":
            float(
                best[
                    "Forecast_Bias"
                ]
            ),

        "Selection_Score":
            float(
                best[
                    "Selection_Score"
                ]
            ),

        "Model_Complexity":
            int(
                best[
                    "Model_Complexity"
                ]
            ),

        "Selection_Rule":
            (
                "Only fully converged rolling candidates "
                "are eligible. Lowest pooled RMSE; "
                "tie-breakers: MAE, absolute Forecast Bias, "
                "then lower SARIMA complexity."
            )
    }

    print(
        "\nSELECTED SARIMA:"
    )

    print(
        f"SARIMA"
        f"{best_configuration['Order']}"
        f"{best_configuration['Seasonal_Order']}"
    )

    print(
        "Converged across all folds:",
        best_configuration[
            "Converged"
        ]
    )

    print(
        "Valid folds:",
        best_configuration[
            "Valid_Folds"
        ]
    )

    return (
        screening_results,
        rolling_df,
        best_configuration
    )
