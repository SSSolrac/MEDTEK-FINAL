from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.es_selection import (
    select_best_es_configuration
)


# ============================================================
# TEST PRODUCT
# ============================================================

PRODUCT_ID = "809-ABB-G3T-001"


# ============================================================
# LOAD SALES DATA
# ============================================================

sales = load_multi_year_sales()


# ============================================================
# CREATE MULTI-YEAR WEEKLY PANEL
# ============================================================

panel = create_multi_year_weekly_panel(
    sales
)


# ============================================================
# GET PRODUCT HISTORY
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
# AUTOMATIC ES CONFIGURATION SELECTION
# ============================================================

results, best = (
    select_best_es_configuration(
        series=series,
        seasonal_periods=52,
        initial_train_weeks=104,
        horizon=13,
        step=13
    )
)


# ============================================================
# VALIDATE
# ============================================================

if results.empty:

    raise RuntimeError(
        "No valid ES configuration "
        "was produced."
    )


if best is None:

    raise RuntimeError(
        "No best ES configuration "
        "was selected."
    )


# ============================================================
# DISPLAY ALL RESULTS
# ============================================================

print(
    "\n\nES CONFIGURATION RESULTS"
)

print(
    "=" * 140
)


columns = [
    "Configuration",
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
    .to_string(
        index=False
    )
)


# ============================================================
# DISPLAY WINNER
# ============================================================

print(
    "\n\nSELECTED ES CONFIGURATION"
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
        "Configuration"
    ]
    in [
        "Seasonal Only",
        "Additive Trend",
        "Damped Trend"
    ]
)


print(
    "\n"
    + "=" * 80
)

print(
    "AUTOMATIC ES CONFIGURATION "
    "SELECTION TEST PASSED"
)

print(
    "=" * 80
)