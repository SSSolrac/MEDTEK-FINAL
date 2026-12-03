from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.forecast_history import weekly_history
from database.database import get_db
from database.models import (
    ForecastDemandAllocation,
    ForecastMetric,
    ForecastProductModel,
    ForecastResult,
    ForecastRun,
)


router = APIRouter(
    prefix="/api",
    tags=["Forecasting"],
)


ALL_PRODUCTS = "All Products"
ALL_REGIONS = "All Regions"


def forecast_history_provider():
    return weekly_history


def _legacy_forecast_number(value):
    """Preserve the original six-decimal API presentation."""
    return float(
        Decimal(str(value)).quantize(
            Decimal("0.000001"),
            rounding=ROUND_HALF_EVEN,
        )
    )

INITIAL_TRAINING_WEEKS = 104
VALIDATION_HORIZON_WEEKS = 13


def frontend_model_name(value: str | None):
    if not value:
        return None

    normalized = value.strip().upper()

    if normalized == "SARIMA":
        return "SARIMA"

    if normalized == "EXPONENTIAL_SMOOTHING":
        return "Exponential Smoothing"

    return None


def valid_region_conditions():
    """Conditions that exclude missing/invalid region placeholders."""
    return (
        ForecastDemandAllocation.region.isnot(None),
        func.trim(ForecastDemandAllocation.region) != "",
        func.lower(func.trim(ForecastDemandAllocation.region)) != "nan",
    )


def get_latest_forecast_run(db: Session):
    run = (
        db.query(ForecastRun)
        .filter(ForecastRun.status == "READY")
        .order_by(ForecastRun.forecast_run_id.desc())
        .first()
    )

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="No completed forecast run found.",
        )

    return run


@router.get("/forecast-options")
def get_forecast_options(
    db: Session = Depends(get_db),
):
    run = get_latest_forecast_run(db)

    years = (
        db.query(
            func.extract(
                "year",
                ForecastResult.forecast_period_start,
            )
        )
        .filter(
            ForecastResult.forecast_run_id
            == run.forecast_run_id
        )
        .distinct()
        .order_by(
            func.extract(
                "year",
                ForecastResult.forecast_period_start,
            )
        )
        .all()
    )

    periods = [
        str(row[0])
        for row in years
        if row[0] is not None
    ]

    product_rows = (
        db.query(ForecastResult.product_id)
        .filter(
            ForecastResult.forecast_run_id
            == run.forecast_run_id
        )
        .distinct()
        .order_by(ForecastResult.product_id)
        .all()
    )

    products = [
        ALL_PRODUCTS,
        *[
            str(row[0])
            for row in product_rows
            if row[0] is not None
        ],
    ]

    region_rows = (
        db.query(ForecastDemandAllocation.region)
        .filter(
            ForecastDemandAllocation.forecast_run_id
            == run.forecast_run_id,
            *valid_region_conditions(),
        )
        .distinct()
        .order_by(ForecastDemandAllocation.region)
        .all()
    )

    regions = [
        ALL_REGIONS,
        *[
            str(row[0])
            for row in region_rows
            if row[0] is not None
        ],
    ]

    return {
        "periods": periods,
        "products": products,
        "regions": regions,
    }


def get_performance(
    db: Session,
    forecast_run_id: int,
    product_id: str,
):
    rows = (
        db.query(ForecastMetric)
        .filter(
            ForecastMetric.forecast_run_id
            == forecast_run_id,
            ForecastMetric.product_id == product_id,
        )
        .all()
    )

    metrics = {
        row.metric_name: (
            _legacy_forecast_number(row.metric_value)
            if row.metric_value is not None
            else None
        )
        for row in rows
    }

    performance = []

    es_values = {
        "mae": metrics.get("ES_MAE"),
        "rmse": metrics.get("ES_RMSE"),
        "mape": metrics.get("ES_MAPE"),
        "bias": metrics.get("ES_FORECAST_BIAS"),
    }

    if any(
        value is not None
        for value in es_values.values()
    ):
        performance.append(
            {
                "model": "Exponential Smoothing",
                **es_values,
            }
        )

    sarima_values = {
        "mae": metrics.get("SARIMA_MAE"),
        "rmse": metrics.get("SARIMA_RMSE"),
        "mape": metrics.get("SARIMA_MAPE"),
        "bias": metrics.get("SARIMA_FORECAST_BIAS"),
    }

    if any(
        value is not None
        for value in sarima_values.values()
    ):
        performance.append(
            {
                "model": "SARIMA",
                **sarima_values,
            }
        )

    return performance


