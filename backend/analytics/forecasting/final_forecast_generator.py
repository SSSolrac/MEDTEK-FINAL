from __future__ import annotations

import argparse
import ast
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from analytics.forecasting.portfolio_runner import load_multi_year_sales
from analytics.forecasting.preprocess import create_multi_year_weekly_panel
from analytics.forecasting.exponential_smoothing import (
    fit_exponential_smoothing,
)
from analytics.forecasting.sarima import fit_sarima


LOGGER = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]

FORECAST_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "forecasting"
)

MODEL_SELECTION_FILE = (
    FORECAST_DIR
    / "FORECAST_MODEL_SELECTION_RESULTS.csv"
)

OUTPUT_FILE = (
    FORECAST_DIR
    / "SALES_FORECAST_OUTPUT.csv"
)

FAILURE_FILE = (
    FORECAST_DIR
    / "SALES_FORECAST_FINAL_FIT_FAILURES.csv"
)

SUMMARY_FILE = (
    FORECAST_DIR
    / "SALES_FORECAST_OUTPUT_SUMMARY.csv"
)

DEFAULT_HORIZON_WEEKS = 52

EXPECTED_LAST_TRAINING_WEEK = pd.Timestamp(
    "2025-12-28"
)


def parse_tuple(value, field_name):
    if pd.isna(value):
        raise ValueError(
            f"{field_name} is missing."
        )

    parsed = ast.literal_eval(
        str(value)
    )

    if not isinstance(parsed, tuple):
        raise ValueError(
            f"{field_name} did not decode to a tuple."
        )

    return parsed


def es_parameters(row):
    config = str(
        row["Best_ES_Configuration"]
    ).strip()

    if config == "Seasonal Only":
        return {
            "trend": None,
            "damped_trend": False,
            "seasonal": "add",
            "seasonal_periods": 52,
        }

    if config == "Additive Trend":
        return {
            "trend": "add",
            "damped_trend": False,
            "seasonal": "add",
            "seasonal_periods": 52,
        }

    if config == "Damped Trend":
        return {
            "trend": "add",
            "damped_trend": True,
            "seasonal": "add",
            "seasonal_periods": 52,
        }

    raise ValueError(
        f"Unsupported ES configuration: {config}"
    )


def build_training_series(product_panel):
    product_panel = (
        product_panel
        .sort_values("invoice_date")
        .copy()
    )

    dates = pd.to_datetime(
        product_panel["invoice_date"]
    )

    values = pd.to_numeric(
        product_panel["weekly_sales_qty"],
        errors="raise",
    ).astype(float)

    series = pd.Series(
        values.to_numpy(),
        index=pd.DatetimeIndex(dates),
        name="weekly_sales_qty",
    )

    if series.empty:
        raise ValueError(
            "Training series is empty."
        )

    if series.index.duplicated().any():
        raise ValueError(
            "Duplicate weekly dates found."
        )

    if (series < 0).any():
        raise ValueError(
            "Negative historical weekly sales found."
        )

    last_week = pd.Timestamp(
        series.index.max()
    )

    if last_week != EXPECTED_LAST_TRAINING_WEEK:
        raise ValueError(
            "Unexpected final training week. "
            f"Expected {EXPECTED_LAST_TRAINING_WEEK.date()}, "
            f"found {last_week.date()}."
        )

    return series


def future_weeks(training_series, horizon):
    last_week = pd.Timestamp(
        training_series.index.max()
    )

    return pd.date_range(
        start=last_week + pd.Timedelta(weeks=1),
        periods=horizon,
        freq="W-SUN",
    )


