import os
import time
import logging
import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd

from app.data_loader import (
    load_multi_year_sales
)

from analytics.forecasting.preprocess import (
    create_multi_year_weekly_panel
)

from analytics.forecasting.unified_selector import (
    select_model_for_sku,
    create_result_template
)


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = (
    Path(__file__)
    .resolve()
    .parents[2]
)

OUTPUT_DIR = (
    BACKEND_DIR
    / "data"
    / "outputs"
    / "forecasting"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


CHECKPOINT_PKL = (
    OUTPUT_DIR
    / "portfolio_checkpoint.pkl"
)

CHECKPOINT_CSV = (
    OUTPUT_DIR
    / "portfolio_checkpoint.csv"
)

MASTER_CSV = (
    OUTPUT_DIR
    / "FORECAST_MODEL_SELECTION_RESULTS.csv"
)

MASTER_XLSX = (
    OUTPUT_DIR
    / "FORECAST_MODEL_SELECTION_RESULTS.xlsx"
)

SUMMARY_CSV = (
    OUTPUT_DIR
    / "FORECAST_PORTFOLIO_SUMMARY.csv"
)

LOG_FILE = (
    OUTPUT_DIR
    / "portfolio_run.log"
)


# ============================================================
# LOGGER
# ============================================================

def create_logger():

    logger = logging.getLogger(
        "medtek_portfolio_forecasting"
    )

    logger.setLevel(
        logging.INFO
    )

    # Prevent duplicate handlers when imported again.
    if logger.handlers:
        return logger


    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )


    # Console
    console_handler = (
        logging.StreamHandler()
    )

    console_handler.setFormatter(
        formatter
    )


    # File
    file_handler = logging.FileHandler(
        LOG_FILE,
        mode="a"
    )

    file_handler.setFormatter(
        formatter
    )


    logger.addHandler(
        console_handler
    )

    logger.addHandler(
        file_handler
    )


    return logger


LOGGER = create_logger()


# ============================================================
# ATOMIC FILE WRITES
#
# Write temporary file first, then replace target.
# This lowers the risk of checkpoint corruption if the
# process is interrupted during saving.
# ============================================================

def atomic_pickle_save(
    dataframe,
    target_path
):

    temp_path = Path(
        str(target_path)
        + ".tmp"
    )

    dataframe.to_pickle(
        temp_path
    )

    os.replace(
        temp_path,
        target_path
    )


def atomic_csv_save(
    dataframe,
    target_path
):

    temp_path = Path(
        str(target_path)
        + ".tmp"
    )

    dataframe.to_csv(
        temp_path,
        index=False
    )

    os.replace(
        temp_path,
        target_path
    )


# ============================================================
# CHECKPOINT LOADING
# ============================================================

def load_checkpoint():

    if not CHECKPOINT_PKL.exists():

        LOGGER.info(
            "No existing checkpoint found."
        )

        return pd.DataFrame()


    try:

        checkpoint = pd.read_pickle(
            CHECKPOINT_PKL
        )


        # If duplicates somehow exist,
        # retain the latest result per SKU.

        if (
            not checkpoint.empty
            and
            "Product_ID"
            in checkpoint.columns
        ):

            checkpoint = (
                checkpoint
                .drop_duplicates(
                    subset=[
                        "Product_ID"
                    ],
                    keep="last"
                )
                .reset_index(
                    drop=True
                )
            )


        LOGGER.info(
            "Checkpoint loaded: %s SKU results.",
            len(checkpoint)
        )


        return checkpoint


    except Exception as error:

        LOGGER.exception(
            "Checkpoint could not be loaded: %s",
            error
        )

        raise


# ============================================================
# SAVE CHECKPOINT
# ============================================================

def save_checkpoint(
    dataframe
):

    dataframe = (
        dataframe
        .drop_duplicates(
            subset=[
                "Product_ID"
            ],
            keep="last"
        )
        .reset_index(
            drop=True
        )
    )


    # Pickle preserves tuples such as SARIMA orders.
    atomic_pickle_save(
        dataframe,
        CHECKPOINT_PKL
    )


    # CSV is also saved so the checkpoint can
    # easily be inspected by a person.
    atomic_csv_save(
        dataframe,
        CHECKPOINT_CSV
    )


# ============================================================
# ADD / REPLACE ONE SKU RESULT
# ============================================================

def upsert_result(
    results_df,
    result
):

    product_id = result[
        "Product_ID"
    ]


    if results_df.empty:

        return pd.DataFrame(
            [result]
        )


    # Remove older result for the same SKU.
    results_df = (
        results_df[
            results_df[
                "Product_ID"
            ]
            !=
            product_id
        ]
        .copy()
    )


    return pd.concat(
        [
            results_df,
            pd.DataFrame(
                [result]
            )
        ],
        ignore_index=True
    )


