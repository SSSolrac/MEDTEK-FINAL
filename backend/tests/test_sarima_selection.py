from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.sarima_selection import (
    select_best_sarima_configuration
)


# ============================================================
# TEST PRODUCT
# ============================================================

PRODUCT_ID = "809-ABB-G3T-001"


# ============================================================
# LOAD DATA
# ============================================================

sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)


# ============================================================
# PRODUCT SERIES
# ============================================================

product_data = (
    panel[
        panel["invoice_item_id"]
        == PRODUCT_ID
    ]
    .sort_values(
        "invoice_date"
    )
)


if product_data.empty:

    raise ValueError(
        f"Product {PRODUCT_ID} "
        f"was not found."
    )


series = (
    product_data
    .set_index(
        "invoice_date"
    )[
        "weekly_sales_qty"
    ]
    .asfreq(
        "W-SUN"
    )
)


# ============================================================
# DISPLAY HISTORY
# ============================================================

print(
    "\nPRODUCT"
)

print(
    "=" * 80
)

print(
    PRODUCT_ID
)

print(
    "Total weeks:",
    len(series)
)

print(
    "Active weeks:",
    int(
        (series > 0).sum()
    )
)


# ============================================================
# AUTOMATIC SARIMA SELECTION
# ============================================================

results, best = (
    select_best_sarima_configuration(
        series=series,
        initial_train_weeks=104,
        horizon=13,
        step=13
    )
)


# ============================================================
# VALIDATION
# ============================================================

if results.empty:

    raise RuntimeError(
        "No valid SARIMA configuration "
        "was produced."
    )


if best is None:

    raise RuntimeError(
        "No SARIMA model was selected."
    )


# ============================================================
# DISPLAY TOP 10
# ============================================================

print(
    "\n\nTOP 10 SARIMA CONFIGURATIONS"
)

print(
    "=" * 170
)


columns = [
    "Order",
    "Seasonal_Order",
    "Observations",
    "MAE",
    "RMSE",
    "MAPE",
    "Forecast_Bias",
    "Abs_Forecast_Bias",
    "MAE_Rank",
    "RMSE_Rank",
    "Bias_Rank",
    "Selection_Score",
    "Selected"
]


print(
    results[
        columns
    ]
    .head(10)
    .to_string(
        index=False
    )
)


# ============================================================
# DISPLAY WINNER
# ============================================================

print(
    "\n\nSELECTED SARIMA CONFIGURATION"
)

print(
    "=" * 80
)

print(
    best
)


# ============================================================
# ASSERTIONS
# ============================================================

assert (
    len(results)
    >= 1
)

assert (
    results[
        "Selected"
    ].sum()
    == 1
)

assert (
    best[
        "Order"
    ]
    is not None
)

assert (
    best[
        "Seasonal_Order"
    ]
    is not None
)


print(
    "\n"
    + "=" * 80
)

print(
    "AUTOMATIC SARIMA CONFIGURATION "
    "SELECTION TEST PASSED"
)

print(
    "=" * 80
)