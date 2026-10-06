
import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.unified_selector import (
    select_model_for_sku
)


PRODUCTS = [
    "807-INT-DOA-001",
    "500-JAR-PRE-001",
    "502-BEC-DH6-001"
]

CONFIGURATIONS = [
    {
        "Label": "TOP3_MAX12",
        "top_k_per_metric": 3,
        "max_shortlist_size": 12
    },
    {
        "Label": "TOP2_MAX8",
        "top_k_per_metric": 2,
        "max_shortlist_size": 8
    }
]

print("\nLoading multi-year sales...")
sales = load_multi_year_sales()

print("Creating weekly product panel...")
panel = create_multi_year_weekly_panel(sales)

results = []

for product_id in PRODUCTS:

    product_data = (
        panel[
            panel["invoice_item_id"] == product_id
        ]
        .sort_values("invoice_date")
    )

    if product_data.empty:
        raise ValueError(
            f"{product_id} not found in weekly panel."
        )

    series = (
        product_data
        .set_index("invoice_date")[
            "weekly_sales_qty"
        ]
    )

    print("\n" + "=" * 110)
    print(f"SKU: {product_id}")
    print("=" * 110)

    for config in CONFIGURATIONS:

        label = config["Label"]

        print(f"\nRUNNING {label}")
        print("-" * 110)

        try:

            result = select_model_for_sku(
                product_id=product_id,
                series=series,
                top_k_per_metric=config[
                    "top_k_per_metric"
                ],
                max_shortlist_size=config[
                    "max_shortlist_size"
                ]
            )

            row = {
                "Product_ID": product_id,
                "AB_Setting": label,
                "Top_K": config[
                    "top_k_per_metric"
                ],
                "Max_Shortlist": config[
                    "max_shortlist_size"
                ],
                "Forecast_Status": result.get(
                    "Forecast_Status"
                ),
                "History_Pattern": result.get(
                    "History_Pattern"
                ),
                "Forecastability_Flag": result.get(
                    "Forecastability_Flag"
                ),
                "Best_ES_Configuration": result.get(
                    "Best_ES_Configuration"
                ),
                "ES_MAE": result.get(
                    "ES_MAE"
                ),
                "ES_RMSE": result.get(
                    "ES_RMSE"
                ),
                "ES_Forecast_Bias": result.get(
                    "ES_Forecast_Bias"
                ),
                "Best_SARIMA_Order": result.get(
                    "Best_SARIMA_Order"
                ),
                "Best_SARIMA_Seasonal_Order": result.get(
                    "Best_SARIMA_Seasonal_Order"
                ),
                "SARIMA_MAE": result.get(
                    "SARIMA_MAE"
                ),
                "SARIMA_RMSE": result.get(
                    "SARIMA_RMSE"
                ),
                "SARIMA_Forecast_Bias": result.get(
                    "SARIMA_Forecast_Bias"
                ),
                "MAE_Winner": result.get(
                    "MAE_Winner"
                ),
                "RMSE_Winner": result.get(
                    "RMSE_Winner"
                ),
                "Bias_Winner": result.get(
                    "Bias_Winner"
                ),
                "ES_Wins": result.get(
                    "ES_Wins"
                ),
                "SARIMA_Wins": result.get(
                    "SARIMA_Wins"
                ),
                "Selected_Model": result.get(
                    "Selected_Model"
                ),
                "Selected_Configuration": result.get(
                    "Selected_Configuration"
                ),
                "Selected_MAE": result.get(
                    "Selected_MAE"
                ),
                "Selected_RMSE": result.get(
                    "Selected_RMSE"
                ),
                "Selected_MAPE": result.get(
                    "Selected_MAPE"
                ),
                "Selected_Forecast_Bias": result.get(
                    "Selected_Forecast_Bias"
                ),
                "Selection_Reason": result.get(
                    "Selection_Reason"
                ),
                "Unexpected_Failure": False,
                "Failure_Reason": None
            }

        except Exception as error:

            row = {
                "Product_ID": product_id,
                "AB_Setting": label,
                "Top_K": config[
                    "top_k_per_metric"
                ],
                "Max_Shortlist": config[
                    "max_shortlist_size"
                ],
                "Forecast_Status": "ERROR",
                "Unexpected_Failure": True,
                "Failure_Reason": str(error)
            }

            print(f"ERROR: {error}")

        results.append(row)


