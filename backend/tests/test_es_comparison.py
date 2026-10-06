import pandas as pd

from app.data_loader import load_multi_year_sales

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.exponential_smoothing import (
    forecast_exponential_smoothing
)

from analytics.forecasting.metrics import (
    calculate_all_metrics
)


PRODUCT_ID = "809-ABB-G3T-001"
TEST_WEEKS = 26


sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)

series = (
    panel[
        panel["invoice_item_id"] == PRODUCT_ID
    ]
    .sort_values("invoice_date")
    .set_index("invoice_date")[
        "weekly_sales_qty"
    ]
    .asfreq("W-SUN")
)


train = series.iloc[:-TEST_WEEKS]
test = series.iloc[-TEST_WEEKS:]


configurations = [
    {
        "name": "Seasonal Only",
        "trend": None,
        "damped": False
    },
    {
        "name": "Additive Trend",
        "trend": "add",
        "damped": False
    },
    {
        "name": "Damped Trend",
        "trend": "add",
        "damped": True
    }
]


results = []


for config in configurations:

    try:

        forecast, model = (
            forecast_exponential_smoothing(
                train_series=train,
                forecast_horizon=len(test),
                trend=config["trend"],
                seasonal="add",
                damped_trend=config["damped"],
                seasonal_periods=52
            )
        )

        forecast.index = test.index

        metrics = calculate_all_metrics(
            actual=test.values,
            forecast=forecast.values
        )

        results.append({
            "Model": config["name"],
            "MAE": float(metrics["MAE"]),
            "RMSE": float(metrics["RMSE"]),
            "MAPE": float(metrics["MAPE"]),
            "Forecast_Bias": float(
                metrics["Forecast_Bias"]
            )
        })

    except Exception as error:

        print(
            f"{config['name']} failed:",
            error
        )


results_df = pd.DataFrame(results)

print("\nEXPONENTIAL SMOOTHING COMPARISON")
print("=" * 70)

print(
    results_df
    .sort_values("RMSE")
    .to_string(index=False)
)