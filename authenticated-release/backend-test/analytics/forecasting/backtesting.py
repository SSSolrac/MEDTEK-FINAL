import pandas as pd

from analytics.forecasting.metrics import (
    calculate_all_metrics
)

from analytics.forecasting.exponential_smoothing import (
    forecast_exponential_smoothing
)

from analytics.forecasting.sarima import (
    fit_sarima
)


def create_rolling_origins(
    series,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Create expanding-window rolling-origin folds.

    Example:
    Train 104 weeks -> test next 13
    Train 117 weeks -> test next 13
    Train 130 weeks -> test next 13
    """

    folds = []

    train_end = initial_train_weeks
    fold_number = 1

    while train_end + horizon <= len(series):

        train = series.iloc[:train_end]

        test = series.iloc[
            train_end:
            train_end + horizon
        ]

        folds.append({
            "Fold": fold_number,
            "Train": train,
            "Test": test
        })

        train_end += step
        fold_number += 1

    return folds


def backtest_exponential_smoothing(
    series,
    trend=None,
    damped_trend=False,
    seasonal_periods=52,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Rolling-origin backtest for one
    Exponential Smoothing configuration.

    Returns:
    1. Fold-level metrics
    2. Week-level predictions
    """

    folds = create_rolling_origins(
        series=series,
        initial_train_weeks=initial_train_weeks,
        horizon=horizon,
        step=step
    )

    results = []
    prediction_rows = []

    for fold in folds:

        train = fold["Train"]
        test = fold["Test"]

        try:

            forecast, fitted = (
                forecast_exponential_smoothing(
                    train_series=train,
                    forecast_horizon=len(test),
                    trend=trend,
                    seasonal="add",
                    damped_trend=damped_trend,
                    seasonal_periods=seasonal_periods
                )
            )

            forecast.index = test.index

            # Store every forecasted week
            for date, actual, predicted in zip(
                test.index,
                test.values,
                forecast.values
            ):

                prediction_rows.append({
                    "Fold": fold["Fold"],
                    "Date": date,
                    "Actual": float(actual),
                    "Forecast": float(predicted)
                })

            # Fold-level metrics
            metrics = calculate_all_metrics(
                actual=test.values,
                forecast=forecast.values
            )

            results.append({
                "Fold": fold["Fold"],

                "Train_Start": train.index.min(),
                "Train_End": train.index.max(),

                "Test_Start": test.index.min(),
                "Test_End": test.index.max(),

                "MAE": float(
                    metrics["MAE"]
                ),

                "RMSE": float(
                    metrics["RMSE"]
                ),

                "MAPE": float(
                    metrics["MAPE"]
                ),

                "Forecast_Bias": float(
                    metrics["Forecast_Bias"]
                )
            })

        except Exception as error:

            print(
                f"ES Fold {fold['Fold']} failed:",
                error
            )

    return (
        pd.DataFrame(results),
        pd.DataFrame(prediction_rows)
    )


def backtest_sarima(
    series,
    order,
    seasonal_order,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Rolling-origin backtest for one
    fixed SARIMA configuration.

    Returns:
    1. Fold-level metrics
    2. Week-level predictions
    """

    folds = create_rolling_origins(
        series=series,
        initial_train_weeks=initial_train_weeks,
        horizon=horizon,
        step=step
    )

    results = []
    prediction_rows = []

    for fold in folds:

        train = fold["Train"]
        test = fold["Test"]

        try:

            fitted = fit_sarima(
                train=train,
                order=order,
                seasonal_order=seasonal_order
            )

            forecast = fitted.forecast(
                steps=len(test)
            )

            forecast.index = test.index

            # Store every forecasted week
            for date, actual, predicted in zip(
                test.index,
                test.values,
                forecast.values
            ):

                prediction_rows.append({
                    "Fold": fold["Fold"],
                    "Date": date,
                    "Actual": float(actual),
                    "Forecast": float(predicted)
                })

            # Fold-level metrics
            metrics = calculate_all_metrics(
                actual=test.values,
                forecast=forecast.values
            )

            results.append({
                "Fold": fold["Fold"],

                "Train_Start": train.index.min(),
                "Train_End": train.index.max(),

                "Test_Start": test.index.min(),
                "Test_End": test.index.max(),

                "MAE": float(
                    metrics["MAE"]
                ),

                "RMSE": float(
                    metrics["RMSE"]
                ),

                "MAPE": float(
                    metrics["MAPE"]
                ),

                "Forecast_Bias": float(
                    metrics["Forecast_Bias"]
                )
            })

        except Exception as error:

            print(
                f"SARIMA Fold {fold['Fold']} failed:",
                error
            )

    return (
        pd.DataFrame(results),
        pd.DataFrame(prediction_rows)
    )


def summarize_backtest(
    results,
    model_name
):
    """
    Average the fold-level metrics.
    """

    if results.empty:

        return {
            "Model": model_name,
            "Folds": 0,
            "MAE": None,
            "RMSE": None,
            "MAPE": None,
            "Forecast_Bias": None
        }

    return {
        "Model": model_name,

        "Folds": len(results),

        "MAE": float(
            results["MAE"].mean()
        ),

        "RMSE": float(
            results["RMSE"].mean()
        ),

        "MAPE": float(
            results["MAPE"].mean()
        ),

        "Forecast_Bias": float(
            results["Forecast_Bias"].mean()
        )
    }


def pool_backtest_predictions(
    predictions,
    model_name
):
    """
    Calculate one pooled set of metrics
    across all forecasted weeks from all folds.

    This is useful because it evaluates all
    rolling-origin predictions together.
    """

    if predictions.empty:

        return {
            "Model": model_name,
            "Observations": 0,
            "MAE": None,
            "RMSE": None,
            "MAPE": None,
            "Forecast_Bias": None
        }

    metrics = calculate_all_metrics(
        actual=predictions["Actual"].values,
        forecast=predictions["Forecast"].values
    )

    return {
        "Model": model_name,

        "Observations": len(predictions),

        "MAE": float(
            metrics["MAE"]
        ),

        "RMSE": float(
            metrics["RMSE"]
        ),

        "MAPE": float(
            metrics["MAPE"]
        ),

        "Forecast_Bias": float(
            metrics["Forecast_Bias"]
        )
    }