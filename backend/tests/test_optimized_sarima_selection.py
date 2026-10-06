from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.optimized_sarima_selection import (
    select_best_sarima_optimized
)


# ============================================================
# TEST PRODUCT
# ============================================================

PRODUCT_ID = "809-ABB-G3T-001"


# ============================================================
# LOAD SALES
# ============================================================

sales = load_multi_year_sales()


# ============================================================
# CREATE WEEKLY PANEL
# ============================================================

panel = create_multi_year_weekly_panel(
    sales
)


# ============================================================
# GET PRODUCT SERIES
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
# DISPLAY PRODUCT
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
# RUN OPTIMIZED SARIMA SEARCH
# ============================================================

screening, rolling, best = (
    select_best_sarima_optimized(
        series=series,
        initial_train_weeks=104,
        horizon=13,
        step=13,
        screening_horizon=13,
        top_k_per_metric=3
    )
)


# ============================================================
# VALIDATION
# ============================================================

if screening.empty:

    raise RuntimeError(
        "No SARIMA screening results."
    )


if rolling.empty:

    raise RuntimeError(
        "No rolling SARIMA results."
    )


if best is None:

    raise RuntimeError(
        "No optimized SARIMA "
        "configuration selected."
    )


# ============================================================
# SCREENING RESULTS
# ============================================================

print(
    "\n\nTOP 10 SCREENING RESULTS"
)

print(
    "=" * 150
)


screening_columns = [
    "Order",
    "Seasonal_Order",
    "MAE",
    "RMSE",
    "Forecast_Bias",
    "AIC",
    "Screening_Score"
]


print(
    screening[
        screening_columns
    ]
    .head(10)
    .to_string(
        index=False
    )
)


# ============================================================
# FINAL ROLLING RESULTS
# ============================================================

print(
    "\n\nFINAL ROLLING RESULTS"
)

print(
    "=" * 160
)


rolling_columns = [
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
    rolling[
        rolling_columns
    ]
    .to_string(
        index=False
    )
)


# ============================================================
# WINNER
# ============================================================

print(
    "\n\nOPTIMIZED SARIMA WINNER"
)

print(
    "=" * 90
)

print(
    best
)


# ============================================================
# ASSERTIONS
# ============================================================

assert not screening.empty

assert not rolling.empty

assert best is not None

assert (
    rolling[
        "Selected"
    ].sum()
    == 1
)


print(
    "\n"
    + "=" * 90
)

print(
    "OPTIMIZED SARIMA "
    "SELECTION TEST PASSED"
)

print(
    "=" * 90
)