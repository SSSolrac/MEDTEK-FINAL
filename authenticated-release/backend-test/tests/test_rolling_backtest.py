import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.backtesting import (
    backtest_exponential_smoothing,
    backtest_sarima,
    summarize_backtest,
    pool_backtest_predictions
)

PRODUCT_ID = "809-ABB-G3T-001"


sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)


series = (
    panel[
        panel["invoice_item_id"]
        == PRODUCT_ID
    ]
    .sort_values("invoice_date")
    .set_index("invoice_date")[
        "weekly_sales_qty"
    ]
    .asfreq("W-SUN")
)


# Use the full 5-year historical series
development_series = series.copy()


print("\nROLLING BACKTEST")
print("=" * 70)

print(
    "Product:",
    PRODUCT_ID
)

print(
    "Observations:",
    len(development_series)
)

print(
    "Start:",
    development_series.index.min()
)

print(
    "End:",
    development_series.index.max()
)


# ---------------------------------
# ES - ADDITIVE TREND
# ---------------------------------

es_results, es_predictions = (
    backtest_exponential_smoothing(
        series=development_series,
        trend="add",
        damped_trend=False,
        seasonal_periods=52,
        initial_train_weeks=104,
        horizon=13,
        step=13
    )
)


# ---------------------------------
# SARIMA
# ---------------------------------

sarima_results, sarima_predictions = (
    backtest_sarima(
        series=development_series,
        order=(2, 0, 2),
        seasonal_order=(0, 1, 0, 52),
        initial_train_weeks=104,
        horizon=13,
        step=13
    )
)


# ---------------------------------
# SUMMARIES
# ---------------------------------

comparison = pd.DataFrame([
    summarize_backtest(
        es_results,
        "ES Additive Trend"
    ),

    summarize_backtest(
        sarima_results,
        "SARIMA(2,0,2)(0,1,0,52)"
    )
])


print("\nES FOLDS")
print("=" * 70)

print(
    es_results.to_string(
        index=False
    )
)


print("\nSARIMA FOLDS")
print("=" * 70)

print(
    sarima_results.to_string(
        index=False
    )
)


print("\nROLLING BACKTEST SUMMARY")
print("=" * 70)

print(
    comparison
    .sort_values("RMSE")
    .to_string(index=False)
)

pooled_comparison = pd.DataFrame([
    pool_backtest_predictions(
        es_predictions,
        "ES Additive Trend"
    ),

    pool_backtest_predictions(
        sarima_predictions,
        "SARIMA(2,0,2)(0,1,0,52)"
    )
])


print("\nPOOLED BACKTEST SUMMARY")
print("=" * 70)

print(
    pooled_comparison
    .sort_values("RMSE")
    .to_string(index=False)
)