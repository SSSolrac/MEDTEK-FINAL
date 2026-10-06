from app.data_loader import load_multi_year_sales

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel,
    create_product_history_summary
)


sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)

summary = create_product_history_summary(
    panel
)


print("\nMULTI-YEAR WEEKLY PANEL")
print("=" * 50)

print(
    "Rows:",
    len(panel)
)

print(
    "Products:",
    panel["invoice_item_id"].nunique()
)

print(
    "Weeks available globally:",
    panel["invoice_date"].nunique()
)

print(
    "Earliest week:",
    panel["invoice_date"].min()
)

print(
    "Latest week:",
    panel["invoice_date"].max()
)


print("\nPRODUCT HISTORY LENGTH")
print("=" * 50)

print(
    summary["Total_Weeks"]
    .describe()
)


print("\nPRODUCTS WITH FULL 260 WEEKS")
print("=" * 50)

print(
    (summary["Total_Weeks"] == 260).sum()
)


print("\nACTIVE WEEK SUMMARY")
print("=" * 50)

print(
    summary["Active_Weeks"]
    .describe()
)


print("\nZERO-SALES WEEK SUMMARY")
print("=" * 50)

print(
    summary["Zero_Sales_Weeks"]
    .describe()
)


print("\nTOP 20 LONGEST PRODUCT HISTORIES")
print("=" * 50)

print(
    summary
    .sort_values(
        [
            "Total_Weeks",
            "Active_Weeks"
        ],
        ascending=False
    )
    .head(20)
    .to_string(index=False)
)