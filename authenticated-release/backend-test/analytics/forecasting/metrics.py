import numpy as np


def calculate_mae(actual, forecast):
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)

    return np.mean(
        np.abs(actual - forecast)
    )


def calculate_rmse(actual, forecast):
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)

    return np.sqrt(
        np.mean(
            (actual - forecast) ** 2
        )
    )


def calculate_mape(actual, forecast):
    """
    Calculate MAPE using only observations
    where actual value is not zero.
    """

    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)

    valid = actual != 0

    if valid.sum() == 0:
        return np.nan

    return (
        np.mean(
            np.abs(
                (actual[valid] - forecast[valid])
                / actual[valid]
            )
        )
        * 100
    )


def calculate_forecast_bias(actual, forecast):
    """
    Mean forecast error.

    Positive bias = underforecasting.
    Negative bias = overforecasting.
    """

    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)

    return np.mean(
        actual - forecast
    )

def calculate_all_metrics(actual, forecast):
    return {
        "MAE": calculate_mae(
            actual,
            forecast
        ),
        "RMSE": calculate_rmse(
            actual,
            forecast
        ),
        "MAPE": calculate_mape(
            actual,
            forecast
        ),
        "Forecast_Bias": calculate_forecast_bias(
            actual,
            forecast
        )
    }