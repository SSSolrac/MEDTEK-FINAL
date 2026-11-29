"""Validate and load the approved historical workbooks into the local sales mart."""

import argparse
import hashlib
import os
import sqlite3
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from api.historical_sales import (  # noqa: E402
    CATEGORY_FIELD,
    DATE_FIELD,
    ELIGIBILITY_FIELD,
    PRODUCT_FIELD,
    QUANTITY_FIELD,
    REGION_FIELD,
    HistoricalEvidenceError,
    base_quantity,
    eligible,
    invoice_date,
    load_validated_history,
    normalized_text,
)
from api.historical_workbook import projected_rows  # noqa: E402
from database.db_config import sqlite_database_path  # noqa: E402
from database.sales_datamart import (  # noqa: E402
    FactRow,
    ensure_schema,
    rebuild_marts,
    register_source,
)
from openpyxl import load_workbook  # noqa: E402


SOURCE_DIRECTORY = BACKEND / "data" / "model_ready" / "sales"
YEARS = range(2021, 2026)
FIELDS = {DATE_FIELD, QUANTITY_FIELD, REGION_FIELD, CATEGORY_FIELD, ELIGIBILITY_FIELD, PRODUCT_FIELD}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _historical_facts(path, year, source_key):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = projected_rows(workbook, FIELDS)
        headers = next(rows, ())
        if not FIELDS.issubset(headers) or len(set(headers)) != len(headers):
            raise HistoricalEvidenceError(f"Historical source schema is incomplete or ambiguous: {path.name}")
        column = {name: headers.index(name) for name in FIELDS}
        for row_number, row in enumerate(rows, start=2):
            if all(value in (None, "") for value in row):
                continue
            day = invoice_date(row[column[DATE_FIELD]])
            if day.year != year:
                raise HistoricalEvidenceError(f"Invoice dates disagree with the source workbook year: {path.name}")
            is_eligible = eligible(row[column[ELIGIBILITY_FIELD]])
            raw_region = normalized_text(row[column[REGION_FIELD]])
            raw_category = normalized_text(row[column[CATEGORY_FIELD]])
            quantity = base_quantity(row[column[QUANTITY_FIELD]]) if is_eligible else None
            product = normalized_text(row[column[PRODUCT_FIELD]])
            yield FactRow(
                fact_id=f"{source_key}:{row_number}",
                source_key=source_key,
                invoice_date=day.isoformat(),
                product_id=product,
                quantity_base=format(quantity, "f") if quantity is not None else None,
                region=raw_region.upper() if raw_region else "Unspecified",
                subcategory=raw_category or "Unclassified",
                forecast_eligible=int(is_eligible),
                missing_region=int(raw_region is None),
                interco=int(bool(raw_region) and raw_region.upper() == "INTERCO"),
                unclassified_category=int(raw_category is None),
            )
    finally:
        workbook.close()


def initialize(connection, source_directory=SOURCE_DIRECTORY):
    """Backfill/reconcile all five annual sources; validation completes before DB writes."""
    paths = [(year, Path(source_directory) / f"Sales_MODEL_READY_{year}.xlsx") for year in YEARS]
    try:
        fingerprints = {year: sha256(path) for year, path in paths}
    except OSError as exc:
        raise HistoricalEvidenceError(
            "All five historical sales workbooks must be available before initializing the Data Mart."
        ) from exc
    snapshot = load_validated_history(paths)
    if fingerprints != {year: sha256(path) for year, path in paths}:
        raise HistoricalEvidenceError("Historical sales sources changed during validation; retry initialization.")

    source_evidence = {int(source[0][-9:-5]): source for source in snapshot.sources}
    owns_transaction = not connection.in_transaction
    if owns_transaction:
        connection.execute("BEGIN IMMEDIATE")
    try:
        ensure_schema(connection)
        changed = False
        for year, path in paths:
            source_key = f"historical:{year}"
            source_hash = fingerprints[year]
            old = connection.execute(
                "SELECT sha256 FROM sales_mart_sources WHERE source_key = ?", (source_key,)
            ).fetchone()
            existing_facts = connection.execute(
                "SELECT 1 FROM sales_fact WHERE source_key = ? LIMIT 1", (source_key,)
            ).fetchone()
            if old and old[0] == source_hash and existing_facts:
                continue
            connection.execute("DELETE FROM sales_fact WHERE source_key = ?", (source_key,))
            source = source_evidence[year]
            source_record_count = source[3]
            eligible_record_count = source[4]
            batch = []
            first = last = None
            for fact in _historical_facts(path, year, source_key):
                first = min(first, fact.invoice_date) if first else fact.invoice_date
                last = max(last, fact.invoice_date) if last else fact.invoice_date
                batch.append(fact)
                if len(batch) >= 1000:
                    _insert_fact_batch(connection, batch)
                    batch.clear()
            if batch:
                _insert_fact_batch(connection, batch)
            if not first:
                raise HistoricalEvidenceError(f"Historical source workbook has no record coverage: {path.name}")
            register_source(
                connection,
                source_key=source_key,
                name=path.name,
                source_type="historical_xlsx",
                sha256=source_hash,
                period_from=first,
                period_to=last,
                source_record_count=source_record_count,
                eligible_record_count=eligible_record_count,
            )
            changed = True

        if changed or not connection.execute("SELECT 1 FROM mart_sales_daily_coverage LIMIT 1").fetchone():
            rebuild_marts(connection)
        if fingerprints != {year: sha256(path) for year, path in paths}:
            raise HistoricalEvidenceError("Historical sales sources changed during initialization; transaction rolled back.")
        if owns_transaction:
            connection.commit()
        return {
            "sources": len(paths),
            "sourceRecords": sum(source[3] for source in snapshot.sources),
            "eligibleRecords": sum(source[4] for source in snapshot.sources),
        }
    except Exception:
        if owns_transaction:
            connection.rollback()
        raise


def _insert_fact_batch(connection, batch):
    connection.executemany(
        """INSERT INTO sales_fact (
            fact_id, source_key, invoice_date, product_id, quantity_base, region,
            subcategory, forecast_eligible, missing_region, interco, unclassified_category
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (fact.fact_id, fact.source_key, fact.invoice_date, fact.product_id,
             fact.quantity_base, fact.region, fact.subcategory, fact.forecast_eligible,
             fact.missing_region, fact.interco, fact.unclassified_category)
            for fact in batch
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=sqlite_database_path())
    parser.add_argument("--sales-directory", type=Path, default=SOURCE_DIRECTORY)
    args = parser.parse_args()
    if not args.database.is_file():
        raise FileNotFoundError(f"MedTek SQLite database not found: {args.database}")
    with sqlite3.connect(args.database, timeout=60) as connection:
        result = initialize(connection, args.sales_directory)
    print(
        f"Sales Data Mart initialized: {result['sources']} annual sources, "
        f"{result['sourceRecords']:,} source records, {result['eligibleRecords']:,} eligible records."
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
