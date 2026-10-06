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


product_series = (
    panel[
        panel["invoice_item_id"] == PRODUCT_ID
    ]
    .sort_values("invoice_date")
    .set_index("invoice_date")[
        "weekly_sales_qty"
    ]
)

product_series = product_series.asfreq("W-SUN")


print("\nPRODUCT")
print("=" * 50)

print(PRODUCT_ID)

print(
    "Total observations:",
    len(product_series)
)


# --------------------------------
# TRAIN / TEST SPLIT
# --------------------------------

train = product_series.iloc[
    :-TEST_WEEKS
]

test = product_series.iloc[
    -TEST_WEEKS:
]


print("\nTRAIN / TEST")
print("=" * 50)

print(
    "Train observations:",
    len(train)
)

print(
    "Test observations:",
    len(test)
)

print(
    "Train start:",
    train.index.min()
)

print(
    "Train end:",
    train.index.max()
)

print(
    "Test start:",
    test.index.min()
)

print(
    "Test end:",
    test.index.max()
)


# --------------------------------
# FORECAST
# --------------------------------

forecast, model = (
    forecast_exponential_smoothing(
        train_series=train,
        forecast_horizon=len(test),
        seasonal_periods=52
    )
)


# Make forecast index match test
forecast.index = test.index


# --------------------------------
# METRICS
# --------------------------------

metrics = calculate_all_metrics(
    actual=test.values,
    forecast=forecast.values
)


print("\nEXPONENTIAL SMOOTHING METRICS")
print("=" * 50)

for metric, value in metrics.items():
    print(
        f"{metric}: {float(value):.4f}"
    )


print("\nFIRST 10 ACTUAL VS FORECAST")
print("=" * 50)

comparison = test.to_frame(
    name="Actual"
)

comparison["Forecast"] = forecast

print(
    comparison
    .head(10)
    .to_string()
)