def get_product_models(
    db: Session,
    forecast_run_id: int,
    product_ids: list[str],
):
    if not product_ids:
        return []

    rows = (
        db.query(ForecastProductModel)
        .filter(
            ForecastProductModel.forecast_run_id
            == forecast_run_id,
            ForecastProductModel.product_id.in_(
                product_ids
            ),
            ForecastProductModel.final_model_used.isnot(
                None
            ),
        )
        .order_by(ForecastProductModel.product_id)
        .all()
    )

    results = []

    for row in rows:
        model = frontend_model_name(
            row.final_model_used
            or row.selected_model
        )

        if model is None:
            continue

        results.append(
            {
                "product": row.product_id,
                "model": model,
            }
        )

    return results


@router.get("/forecasts")
def get_forecast(
    period: str = Query(...),
    product: str = Query(...),
    region: str = Query(...),
    include_history: bool = Query(False),
    db: Session = Depends(get_db),
    history_provider=Depends(forecast_history_provider),
):
    try:
        year = int(period)
        if not 1 <= year <= 9999:
            raise ValueError("Year is outside the supported calendar range.")
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Forecast period must be a valid calendar year from 1 to 9999.",
        )

    run = get_latest_forecast_run(db)

    supported_year = (
        db.query(ForecastResult.forecast_result_id)
        .filter(
            ForecastResult.forecast_run_id == run.forecast_run_id,
            ForecastResult.forecast_period_start >= start_date,
            ForecastResult.forecast_period_start <= end_date,
        )
        .first()
    )

    if supported_year is None:
        raise HTTPException(
            status_code=400,
            detail="Forecast year is not available in the latest completed forecast run.",
        )

    all_products = product == ALL_PRODUCTS
    all_regions = region == ALL_REGIONS

    if (
        not all_regions
        and (
            not region.strip()
            or region.strip().lower() == "nan"
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid forecast region.",
        )

    # --------------------------------------------------
    # ALL REGIONS:
    # use the true product-week predictive forecast.
    # --------------------------------------------------
    if all_regions:
        query = (
            db.query(
                ForecastResult.forecast_period_start,
                func.sum(
                    ForecastResult.forecast_quantity
                ),
            )
            .filter(
                ForecastResult.forecast_run_id
                == run.forecast_run_id,
                ForecastResult.forecast_period_start
                >= start_date,
                ForecastResult.forecast_period_start
                <= end_date,
            )
        )

        if not all_products:
            query = query.filter(
                ForecastResult.product_id == product
            )

        weekly_rows = (
            query.group_by(
                ForecastResult.forecast_period_start
            )
            .order_by(
                ForecastResult.forecast_period_start
            )
            .all()
        )

        product_query = (
            db.query(ForecastResult.product_id)
            .filter(
                ForecastResult.forecast_run_id
                == run.forecast_run_id,
                ForecastResult.forecast_period_start
                >= start_date,
                ForecastResult.forecast_period_start
                <= end_date,
            )
        )

        if not all_products:
            product_query = product_query.filter(
                ForecastResult.product_id == product
            )

        product_ids = sorted(
            {
                str(row[0])
                for row in product_query.distinct().all()
            }
        )

        region_count = (
            db.query(ForecastDemandAllocation.region)
            .filter(
                ForecastDemandAllocation.forecast_run_id
                == run.forecast_run_id,
                *valid_region_conditions(),
            )
            .distinct()
            .count()
        )

    # --------------------------------------------------
    # SPECIFIC REGION:
    # use the documented historical-share allocation
    # layer, not a separate location forecast.
    # --------------------------------------------------
    else:
        query = (
            db.query(
                ForecastDemandAllocation.forecast_week,
                func.sum(
                    ForecastDemandAllocation.regional_forecast_quantity
                ),
            )
            .filter(
                ForecastDemandAllocation.forecast_run_id
                == run.forecast_run_id,
                ForecastDemandAllocation.region == region,
                ForecastDemandAllocation.forecast_week
                >= start_date,
                ForecastDemandAllocation.forecast_week
                <= end_date,
            )
        )

        if not all_products:
            query = query.filter(
                ForecastDemandAllocation.product_id
                == product
            )

        weekly_rows = (
            query.group_by(
                ForecastDemandAllocation.forecast_week
            )
            .order_by(
                ForecastDemandAllocation.forecast_week
            )
            .all()
        )

        product_query = (
            db.query(
                ForecastDemandAllocation.product_id
            )
            .filter(
                ForecastDemandAllocation.forecast_run_id
                == run.forecast_run_id,
                ForecastDemandAllocation.region == region,
                ForecastDemandAllocation.forecast_week
                >= start_date,
                ForecastDemandAllocation.forecast_week
                <= end_date,
            )
        )

        if not all_products:
            product_query = product_query.filter(
                ForecastDemandAllocation.product_id
                == product
            )

        product_ids = sorted(
            {
                str(row[0])
                for row in product_query.distinct().all()
            }
        )

        region_count = 1

    if not weekly_rows:
        return None

    series = [
        {
            "period": row[0].isoformat(),
            "forecast": _legacy_forecast_number(row[1]),
        }
        for row in weekly_rows
        if row[1] is not None
    ]

    demand = sum(
        row["forecast"]
        for row in series
    )

    # Keep the full sales forecast separate from the subset that is
    # actually eligible to enter the logistics simulation.
    simulation_scope = (
        db.query(
            func.sum(
                ForecastDemandAllocation.regional_forecast_quantity
            )
        )
        .filter(
            ForecastDemandAllocation.forecast_run_id
            == run.forecast_run_id,
            ForecastDemandAllocation.simulation_eligible_flag.is_(True),
            ForecastDemandAllocation.forecast_week
            >= start_date,
            ForecastDemandAllocation.forecast_week
            <= end_date,
        )
    )

    eligible_products_scope = (
        db.query(
            func.count(
                func.distinct(
                    ForecastDemandAllocation.product_id
                )
            )
        )
        .filter(
            ForecastDemandAllocation.forecast_run_id
            == run.forecast_run_id,
            ForecastDemandAllocation.simulation_eligible_flag.is_(True),
            ForecastDemandAllocation.forecast_week
            >= start_date,
            ForecastDemandAllocation.forecast_week
            <= end_date,
        )
    )

    if not all_regions:
        simulation_scope = simulation_scope.filter(
            ForecastDemandAllocation.region == region
        )
        eligible_products_scope = eligible_products_scope.filter(
            ForecastDemandAllocation.region == region
        )

    if not all_products:
        simulation_scope = simulation_scope.filter(
            ForecastDemandAllocation.product_id == product
        )
        eligible_products_scope = eligible_products_scope.filter(
            ForecastDemandAllocation.product_id == product
        )

    simulation_demand_value = simulation_scope.scalar()
    simulation_demand = (
        _legacy_forecast_number(simulation_demand_value)
        if simulation_demand_value is not None
        else 0.0
    )

    simulation_eligible_products = (
        eligible_products_scope.scalar() or 0
    )

    product_models = get_product_models(
        db,
        run.forecast_run_id,
        product_ids,
    )

    selected_model = "Per-product selection"
    completed_folds = None
    performance = []

    if (
        not all_products
        and len(product_ids) == 1
    ):
        model_row = (
            db.query(ForecastProductModel)
            .filter(
                ForecastProductModel.forecast_run_id
                == run.forecast_run_id,
                ForecastProductModel.product_id
                == product,
            )
            .first()
        )

        if model_row is not None:
            final_model = frontend_model_name(
                model_row.final_model_used
                or model_row.selected_model
            )

            if final_model is not None:
                selected_model = final_model

        performance = get_performance(
            db,
            run.forecast_run_id,
            product,
        )

    forecast_id = (
        f"forecast-run-{run.forecast_run_id}"
        f":{period}"
        f":{product}"
        f":{region}"
    )

    history_series, historical_context = ([], None)
    if include_history:
        history_series, historical_context = history_provider(
            db, run, product_ids, region, weekly_rows[0][0],
        )

    return {
        "id": forecast_id,
        "filters": {
            "period": period,
            "product": product,
            "region": region,
        },
        "demand": demand,
        "simulationDemand": simulation_demand,
        "products": len(product_ids),
        "simulationEligibleProducts": simulation_eligible_products,
        "regions": region_count,
        "selectedModel": selected_model,
        "productModels": product_models,
        "methodology": {
            "frequency": "weekly",
            "forecastYear": year,
            "demandBasis": (
                "SARIMA/Exponential Smoothing forecast demand at product × week level."
                if all_regions
                else "Regional demand is a historical-share allocation of the product-level "
                "forecast. SARIMA/Exponential Smoothing forecast products at weekly "
                "level; they do not directly forecast regions."
            ),
            "initialTrainingWeeks": INITIAL_TRAINING_WEEKS,
            "validationHorizonWeeks": VALIDATION_HORIZON_WEEKS,
            "completedFolds": completed_folds,
            "biasUnit": "units",
            "biasDefinition": (
                "Forecast Bias is reported from product-level "
                "rolling-origin validation."
            ),
        },
        "horizon": len(series),
        # The default response is unchanged. Overview can opt into current
        # curated history without changing forecast quantities or horizon.
        "series": history_series + series,
        **({"historicalContext": historical_context} if include_history else {}),
        "performance": performance,
    }
