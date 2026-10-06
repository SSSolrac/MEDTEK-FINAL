from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.unified_selector import (
    select_model_for_sku
)


PRODUCT_ID = "809-ABB-G3T-001"


sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)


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
        f"{PRODUCT_ID} not found."
    )


series = (
    product_data
    .set_index(
        "invoice_date"
    )[
        "weekly_sales_qty"
    ]
)


result = select_model_for_sku(
    product_id=PRODUCT_ID,
    series=series
)


print(
    "\nFINAL UNIFIED SELECTOR RESULT"
)

print(
    "=" * 90
)


for key, value in result.items():

    print(
        f"{key}: {value}"
    )


# ============================================================
# BASIC VALIDATION
# ============================================================

assert result[
    "Forecast_Status"
] in [
    "READY",
    "NOT_READY",
    "NO_VALID_MODEL"
]


if result[
    "Forecast_Status"
] == "READY":

    assert result[
        "Selected_Model"
    ] in [
        "SARIMA",
        "EXPONENTIAL_SMOOTHING"
    ]

    assert result[
        "Selected_Configuration"
    ] is not None


print(
    "\n"
    + "=" * 90
)

print(
    "UNIFIED PER-SKU SELECTOR TEST PASSED"
)

print(
    "=" * 90
)