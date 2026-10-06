import pandas as pd

from statsmodels.tsa.holtwinters import ExponentialSmoothing


def fit_exponential_smoothing(
    train_series: pd.Series,
    trend=None,
    seasonal="add",
    damped_trend=False,
    seasonal_periods=52
):
    """
    Fit an Exponential Smoothing model.
    """

    model = ExponentialSmoothing(
        train_series,
        trend=trend,
        damped_trend=damped_trend if trend is not None else False,
        seasonal=seasonal,
        seasonal_periods=seasonal_periods,
        initialization_method="estimated"
    )

    return model.fit(
        optimized=True
    )


def forecast_exponential_smoothing(
    train_series,
    forecast_horizon,
    trend=None,
    seasonal="add",
    damped_trend=False,
    seasonal_periods=52
):
    fitted_model = fit_exponential_smoothing(
        train_series=train_series,
        trend=trend,
        seasonal=seasonal,
        damped_trend=damped_trend,
        seasonal_periods=seasonal_periods
    )

    forecast = fitted_model.forecast(
        forecast_horizon
    )

    return forecast, fitted_model