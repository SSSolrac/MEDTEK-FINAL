"""Read descriptive historical analytics from curated sales Data Mart tables."""

from datetime import date
from decimal import Decimal
from collections import OrderedDict
from copy import deepcopy
from threading import Lock

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from api.historical_sales import HistoricalEvidenceError, Snapshot, historical_response
from database.database import engine


class HistoricalSalesDataMart:
    def __init__(self, database_engine=engine):
        self.engine = database_engine
        self._response_cache = OrderedDict()
        self._cache_lock = Lock()
        self._cache_limit = 16

    def _has_mart(self, connection):
        inspector = inspect(connection)
        return (
            inspector.has_table("mart_sales_daily_coverage")
            and inspector.has_table("mart_sales_daily_by_region_category")
            and inspector.has_table("sales_mart_sources")
        )

    def latest_available_date(self):
        try:
            with self.engine.connect() as connection:
                if not self._has_mart(connection):
                    return None
                value = connection.execute(
                    text("SELECT MAX(invoice_date) FROM mart_sales_daily_coverage")
                ).scalar_one_or_none()
                return date.fromisoformat(value) if value else None
        except SQLAlchemyError:
            return None

    def get(self, start, end):
        try:
            with self.engine.connect() as connection:
                if not self._has_mart(connection):
                    raise HistoricalEvidenceError(
                        "The sales Data Mart has not been initialized for this database."
                    )
                source_rows = connection.execute(
                    text("""SELECT name, source_key, sha256, period_from, period_to,
                               source_record_count, eligible_record_count, imported_at
                        FROM sales_mart_sources ORDER BY name, source_key""")
                ).all()
                revision = tuple(tuple(row) for row in source_rows)
                cache_key = (revision, start.isoformat(), end.isoformat())
                with self._cache_lock:
                    cached = self._response_cache.get(cache_key)
                    if cached is not None:
                        self._response_cache.move_to_end(cache_key)
                        return deepcopy(cached)
                coverage_rows = connection.execute(
                    text("""SELECT invoice_date, source_record_count
                        FROM mart_sales_daily_coverage
                        WHERE invoice_date BETWEEN :start AND :end ORDER BY invoice_date"""),
                    {"start": start.isoformat(), "end": end.isoformat()},
                ).all()
                dimension_rows = connection.execute(
                    text("""SELECT invoice_date, region, subcategory, eligible_units,
                               eligible_record_count, missing_region_rows, interco_rows,
                               unclassified_category_rows
                        FROM mart_sales_daily_by_region_category
                        WHERE invoice_date BETWEEN :start AND :end
                        ORDER BY invoice_date, region, subcategory"""),
                    {"start": start.isoformat(), "end": end.isoformat()},
                ).all()
        except HistoricalEvidenceError:
            raise
        except SQLAlchemyError as exc:
            raise HistoricalEvidenceError("The sales Data Mart could not be queried.") from exc

        snapshot = Snapshot(
            cells=tuple(
                (
                    date.fromisoformat(row[0]), row[1], row[2], Decimal(row[3]),
                    row[4], row[5], row[6], row[7],
                )
                for row in dimension_rows
            ),
            source_dates=tuple(
                (date.fromisoformat(row[0]), row[1]) for row in coverage_rows
            ),
            sources=tuple(
                (row[0], row[3], row[4], row[5], row[6]) for row in source_rows
            ),
        )
        result = historical_response(snapshot, start, end)
        with self._cache_lock:
            self._response_cache[cache_key] = deepcopy(result)
            self._response_cache.move_to_end(cache_key)
            while len(self._response_cache) > self._cache_limit:
                self._response_cache.popitem(last=False)
        return result


_datamart = HistoricalSalesDataMart()


def historical_datamart():
    return _datamart
