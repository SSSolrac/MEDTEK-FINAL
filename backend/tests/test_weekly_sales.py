from app.data_loader import load_sales_data
from analytics.forecasting.preprocess import (
    prepare_sales_data,
    create_weekly_sales_series
)


sales = load_sales_data()

prepared = prepare_sales_data(sales)

print("Original rows:", len(sales))
print("Forecast eligible rows:", len(prepared))

weekly = create_weekly_sales_series(sales)

print("\nWeekly observations:", len(weekly))

print("\nDate range:")
print("Start:", weekly["invoice_date"].min())
print("End:", weekly["invoice_date"].max())

print("\nFirst 10 weeks:")
print(weekly.head(10).to_string(index=False))

print("\nLast 10 weeks:")
print(weekly.tail(10).to_string(index=False))

print("\nWeekly sales summary:")
print(weekly["weekly_sales_qty"].describe())