def final_forecast_for_product(
    row,
    training_series,
    horizon,
):
    """
    Generate the final forecast using the selected model.

    Final-fit policy:
    - Use the originally selected model first.
    - If selected SARIMA fails or does not converge during
      the final full-history refit, use that product's
      already-validated best Exponential Smoothing model.
    - The original Selected_Model remains unchanged for
      audit purposes.
    """

    selected_model = str(
        row["Selected_Model"]
    ).strip()

    if selected_model == "SARIMA":

        # Parsing is outside the fallback try-block so malformed
        # model-selection data are not silently hidden.
        order = parse_tuple(
            row["Best_SARIMA_Order"],
            "Best_SARIMA_Order",
        )

        seasonal_order = parse_tuple(
            row["Best_SARIMA_Seasonal_Order"],
            "Best_SARIMA_Seasonal_Order",
        )

        try:
            fitted = fit_sarima(
                train=training_series,
                order=order,
                seasonal_order=seasonal_order,
            )

            converged = bool(
                fitted.mle_retvals.get(
                    "converged",
                    False,
                )
            )

            if not converged:
                raise RuntimeError(
                    "Selected SARIMA did not converge "
                    "during final full-history refit."
                )

            forecast = fitted.forecast(
                steps=horizon
            )

            return (
                np.asarray(
                    forecast,
                    dtype=float,
                ),
                "SARIMA",
                row["Selected_Configuration"],
                "READY",
                None,
            )

        except Exception as sarima_error:

            # ================================================
            # Validated ES fallback
            # ================================================

            params = es_parameters(
                row
            )

            try:
                fitted_es = (
                    fit_exponential_smoothing(
                        train_series=training_series,
                        **params,
                    )
                )

                forecast_es = (
                    fitted_es.forecast(
                        horizon
                    )
                )

            except Exception as es_error:
                raise RuntimeError(
                    "Final SARIMA refit failed and the "
                    "validated ES fallback also failed. "
                    f"SARIMA error: {sarima_error}. "
                    f"ES error: {es_error}"
                ) from es_error

            return (
                np.asarray(
                    forecast_es,
                    dtype=float,
                ),
                "EXPONENTIAL_SMOOTHING",
                row["Best_ES_Configuration"],
                "FALLBACK_ES",
                (
                    "SARIMA_FINAL_REFIT_FAILED: "
                    f"{sarima_error}"
                ),
            )

    if selected_model == "EXPONENTIAL_SMOOTHING":

        params = es_parameters(
            row
        )

        fitted = fit_exponential_smoothing(
            train_series=training_series,
            **params,
        )

        forecast = fitted.forecast(
            horizon
        )

        return (
            np.asarray(
                forecast,
                dtype=float,
            ),
            "EXPONENTIAL_SMOOTHING",
            row["Best_ES_Configuration"],
            "READY",
            None,
        )

    raise ValueError(
        f"Unsupported Selected_Model: {selected_model}"
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--horizon-weeks",
        type=int,
        default=DEFAULT_HORIZON_WEEKS,
    )

    args = parser.parse_args()

    horizon = args.horizon_weeks

    if horizon <= 0:
        raise ValueError(
            "--horizon-weeks must be greater than zero."
        )

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | %(levelname)s | %(message)s"
        ),
    )

    LOGGER.info(
        "Loading model-selection results..."
    )

    selection = pd.read_csv(
        MODEL_SELECTION_FILE
    )

    selection["Product_ID"] = (
        selection["Product_ID"]
        .astype(str)
        .str.strip()
    )

    if selection["Product_ID"].duplicated().any():
        raise ValueError(
            "Duplicate Product_ID rows exist "
            "in model-selection results."
        )

    ready = selection[
        selection["Forecast_Status"].eq(
            "READY"
        )
    ].copy()

    if ready["Selected_Model"].isna().any():
        raise ValueError(
            "READY products with missing "
            "Selected_Model were found."
        )

    LOGGER.info(
        "READY products: %s",
        len(ready),
    )

    LOGGER.info(
        "Loading historical sales..."
    )

    sales = load_multi_year_sales()

    LOGGER.info(
        "Rebuilding weekly panel..."
    )

    panel = create_multi_year_weekly_panel(
        sales
    )

    panel["invoice_item_id"] = (
        panel["invoice_item_id"]
        .astype(str)
        .str.strip()
    )

    panel["invoice_date"] = pd.to_datetime(
        panel["invoice_date"]
    )

    grouped = panel.groupby(
        "invoice_item_id",
        sort=False,
    )

    output_rows = []
    failure_rows = []

    sarima_success = 0
    es_success = 0
    fallback_es_success = 0

    for number, (_, row) in enumerate(
        ready.iterrows(),
        start=1,
    ):
        product_id = str(
            row["Product_ID"]
        ).strip()

        model_name = str(
            row["Selected_Model"]
        ).strip()

        LOGGER.info(
            "[%s/%s] %s | %s",
            number,
            len(ready),
            product_id,
            model_name,
        )

        try:
            if product_id not in grouped.groups:
                raise ValueError(
                    "READY product not found "
                    "in rebuilt weekly panel."
                )

            product_panel = grouped.get_group(
                product_id
            )

            training_series = (
                build_training_series(
                    product_panel
                )
            )

            (
                raw_forecast,
                final_model_used,
                final_configuration_used,
                final_fit_status,
                fallback_reason,
            ) = final_forecast_for_product(
                row=row,
                training_series=training_series,
                horizon=horizon,
            )

            if len(raw_forecast) != horizon:
                raise RuntimeError(
                    "Unexpected forecast length."
                )

            if not np.isfinite(
                raw_forecast
            ).all():
                raise RuntimeError(
                    "Forecast contains NaN "
                    "or infinite values."
                )

            clipped_forecast = np.maximum(
                raw_forecast,
                0.0,
            )

            weeks = future_weeks(
                training_series,
                horizon,
            )

            for (
                week,
                raw_qty,
                forecast_qty,
            ) in zip(
                weeks,
                raw_forecast,
                clipped_forecast,
            ):
                output_rows.append(
                    {
                        "Product_ID":
                            product_id,

                        "Forecast_Week":
                            week.strftime(
                                "%Y-%m-%d"
                            ),

                        "Forecast_Qty":
                            float(
                                forecast_qty
                            ),

                        "Raw_Forecast_Qty":
                            float(
                                raw_qty
                            ),

                        "Negative_Clip_Applied":
                            bool(
                                raw_qty < 0
                            ),

                        "Selected_Model":
                            model_name,

                        "Selected_Configuration":
                            row[
                                "Selected_Configuration"
                            ],

                        "Forecastability_Flag":
                            row[
                                "Forecastability_Flag"
                            ],

                        "Forecast_Status":
                            "READY",

                        "Final_Model_Used":
                            final_model_used,

                        "Final_Configuration_Used":
                            final_configuration_used,

                        "Final_Fit_Status":
                            final_fit_status,

                        "Fallback_Reason":
                            fallback_reason,

                        "Training_Start_Week":
                            pd.Timestamp(
                                training_series
                                .index.min()
                            ).strftime(
                                "%Y-%m-%d"
                            ),

                        "Training_End_Week":
                            pd.Timestamp(
                                training_series
                                .index.max()
                            ).strftime(
                                "%Y-%m-%d"
                            ),

                        "Training_Weeks":
                            len(
                                training_series
                            ),
                    }
                )

            if final_model_used == "SARIMA":
                sarima_success += 1

            elif (
                final_model_used
                == "EXPONENTIAL_SMOOTHING"
            ):
                es_success += 1

            if final_fit_status == "FALLBACK_ES":
                fallback_es_success += 1

        except Exception as error:
            LOGGER.error(
                "FAILED %s | %s",
                product_id,
                error,
            )

            failure_rows.append(
                {
                    "Product_ID":
                        product_id,

                    "Selected_Model":
                        model_name,

                    "Selected_Configuration":
                        row[
                            "Selected_Configuration"
                        ],

                    "Forecastability_Flag":
                        row[
                            "Forecastability_Flag"
                        ],

                    "Final_Fit_Status":
                        "FAILED",

                    "Failure_Reason":
                        str(error),
                }
            )

    output = pd.DataFrame(
        output_rows
    )

    failures = pd.DataFrame(
        failure_rows,
        columns=[
            "Product_ID",
            "Selected_Model",
            "Selected_Configuration",
            "Forecastability_Flag",
            "Final_Fit_Status",
            "Failure_Reason",
        ],
    )

    successful_products = (
        output["Product_ID"].nunique()
        if not output.empty
        else 0
    )

    expected_rows = (
        successful_products
        * horizon
    )

    if len(output) != expected_rows:
        raise RuntimeError(
            "Forecast row reconciliation failed. "
            f"Expected {expected_rows}, "
            f"found {len(output)}."
        )

    duplicates = (
        output.duplicated(
            [
                "Product_ID",
                "Forecast_Week",
            ]
        ).sum()
        if not output.empty
        else 0
    )

    if duplicates:
        raise RuntimeError(
            f"{duplicates} duplicate "
            "Product x Week rows found."
        )

    FORECAST_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output.to_csv(
        OUTPUT_FILE,
        index=False,
    )

    failures.to_csv(
        FAILURE_FILE,
        index=False,
    )

    summary = pd.DataFrame(
        [
            {
                "Metric":
                    "Model_Selection_Total",
                "Value":
                    len(selection),
            },
            {
                "Metric":
                    "Model_Selection_READY",
                "Value":
                    len(ready),
            },
            {
                "Metric":
                    "Final_Fit_Successful_Products",
                "Value":
                    successful_products,
            },
            {
                "Metric":
                    "Final_Fit_Failed_Products",
                "Value":
                    len(failures),
            },
            {
                "Metric":
                    "Successful_SARIMA_Products",
                "Value":
                    sarima_success,
            },
            {
                "Metric":
                    "Successful_ES_Products",
                "Value":
                    es_success,
            },
            {
                "Metric":
                    "Fallback_ES_Products",
                "Value":
                    fallback_es_success,
            },
            {
                "Metric":
                    "Forecast_Horizon_Weeks",
                "Value":
                    horizon,
            },
            {
                "Metric":
                    "Forecast_Output_Rows",
                "Value":
                    len(output),
            },
            {
                "Metric":
                    "Negative_Values_Clipped",
                "Value":
                    int(
                        output[
                            "Negative_Clip_Applied"
                        ].sum()
                    )
                    if not output.empty
                    else 0,
            },
            {
                "Metric":
                    "First_Forecast_Week",
                "Value":
                    output[
                        "Forecast_Week"
                    ].min()
                    if not output.empty
                    else None,
            },
            {
                "Metric":
                    "Last_Forecast_Week",
                "Value":
                    output[
                        "Forecast_Week"
                    ].max()
                    if not output.empty
                    else None,
            },
        ]
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
    )

    print()
    print("=" * 78)
    print(
        "FINAL SALES FORECAST GENERATION COMPLETE"
    )
    print("=" * 78)
    print(
        summary.to_string(
            index=False
        )
    )
    print()

    print(
        "Forecast output:",
        OUTPUT_FILE,
    )

    print(
        "Failure report:",
        FAILURE_FILE,
    )

    print(
        "Summary:",
        SUMMARY_FILE,
    )

    if not failures.empty:
        print()
        print(
            "WARNING: Some READY products "
            "failed their final refit."
        )
        print(
            "No fabricated fallback forecasts "
            "were created for them."
        )


if __name__ == "__main__":
    main()
