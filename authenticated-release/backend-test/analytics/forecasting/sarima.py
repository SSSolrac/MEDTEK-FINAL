import warnings
import numpy as np
import pandas as pd

from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.stats.diagnostic import acorr_ljungbox

from analytics.forecasting.metrics import (
    calculate_all_metrics
)


def fit_sarima(
    train,
    order,
    seasonal_order
):
    """
    Fit one specified SARIMA model.
    """

    D = seasonal_order[1]

    trend = (
        "c"
        if D == 0
        else "n"
    )

    model = SARIMAX(
        train,
        order=order,
        seasonal_order=seasonal_order,
        trend=trend,
        enforce_stationarity=True,
        enforce_invertibility=True
    )

    fitted = model.fit(
        disp=False,
        maxiter=200
    )

    return fitted


def search_sarima_models(
    train,
    test,
    seasonal_period=52
):
    """
    Controlled SARIMA search.

    Based on current diagnostics:
    d = 0

    Search:
    p, q = 0, 1, 2
    P, Q = 0, 1
    D = 0, 1
    """

    results = []

    for p in [0, 1, 2]:
        for q in [0, 1, 2]:
            for P in [0, 1]:
                for Q in [0, 1]:
                    for D in [0, 1]:

                        order = (
                            p,
                            0,
                            q
                        )

                        seasonal_order = (
                            P,
                            D,
                            Q,
                            seasonal_period
                        )

                        # Avoid completely empty model
                        if (
                            p == 0 and
                            q == 0 and
                            P == 0 and
                            Q == 0
                        ):
                            continue

                        try:

                            trend = (
                                "c"
                                if D == 0
                                else "n"
                            )

                            with warnings.catch_warnings():

                                warnings.simplefilter(
                                    "ignore",
                                    ConvergenceWarning
                                )

                                model = SARIMAX(
                                    train,
                                    order=order,
                                    seasonal_order=seasonal_order,
                                    trend=trend,
                                    enforce_stationarity=True,
                                    enforce_invertibility=True
                                )

                                fitted = model.fit(
                                    disp=False,
                                    maxiter=200
                                )

                            if not fitted.mle_retvals.get(
                                "converged",
                                False
                            ):
                                continue

                            forecast = fitted.forecast(
                                steps=len(test)
                            )

                            forecast.index = test.index

                            metrics = calculate_all_metrics(
                                actual=test.values,
                                forecast=forecast.values
                            )

                            results.append({
                                "p": p,
                                "d": 0,
                                "q": q,
                                "P": P,
                                "D": D,
                                "Q": Q,
                                "s": seasonal_period,
                                "AIC": float(
                                    fitted.aic
                                ),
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
                                    metrics[
                                        "Forecast_Bias"
                                    ]
                                )
                            })

                        except Exception as error:

                            print(
                                f"Failed: "
                                f"{order} "
                                f"{seasonal_order} "
                                f"| {error}"
                            )

    return pd.DataFrame(results)


def validate_sarima_candidate(
    train,
    order,
    seasonal_order,
    lags=(10, 20, 40)
):
    """
    Validate a SARIMA model using standardized
    one-step-ahead forecast errors.

    Ljung-Box:
    p > 0.05 means no significant evidence
    of remaining autocorrelation.
    """

    fitted = fit_sarima(
        train=train,
        order=order,
        seasonal_order=seasonal_order
    )

    residuals = pd.Series(
        fitted.filter_results
        .standardized_forecasts_error[0]
    )

    burn = getattr(
        fitted,
        "loglikelihood_burn",
        0
    )

    if burn > 0:
        residuals = residuals.iloc[burn:]

    residuals = (
        residuals
        .replace(
            [np.inf, -np.inf],
            np.nan
        )
        .dropna()
    )

    p, d, q = order
    P, D, Q, s = seasonal_order

    model_df = (
        p + q + P + Q
    )

    ljung = acorr_ljungbox(
        residuals,
        lags=list(lags),
        model_df=model_df,
        return_df=True
    )

    return {
        "Residual_Mean": float(
            residuals.mean()
        ),

        "Residual_Std": float(
            residuals.std()
        ),

        "LB_pvalue_10": float(
            ljung.loc[10, "lb_pvalue"]
        ),

        "LB_pvalue_20": float(
            ljung.loc[20, "lb_pvalue"]
        ),

        "LB_pvalue_40": float(
            ljung.loc[40, "lb_pvalue"]
        ),

        "Residuals_Pass": bool(
            (
                ljung["lb_pvalue"]
                > 0.05
            ).all()
        )
    }