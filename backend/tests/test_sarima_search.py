from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.sarima import (
    search_sarima_models
)


PRODUCT_ID = "809-ABB-G3T-001"
TEST_WEEKS = 26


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


train = series.iloc[:-TEST_WEEKS]

test = series.iloc[-TEST_WEEKS:]


print("\nSARIMA MODEL SEARCH")
print("=" * 70)

print(
    "Product:",
    PRODUCT_ID
)

print(
    "Train:",
    len(train)
)

print(
    "Test:",
    len(test)
)


results = search_sarima_models(
    train=train,
    test=test,
    seasonal_period=52
)


print("\nVALID MODELS")
print("=" * 70)

print(
    len(results)
)


print("\nTOP 10 BY RMSE")
print("=" * 70)

print(
    results
    .sort_values(
        [
            "RMSE",
            "MAE"
        ]
    )
    .head(10)
    .to_string(index=False)
)