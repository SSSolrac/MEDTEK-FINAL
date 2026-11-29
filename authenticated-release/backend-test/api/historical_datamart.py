"""Read descriptive historical analytics from curated sales Data Mart tables."""

from datetime import date
from decimal import Decimal

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from api.historical_sales import HistoricalEvidenceError, Snapshot, historical_response
from database.database import engine


class HistoricalSalesDataMart:
    def __init__(self, database_engine=engine):
        self.engine = database_engine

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
                source_rows = connection.execute(
                    text("""SELECT name, period_from, period_to, source_record_count,
                               eligible_record_count
                        FROM sales_mart_sources ORDER BY name""")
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
                (row[0], row[1], row[2], row[3], row[4]) for row in source_rows
            ),
        )
        return historical_response(snapshot, start, end)


_datamart = HistoricalSalesDataMart()


def historical_datamart():
    return _datamart
