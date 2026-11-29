"""All writes target temporary databases and copied/derived test artifacts."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from datetime import datetime
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from analytics.simulation.runner import demand_workload_hash
from api.routes.forecast import router as forecast_router
from api.routes.simulation import router as simulation_router
from database.database import Base, get_db
from database.import_forecast_outputs import import_forecast_outputs
from database.import_manifest import PRODUCTION_DATABASE, checked_database_path, snapshot_bundle
from database.import_simulation_outputs import import_simulation_outputs
from database.migrate_import_registry import migrate_import_registry
from database.models import ForecastRun, KPIResult, ScenarioResult, SimulationRun


BACKEND = Path(__file__).resolve().parents[1]
SOURCES = {
    "selection": BACKEND / "data/outputs/forecasting/FORECAST_MODEL_SELECTION_RESULTS.csv",
    "forecast": BACKEND / "data/outputs/forecasting/SALES_FORECAST_OUTPUT.csv",
    "allocation": BACKEND / "data/outputs/simulation_inputs/SIM_DEMAND_INPUT.csv",
    "summary": BACKEND / "data/outputs/simulation_runs/SIM_RUN_SUMMARY.csv",
    "kpi": BACKEND / "data/outputs/simulation_runs/SIM_KPI_COMPARISON.csv",
    "cost": BACKEND / "data/outputs/simulation_runs/SIM_COST_COMPARISON.csv",
}


def copy_artifacts(directory):
    directory.mkdir(parents=True, exist_ok=True)
    result = {}
    for role, source in SOURCES.items():
        destination = directory / source.name
        shutil.copyfile(source, destination)
        result[role] = destination
    return result


def table_snapshots(database, ceilings=None):
    """Digest ordered complete rows, including IDs and timestamps, without rounding."""
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        tables = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        result = {}
        for table in tables:
            if ceilings is not None and table not in ceilings:
                continue
            info = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            pk = [r[1] for r in sorted(info, key=lambda x: x[5]) if r[5]]
            order = ', '.join('"' + name + '"' for name in pk)
            query = f'SELECT * FROM "{table}"'
            if ceilings is not None:
                bound = ceilings[table]
                query += " WHERE 0" if bound is None else f' WHERE "{pk[0]}" <= {int(bound)}'
            digest, count = hashlib.sha256(), 0
            for row in connection.execute(query + " ORDER BY " + order):
                digest.update((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                count += 1
            result[table] = {"count": count, "sha256": digest.hexdigest()}
        return result


def original_ceilings(database):
    with closing(sqlite3.connect(database)) as connection:
        result = {}
        for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            pk = next(r[1] for r in connection.execute(f'PRAGMA table_info("{table}")') if r[5] == 1)
            result[table] = connection.execute(f'SELECT MAX("{pk}") FROM "{table}"').fetchone()[0]
        return result


def forecast_import(database, paths, archive):
    return import_forecast_outputs(
        database_path=database, selection_path=paths["selection"], forecast_path=paths["forecast"],
        allocation_path=paths["allocation"], archive_dir=archive,
    )


def simulation_import(database, paths, archive, forecast_id):
    return import_simulation_outputs(
        database_path=database, forecast_run_id=forecast_id, summary_path=paths["summary"],
        kpi_path=paths["kpi"], cost_path=paths["cost"], demand_path=paths["allocation"], archive_dir=archive,
    )


class AppendOnlyImporterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.TemporaryDirectory(prefix="medtek-import-fixtures-")
        cls.templates = copy_artifacts(Path(cls.template.name))
        allocation = pd.read_csv(cls.templates["allocation"])
        product = allocation.loc[allocation["Simulation_Eligible_Flag"].eq(True), "Product_ID"].iloc[0]
        for key in ["selection", "forecast", "allocation"]:
            frame = pd.read_csv(cls.templates[key], low_memory=False)
            frame.loc[frame["Product_ID"].eq(product)].to_csv(cls.templates[key], index=False)
        demand = pd.read_csv(cls.templates["allocation"])
        summary = pd.read_csv(cls.templates["summary"])
        summary["Demand_Workload_SHA256"] = demand_workload_hash(demand)
        summary.to_csv(cls.templates["summary"], index=False)

    @classmethod
    def tearDownClass(cls):
        cls.template.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="medtek-import-test-")
        self.root = Path(self.temp.name)
        self.database = self.root / "copy.db"
        self.paths = {}
        for key, source in self.templates.items():
            destination = self.root / source.name
            shutil.copyfile(source, destination)
            self.paths[key] = destination
        self.archive = self.root / "archive"
        self.engine = create_engine(URL.create("sqlite", database=str(self.database)))
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as session:
            forecast = ForecastRun(model_type="SARIMA_ES_SELECTION", status="READY", notes="Historical forecast",
                                   created_at=datetime(2020, 1, 1))
            session.add(forecast)
            session.flush()
            simulation = SimulationRun(forecast_run_id=forecast.forecast_run_id, status="READY", random_seed=42,
                                       notes="Historical simulation", created_at=datetime(2020, 1, 1))
            session.add(simulation)
            session.flush()
            scenario = ScenarioResult(simulation_run_id=simulation.simulation_run_id, scenario_name="CENTRALIZED", status="READY")
            session.add(scenario)
            session.flush()
            session.add(KPIResult(scenario_result_id=scenario.scenario_result_id, kpi_code="OLD", kpi_name="Historical", value=99, status="READY"))
            session.commit()
        self.ceilings = original_ceilings(self.database)
        self.before = table_snapshots(self.database, self.ceilings)
        self.output = StringIO()
        self.quiet = redirect_stdout(self.output)
        self.quiet.__enter__()

    def tearDown(self):
        self.assertEqual(table_snapshots(self.database, self.ceilings), self.before)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
            self.assertEqual(connection.exec_driver_sql("PRAGMA integrity_check").all(), [("ok",)])
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        self.quiet.__exit__(None, None, None)
        self.engine.dispose()
        self.temp.cleanup()

    def forecast(self):
        return forecast_import(self.database, self.paths, self.archive)

    def simulation(self, forecast_id):
        return simulation_import(self.database, self.paths, self.archive, forecast_id)

    def test_forecast_repeat_and_changed_bundle(self):
        first = self.forecast()
        self.assertGreater(first, 1)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql(
                "SELECT input_dataset_hash, started_at, completed_at FROM forecast_runs WHERE forecast_run_id=?", (first,),
            ).first(), (None, None, None))
        before = table_snapshots(self.database)
        self.assertEqual(self.forecast(), first)
        self.assertEqual(table_snapshots(self.database), before)
        # Change only source bytes: exact-file identity, quantities unchanged.
        with self.paths["selection"].open("ab") as stream:
            stream.write(b"\n")
        second = self.forecast()
        self.assertGreater(second, first)

    def test_simulation_repeat_changed_cost_and_changed_output(self):
        forecast_id = self.forecast()
        first = self.simulation(forecast_id)
        before = table_snapshots(self.database)
        self.assertEqual(self.simulation(forecast_id), first)
        self.assertEqual(table_snapshots(self.database), before)
        costs = pd.read_csv(self.paths["cost"])
        costs["Notes"] = "Changed test-artifact note; cost quantities unchanged"
        costs.to_csv(self.paths["cost"], index=False)
        second = self.simulation(forecast_id)
        self.assertGreater(second, first)
        with self.paths["kpi"].open("ab") as stream:
            stream.write(b"\n")
        third = self.simulation(forecast_id)
        self.assertGreater(third, second)
        with self.engine.connect() as connection:
            rows = connection.exec_driver_sql("SELECT random_seed, workload_hash FROM simulation_runs WHERE simulation_run_id > 1").all()
            self.assertEqual(len(set(rows)), 1)

    def test_forecast_link_is_part_of_simulation_identity(self):
        first_forecast = self.forecast()
        first_simulation = self.simulation(first_forecast)
        with self.paths["selection"].open("ab") as stream:
            stream.write(b"\n")
        second_forecast = self.forecast()
        self.assertGreater(self.simulation(second_forecast), first_simulation)

    def test_explicit_valid_forecast_required(self):
        before = table_snapshots(self.database)
        for value in [None, 0, -1, True, "1", 9999, 1]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.simulation(value)
        args = dict(database_path=self.database, summary_path=self.paths["summary"], kpi_path=self.paths["kpi"],
                    cost_path=self.paths["cost"], demand_path=self.paths["allocation"], archive_dir=self.archive)
        with self.assertRaises(TypeError):
            import_simulation_outputs(**args)
        self.assertEqual(table_snapshots(self.database), before)

    def test_mismatched_workload_and_scope_rejected(self):
        forecast_id = self.forecast()
        before = table_snapshots(self.database)
        demand = pd.read_csv(self.paths["allocation"])
        demand.loc[0, "Regional_Forecast_Qty"] += 1
        demand.to_csv(self.paths["allocation"], index=False)
        with self.assertRaisesRegex(ValueError, "workload hash"):
            self.simulation(forecast_id)
        summary = pd.read_csv(self.paths["summary"])
        summary["Demand_Workload_SHA256"] = demand_workload_hash(demand)
        summary.to_csv(self.paths["summary"], index=False)
        with self.assertRaisesRegex(ValueError, "linked forecast allocations"):
            self.simulation(forecast_id)
        self.assertEqual(table_snapshots(self.database), before)

    def test_missing_and_inconsistent_metadata_rejected(self):
        forecast_id = self.forecast()
        before = table_snapshots(self.database)
        original = self.paths["summary"].read_bytes()
        for field, value in [("Random_Seed", None), ("Random_Seed", 1.5), ("Demand_Workload_SHA256", None), ("Random_Seed", 43)]:
            frame = pd.read_csv(StringIO(original.decode()))
            frame[field] = frame[field].astype(object)
            frame.loc[0, field] = value
            frame.to_csv(self.paths["summary"], index=False)
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.simulation(forecast_id)
        self.assertEqual(table_snapshots(self.database), before)

    def test_failure_after_parent_children_and_registry_rolls_back(self):
        from database.import_manifest import register_import
        def fail_after_registration(*args):
            register_import(*args)
            raise RuntimeError("Injected failure after artifact registration")
        before = table_snapshots(self.database)
        with patch("database.import_forecast_outputs.register_import", side_effect=fail_after_registration):
            with self.assertRaises(RuntimeError):
                self.forecast()
        self.assertEqual(table_snapshots(self.database), before)
        forecast_id = self.forecast()
        before = table_snapshots(self.database)
        with patch("database.import_simulation_outputs.register_import", side_effect=fail_after_registration):
            with self.assertRaises(RuntimeError):
                self.simulation(forecast_id)
        self.assertEqual(table_snapshots(self.database), before)

    def test_invalid_forecast_leaves_no_partial_rows(self):
        frame = pd.read_csv(self.paths["forecast"])
        frame.iloc[:-1].to_csv(self.paths["forecast"], index=False)
        before = table_snapshots(self.database)
        with self.assertRaises(ValueError):
            self.forecast()
        self.assertEqual(table_snapshots(self.database), before)

    def test_concurrent_repeat_imports_allocate_one_run(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(lambda _: self.forecast(), range(2)))
        self.assertEqual(ids[0], ids[1])
        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(lambda _: self.simulation(ids[0]), range(2)))
        self.assertEqual(ids[0], ids[1])
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT COUNT(*) FROM run_imports").scalar(), 2)

    def test_archive_identity_and_integrity(self):
        original = self.paths["selection"]
        renamed = self.root / "renamed.csv"
        shutil.copyfile(original, renamed)
        first = snapshot_bundle("FORECAST", {"selection": original}, self.archive, interpretation_version="TEST_V1")
        second = snapshot_bundle("FORECAST", {"selection": renamed}, self.root / "other-archive", interpretation_version="TEST_V1")
        self.assertEqual(first.identity, second.identity)
        artifact = first.artifacts[0]
        self.assertEqual(artifact.sha256, hashlib.sha256(original.read_bytes()).hexdigest())
        artifact.archive_path.write_bytes(b"corrupt test copy")
        with self.assertRaisesRegex(ValueError, "Corrupt artifact archive"):
            snapshot_bundle("FORECAST", {"selection": original}, self.archive, interpretation_version="TEST_V1")

    def test_registry_constraints_and_foreign_keys(self):
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.exec_driver_sql("INSERT INTO simulation_runs (forecast_run_id, status) VALUES (9999, 'READY')")
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.exec_driver_sql(
                    "INSERT INTO run_imports (import_kind, identity_sha256, manifest_version, interpretation_version, manifest_json) "
                    "VALUES ('FORECAST', ?, 1, 'TEST', '{}')", ("0" * 64,),
                )

    def test_production_and_aliases_are_blocked(self):
        with self.assertRaisesRegex(ValueError, "production"):
            checked_database_path(PRODUCTION_DATABASE)
        alias = self.root / "alias.db"
        alias.symlink_to(PRODUCTION_DATABASE)
        with self.assertRaisesRegex(ValueError, "production"):
            migrate_import_registry(alias)
        # Exercise hard-link protection using a temporary production stand-in.
        hard_alias = self.root / "hard-alias.db"
        os.link(self.database, hard_alias)
        with patch("database.import_manifest.PRODUCTION_DATABASE", self.database):
            with self.assertRaisesRegex(ValueError, "production"):
                checked_database_path(hard_alias)


class ProductionCopyIntegrationTests(unittest.TestCase):
    def test_migrate_and_import_full_copy_preserving_all_existing_rows(self):
        report_dir = Path(os.environ.get("MEDTEK_PHASE3B1_REPORT_DIR") or tempfile.mkdtemp(prefix="medtek-copy-proof-"))
        report_dir.mkdir(parents=True, exist_ok=True)
        database = report_dir / "integration-copy.db"
        production_before = hashlib.sha256(PRODUCTION_DATABASE.read_bytes()).hexdigest()
        with closing(sqlite3.connect(PRODUCTION_DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(database)) as destination:
                source.backup(destination)
        paths = copy_artifacts(report_dir / "artifacts")
        archive = report_dir / "archive"
        before = table_snapshots(database)
        ceilings = original_ceilings(database)
        migrate_import_registry(database)
        after_migration = table_snapshots(database, ceilings)
        self.assertEqual(after_migration, before)
        migration_complete = table_snapshots(database)
        migrate_import_registry(database)
        self.assertEqual(table_snapshots(database), migration_complete)
        with redirect_stdout(StringIO()):
            first_forecast = forecast_import(database, paths, archive)
            first_state = table_snapshots(database)
            self.assertEqual(forecast_import(database, paths, archive), first_forecast)
            self.assertEqual(table_snapshots(database), first_state)
            with paths["selection"].open("ab") as stream:
                stream.write(b"\n")
            second_forecast = forecast_import(database, paths, archive)
            first_simulation = simulation_import(database, paths, archive, first_forecast)
            first_state = table_snapshots(database)
            self.assertEqual(simulation_import(database, paths, archive, first_forecast), first_simulation)
            self.assertEqual(table_snapshots(database), first_state)
            # Byte-only cost change keeps every business value and blocker intact.
            with paths["cost"].open("ab") as stream:
                stream.write(b"\n")
            second_simulation = simulation_import(database, paths, archive, first_forecast)
        self.assertEqual((first_forecast, second_forecast, first_simulation, second_simulation), (2, 3, 2, 3))
        after_imports = table_snapshots(database, ceilings)
        self.assertEqual(after_imports, before)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("PRAGMA foreign_keys=ON")
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM run_imports WHERE forecast_run_id=1 OR simulation_run_id=1").fetchone()[0], 0)
            for table in ["forecast_results", "forecast_metrics", "forecast_product_models", "forecast_demand_allocations"]:
                info = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
                columns = [r[1] for r in info if not r[5] and r[1] not in {"forecast_run_id", "created_at"}]
                select = ', '.join('"' + c + '"' for c in columns)
                payloads = []
                for run_id in [1, 2, 3]:
                    digest = hashlib.sha256()
                    for row in connection.execute(
                        f"SELECT {select} FROM {table} WHERE forecast_run_id=? ORDER BY {select}", (run_id,),
                    ):
                        digest.update(json.dumps(row, separators=(",", ":")).encode())
                    payloads.append(digest.hexdigest())
                self.assertEqual(payloads[0], payloads[1], table)
                self.assertEqual(payloads[1], payloads[2], table)
            for table, parent, code in [("kpi_results", "scenario_result_id", "kpi_code"), ("cost_results", "scenario_result_id", "cost_code")]:
                excluded = {table[:-1] + "_id", "scenario_result_id", "created_at"}
                columns = [r[1] for r in connection.execute(f'PRAGMA table_info("{table}")') if r[1] not in excluded]
                select = ', '.join('r."' + c + '"' for c in columns)
                results = []
                for run_id in [1, 2, 3]:
                    results.append(connection.execute(
                        f"SELECT s.scenario_name, {select} FROM {table} r JOIN scenario_results s USING(scenario_result_id) "
                        f"WHERE s.simulation_run_id=? ORDER BY s.scenario_name, r.{code}", (run_id,),
                    ).fetchall())
                # Original rows were already proven byte-for-byte unchanged
                # above. Legacy run 1 reflects historical artifacts; current
                # regenerated notes/cost definitions need not equal that run.
                self.assertEqual(results[1], results[2])
                if table == "cost_results":
                    self.assertTrue(any("SCENARIO_COMPARABLE_LOGISTICS_COST" in row for row in results[1]))
        engine = create_engine(URL.create("sqlite", database=str(database)))
        app = FastAPI()
        app.include_router(forecast_router)
        app.include_router(simulation_router)
        def test_db():
            with Session(engine) as session:
                yield session
        app.dependency_overrides[get_db] = test_db
        with TestClient(app) as client:
            forecast_response = client.get("/api/forecasts", params={
                "period": "2026", "product": "All Products", "region": "All Regions",
            })
            self.assertEqual(forecast_response.status_code, 200)
            self.assertTrue(forecast_response.json()["id"].startswith("forecast-run-3:"))
            latest = client.get("/api/simulation/runs/latest")
            self.assertEqual(latest.status_code, 200)
            self.assertEqual(latest.json()["simulation_run_id"], 3)
            self.assertEqual(latest.json()["forecast_run_id"], 2)
        with engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
        engine.dispose()
        production_after = hashlib.sha256(PRODUCTION_DATABASE.read_bytes()).hexdigest()
        self.assertEqual(production_after, production_before)
        report = {
            "copied_database": str(database), "original_rows_before": before,
            "original_rows_after_migration": after_migration, "original_rows_after_imports": after_imports,
            "final_tables": table_snapshots(database), "new_forecast_ids": [2, 3], "new_simulation_ids": [2, 3],
            "production_sha256_before": production_before, "production_sha256_after": production_after,
            "integrity_check": "ok", "foreign_key_check": [], "legacy_registry_entries": 0,
            "new_kpi_cost_payloads_equal": True, "legacy_rows_unchanged": True,
        }
        (report_dir / "copy-verification.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    unittest.main()
