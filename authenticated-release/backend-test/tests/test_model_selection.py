from analytics.forecasting.model_selection import (
    select_forecast_model
)


# ============================================================
# TEST 1
# 809-ABB-G3T-001
# Expected: SARIMA
# ============================================================

es_metrics_1 = {
    "MAE": 71.322625,
    "RMSE": 93.450087,
    "MAPE": 109.200425,
    "Forecast_Bias": -0.613888
}

sarima_metrics_1 = {
    "MAE": 57.021231,
    "RMSE": 87.083651,
    "MAPE": 78.416885,
    "Forecast_Bias": -0.082943
}


result_1 = select_forecast_model(
    es_metrics_1,
    sarima_metrics_1
)


print(
    "\nTEST 1 — 809-ABB-G3T-001"
)

print(
    "=" * 70
)

print(
    result_1
)


# ============================================================
# TEST 2
# 500-JAR-PRE-001
#
# ES:
# RMSE better
# Bias better
#
# SARIMA:
# MAE better
#
# Expected: ES
# ============================================================

es_metrics_2 = {
    "MAE": 11.954899,
    "RMSE": 16.438761,
    "MAPE": 54.639872,
    "Forecast_Bias": 0.565436
}

sarima_metrics_2 = {
    "MAE": 11.501011,
    "RMSE": 17.344974,
    "MAPE": 46.104115,
    "Forecast_Bias": 1.308360
}


result_2 = select_forecast_model(
    es_metrics_2,
    sarima_metrics_2
)


print(
    "\nTEST 2 — 500-JAR-PRE-001"
)

print(
    "=" * 70
)

print(
    result_2
)


# ============================================================
# TEST 3
# 500-JAR-REP-001
#
# ES:
# RMSE better
#
# SARIMA:
# MAE better
# Bias better
#
# Expected: SARIMA
# ============================================================

es_metrics_3 = {
    "MAE": 2.386768,
    "RMSE": 2.912541,
    "MAPE": 29.215896,
    "Forecast_Bias": 0.391421
}

sarima_metrics_3 = {
    "MAE": 2.340478,
    "RMSE": 2.928830,
    "MAPE": 27.775789,
    "Forecast_Bias": 0.338864
}


result_3 = select_forecast_model(
    es_metrics_3,
    sarima_metrics_3
)


print(
    "\nTEST 3 — 500-JAR-REP-001"
)

print(
    "=" * 70
)

print(
    result_3
)


# ============================================================
# TEST 4
# ES failure
# Expected: SARIMA
# ============================================================

result_4 = select_forecast_model(
    None,
    sarima_metrics_1
)


print(
    "\nTEST 4 — ES FAILURE"
)

print(
    "=" * 70
)

print(
    result_4
)


# ============================================================
# TEST 5
# SARIMA failure
# Expected: ES
# ============================================================

result_5 = select_forecast_model(
    es_metrics_1,
    None
)


print(
    "\nTEST 5 — SARIMA FAILURE"
)

print(
    "=" * 70
)

print(
    result_5
)


# ============================================================
# ASSERTIONS
# ============================================================

assert (
    result_1["Selected_Model"]
    == "SARIMA"
)

assert (
    result_2["Selected_Model"]
    == "EXPONENTIAL_SMOOTHING"
)

assert (
    result_3["Selected_Model"]
    == "SARIMA"
)

assert (
    result_4["Selected_Model"]
    == "SARIMA"
)

assert (
    result_5["Selected_Model"]
    == "EXPONENTIAL_SMOOTHING"
)


print(
    "\n"
    + "=" * 70
)

print(
    "ALL MODEL SELECTION TESTS PASSED"
)

print(
    "=" * 70
)