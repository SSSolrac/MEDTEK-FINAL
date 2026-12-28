"""Schema-only migration tests: no artifact importers are invoked."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from database.import_manifest import checked_database_path, import_transaction
from database.migrate_import_registry import existing_table_digests, migrate_import_registry
from database.models import ImportArtifact


class RegistryMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="medtek-schema-only-")
        self.path = Path(self.temp.name) / "stand-in.db"
        with closing(sqlite3.connect(self.path)) as connection:
            connection.executescript(
                "CREATE TABLE forecast_runs (forecast_run_id INTEGER PRIMARY KEY, created_at TEXT);"
                "CREATE TABLE simulation_runs (simulation_run_id INTEGER PRIMARY KEY, forecast_run_id INTEGER "
                "REFERENCES forecast_runs(forecast_run_id), created_at TEXT);"
                "INSERT INTO forecast_runs VALUES (1, '2020-01-01 00:00:00');"
                "INSERT INTO simulation_runs VALUES (1, 1, '2020-01-01 00:00:00');"
            )
        self.engine = create_engine(URL.create("sqlite", database=str(self.path)))
        with self.engine.connect() as connection:
            self.before = existing_table_digests(connection)

    def tearDown(self):
        with self.engine.connect() as connection:
            self.assertEqual(existing_table_digests(connection, self.before), self.before)
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        self.engine.dispose()
        self.temp.cleanup()

    def registry_tables(self):
        with self.engine.connect() as connection:
            return connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE name IN ('run_imports', 'import_artifacts') ORDER BY name"
            ).all()

    def test_confirmation_is_required_for_production(self):
        with patch("database.migrate_import_registry.PRODUCTION_DATABASE", self.path), patch(
            "database.import_manifest.PRODUCTION_DATABASE", self.path,
        ):
            for flag in [False, None, 1, "True"]:
                with self.subTest(flag=flag), self.assertRaises(ValueError):
                    migrate_import_registry(self.path, confirm_production_schema_migration=flag)
        self.assertEqual(self.registry_tables(), [])

    def test_confirmation_enables_only_schema_migration(self):
        with patch("database.migrate_import_registry.PRODUCTION_DATABASE", self.path), patch(
            "database.import_manifest.PRODUCTION_DATABASE", self.path,
        ):
            migrate_import_registry(self.path, confirm_production_schema_migration=True)
            with self.assertRaises(ValueError):
                checked_database_path(self.path)
            with self.assertRaises(ValueError):
                with import_transaction(self.path):
                    self.fail("Production import transaction must remain blocked")
        self.assertEqual(self.registry_tables(), [("import_artifacts",), ("run_imports",)])
        with self.engine.connect() as connection:
            for table in ["run_imports", "import_artifacts"]:
                self.assertEqual(connection.exec_driver_sql(f"SELECT COUNT(*) FROM {table}").scalar(), 0)

    def test_symlink_confirmation_and_default_protection(self):
        alias = self.path.parent / "alias.db"
        try:
            alias.symlink_to(self.path)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                self.skipTest("Windows symlink creation privilege is unavailable")
            raise
        with patch("database.migrate_import_registry.PRODUCTION_DATABASE", self.path), patch(
            "database.import_manifest.PRODUCTION_DATABASE", self.path,
        ):
            with self.assertRaises(ValueError):
                migrate_import_registry(alias)
            migrate_import_registry(alias, confirm_production_schema_migration=True)

    def test_second_table_failure_rolls_back_all_ddl(self):
        with patch.object(ImportArtifact.__table__, "create", side_effect=RuntimeError("Injected DDL failure")):
            with self.assertRaisesRegex(RuntimeError, "Injected"):
                migrate_import_registry(self.path)
        self.assertEqual(self.registry_tables(), [])

    def test_row_difference_stops_and_rolls_back_migration(self):
        changed = dict(self.before, forecast_runs={"count": 1, "sha256": "changed"})
        with patch("database.migrate_import_registry.existing_table_digests", side_effect=[self.before, changed]):
            with self.assertRaisesRegex(RuntimeError, "Pre-existing rows changed"):
                migrate_import_registry(self.path)
        self.assertEqual(self.registry_tables(), [])

    def test_repeat_migration_leaves_all_rows_unchanged(self):
        migrate_import_registry(self.path)
        with self.engine.connect() as connection:
            before = existing_table_digests(connection)
        migrate_import_registry(self.path)
        with self.engine.connect() as connection:
            self.assertEqual(existing_table_digests(connection), before)


if __name__ == "__main__":
    unittest.main()
