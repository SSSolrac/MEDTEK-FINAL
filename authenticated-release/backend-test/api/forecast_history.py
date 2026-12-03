"""Read-only weekly sales context for the overview forecast chart.

This is current curated sales evidence, not an immutable model-training snapshot.
No forecast, allocation, or model-selection results are calculated here.
"""
from collections import defaultdict
from datetime import date, timedelta
from math import isfinite
from decimal import Decimal, InvalidOperation

from sqlalchemy import bindparam, inspect, text
from sqlalchemy.exc import SQLAlchemyError


SOURCE = "Current sales Data Mart · eligible base-UOM sales · weeks ending Sunday"


def datamart_weekly_history(db, first_forecast_week, region, forecast_products):
    """Contextual prior-calendar-year totals; the mart has no product keys."""
    start = date(first_forecast_week.year - 1, 1, 1)
    end = date(first_forecast_week.year - 1, 12, 31)
    context = {
        "status": "UNAVAILABLE", "source": "Authorized sales Data Mart · weeks beginning Sunday", "reason": None,
        "start": start.isoformat(), "end": end.isoformat(),
        "productsWithRecords": None, "forecastProducts": forecast_products,
        "cohortMatched": False, "weekConvention": "SUNDAY_START",
    }
    try:
        coverage = db.execute(text("""SELECT invoice_date, source_record_count
            FROM mart_sales_daily_coverage WHERE invoice_date BETWEEN :start AND :end"""),
            {"start": start.isoformat(), "end": end.isoformat()}).all()
        rows = db.execute(text("""SELECT invoice_date, eligible_units, eligible_record_count
            FROM mart_sales_daily_by_region_category
            WHERE invoice_date BETWEEN :start AND :end""" +
            (" AND region = :region" if region != "All Regions" else "")),
            {"start": start.isoformat(), "end": end.isoformat(), "region": region}).all()
        totals = defaultdict(Decimal)
        record_count = 0
        for raw_day, raw_amount, count in rows:
            day = date.fromisoformat(str(raw_day))
            amount = Decimal(str(raw_amount))
            if not amount.is_finite() or amount < 0 or not isfinite(float(amount)):
                raise ValueError("Invalid historical quantity")
            week = day - timedelta(days=(day.weekday() + 1) % 7)
            totals[week] += amount
            record_count += count
        if not totals or any(not isfinite(float(value)) for value in totals.values()):
            raise ValueError("No valid historical observations")
    except (SQLAlchemyError, ValueError, TypeError, InvalidOperation):
        return [], {**context, "reason": "Authorized historical Data Mart evidence is unavailable; forecast values are unchanged."}
    week = start - timedelta(days=(start.weekday() + 1) % 7)
    series = []
    while week <= end:
        series.append({"period": week.isoformat(), "historical": float(totals[week]) if week in totals else None})
        week += timedelta(weeks=1)
    context.update(status="AVAILABLE", sourceRecordCount=sum(row[1] for row in coverage),
                   eligibleRecordCount=record_count, totalQuantity=float(sum(totals.values())),
                   reason="All eligible historical products; product coverage is not supplied by the Data Mart. This is contextual, not product-matched history. Calendar boundary weeks are partial; missing weeks remain gaps.")
    return series, context


def weekly_history(db, run, product_ids, region, first_forecast_week):
    context = {
        "status": "UNAVAILABLE", "source": SOURCE,
        "reason": None, "start": None, "end": None,
        "productsWithRecords": 0, "forecastProducts": len(product_ids),
    }

    def unavailable(reason):
        return [], {**context, "reason": reason}

    if not run.training_start_date or not run.training_end_date:
        return unavailable("The stored forecast does not supply a training date range for matching historical context.")
    # Clip to complete Sunday-ending weeks strictly before the displayed forecast.
    end = first_forecast_week - timedelta(days=(first_forecast_week.weekday() + 1) % 7 or 7)
    training_end = run.training_end_date
    training_end -= timedelta(days=(training_end.weekday() + 1) % 7)
    end = min(end, training_end)
    start = run.training_start_date
    start += timedelta(days=(6 - start.weekday()) % 7)
    start = max(start, end - timedelta(weeks=51))
    if start > end or not product_ids:
        return unavailable("No historical weekly window is available before this forecast.")
    context.update(start=start.isoformat(), end=end.isoformat())

    try:
        if not inspect(db.connection()).has_table("sales_fact"):
            return unavailable("Historical sales records are unavailable in the current database.")
        statement = text("""SELECT invoice_date, product_id, quantity_base
            FROM sales_fact
            WHERE forecast_eligible = 1
              AND product_id IN :products
              AND invoice_date BETWEEN :start AND :end
        """ + (" AND region = :region" if region != "All Regions" else ""))
        statement = statement.bindparams(bindparam("products", expanding=True))
        parameters = {
            "products": product_ids,
            "start": (start - timedelta(days=6)).isoformat(), "end": end.isoformat(),
        }
        if region != "All Regions":
            parameters["region"] = region
        rows = db.execute(statement, parameters).all()
    except SQLAlchemyError:
        return unavailable("Historical sales records could not be loaded; the stored forecast remains available.")

    totals = defaultdict(Decimal)
    products_with_records = set()
    try:
        for invoice_day, product_id, raw_quantity in rows:
            # Values are validated before returning any aggregates. Bad evidence is
            # never silently converted to zero or omitted from an aggregate.
            day = date.fromisoformat(str(invoice_day))
            amount = Decimal(str(raw_quantity))
            if not amount.is_finite() or amount < 0 or not isfinite(float(amount)):
                raise ValueError("Invalid historical quantity")
            week = day + timedelta(days=(6 - day.weekday()) % 7)
            totals[week] += amount
            products_with_records.add(product_id)
    except (ValueError, TypeError, InvalidOperation):
        return unavailable("Historical sales contain invalid dates or quantities; no incomplete historical total is displayed.")
    if any(not isfinite(float(total)) for total in totals.values()):
        return unavailable("Historical weekly totals exceed the supported numeric range.")
    if not totals:
        return unavailable("No eligible historical sales records match these forecast products and region in the displayed window.")

    # Explicit null weeks preserve gaps. No observation is invented for an empty
    # week, and observed zero sales remain legitimate zero-valued points.
    series = []
    week = start
    while week < first_forecast_week:
        series.append({"period": week.isoformat(), "historical": float(totals[week]) if week in totals else None})
        week += timedelta(weeks=1)
    context.update(
        status="AVAILABLE", productsWithRecords=len(products_with_records),
        reason="Historical actuals use current curated sales records, not a saved training snapshot. Weeks without eligible records are shown as gaps, not zero.",
    )
    return series, context
