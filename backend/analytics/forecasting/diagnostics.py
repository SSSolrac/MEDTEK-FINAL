import pandas as pd

from statsmodels.tsa.stattools import adfuller
from statsmodels.tsa.seasonal import seasonal_decompose
from statsmodels.stats.diagnostic import acorr_ljungbox
import numpy as np

def adf_stationarity_test(series: pd.Series):
    """
    Augmented Dickey-Fuller stationarity test.

    Null hypothesis:
    The series has a unit root / is non-stationary.

    p <= 0.05:
    Reject null -> evidence of stationarity.
    """

    series = series.dropna()

    result = adfuller(
    series,
    autolag="AIC",
    result_object=False
)

    return {
        "ADF_Statistic": float(result[0]),
        "P_Value": float(result[1]),
        "Used_Lags": int(result[2]),
        "Observations": int(result[3]),
        "Critical_1pct": float(result[4]["1%"]),
        "Critical_5pct": float(result[4]["5%"]),
        "Critical_10pct": float(result[4]["10%"]),
        "Stationary_5pct": bool(result[1] <= 0.05)
    }


def run_stationarity_diagnostics(
    series: pd.Series,
    seasonal_period: int = 52
):
    """
    Test:
    1. Original series
    2. First difference
    3. Seasonal difference
    4. First + seasonal difference
    """

    series = series.dropna()

    diagnostics = {}

    diagnostics["ORIGINAL"] = (
        adf_stationarity_test(series)
    )

    first_diff = (
        series.diff()
        .dropna()
    )

    diagnostics["FIRST_DIFF"] = (
        adf_stationarity_test(first_diff)
    )

    seasonal_diff = (
        series.diff(seasonal_period)
        .dropna()
    )

    diagnostics["SEASONAL_DIFF"] = (
        adf_stationarity_test(seasonal_diff)
    )

    combined_diff = (
        series
        .diff()
        .diff(seasonal_period)
        .dropna()
    )

    diagnostics["FIRST_PLUS_SEASONAL_DIFF"] = (
        adf_stationarity_test(combined_diff)
    )

    return diagnostics


def decompose_series(
    series: pd.Series,
    seasonal_period: int = 52
):
    """
    Additive seasonal decomposition.
    """

    series = series.dropna()

    result = seasonal_decompose(
        series,
        model="additive",
        period=seasonal_period
    )

    return result

def sarima_residual_diagnostics(
    fitted_model,
    lags=(10, 20, 40),
    model_df=0
):
    """
    Evaluate whether SARIMA residuals still contain
    serial correlation.

    Ljung-Box:
    p > 0.05 = no significant evidence of
               remaining autocorrelation.
    """

    residuals = pd.Series(
        fitted_model.resid
    ).dropna()

    # Remove initialization/burn-in residuals
    burn = getattr(
        fitted_model,
        "loglikelihood_burn",
        0
    )

    if burn > 0:
        residuals = residuals.iloc[burn:]

    ljung_box = acorr_ljungbox(
        residuals,
        lags=list(lags),
        model_df=model_df,
        return_df=True
    )

    return {
        "Residual_Count": len(residuals),
        "Residual_Mean": float(
            residuals.mean()
        ),
        "Residual_Std": float(
            residuals.std()
        ),
        "Ljung_Box": ljung_box
    }