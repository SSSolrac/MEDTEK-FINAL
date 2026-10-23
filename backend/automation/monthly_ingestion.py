"""Append new monthly MedTek sales CSV records to local SQLite safely.

CSV files must be available in backend/data/monthly_sales_incoming before the run.
Validated records update the local sales warehouse facts and chart-ready Data Mart.
"""
import csv
from contextlib import contextmanager
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from database.db_config import sqlite_database_path  # noqa: E402
from database.sales_datamart import (  # noqa: E402
    FactRow,
    ensure_schema,
    insert_facts,
    normalized_text,
    register_source,
)

INCOMING = BACKEND / "data" / "monthly_sales_incoming"
DB_PATH = sqlite_database_path()
HISTORICAL_SALES = BACKEND / "data" / "model_ready" / "sales"
REQUIRED = {
    "invoice_id", "Line_No", "invoice_date", "invoice_item_id",
    "invoice_item_quantity_uom_item_base", "region_(sales)",
    "subcategory", "Forecast_Eligible_Flag",
}


@contextmanager
def database_transaction(path):
    connection = sqlite3.connect(path, timeout=30)
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
    finally:
        connection.close()


def validate(row, row_number):
    for key in ("invoice_id", "Line_No", "invoice_date", "invoice_item_id"):
        if not (row.get(key) or "").strip():
            raise ValueError(f"Row {row_number}: missing {key}")
    try:
        parsed_date = datetime.fromisoformat(row["invoice_date"].strip()).date().isoformat()
    except ValueError:
        try:
            parsed_date = datetime.strptime(row["invoice_date"].strip(), "%m/%d/%Y").date().isoformat()
        except ValueError:
            raise ValueError(f"Row {row_number}: invalid invoice_date") from None
    try:
        qty = Decimal(row["invoice_item_quantity_uom_item_base"].strip())
    except (InvalidOperation, AttributeError):
        raise ValueError(f"Row {row_number}: invalid quantity") from None
    if not qty.is_finite() or qty < 0:
        raise ValueError(f"Row {row_number}: quantity must be finite and nonnegative")
    eligibility = (row["Forecast_Eligible_Flag"] or "").strip().upper()
    if eligibility not in {"TRUE", "FALSE", "1", "0", "1.0", "0.0", "YES", "NO", "Y", "N", ""}:
        raise ValueError(f"Row {row_number}: invalid Forecast_Eligible_Flag")
    payload = json.dumps(row, sort_keys=True, ensure_ascii=False)
    # Exact-record hash avoids re-inserting identical records across overlapping monthly files.
    record_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return (record_hash, row["invoice_id"].strip(), row["Line_No"].strip(),
            parsed_date, row["invoice_item_id"].strip(), str(qty),
            row["region_(sales)"], row["subcategory"],
            int(eligibility in {"TRUE", "1", "1.0", "YES", "Y"}), payload)


def parse_csv(path):
    result = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path.name}: missing or duplicate headers")
        missing = REQUIRED - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path.name}: missing columns: {', '.join(sorted(missing))}")
        for n, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"{path.name}, row {n}: extra CSV fields")
            result.append(validate(row, n))
    if not result:
        raise ValueError(f"{path.name}: CSV contains no records")
    return result


def _fact(row, source_key):
    record_hash, invoice, line, day, product, quantity, region, category, eligible_flag, _payload = row
    normalized_region = normalized_text(region)
    normalized_category = normalized_text(category)
    return FactRow(
        fact_id=f"monthly:{record_hash}",
        source_key=source_key,
        invoice_date=day,
        product_id=product or None,
        quantity_base=quantity,
        region=normalized_region.upper() if normalized_region else "Unspecified",
        subcategory=normalized_category or "Unclassified",
        forecast_eligible=eligible_flag,
        missing_region=int(normalized_region is None),
        interco=int(bool(normalized_region) and normalized_region.upper() == "INTERCO"),
        unclassified_category=int(normalized_category is None),
    )


