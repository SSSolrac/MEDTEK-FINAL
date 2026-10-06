import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from api.historical_sales import (
    SUPPORTED_FROM, SUPPORTED_TO, HistoricalEvidenceError, HistoricalSalesCache,
    historical_cache, unavailable_response,
)

router = APIRouter(prefix="/api", tags=["Historical Analytics"])


def validated_date(value, field):
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError()
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field} must be a valid date in YYYY-MM-DD format.") from None


@router.get("/analytics")
def get_analytics(
    from_date: str = Query(SUPPORTED_FROM.isoformat(), alias="from"),
    to_date: str = Query(SUPPORTED_TO.isoformat(), alias="to"),
    history: HistoricalSalesCache = Depends(historical_cache),
):
    start, end = validated_date(from_date, "from"), validated_date(to_date, "to")
    if start > end:
        raise HTTPException(status_code=400, detail="from must be on or before to.")
    if start < SUPPORTED_FROM or end > SUPPORTED_TO:
        raise HTTPException(status_code=400, detail=f"Supported historical dates are {SUPPORTED_FROM} through {SUPPORTED_TO}.")
    try:
        return history.get(start, end)
    except HistoricalEvidenceError as exc:
        return unavailable_response(start, end, str(exc))
