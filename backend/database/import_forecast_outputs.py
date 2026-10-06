import argparse
from io import BytesIO
import math

import pandas as pd


from database.import_manifest import (
    checked_database_path, find_import, import_transaction, register_import, snapshot_bundle,
)


TOLERANCE = 0.000001


def clean(value):
    if pd.isna(value):
        return None

    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    return value


def to_bool(value):
    if pd.isna(value):
        return None

    if isinstance(value, bool):
        return value

    text = str(value).strip().lower()

    if text in {"true", "1", "yes"}:
        return True

    if text in {"false", "0", "no"}:
        return False

    raise ValueError(
        f"Unable to interpret boolean value: {value}"
    )


def validate_sources(
    selection,
    forecast,
    allocation,
):
    print("Validating forecast artifacts...")
    if selection.empty or forecast.empty or allocation.empty:
        raise ValueError("Forecast artifacts must not be empty.")
    for frame, columns in [(forecast, ["Forecast_Qty"]), (allocation, ["Product_Forecast_Qty", "Regional_Forecast_Qty"])]:
        for column in columns:
            values = pd.to_numeric(frame[column], errors="raise")
            if not values.map(math.isfinite).all() or not values.ge(0).all():
                raise ValueError(f"{column} must contain finite nonnegative quantities.")

    if selection.duplicated(
        ["Product_ID"]
    ).any():
        raise ValueError(
            "Duplicate Product_ID found in model selection results."
        )

    if forecast.duplicated(
        ["Product_ID", "Forecast_Week"]
    ).any():
        raise ValueError(
            "Duplicate Product_ID + Forecast_Week found in forecast output."
        )

    if allocation.duplicated(
        [
            "Product_ID",
            "Region",
            "Forecast_Week",
        ]
    ).any():
        raise ValueError(
            "Duplicate Product_ID + Region + Forecast_Week "
            "found in simulation demand input."
        )

    ready_products = set(
        selection.loc[
            selection["Forecast_Status"] == "READY",
            "Product_ID",
        ].astype(str)
    )

    forecast_products = set(
        forecast["Product_ID"].astype(str)
    )

    if ready_products != forecast_products:
        missing = sorted(
            ready_products - forecast_products
        )

        unexpected = sorted(
            forecast_products - ready_products
        )

        raise ValueError(
            "Forecast product set does not match READY "
            f"model-selection products. "
            f"Missing={missing[:10]} "
            f"Unexpected={unexpected[:10]}"
        )

    weeks_per_product = (
        forecast.groupby("Product_ID")[
            "Forecast_Week"
        ].nunique()
    )

    if not (
        weeks_per_product == 52
    ).all():
        raise ValueError(
            "Not all forecast-ready products have 52 weeks."
        )

    forecast_lookup = forecast[
        [
            "Product_ID",
            "Forecast_Week",
            "Forecast_Qty",
        ]
    ].copy()

    merged = allocation.merge(
        forecast_lookup,
        on=[
            "Product_ID",
            "Forecast_Week",
        ],
        how="left",
        validate="many_to_one",
    )

    if merged["Forecast_Qty"].isna().any():
        raise ValueError(
            "Regional allocation contains rows "
            "without a matching product-week forecast."
        )

    allocation_source_diff = (
        pd.to_numeric(
            merged["Product_Forecast_Qty"],
            errors="raise",
        )
        - pd.to_numeric(
            merged["Forecast_Qty"],
            errors="raise",
        )
    ).abs()

    if (
        allocation_source_diff
        > TOLERANCE
    ).any():
        raise ValueError(
            "Regional allocation source quantities "
            "do not match SALES_FORECAST_OUTPUT."
        )

    shares = allocation.copy()

    shares[
        "Historical_Region_Share"
    ] = pd.to_numeric(
        shares[
            "Historical_Region_Share"
        ],
        errors="raise",
    )

    share_sums = (
        shares.groupby(
            [
                "Product_ID",
                "Forecast_Week",
            ]
        )["Historical_Region_Share"]
        .sum()
    )

    if (
        (share_sums - 1.0).abs()
        > TOLERANCE
    ).any():
        raise ValueError(
            "Historical regional shares do not "
            "sum to approximately 1.0."
        )

    regional = allocation.copy()

    regional[
        "Regional_Forecast_Qty"
    ] = pd.to_numeric(
        regional[
            "Regional_Forecast_Qty"
        ],
        errors="raise",
    )

    regional_sum = (
        regional.groupby(
            [
                "Product_ID",
                "Forecast_Week",
            ]
        )["Regional_Forecast_Qty"]
        .sum()
        .reset_index()
    )

    regional_check = (
        regional_sum.merge(
            forecast_lookup,
            on=[
                "Product_ID",
                "Forecast_Week",
            ],
            how="left",
            validate="one_to_one",
        )
    )

    regional_diff = (
        pd.to_numeric(
            regional_check[
                "Regional_Forecast_Qty"
            ],
            errors="raise",
        )
        - pd.to_numeric(
            regional_check[
                "Forecast_Qty"
            ],
            errors="raise",
        )
    ).abs()

    if (
        regional_diff
        > TOLERANCE
    ).any():
        raise ValueError(
            "Regional forecast quantities do not "
            "reconcile to product-week forecasts."
        )

    # Every final forecast product should have
    # one consistent final model/configuration
    # across its 52 weekly rows.
    consistency_columns = [
        "Final_Model_Used",
        "Final_Configuration_Used",
        "Final_Fit_Status",
        "Fallback_Reason",
        "Training_Start_Week",
        "Training_End_Week",
        "Training_Weeks",
    ]

    for column in consistency_columns:
        counts = (
            forecast.groupby(
                "Product_ID"
            )[column]
            .nunique(
                dropna=False
            )
        )

        if (
            counts > 1
        ).any():
            bad = counts[
                counts > 1
            ].index.tolist()

            raise ValueError(
                f"{column} is not consistent "
                f"within product forecast rows: "
                f"{bad[:10]}"
            )

    print("Source validation: PASS")