def _ensure_staging_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS monthly_sales_records (
        record_hash TEXT PRIMARY KEY,
        invoice_id TEXT NOT NULL,
        line_no TEXT NOT NULL,
        invoice_date TEXT NOT NULL,
        invoice_item_id TEXT NOT NULL,
        quantity_base TEXT NOT NULL,
        region TEXT,
        subcategory TEXT,
        forecast_eligible INTEGER NOT NULL,
        raw_record_json TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS monthly_sales_import_log (
        file_sha256 TEXT PRIMARY KEY,
        file_name TEXT NOT NULL,
        processed_at TEXT NOT NULL,
        input_rows INTEGER NOT NULL,
        inserted_rows INTEGER NOT NULL
    )""")


def _migrate_existing_monthly_rows(conn):
    """Add rows imported by the earlier automation version to the new fact layer."""
    if conn.execute(
        "SELECT 1 FROM sales_mart_state WHERE state_key='legacy_monthly_rows_migrated'"
    ).fetchone():
        return
    rows = conn.execute("""SELECT record_hash, invoice_id, line_no, invoice_date,
        invoice_item_id, quantity_base, region, subcategory, forecast_eligible
        FROM monthly_sales_records ORDER BY record_hash""").fetchall()
    pending = []
    for row in rows:
        fact = _fact((*row, ""), "monthly:legacy")
        if not conn.execute("SELECT 1 FROM sales_fact WHERE fact_id = ?", (fact.fact_id,)).fetchone():
            pending.append(fact)
    inserted_facts = insert_facts(conn, pending)
    if inserted_facts:
        hashes = "".join(sorted(fact.fact_id for fact in inserted_facts))
        digest = hashlib.sha256(hashes.encode("utf-8")).hexdigest()
        days = [fact.invoice_date for fact in inserted_facts]
        register_source(
            conn, source_key="monthly:legacy", name="Previously imported monthly CSV records",
            source_type="monthly_csv", sha256=digest, period_from=min(days), period_to=max(days),
            source_record_count=len(inserted_facts),
            eligible_record_count=sum(fact.forecast_eligible for fact in inserted_facts),
        )
    conn.execute(
        "INSERT INTO sales_mart_state(state_key, state_value) VALUES ('legacy_monthly_rows_migrated', 'true')"
    )


def run():
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    files = sorted(INCOMING.glob("*.csv"))
    if not files:
        raise ValueError(f"No CSV files found in {INCOMING}")

    # Validate every input before writing anything to the database.
    batches = [(path, hashlib.sha256(path.read_bytes()).hexdigest(), parse_csv(path)) for path in files]
    with database_transaction(DB_PATH) as conn:
        ensure_schema(conn)
        _ensure_staging_tables(conn)
        historical_sources = conn.execute(
            "SELECT COUNT(*) FROM sales_mart_sources WHERE source_type='historical_xlsx'"
        ).fetchone()[0]
        if historical_sources < 5:
            from automation.initialize_sales_datamart import initialize
            initialize(conn, HISTORICAL_SALES)
        _migrate_existing_monthly_rows(conn)
        for path, file_hash, rows in batches:
            already = conn.execute("SELECT 1 FROM monthly_sales_import_log WHERE file_sha256 = ?", (file_hash,)).fetchone()
            if already:
                print(f"SKIPPED: {path.name} was already imported.")
                continue
            source_key = f"monthly:{file_hash}"
            unique_hashes = list(dict.fromkeys(row[0] for row in rows))
            prior_hashes = set()
            for offset in range(0, len(unique_hashes), 500):
                chunk = unique_hashes[offset:offset + 500]
                placeholders = ",".join("?" for _ in chunk)
                prior_hashes.update(
                    row[0] for row in conn.execute(
                        f"SELECT record_hash FROM monthly_sales_records WHERE record_hash IN ({placeholders})",
                        chunk,
                    ).fetchall()
                )
            new_rows = []
            seen = set()
            for row in rows:
                if row[0] not in prior_hashes and row[0] not in seen:
                    new_rows.append(row)
                    seen.add(row[0])
            conn.executemany("""INSERT OR IGNORE INTO monthly_sales_records (
                record_hash, invoice_id, line_no, invoice_date, invoice_item_id,
                quantity_base, region, subcategory, forecast_eligible, raw_record_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
            fact_rows = [_fact(row, source_key) for row in new_rows]
            inserted_facts = insert_facts(conn, fact_rows)
            inserted = len(inserted_facts)
            days = [fact.invoice_date for fact in inserted_facts]
            register_source(
                conn, source_key=source_key, name=path.name, source_type="monthly_csv",
                sha256=file_hash, period_from=min(days) if days else None,
                period_to=max(days) if days else None, source_record_count=inserted,
                eligible_record_count=sum(fact.forecast_eligible for fact in inserted_facts),
            )
            conn.execute("""INSERT INTO monthly_sales_import_log
                (file_sha256, file_name, processed_at, input_rows, inserted_rows)
                VALUES (?, ?, ?, ?, ?)""",
                (file_hash, path.name, datetime.now().isoformat(timespec="seconds"), len(rows), inserted))
            print(f"IMPORTED: {path.name}: {inserted} new rows ({len(rows)} supplied); Data Mart updated.")
    print("Monthly ingestion finished successfully.")


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, sqlite3.Error, csv.Error) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
