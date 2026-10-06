import pandas as pd

from app.data_loader import load_multi_year_sales
from analytics.forecasting.preprocess import (
    prepare_sales_data,
    create_multi_year_weekly_panel
)


sales = load_multi_year_sales()

prepared = prepare_sales_data(sales)

panel = create_multi_year_weekly_panel(sales)


# --------------------------------
# Complete weekly window only
# --------------------------------

first_full_week = pd.Timestamp("2021-01-10")
last_full_week = pd.Timestamp("2025-12-28")

prepared["week"] = (
    prepared["invoice_date"]
    .dt.to_period("W-SUN")
    .dt.end_time
    .dt.normalize()
)

eligible_window = prepared[
    prepared["week"].between(
        first_full_week,
        last_full_week
    )
].copy()


# --------------------------------
# Compare quantities
# --------------------------------

transaction_total = (
    eligible_window[
        "invoice_item_quantity_uom_item_base"
    ].sum()
)

panel_total = (
    panel["weekly_sales_qty"].sum()
)


print("\nQUANTITY CONSERVATION CHECK")
print("=" * 50)

print(
    "Eligible transaction quantity:",
    transaction_total
)

print(
    "Weekly panel quantity:",
    panel_total
)

print(
    "Difference:",
    panel_total - transaction_total
)

print(
    "Match:",
    abs(
        panel_total - transaction_total
    ) < 0.0001
)