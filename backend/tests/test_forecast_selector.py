from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.forecast_selector import (
    select_best_forecasting_model
)


PRODUCT_ID = "809-ABB-G3T-001"


# ============================================================
# LOAD DATA
# ============================================================

sales = load_multi_year_sales()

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
        f"Product {PRODUCT_ID} not found."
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
# RUN COMPLETE SELECTOR
# ============================================================

result, es_results, sarima_results = (
    select_best_forecasting_model(
        series=series,
        seasonal_periods=52,
        initial_train_weeks=104,
        horizon=13,
        step=13
    )
)


# ============================================================
# DISPLAY RESULT
# ============================================================

print(
    "\nFINAL FORECAST MODEL SELECTION"
)

print(
    "=" * 90
)

print(
    "Product:",
    PRODUCT_ID
)

print(
    "\nSelected Model:"
)

print(
    result[
        "Selected_Model"
    ]
)

print(
    "\nES Wins:",
    result[
        "ES_Wins"
    ]
)

print(
    "SARIMA Wins:",
    result[
        "SARIMA_Wins"
    ]
)

print(
    "\nSelection Reason:"
)

print(
    result[
        "Selection_Reason"
    ]
)


print(
    "\nBEST ES"
)

print(
    "=" * 90
)

print(
    result[
        "Best_ES"
    ]
)


print(
    "\nBEST SARIMA"
)

print(
    "=" * 90
)

print(
    result[
        "Best_SARIMA"
    ]
)


print(
    "\nSELECTED CONFIGURATION"
)

print(
    "=" * 90
)

print(
    result[
        "Selected_Configuration"
    ]
)


# ============================================================
# ASSERTIONS
# ============================================================

assert (
    result[
        "Selected_Model"
    ]
    in [
        "SARIMA",
        "EXPONENTIAL_SMOOTHING"
    ]
)

assert (
    result[
        "Selected_Configuration"
    ]
    is not None
)


print(
    "\n"
    + "=" * 90
)

print(
    "COMPLETE FORECAST MODEL "
    "SELECTION TEST PASSED"
)

print(
    "=" * 90
)