def build_product_models(
    selection,
    forecast,
    forecast_run_id,
):
    final = (
        forecast[
            [
                "Product_ID",
                "Final_Model_Used",
                "Final_Configuration_Used",
                "Final_Fit_Status",
                "Fallback_Reason",
                "Training_Start_Week",
                "Training_End_Week",
                "Training_Weeks",
            ]
        ]
        .drop_duplicates(
            subset=["Product_ID"]
        )
    )

    merged = selection.merge(
        final,
        on="Product_ID",
        how="left",
        validate="one_to_one",
    )

    rows = []

    for _, row in merged.iterrows():
        rows.append(
            (
                forecast_run_id,
                str(row["Product_ID"]),
                clean(
                    row[
                        "Selected_Model"
                    ]
                ),
                clean(
                    row[
                        "Selected_Configuration"
                    ]
                ),
                clean(
                    row[
                        "Forecastability_Flag"
                    ]
                ),
                clean(
                    row[
                        "Forecast_Status"
                    ]
                ),
                clean(
                    row[
                        "Final_Model_Used"
                    ]
                ),
                clean(
                    row[
                        "Final_Configuration_Used"
                    ]
                ),
                clean(
                    row[
                        "Final_Fit_Status"
                    ]
                ),
                clean(
                    row[
                        "Fallback_Reason"
                    ]
                ),
                clean(
                    row[
                        "Training_Start_Week"
                    ]
                ),
                clean(
                    row[
                        "Training_End_Week"
                    ]
                ),
                (
                    int(
                        row[
                            "Training_Weeks"
                        ]
                    )
                    if not pd.isna(
                        row[
                            "Training_Weeks"
                        ]
                    )
                    else None
                ),
            )
        )

    return rows


def build_forecast_results(
    forecast,
    forecast_run_id,
):
    rows = []

    for _, row in forecast.iterrows():
        rows.append(
            (
                forecast_run_id,
                str(row["Product_ID"]),
                None,
                str(
                    row[
                        "Forecast_Week"
                    ]
                ),
                None,
                float(
                    row[
                        "Forecast_Qty"
                    ]
                ),
                None,
                None,
                clean(
                    row[
                        "Final_Fit_Status"
                    ]
                )
                or "READY",
            )
        )

    return rows


