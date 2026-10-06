"""Add only import registry tables. Never rebuild or backfill existing runs."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from database.import_manifest import PRODUCTION_DATABASE, checked_database_path
from database.models import ImportArtifact, RunImport


def existing_table_digests(connection, tables=None):
    """Include every column, ID and timestamp; also preserve SQLite sequences."""
    if tables is None:
        tables = [row[0] for row in connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )]
    result = {}
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        columns = connection.exec_driver_sql(f"PRAGMA table_info({quoted})").all()
        keys = [row[1] for row in sorted(columns, key=lambda row: row[5]) if row[5]]
        order = keys or [row[1] for row in columns]
        order_sql = ', '.join('"' + name.replace('"', '""') + '"' for name in order)
        digest, count = hashlib.sha256(), 0
        for row in connection.exec_driver_sql(f"SELECT * FROM {quoted} ORDER BY {order_sql}"):
            values = [value if not isinstance(value, bytes) else {"blob_hex": value.hex()} for value in row]
            digest.update((json.dumps(values, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
            count += 1
        result[table] = {"count": count, "sha256": digest.hexdigest()}
    return result


@contextmanager
def migration_transaction(database_path, *, confirm_production_schema_migration=False):
    # This bypass belongs exclusively to schema migration. Importers continue
    # to use checked_database_path/import_transaction, which always block production.
    path = Path(database_path).resolve(strict=True)
    production = PRODUCTION_DATABASE.resolve()
    is_production = path == production or (production.exists() and os.path.samefile(path, production))
    if not (is_production and confirm_production_schema_migration is True):
        checked_database_path(path)
    engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout": 60})
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
    finally:
        engine.dispose()


def migrate_import_registry(database_path, *, confirm_production_schema_migration=False):
    with migration_transaction(
        database_path, confirm_production_schema_migration=confirm_production_schema_migration,
    ) as connection:
        before = existing_table_digests(connection)
        RunImport.__table__.create(connection, checkfirst=True)
        ImportArtifact.__table__.create(connection, checkfirst=True)
        if existing_table_digests(connection, before) != before:
            raise RuntimeError("Pre-existing rows changed; rolling back schema migration.")
        if connection.exec_driver_sql("PRAGMA integrity_check").all() != [("ok",)]:
            raise RuntimeError("Integrity check failed; rolling back schema migration.")
        if connection.exec_driver_sql("PRAGMA foreign_key_check").all():
            raise RuntimeError("Foreign-key check failed; rolling back schema migration.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Existing SQLite database.")
    parser.add_argument(
        "--confirm-production-schema-migration", action="store_true",
        help="Explicitly permit registry DDL on production; does not enable importing.",
    )
    args = parser.parse_args()
    migrate_import_registry(
        args.database, confirm_production_schema_migration=args.confirm_production_schema_migration,
    )


if __name__ == "__main__":
    main()