# ============================================================
# ERROR RESULT
# ============================================================

def create_error_result(
    product_id,
    error
):

    result = create_result_template(
        product_id
    )


    result[
        "Forecast_Status"
    ] = "ERROR"


    result[
        "Unexpected_Failure"
    ] = True


    result[
        "Failure_Reason"
    ] = str(
        error
    )


    result[
        "Run_Timestamp"
    ] = datetime.now().isoformat(
        timespec="seconds"
    )


    return result


# ============================================================
# EXCEL-SAFE COPY
# ============================================================

def make_excel_safe(
    dataframe
):

    output = dataframe.copy()


    for column in output.columns:

        output[
            column
        ] = output[
            column
        ].map(
            lambda value:
                repr(value)
                if isinstance(
                    value,
                    (
                        tuple,
                        list,
                        dict,
                        set
                    )
                )
                else value
        )


    return output


# ============================================================
# MASTER OUTPUTS
# ============================================================

def save_master_results(
    dataframe
):

    if dataframe.empty:
        return


    master = (
        dataframe
        .drop_duplicates(
            subset=[
                "Product_ID"
            ],
            keep="last"
        )
        .sort_values(
            "Product_ID"
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # CSV
    # --------------------------------------------------------

    atomic_csv_save(
        master,
        MASTER_CSV
    )


    # --------------------------------------------------------
    # EXCEL
    # --------------------------------------------------------

    excel_df = make_excel_safe(
        master
    )


    temp_excel = (
        OUTPUT_DIR
        / "FORECAST_MODEL_SELECTION_RESULTS.tmp.xlsx"
    )


    excel_df.to_excel(
        temp_excel,
        index=False
    )


    os.replace(
        temp_excel,
        MASTER_XLSX
    )


    LOGGER.info(
        "Master results saved: %s",
        MASTER_CSV
    )

    LOGGER.info(
        "Master Excel saved: %s",
        MASTER_XLSX
    )


# ============================================================
# SUMMARY OUTPUT
# ============================================================

def save_summary(
    dataframe
):

    if dataframe.empty:
        return


    summary_rows = []


    # --------------------------------------------------------
    # Forecast status
    # --------------------------------------------------------

    if (
        "Forecast_Status"
        in dataframe.columns
    ):

        counts = (
            dataframe[
                "Forecast_Status"
            ]
            .value_counts(
                dropna=False
            )
        )


        for name, count in counts.items():

            summary_rows.append({
                "Category":
                    "Forecast_Status",

                "Value":
                    name,

                "Count":
                    int(count)
            })


    # --------------------------------------------------------
    # Selected model
    # --------------------------------------------------------

    if (
        "Selected_Model"
        in dataframe.columns
    ):

        counts = (
            dataframe[
                "Selected_Model"
            ]
            .value_counts(
                dropna=False
            )
        )


        for name, count in counts.items():

            summary_rows.append({
                "Category":
                    "Selected_Model",

                "Value":
                    name,

                "Count":
                    int(count)
            })


    # --------------------------------------------------------
    # Forecastability
    # --------------------------------------------------------

    if (
        "Forecastability_Flag"
        in dataframe.columns
    ):

        counts = (
            dataframe[
                "Forecastability_Flag"
            ]
            .value_counts(
                dropna=False
            )
        )


        for name, count in counts.items():

            summary_rows.append({
                "Category":
                    "Forecastability_Flag",

                "Value":
                    name,

                "Count":
                    int(count)
            })


    summary = pd.DataFrame(
        summary_rows
    )


    atomic_csv_save(
        summary,
        SUMMARY_CSV
    )


# ============================================================
# DETERMINE WHICH SKUS ARE COMPLETED
# ============================================================

def get_completed_product_ids(
    checkpoint,
    retry_errors=True
):

    if (
        checkpoint.empty
        or
        "Product_ID"
        not in checkpoint.columns
    ):

        return set()


    # These statuses are considered complete.
    completed_statuses = {
        "READY",
        "NOT_READY",
        "NO_VALID_MODEL"
    }


    # If errors should NOT be retried,
    # treat ERROR as completed too.

    if not retry_errors:

        completed_statuses.add(
            "ERROR"
        )


    completed = checkpoint[
        checkpoint[
            "Forecast_Status"
        ]
        .isin(
            completed_statuses
        )
    ]


    return set(
        completed[
            "Product_ID"
        ]
        .astype(str)
    )


# ============================================================
# FORMAT ETA / DURATION
# ============================================================

def format_seconds(
    seconds
):

    if seconds is None:
        return "NA"


    seconds = max(
        0,
        int(seconds)
    )


    hours = (
        seconds
        //
        3600
    )


    minutes = (
        seconds
        %
        3600
    ) // 60


    secs = (
        seconds
        %
        60
    )


    if hours > 0:

        return (
            f"{hours}h "
            f"{minutes}m "
            f"{secs}s"
        )


    if minutes > 0:

        return (
            f"{minutes}m "
            f"{secs}s"
        )


    return (
        f"{secs}s"
    )


# ============================================================
# MAIN PORTFOLIO RUNNER
# ============================================================

def run_portfolio_forecasting(
    product_ids=None,
    resume=True,
    retry_errors=True,
    limit=None
):
    """
    Run the official unified selector across the SKU portfolio.

    Features:
    - Resume from checkpoint
    - Save after every SKU
    - Retry unexpected failures
    - Skip completed products
    - Console + file logging
    - Master CSV / Excel outputs

    Parameters
    ----------
    product_ids:
        Optional list of specific SKUs.
        None means all available SKUs.

    resume:
        True = load existing checkpoint.
        False = start a new run.

    retry_errors:
        True = ERROR SKUs are attempted again.
        False = previous errors are skipped.

    limit:
        Optional number of SKUs to process.
        Useful for smoke tests.
    """


    LOGGER.info(
        "=" * 80
    )

    LOGGER.info(
        "MEDTEK PORTFOLIO FORECASTING RUN"
    )

    LOGGER.info(
        "=" * 80
    )


    # ========================================================
    # LOAD DATA
    # ========================================================

    LOGGER.info(
        "Loading 2021-2025 sales data..."
    )


    sales = load_multi_year_sales()


    LOGGER.info(
        "Creating multi-year weekly panel..."
    )


    panel = (
        create_multi_year_weekly_panel(
            sales
        )
    )


    LOGGER.info(
        "Weekly panel created: %s rows.",
        len(panel)
    )


    # ========================================================
    # GROUP PRODUCTS ONCE
    #
    # Avoid repeatedly filtering the entire panel.
    # ========================================================

    grouped = panel.groupby(
        "invoice_item_id",
        sort=False
    )


    available_product_ids = list(
        grouped.groups.keys()
    )


    available_product_set = set(
        str(product_id)
        for product_id
        in available_product_ids
    )


    # ========================================================
    # CHOOSE PRODUCTS
    # ========================================================

    if product_ids is None:

        selected_product_ids = sorted(
            available_product_ids,
            key=str
        )


    else:

        selected_product_ids = []


        for product_id in product_ids:

            if (
                str(product_id)
                not in
                available_product_set
            ):

                LOGGER.warning(
                    "Requested SKU not found: %s",
                    product_id
                )

                continue


            selected_product_ids.append(
                product_id
            )


    if limit is not None:

        selected_product_ids = (
            selected_product_ids[
                :limit
            ]
        )


    LOGGER.info(
        "Products selected for this portfolio: %s",
        len(selected_product_ids)
    )


    # ========================================================
    # LOAD / INITIALIZE CHECKPOINT
    # ========================================================

    if resume:

        results_df = (
            load_checkpoint()
        )


    else:

        LOGGER.info(
            "Restart mode: ignoring existing checkpoint."
        )

        results_df = pd.DataFrame()


    completed_ids = (
        get_completed_product_ids(
            results_df,
            retry_errors=retry_errors
        )
    )


    pending_product_ids = [
        product_id
        for product_id
        in selected_product_ids
        if str(product_id)
        not in completed_ids
    ]


    LOGGER.info(
        "Already completed: %s",
        len(
            selected_product_ids
        )
        -
        len(
            pending_product_ids
        )
    )


    LOGGER.info(
        "Pending: %s",
        len(
            pending_product_ids
        )
    )


    # ========================================================
    # NOTHING LEFT
    # ========================================================

    if not pending_product_ids:

        LOGGER.info(
            "No pending SKUs. Portfolio is already complete."
        )


        save_master_results(
            results_df
        )


        save_summary(
            results_df
        )


        return results_df


    # ========================================================
    # RUN PRODUCTS
    # ========================================================

    session_start = (
        time.perf_counter()
    )


    session_runtimes = []


    total_pending = len(
        pending_product_ids
    )


    try:

        for current_number, product_id in enumerate(
            pending_product_ids,
            start=1
        ):

            sku_start = (
                time.perf_counter()
            )


            LOGGER.info(
                "-" * 80
            )


            LOGGER.info(
                "[%s/%s] Starting SKU %s",
                current_number,
                total_pending,
                product_id
            )


            try:

                # ============================================
                # PRODUCT SERIES
                # ============================================

                product_data = (
                    grouped.get_group(
                        product_id
                    )
                    .sort_values(
                        "invoice_date"
                    )
                )


                series = (
                    product_data
                    .set_index(
                        "invoice_date"
                    )[
                        "weekly_sales_qty"
                    ]
                )


                # ============================================
                # OFFICIAL UNIFIED SELECTOR
                # ============================================

                result = (
                    select_model_for_sku(
                        product_id=(
                            product_id
                        ),
                        series=series,
                        top_k_per_metric=2,
                        max_shortlist_size=8
                    )
                )


                result[
                    "Unexpected_Failure"
                ] = False


                result[
                    "Failure_Reason"
                ] = None


            # ================================================
            # PER-SKU FAILURE
            # ================================================

            except Exception as error:

                LOGGER.exception(
                    "SKU %s failed: %s",
                    product_id,
                    error
                )


                result = (
                    create_error_result(
                        product_id,
                        error
                    )
                )


            # =================================================
            # RUNTIME INFORMATION
            # =================================================

            sku_runtime = (
                time.perf_counter()
                -
                sku_start
            )


            result[
                "Runtime_Seconds"
            ] = round(
                sku_runtime,
                3
            )


            result[
                "Run_Timestamp"
            ] = datetime.now().isoformat(
                timespec="seconds"
            )


            # =================================================
            # UPDATE RESULTS
            # =================================================

            results_df = upsert_result(
                results_df,
                result
            )


            # =================================================
            # CHECKPOINT AFTER EVERY SKU
            # =================================================

            save_checkpoint(
                results_df
            )


            session_runtimes.append(
                sku_runtime
            )


            # =================================================
            # PROGRESS INFORMATION
            # =================================================

            average_runtime = (
                sum(
                    session_runtimes
                )
                /
                len(
                    session_runtimes
                )
            )


            remaining_count = (
                total_pending
                -
                current_number
            )


            rough_remaining = (
                average_runtime
                *
                remaining_count
            )


            LOGGER.info(
                "[%s/%s] %s | Status=%s | Model=%s "
                "| Runtime=%s | Remaining-work estimate=%s",
                current_number,
                total_pending,
                product_id,
                result.get(
                    "Forecast_Status"
                ),
                result.get(
                    "Selected_Model"
                ),
                format_seconds(
                    sku_runtime
                ),
                format_seconds(
                    rough_remaining
                )
            )


    # ========================================================
    # CTRL+C / MANUAL INTERRUPTION
    # ========================================================

    except KeyboardInterrupt:

        LOGGER.warning(
            "Run interrupted by user."
        )

        LOGGER.warning(
            "Completed results are already checkpointed."
        )

        raise ValueError(
            "Portfolio forecasting was interrupted before all selected products completed."
        ) from None


    # ========================================================
    # FINAL OUTPUTS
    # ========================================================

    finally:

        save_checkpoint(
            results_df
        )


        save_master_results(
            results_df
        )


        save_summary(
            results_df
        )


        session_elapsed = (
            time.perf_counter()
            -
            session_start
        )


        LOGGER.info(
            "=" * 80
        )


        LOGGER.info(
            "Portfolio run ended."
        )


        LOGGER.info(
            "Session runtime: %s",
            format_seconds(
                session_elapsed
            )
        )


        if (
            "Forecast_Status"
            in results_df.columns
        ):

            LOGGER.info(
                "Status summary:\n%s",
                results_df[
                    "Forecast_Status"
                ]
                .value_counts(
                    dropna=False
                )
                .to_string()
            )


        if (
            "Selected_Model"
            in results_df.columns
        ):

            LOGGER.info(
                "Model summary:\n%s",
                results_df[
                    "Selected_Model"
                ]
                .value_counts(
                    dropna=False
                )
                .to_string()
            )


        LOGGER.info(
            "=" * 80
        )


    return results_df


# ============================================================
# COMMAND LINE
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Run MedTek portfolio-wide "
            "forecast model selection."
        )
    )


    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=(
            "Process only the first N SKUs. "
            "Useful for smoke testing."
        )
    )


    parser.add_argument(
        "--products",
        nargs="*",
        default=None,
        help=(
            "Optional explicit SKU list."
        )
    )


    parser.add_argument(
        "--restart",
        action="store_true",
        help=(
            "Ignore the existing checkpoint "
            "and begin a new portfolio run."
        )
    )


    parser.add_argument(
        "--skip-errors",
        action="store_true",
        help=(
            "Do not retry SKUs that previously "
            "ended with ERROR status."
        )
    )


    args = parser.parse_args()


    run_portfolio_forecasting(
        product_ids=(
            args.products
        ),
        resume=(
            not args.restart
        ),
        retry_errors=(
            not args.skip_errors
        ),
        limit=args.limit
    )


if __name__ == "__main__":
    main()