def build_metrics(
    selection,
    forecast_run_id,
):
    metric_definitions = [
        (
            "ES_MAE",
            "ES_MAE",
            "units",
        ),
        (
            "ES_RMSE",
            "ES_RMSE",
            "units",
        ),
        (
            "ES_MAPE",
            "ES_MAPE",
            "percent",
        ),
        (
            "ES_FORECAST_BIAS",
            "ES_Forecast_Bias",
            "units",
        ),
        (
            "SARIMA_MAE",
            "SARIMA_MAE",
            "units",
        ),
        (
            "SARIMA_RMSE",
            "SARIMA_RMSE",
            "units",
        ),
        (
            "SARIMA_MAPE",
            "SARIMA_MAPE",
            "percent",
        ),
        (
            "SARIMA_FORECAST_BIAS",
            "SARIMA_Forecast_Bias",
            "units",
        ),
        (
            "SELECTED_MAE",
            "Selected_MAE",
            "units",
        ),
        (
            "SELECTED_RMSE",
            "Selected_RMSE",
            "units",
        ),
        (
            "SELECTED_MAPE",
            "Selected_MAPE",
            "percent",
        ),
        (
            "SELECTED_FORECAST_BIAS",
            "Selected_Forecast_Bias",
            "units",
        ),
    ]

    rows = []

    for _, row in selection.iterrows():
        product_id = str(
            row["Product_ID"]
        )

        status = clean(
            row[
                "Forecast_Status"
            ]
        ) or "NOT_READY"

        for (
            metric_name,
            source_column,
            unit,
        ) in metric_definitions:
            raw_value = row[
                source_column
            ]

            metric_value = (
                None
                if pd.isna(
                    raw_value
                )
                else float(
                    raw_value
                )
            )

            rows.append(
                (
                    forecast_run_id,
                    product_id,
                    None,
                    metric_name,
                    metric_value,
                    unit,
                    status,
                    (
                        "Product-level rolling backtest "
                        "metric from "
                        "FORECAST_MODEL_SELECTION_RESULTS.csv."
                    ),
                )
            )

    return rows


def build_allocations(
    allocation,
    forecast_run_id,
):
    rows = []

    for _, row in allocation.iterrows():
        rows.append(
            (
                forecast_run_id,
                str(
                    row[
                        "Product_ID"
                    ]
                ),
                str(
                    row[
                        "Region"
                    ]
                ),
                str(
                    row[
                        "Forecast_Week"
                    ]
                ),
                float(
                    row[
                        "Product_Forecast_Qty"
                    ]
                ),
                float(
                    row[
                        "Historical_Region_Share"
                    ]
                ),
                float(
                    row[
                        "Regional_Forecast_Qty"
                    ]
                ),
                clean(
                    row[
                        "Selected_Model"
                    ]
                ),
                clean(
                    row[
                        "Forecastability_Flag"
                    ]
                ),
                to_bool(
                    row[
                        "Physical_Product_Flag"
                    ]
                ),
                to_bool(
                    row[
                        "Product_Simulation_Eligible_Flag"
                    ]
                ),
                to_bool(
                    row[
                        "Simulation_Eligible_Flag"
                    ]
                ),
                clean(
                    row[
                        "Exclusion_Reason"
                    ]
                ),
                clean(
                    row[
                        "Forecast_Source"
                    ]
                ),
            )
        )

    return rows


