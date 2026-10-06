import pandas as pd
from pathlib import Path

from app.data_loader import load_multi_year_sales

sales = load_multi_year_sales()

missing_forecast_fields = sales[
    sales["invoice_item_id"].isna() |
    sales["invoice_item_quantity_uom_item_base"].isna()
].copy()

print("Total affected rows:", len(missing_forecast_fields))

print("\nBY YEAR")
print(
    missing_forecast_fields["Source_Year"]
    .value_counts()
    .sort_index()
)

print("\nFORECAST ELIGIBILITY")
print(
    missing_forecast_fields[
        "Forecast_Eligible_Flag"
    ].value_counts(dropna=False)
)

print("\nBOTH FIELDS MISSING?")
print(
    (
        missing_forecast_fields["invoice_item_id"].isna() &
        missing_forecast_fields[
            "invoice_item_quantity_uom_item_base"
        ].isna()
    ).value_counts()
)

from pathlib import Path
import pandas as pd


sales_dir = Path(
    "data/model_ready/sales"
)

files = sorted(
    sales_dir.glob(
        "Sales_MODEL_READY_*.xlsx"
    )
)

schemas = {}

for file in files:
    columns = pd.read_excel(
        file,
        nrows=0
    ).columns.tolist()

    schemas[file.name] = set(columns)


reference_file = files[-1].name
reference_schema = schemas[reference_file]

print(
    "Reference:",
    reference_file
)

for filename, schema in schemas.items():

    missing = reference_schema - schema
    extra = schema - reference_schema

    print(
        f"\n{filename}"
    )

    print(
        "Missing columns:",
        sorted(missing)
    )

    print(
        "Extra columns:",
        sorted(extra)
    )

    eligible = sales[
    sales["Forecast_Eligible_Flag"] == True
].copy()

eligible["invoice_date"] = pd.to_datetime(
    eligible["invoice_date"],
    errors="coerce"
)

product_history = (
    eligible
    .groupby("invoice_item_id")
    .agg(
        First_Sale_Date=(
            "invoice_date",
            "min"
        ),
        Last_Sale_Date=(
            "invoice_date",
            "max"
        ),
        Active_Years=(
            "Source_Year",
            "nunique"
        ),
        First_Year=(
            "Source_Year",
            "min"
        ),
        Last_Year=(
            "Source_Year",
            "max"
        )
    )
    .reset_index()
)

print(
    "\nACTIVE YEARS"
)

print(
    product_history[
        "Active_Years"
    ]
    .value_counts()
    .sort_index()
)

print(
    "\nFIRST YEAR"
)

print(
    product_history[
        "First_Year"
    ]
    .value_counts()
    .sort_index()
)

print(
    "\nPRODUCTS PRESENT ALL 5 YEARS:"
)

print(
    (
        product_history[
            "Active_Years"
        ] == 5
    ).sum()
)