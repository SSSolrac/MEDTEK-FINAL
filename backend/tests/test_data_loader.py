from app.data_loader import load_sales_data


sales = load_sales_data()

print("Rows:", len(sales))
print("Columns:", len(sales.columns))

print("\nColumn names:")
print(sales.columns.tolist())

print("\nFirst 5 rows:")
print(sales.head())