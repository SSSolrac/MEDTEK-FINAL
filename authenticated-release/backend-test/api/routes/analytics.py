import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from api.historical_datamart import HistoricalSalesDataMart, historical_datamart
from api.historical_sales import (
    SUPPORTED_FROM, SUPPORTED_TO, HistoricalEvidenceError, unavailable_response,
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
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    history: HistoricalSalesDataMart = Depends(historical_datamart),
):
    start = validated_date(from_date or SUPPORTED_FROM.isoformat(), "from")
    explicit_end = validated_date(to_date, "to") if to_date is not None else None
    end = explicit_end or history.latest_available_date() or SUPPORTED_TO
    if start > end:
        raise HTTPException(status_code=400, detail="from must be on or before to.")
    latest = history.latest_available_date()
    maximum = latest or SUPPORTED_TO
    if start < SUPPORTED_FROM or end > maximum:
        raise HTTPException(status_code=400, detail=f"Supported sales dates are {SUPPORTED_FROM} through {maximum}.")
    try:
        return history.get(start, end)
    except HistoricalEvidenceError as exc:
        return unavailable_response(start, end, str(exc))