results_df = pd.DataFrame(results)

print("\n\n" + "=" * 180)
print("TARGETED TOP-3/MAX-12 VS TOP-2/MAX-8 COMPARISON")
print("=" * 180)

display_columns = [
    "Product_ID",
    "AB_Setting",
    "Forecast_Status",
    "Best_ES_Configuration",
    "Best_SARIMA_Order",
    "Best_SARIMA_Seasonal_Order",
    "Selected_Model",
    "Selected_Configuration",
    "Selected_MAE",
    "Selected_RMSE",
    "Selected_MAPE",
    "Selected_Forecast_Bias",
    "ES_Wins",
    "SARIMA_Wins",
    "Forecastability_Flag",
    "Unexpected_Failure"
]

available_display_columns = [
    column
    for column in display_columns
    if column in results_df.columns
]

print(
    results_df[
        available_display_columns
    ].to_string(index=False)
)

print("\n\n" + "=" * 180)
print("DIRECT DIFFERENCE SUMMARY")
print("=" * 180)

for product_id in PRODUCTS:

    sku_results = (
        results_df[
            results_df["Product_ID"] == product_id
        ]
        .set_index("AB_Setting")
    )

    if (
        "TOP3_MAX12" not in sku_results.index
        or
        "TOP2_MAX8" not in sku_results.index
    ):
        print(
            f"\n{product_id}: Comparison unavailable."
        )
        continue

    old = sku_results.loc["TOP3_MAX12"]
    new = sku_results.loc["TOP2_MAX8"]

    same_model = (
        old.get("Selected_Model")
        ==
        new.get("Selected_Model")
    )

    same_configuration = (
        old.get("Selected_Configuration")
        ==
        new.get("Selected_Configuration")
    )

    print(f"\n{product_id}")
    print("-" * 100)
    print(
        "Top-3 / Max-12:",
        old.get("Selected_Model"),
        "|",
        old.get("Selected_Configuration")
    )
    print(
        "Top-2 / Max-8 :",
        new.get("Selected_Model"),
        "|",
        new.get("Selected_Configuration")
    )
    print(
        "Same model family:",
        same_model
    )
    print(
        "Same exact configuration:",
        same_configuration
    )

    for metric in [
        "Selected_MAE",
        "Selected_RMSE",
        "Selected_MAPE",
        "Selected_Forecast_Bias"
    ]:

        old_value = old.get(metric)
        new_value = new.get(metric)

        if (
            pd.notna(old_value)
            and
            pd.notna(new_value)
        ):
            difference = (
                float(new_value)
                -
                float(old_value)
            )

            print(
                f"{metric} difference "
                f"(Top-2 minus Top-3): "
                f"{difference:.6f}"
            )

print("\n\n" + "=" * 100)
print("A/B VALIDATION SUMMARY")
print("=" * 100)

failure_count = int(
    results_df[
        "Unexpected_Failure"
    ]
    .fillna(False)
    .sum()
)

print(
    "Unexpected failures:",
    failure_count
)

for product_id in PRODUCTS:

    sku_results = (
        results_df[
            results_df["Product_ID"] == product_id
        ]
        .set_index("AB_Setting")
    )

    if (
        "TOP3_MAX12" in sku_results.index
        and
        "TOP2_MAX8" in sku_results.index
    ):

        same_model = (
            sku_results.loc[
                "TOP3_MAX12",
                "Selected_Model"
            ]
            ==
            sku_results.loc[
                "TOP2_MAX8",
                "Selected_Model"
            ]
        )

        same_configuration = (
            sku_results.loc[
                "TOP3_MAX12",
                "Selected_Configuration"
            ]
            ==
            sku_results.loc[
                "TOP2_MAX8",
                "Selected_Configuration"
            ]
        )

        print(
            f"{product_id}: "
            f"Same model={same_model}, "
            f"Same configuration={same_configuration}"
        )

print("\n" + "=" * 100)
print("TARGETED A/B TEST COMPLETED")
print("=" * 100)