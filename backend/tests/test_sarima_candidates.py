import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.sarima import (
    search_sarima_models,
    validate_sarima_candidate
)


PRODUCT_ID = "809-ABB-G3T-001"
TEST_WEEKS = 26


sales = load_multi_year_sales()

panel = create_multi_year_weekly_panel(
    sales
)


series = (
    panel[
        panel["invoice_item_id"]
        == PRODUCT_ID
    ]
    .sort_values("invoice_date")
    .set_index("invoice_date")[
        "weekly_sales_qty"
    ]
    .asfreq("W-SUN")
)


train = series.iloc[:-TEST_WEEKS]
test = series.iloc[-TEST_WEEKS:]


# Re-run controlled SARIMA search
results = search_sarima_models(
    train=train,
    test=test,
    seasonal_period=52
)


# Take top 10 based on forecast RMSE
top_candidates = (
    results
    .sort_values(
        ["RMSE", "MAE"]
    )
    .copy()
)

print("\nSEARCH COVERAGE")
print("=" * 70)

print(
    results[
        ["p", "q"]
    ]
    .drop_duplicates()
    .sort_values(
        ["p", "q"]
    )
    .to_string(index=False)
)

print(
    "\nTotal valid models:",
    len(results)
)

print(
    "Models involving p=2 or q=2:",
    (
        (results["p"] == 2) |
        (results["q"] == 2)
    ).sum()
)

diagnostic_rows = []


for _, row in top_candidates.iterrows():

    order = (
        int(row["p"]),
        int(row["d"]),
        int(row["q"])
    )

    seasonal_order = (
        int(row["P"]),
        int(row["D"]),
        int(row["Q"]),
        int(row["s"])
    )

    diag = validate_sarima_candidate(
        train=train,
        order=order,
        seasonal_order=seasonal_order
    )

    diagnostic_rows.append({
        **row.to_dict(),
        **diag
    })


validated = pd.DataFrame(
    diagnostic_rows
)


print(
    "\nSARIMA CANDIDATE VALIDATION"
)

print("=" * 120)

print(
    validated[
        [
            "p", "d", "q",
            "P", "D", "Q",
            "MAE",
            "RMSE",
            "MAPE",
            "Forecast_Bias",
            "Residual_Mean",
            "LB_pvalue_10",
            "LB_pvalue_20",
            "LB_pvalue_40",
            "Residuals_Pass"
        ]
    ]
    .sort_values(
        ["Residuals_Pass", "RMSE"],
        ascending=[False, True]
    )
    .to_string(index=False)
)

passing_models = validated[
    validated["Residuals_Pass"] == True
].copy()


print("\nMODELS PASSING RESIDUAL DIAGNOSTICS")
print("=" * 120)

print(
    "Count:",
    len(passing_models)
)

if len(passing_models) > 0:

    print(
        passing_models[
            [
                "p", "d", "q",
                "P", "D", "Q",
                "AIC",
                "MAE",
                "RMSE",
                "MAPE",
                "Forecast_Bias",
                "Residual_Mean",
                "LB_pvalue_10",
                "LB_pvalue_20",
                "LB_pvalue_40"
            ]
        ]
        .sort_values(
            ["RMSE", "MAE"]
        )
        .to_string(index=False)
    )

else:

    print(
        "No SARIMA candidate passed all "
        "Ljung-Box checks."
    )