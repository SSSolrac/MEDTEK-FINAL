from analytics.forecasting.metrics import (
    calculate_mae,
    calculate_rmse,
    calculate_mape,
    calculate_forecast_bias,
    calculate_all_metrics
)


actual = [
    100,
    120,
    80
]

forecast = [
    90,
    130,
    85
]


print("\nFORECAST METRIC TEST")
print("=" * 50)

print(
    "MAE:",
    calculate_mae(
        actual,
        forecast
    )
)

print(
    "RMSE:",
    calculate_rmse(
        actual,
        forecast
    )
)

print(
    "MAPE:",
    calculate_mape(
        actual,
        forecast
    )
)

print(
    "Forecast Bias:",
    calculate_forecast_bias(
        actual,
        forecast
    )
)


print("\nALL METRICS")
print("=" * 50)

print(
    calculate_all_metrics(
        actual,
        forecast
    )
)