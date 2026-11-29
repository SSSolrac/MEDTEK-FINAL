from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.sarima import (
    fit_sarima
)

from analytics.forecasting.diagnostics import (
    sarima_residual_diagnostics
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


# Best provisional SARIMA
order = (
    1,
    0,
    1
)

seasonal_order = (
    0,
    1,
    0,
    52
)


fitted = fit_sarima(
    train=train,
    order=order,
    seasonal_order=seasonal_order
)


diagnostics = (
    sarima_residual_diagnostics(
        fitted_model=fitted,

        # p + q + P + Q
        model_df=2
    )
)


print("\nSARIMA RESIDUAL DIAGNOSTICS")
print("=" * 60)

print(
    "Model:",
    "SARIMA(1,0,1)(0,1,0,52)"
)

print(
    "Residual count:",
    diagnostics["Residual_Count"]
)

print(
    "Residual mean:",
    round(
        diagnostics["Residual_Mean"],
        4
    )
)

print(
    "Residual std:",
    round(
        diagnostics["Residual_Std"],
        4
    )
)


print("\nLJUNG-BOX TEST")
print("=" * 60)

print(
    diagnostics[
        "Ljung_Box"
    ].to_string()
)