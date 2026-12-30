"""Read-only historical context for the hosted forecast.

The Data Mart contains no SKU key. Keep this series separate from the selected
forecast cohort and preserve missing weeks.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from api.active_forecast import GEOGRAPHIC_REGIONS
from api.forecast_history import datamart_weekly_history
from database.database import get_db

router = APIRouter(prefix="/api")


@router.get("/forecast-history-context")
def forecast_history_context(period: str, region: str = "All Regions",
                             db: Session = Depends(get_db)):
    if period != "2026" or region not in ("All Regions", *GEOGRAPHIC_REGIONS):
        raise HTTPException(400, "Unsupported forecast period or region.")
    series, context = datamart_weekly_history(db, date(2026, 1, 4), region, None)
    return {
        "region": region,
        "series": series,
        "context": context,
        "scope": "All eligible historical products, not matched to the forecast SKU selection.",
        "unitBasis": "Mixed base-UOM quantities; not a comparable single-unit total.",
    }
