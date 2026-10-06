from app.data_loader import load_sales_data

from analytics.forecasting.preprocess import (
    create_product_weekly_panel,
    create_product_history_summary,
    classify_product_history
)

sales = load_sales_data()

weekly_panel = create_product_weekly_panel(sales)

summary = create_product_history_summary(
    weekly_panel
)

summary = classify_product_history(summary)

print(
    summary["History_Class"]
    .value_counts()
)


print("WEEKLY PANEL")
print("--------------------")

print("Rows:", len(weekly_panel))

print(
    "Products:",
    weekly_panel["invoice_item_id"].nunique()
)

print(
    "Weeks:",
    weekly_panel["invoice_date"].nunique()
)

print(
    "Start:",
    weekly_panel["invoice_date"].min()
)

print(
    "End:",
    weekly_panel["invoice_date"].max()
)


print("\nPRODUCT HISTORY SUMMARY")
print("--------------------")

print(
    summary[
        [
            "Active_Weeks",
            "Zero_Sales_Weeks",
            "Total_Sales_Qty",
            "Active_Week_Rate"
        ]
    ].describe()
)


print("\nACTIVE WEEK DISTRIBUTION")
print("--------------------")

print(
    summary["Active_Weeks"]
    .value_counts()
    .sort_index()
)


print("\nTOP 20 PRODUCTS BY SALES")
print("--------------------")

print(
    summary
    .sort_values(
        "Total_Sales_Qty",
        ascending=False
    )
    .head(20)
    .to_string(index=False)
)


print("\nTOP 20 PRODUCTS BY ACTIVE WEEKS")
print("--------------------")

print(
    summary
    .sort_values(
        [
            "Active_Weeks",
            "Total_Sales_Qty"
        ],
        ascending=False
    )
    .head(20)
    .to_string(index=False)
)