import pandas as pd

from app.data_loader import load_multi_year_sales


sales = load_multi_year_sales()


print("\nMULTI-YEAR SALES DATA")
print("=" * 50)

print("Total rows:", len(sales))

print("\nROWS PER YEAR")
print("-" * 50)

print(
    sales["Source_Year"]
    .value_counts()
    .sort_index()
)


print("\nDATA ORIGIN")
print("-" * 50)

print(
    sales["Data_Origin"]
    .value_counts()
)


# -----------------------------
# DATE VALIDATION
# -----------------------------

sales["invoice_date"] = pd.to_datetime(
    sales["invoice_date"],
    errors="coerce"
)

print("\nDATE RANGE BY YEAR")
print("-" * 50)

date_summary = (
    sales
    .groupby("Source_Year")["invoice_date"]
    .agg(
        Min_Date="min",
        Max_Date="max",
        Missing_Dates=lambda x: x.isna().sum()
    )
)

print(date_summary)


# -----------------------------
# YEAR VS DATE CHECK
# -----------------------------

sales["Invoice_Year"] = (
    sales["invoice_date"].dt.year
)

sales["Year_Mismatch_Flag"] = (
    sales["Invoice_Year"]
    != sales["Source_Year"]
)

print("\nYEAR MISMATCHES")
print("-" * 50)

print(
    sales["Year_Mismatch_Flag"]
    .value_counts()
)


# -----------------------------
# DUPLICATE CHECK
# -----------------------------

print("\nDUPLICATE INVOICE + LINE KEYS")
print("-" * 50)

duplicate_keys = sales.duplicated(
    subset=[
        "Source_Year",
        "invoice_id",
        "Line_No"
    ],
    keep=False
)

print(
    "Rows involved:",
    duplicate_keys.sum()
)


# -----------------------------
# FORECAST FIELD CHECK
# -----------------------------

required_columns = [
    "invoice_date",
    "invoice_item_id",
    "invoice_item_quantity_uom_item_base",
    "Forecast_Eligible_Flag"
]

print("\nREQUIRED FORECAST COLUMNS")
print("-" * 50)

for col in required_columns:

    if col in sales.columns:
        print(
            f"{col}: OK | "
            f"Missing = {sales[col].isna().sum()}"
        )
    else:
        print(
            f"{col}: MISSING COLUMN"
        )


# -----------------------------
# PRODUCT COUNTS
# -----------------------------

print("\nUNIQUE PRODUCTS PER YEAR")
print("-" * 50)

print(
    sales
    .groupby("Source_Year")[
        "invoice_item_id"
    ]
    .nunique()
)


# -----------------------------
# FORECAST ELIGIBLE COUNTS
# -----------------------------

print("\nFORECAST ELIGIBLE ROWS PER YEAR")
print("-" * 50)

print(
    sales[
        sales["Forecast_Eligible_Flag"] == True
    ]
    .groupby("Source_Year")
    .size()
)