def import_forecast_outputs(*, database_path, selection_path, forecast_path, allocation_path, archive_dir):
    checked_database_path(database_path)
    bundle = snapshot_bundle(
        "FORECAST",
        {"model_selection": selection_path, "product_forecast": forecast_path, "demand_allocation": allocation_path},
        archive_dir, interpretation_version="FORECAST_V1",
    )
    selection = pd.read_csv(BytesIO(bundle.content("model_selection")), low_memory=False)
    forecast = pd.read_csv(BytesIO(bundle.content("product_forecast")), low_memory=False)
    allocation = pd.read_csv(BytesIO(bundle.content("demand_allocation")), low_memory=False)

    validate_sources(
        selection,
        forecast,
        allocation,
    )

    product_models = (
        build_product_models(
            selection,
            forecast,
            None,
        )
    )

    forecast_results = (
        build_forecast_results(
            forecast,
            None,
        )
    )

    metrics = build_metrics(
        selection,
        None,
    )

    allocations = build_allocations(
        allocation,
        None,
    )

    training_start = (
        pd.to_datetime(
            forecast[
                "Training_Start_Week"
            ],
            errors="raise",
        )
        .min()
        .date()
        .isoformat()
    )

    training_end = (
        pd.to_datetime(
            forecast[
                "Training_End_Week"
            ],
            errors="raise",
        )
        .max()
        .date()
        .isoformat()
    )

    forecast_start = (
        pd.to_datetime(
            forecast[
                "Forecast_Week"
            ],
            errors="raise",
        )
        .min()
        .date()
        .isoformat()
    )

    forecast_end = (
        pd.to_datetime(
            forecast[
                "Forecast_Week"
            ],
            errors="raise",
        )
        .max()
        .date()
        .isoformat()
    )
    forecast_years = forecast_start[:4] if forecast_start[:4] == forecast_end[:4] else f"{forecast_start[:4]}–{forecast_end[:4]}"
    ready_count = forecast["Product_ID"].nunique()
    evaluated_count = len(selection)
    not_ready_count = int(selection["Forecast_Status"].eq("NOT_READY").sum())

    with import_transaction(database_path) as conn:
        existing = find_import(conn, bundle)
        if existing is not None:
            return existing
        result = conn.exec_driver_sql(
            "INSERT INTO forecast_runs (model_type, forecast_frequency, training_start_date, training_end_date, "
            "forecast_start_date, forecast_end_date, status, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "SARIMA_ES_SELECTION", "WEEKLY", training_start, training_end, forecast_start, forecast_end, "READY",
                (
                    f"Actual {forecast_years} product-week forecasts imported "
                    "from SALES_FORECAST_OUTPUT.csv. "
                    "SARIMA and Exponential Smoothing were "
                    "evaluated per product using rolling "
                    f"backtesting. {ready_count} of {evaluated_count} evaluated products "
                    f"produced final 52-week forecasts; {not_ready_count} remained "
                    "NOT_READY. Product-week forecasts are allocated "
                    "to regions using historical regional shares "
                    "before simulation. Regional allocation is an "
                    "interface step and is not a separate predictive "
                    "forecast."
                ),
            ),
        )
        forecast_run_id = result.lastrowid
        forecast_results = [(forecast_run_id, *row[1:]) for row in forecast_results]
        metrics = [(forecast_run_id, *row[1:]) for row in metrics]
        product_models = [(forecast_run_id, *row[1:]) for row in product_models]
        allocations = [(forecast_run_id, *row[1:]) for row in allocations]

        conn.exec_driver_sql(
            """
            INSERT INTO forecast_results (
                forecast_run_id,
                product_id,
                location_code,
                forecast_period_start,
                forecast_period_end,
                forecast_quantity,
                lower_confidence_bound,
                upper_confidence_bound,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            forecast_results,
        )

        conn.exec_driver_sql(
            """
            INSERT INTO forecast_product_models (
                forecast_run_id,
                product_id,
                selected_model,
                selected_configuration,
                forecastability_flag,
                forecast_status,
                final_model_used,
                final_configuration_used,
                final_fit_status,
                fallback_reason,
                training_start_date,
                training_end_date,
                training_weeks
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?
            )
            """,
            product_models,
        )

        conn.exec_driver_sql(
            """
            INSERT INTO forecast_metrics (
                forecast_run_id,
                product_id,
                location_code,
                metric_name,
                metric_value,
                unit,
                status,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            metrics,
        )

        conn.exec_driver_sql(
            """
            INSERT INTO forecast_demand_allocations (
                forecast_run_id,
                product_id,
                region,
                forecast_week,
                product_forecast_quantity,
                historical_region_share,
                regional_forecast_quantity,
                selected_model,
                forecastability_flag,
                physical_product_flag,
                product_simulation_eligible_flag,
                simulation_eligible_flag,
                exclusion_reason,
                forecast_source
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
            """,
            allocations,
        )

        register_import(conn, bundle, forecast_run_id)
    return forecast_run_id


def main():
    parser = argparse.ArgumentParser(description="Append-only forecast artifact import (test/copy databases only).")
    parser.add_argument("--database", required=True)
    parser.add_argument("--selection", required=True)
    parser.add_argument("--forecast", required=True)
    parser.add_argument("--allocation", required=True)
    parser.add_argument("--archive-dir", required=True)
    args = parser.parse_args()
    run_id = import_forecast_outputs(
        database_path=args.database, selection_path=args.selection, forecast_path=args.forecast,
        allocation_path=args.allocation, archive_dir=args.archive_dir,
    )
    print("Forecast run ID:", run_id)


if __name__ == "__main__":
    main()
