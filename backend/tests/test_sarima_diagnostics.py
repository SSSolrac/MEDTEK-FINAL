from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.diagnostics import (
    run_stationarity_diagnostics,
    decompose_series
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


print("\nSARIMA PRE-MODEL DIAGNOSTICS")
print("=" * 60)

print("Product:", PRODUCT_ID)
print("Training observations:", len(train))


# ---------------------------------
# DECOMPOSITION
# ---------------------------------

decomposition = decompose_series(
    train,
    seasonal_period=52
)

print("\nDECOMPOSITION")
print("=" * 60)

print(
    "Trend non-missing:",
    decomposition.trend.notna().sum()
)

print(
    "Seasonal non-missing:",
    decomposition.seasonal.notna().sum()
)

print(
    "Residual non-missing:",
    decomposition.resid.notna().sum()
)


# ---------------------------------
# STATIONARITY
# ---------------------------------

diagnostics = (
    run_stationarity_diagnostics(
        train,
        seasonal_period=52
    )
)

print("\nADF STATIONARITY RESULTS")
print("=" * 60)

for name, result in diagnostics.items():

    print(f"\n{name}")

    print(
        "ADF Statistic:",
        round(
            result["ADF_Statistic"],
            4
        )
    )

    print(
        "p-value:",
        round(
            result["P_Value"],
            6
        )
    )

    print(
        "Stationary at 5%:",
        result["Stationary_5pct"]
    )