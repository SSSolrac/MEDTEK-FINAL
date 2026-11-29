import math


def _valid_metric(value):
    """
    Check whether a metric value is usable.
    """

    if value is None:
        return False

    try:
        return not math.isnan(float(value))
    except (TypeError, ValueError):
        return False


def select_forecast_model(
    es_metrics,
    sarima_metrics
):
    """
    Select the better forecasting model between
    Exponential Smoothing and SARIMA.

    Primary decision metrics:
    1. MAE
    2. RMSE
    3. Absolute Forecast Bias

    MAPE is retained for reporting but is NOT used
    as a primary selection metric because products
    with zero or very small actual sales can produce
    unstable MAPE values.

    Returns:
        dictionary containing:
        - Selected_Model
        - ES_Wins
        - SARIMA_Wins
        - Selection_Reason
    """

    # ========================================================
    # HANDLE FAILED / MISSING MODELS
    # ========================================================

    if es_metrics is None and sarima_metrics is None:

        return {
            "Selected_Model": "NO_VALID_MODEL",
            "ES_Wins": 0,
            "SARIMA_Wins": 0,
            "Selection_Reason": (
                "Both forecasting models failed."
            )
        }

    if es_metrics is None:

        return {
            "Selected_Model": "SARIMA",
            "ES_Wins": 0,
            "SARIMA_Wins": 3,
            "Selection_Reason": (
                "Exponential Smoothing failed; "
                "SARIMA produced valid forecasts."
            )
        }

    if sarima_metrics is None:

        return {
            "Selected_Model": "EXPONENTIAL_SMOOTHING",
            "ES_Wins": 3,
            "SARIMA_Wins": 0,
            "Selection_Reason": (
                "SARIMA failed; Exponential Smoothing "
                "produced valid forecasts."
            )
        }


    es_wins = 0
    sarima_wins = 0

    winning_metrics = []


    # ========================================================
    # 1. MAE
    # ========================================================

    es_mae = es_metrics.get("MAE")
    sarima_mae = sarima_metrics.get("MAE")

    if (
        _valid_metric(es_mae)
        and
        _valid_metric(sarima_mae)
    ):

        if sarima_mae < es_mae:

            sarima_wins += 1
            winning_metrics.append(
                "SARIMA lower MAE"
            )

        elif es_mae < sarima_mae:

            es_wins += 1
            winning_metrics.append(
                "ES lower MAE"
            )


    # ========================================================
    # 2. RMSE
    # ========================================================

    es_rmse = es_metrics.get("RMSE")
    sarima_rmse = sarima_metrics.get("RMSE")

    if (
        _valid_metric(es_rmse)
        and
        _valid_metric(sarima_rmse)
    ):

        if sarima_rmse < es_rmse:

            sarima_wins += 1
            winning_metrics.append(
                "SARIMA lower RMSE"
            )

        elif es_rmse < sarima_rmse:

            es_wins += 1
            winning_metrics.append(
                "ES lower RMSE"
            )


    # ========================================================
    # 3. ABSOLUTE FORECAST BIAS
    # ========================================================

    es_bias = es_metrics.get(
        "Forecast_Bias"
    )

    sarima_bias = sarima_metrics.get(
        "Forecast_Bias"
    )

    if (
        _valid_metric(es_bias)
        and
        _valid_metric(sarima_bias)
    ):

        es_abs_bias = abs(
            float(es_bias)
        )

        sarima_abs_bias = abs(
            float(sarima_bias)
        )

        if sarima_abs_bias < es_abs_bias:

            sarima_wins += 1
            winning_metrics.append(
                "SARIMA lower absolute bias"
            )

        elif es_abs_bias < sarima_abs_bias:

            es_wins += 1
            winning_metrics.append(
                "ES lower absolute bias"
            )


    # ========================================================
    # FINAL MODEL SELECTION
    # ========================================================

    if sarima_wins > es_wins:

        selected_model = "SARIMA"

    elif es_wins > sarima_wins:

        selected_model = (
            "EXPONENTIAL_SMOOTHING"
        )

    else:

        # ----------------------------------------------------
        # Tie breaker:
        # use RMSE if both RMSE values are available.
        # ----------------------------------------------------

        if (
            _valid_metric(es_rmse)
            and
            _valid_metric(sarima_rmse)
        ):

            if sarima_rmse <= es_rmse:

                selected_model = "SARIMA"

                winning_metrics.append(
                    "Tie resolved using lower RMSE"
                )

            else:

                selected_model = (
                    "EXPONENTIAL_SMOOTHING"
                )

                winning_metrics.append(
                    "Tie resolved using lower RMSE"
                )

        else:

            selected_model = (
                "NO_VALID_MODEL"
            )


    # ========================================================
    # RETURN RESULT
    # ========================================================

    return {
        "Selected_Model":
            selected_model,

        "ES_Wins":
            es_wins,

        "SARIMA_Wins":
            sarima_wins,

        "Selection_Reason":
            "; ".join(
                winning_metrics
            )
    }