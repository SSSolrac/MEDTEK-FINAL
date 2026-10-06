from analytics.forecasting.es_selection import (
    select_best_es_configuration
)

from analytics.forecasting.sarima_selection import (
    select_best_sarima_configuration
)

from analytics.forecasting.model_selection import (
    select_forecast_model
)


def select_best_forecasting_model(
    series,
    seasonal_periods=52,
    initial_train_weeks=104,
    horizon=13,
    step=13
):
    """
    Complete forecasting model-selection pipeline.

    1. Select best Exponential Smoothing configuration
    2. Select best SARIMA configuration
    3. Compare best ES vs best SARIMA
    4. Return final selected model
    """

    # ========================================================
    # BEST EXPONENTIAL SMOOTHING
    # ========================================================

    es_results, best_es = (
        select_best_es_configuration(
            series=series,
            seasonal_periods=seasonal_periods,
            initial_train_weeks=initial_train_weeks,
            horizon=horizon,
            step=step
        )
    )


    # ========================================================
    # BEST SARIMA
    # ========================================================

    sarima_results, best_sarima = (
        select_best_sarima_configuration(
            series=series,
            initial_train_weeks=initial_train_weeks,
            horizon=horizon,
            step=step
        )
    )


    # ========================================================
    # CONVERT ES RESULT TO COMMON METRIC FORMAT
    # ========================================================

    if best_es is not None:

        es_metrics = {
            "MAE":
                best_es["MAE"],

            "RMSE":
                best_es["RMSE"],

            "MAPE":
                best_es["MAPE"],

            "Forecast_Bias":
                best_es["Forecast_Bias"]
        }

    else:

        es_metrics = None


    # ========================================================
    # CONVERT SARIMA RESULT TO COMMON METRIC FORMAT
    # ========================================================

    if best_sarima is not None:

        sarima_metrics = {
            "MAE":
                best_sarima["MAE"],

            "RMSE":
                best_sarima["RMSE"],

            "MAPE":
                best_sarima["MAPE"],

            "Forecast_Bias":
                best_sarima["Forecast_Bias"]
        }

    else:

        sarima_metrics = None


    # ========================================================
    # FINAL ES VS SARIMA SELECTION
    # ========================================================

    final_selection = (
        select_forecast_model(
            es_metrics=es_metrics,
            sarima_metrics=sarima_metrics
        )
    )


    # ========================================================
    # BUILD FINAL RESULT
    # ========================================================

    result = {

        "Selected_Model":
            final_selection[
                "Selected_Model"
            ],

        "ES_Wins":
            final_selection[
                "ES_Wins"
            ],

        "SARIMA_Wins":
            final_selection[
                "SARIMA_Wins"
            ],

        "Selection_Reason":
            final_selection[
                "Selection_Reason"
            ],

        "Best_ES":
            best_es,

        "Best_SARIMA":
            best_sarima
    }


    # ========================================================
    # SELECTED CONFIGURATION
    # ========================================================

    if (
        result["Selected_Model"]
        ==
        "SARIMA"
    ):

        result[
            "Selected_Configuration"
        ] = best_sarima

    elif (
        result["Selected_Model"]
        ==
        "EXPONENTIAL_SMOOTHING"
    ):

        result[
            "Selected_Configuration"
        ] = best_es

    else:

        result[
            "Selected_Configuration"
        ] = None


    return (
        result,
        es_results,
        sarima_results
    )