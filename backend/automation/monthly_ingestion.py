"""Append new monthly MedTek sales CSV records to local SQLite safely.

CSV files must be available in backend/data/monthly_sales_incoming before the run.
Existing MedTek analytics remain unchanged; this script only maintains its own tables.
"""
import csv
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
INCOMING = BACKEND / "data" / "monthly_sales_incoming"
DB_PATH = BACKEND / "data" / "medtek_dss.db"
REQUIRED = {
    "invoice_id", "Line_No", "invoice_date", "invoice_item_id",
    "invoice_item_quantity_uom_item_base", "region_(sales)",
    "subcategory", "Forecast_Eligible_Flag",
}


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


def run():
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    files = sorted(INCOMING.glob("*.csv"))
    if not files:
        raise ValueError(f"No CSV files found in {INCOMING}")

    # Validate every input before writing anything to the database.
    batches = [(path, hashlib.sha256(path.read_bytes()).hexdigest(), parse_csv(path)) for path in files]
    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        conn.execute("BEGIN IMMEDIATE")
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
        for path, file_hash, rows in batches:
            already = conn.execute("SELECT 1 FROM monthly_sales_import_log WHERE file_sha256 = ?", (file_hash,)).fetchone()
            if already:
                print(f"SKIPPED: {path.name} was already imported.")
                continue
            before = conn.total_changes
            conn.executemany("""INSERT OR IGNORE INTO monthly_sales_records (
                record_hash, invoice_id, line_no, invoice_date, invoice_item_id,
                quantity_base, region, subcategory, forecast_eligible, raw_record_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
            inserted = conn.total_changes - before
            conn.execute("""INSERT INTO monthly_sales_import_log
                (file_sha256, file_name, processed_at, input_rows, inserted_rows)
                VALUES (?, ?, ?, ?, ?)""",
                (file_hash, path.name, datetime.now().isoformat(timespec="seconds"), len(rows), inserted))
            print(f"IMPORTED: {path.name}: {inserted} new rows ({len(rows)} supplied).")
    print("Monthly ingestion finished successfully.")


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, sqlite3.Error, csv.Error) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
                