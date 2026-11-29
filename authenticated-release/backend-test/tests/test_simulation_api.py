import unittest
from datetime import date, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.routes.simulation import router
from database.database import Base, get_db
from database.models import CostResult, ForecastRun, KPIResult, ScenarioResult, SimulationRun


class SimulationAPITests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.forecast = ForecastRun(
            model_type="SARIMA_ES_SELECTION", status="READY",
            forecast_start_date=date(2026, 1, 4), forecast_end_date=date(2026, 12, 27),
            input_dataset_hash="stored-forecast-input-hash",
        )
        self.db.add(self.forecast)
        self.db.flush()
        self.run = SimulationRun(
            forecast_run_id=self.forecast.forecast_run_id, status="READY",
            random_seed=0, workload_hash="stored-workload-hash", simulation_horizon_days=364,
            created_at=datetime(2026, 10, 2, 11, 19, 4),
        )
        self.db.add(self.run)
        self.db.flush()
        self.scenarios = []
        for name, lead_time in [("CENTRALIZED", 7.5), ("DECENTRALIZED", 3.5)]:
            scenario = ScenarioResult(simulation_run_id=self.run.simulation_run_id, scenario_name=name, status="READY")
            self.db.add(scenario)
            self.db.flush()
            self.scenarios.append(scenario)
            self.db.add(KPIResult(
                scenario_result_id=scenario.scenario_result_id, kpi_code="LEAD_TIME",
                kpi_name="Lead Time", value=lead_time, unit="DAYS", status="READY",
                calculation_basis="Stored calculation basis", notes="Stored KPI notes",
            ))
            self.db.add(CostResult(
                scenario_result_id=scenario.scenario_result_id, cost_code="FACILITY_WAREHOUSE",
                cost_name="Facility cost", amount=123.45, currency="PHP",
                status="READY_PROVISIONAL_MONTHLY_BASELINE", provisional_flag=True,
                cost_basis="Stored cost basis", blocker_message="Stored cost blocker",
                notes="Stored cost notes",
            ))
        self.db.commit()

        def test_db():
            yield self.db

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def latest(self):
        response = self.client.get("/api/simulation/runs/latest")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_metadata_uses_linked_forecast_not_latest_forecast(self):
        self.db.add(ForecastRun(
            model_type="SARIMA_ES_SELECTION", status="READY",
            forecast_start_date=date(2027, 1, 3), forecast_end_date=date(2027, 12, 26),
        ))
        self.db.commit()
        data = self.latest()
        self.assertEqual(data["simulation_run_id"], self.run.simulation_run_id)
        self.assertEqual(data["forecast_run_id"], self.forecast.forecast_run_id)
        self.assertEqual(data["status"], "READY")
        self.assertEqual(data["random_seed"], 0)
        self.assertEqual(data["simulation_horizon_days"], 364)
        self.assertEqual(data["workload_hash"], "stored-workload-hash")
        self.assertEqual(data["linked_forecast"]["forecast_start_date"], "2026-01-04")
        self.assertEqual(data["linked_forecast"]["forecast_end_date"], "2026-12-27")
        self.assertEqual(data["linked_forecast"]["input_dataset_hash"], "stored-forecast-input-hash")

    def test_creation_timestamp_does_not_become_completion_timestamp(self):
        data = self.latest()
        self.assertEqual(data["created_at"], "2026-10-02T11:19:04")
        self.assertIsNone(data["started_at"])
        self.assertIsNone(data["completed_at"])
        self.run.completed_at = datetime(2026, 10, 3, 9, 30)
        self.db.commit()
        self.assertEqual(self.latest()["completed_at"], "2026-10-03T09:30:00")

    def test_missing_metadata_remains_null(self):
        self.run.random_seed = None
        self.run.workload_hash = None
        self.run.simulation_horizon_days = None
        self.forecast.forecast_start_date = None
        self.forecast.forecast_end_date = None
        self.forecast.input_dataset_hash = None
        self.db.commit()
        data = self.latest()
        for key in ["random_seed", "workload_hash", "simulation_horizon_days", "started_at", "completed_at"]:
            self.assertIsNone(data[key], key)
        for key in ["forecast_start_date", "forecast_end_date", "input_dataset_hash"]:
            self.assertIsNone(data["linked_forecast"][key], key)

    def test_missing_linked_forecast_is_not_reconstructed(self):
        # Exercise a legacy orphan in this isolated in-memory fixture only.
        self.db.connection().exec_driver_sql("PRAGMA foreign_keys = OFF")
        self.run.forecast_run_id = 9999
        self.db.commit()
        self.db.connection().exec_driver_sql("PRAGMA foreign_keys = ON")
        data = self.latest()
        self.assertEqual(data["forecast_run_id"], 9999)
        self.assertIsNone(data["linked_forecast"])

    def test_latest_selection_still_skips_incomplete_simulations(self):
        self.db.add(SimulationRun(forecast_run_id=self.forecast.forecast_run_id, status="NOT_READY"))
        self.db.commit()
        self.assertEqual(self.latest()["simulation_run_id"], self.run.simulation_run_id)

    def test_kpi_values_and_evidence_are_unchanged(self):
        response = self.client.get(f"/api/simulation/runs/{self.run.simulation_run_id}/kpis")
        self.assertEqual(response.status_code, 200)
        values = {s["scenario"]: s["kpis"][0] for s in response.json()["scenarios"]}
        self.assertEqual(values["CENTRALIZED"]["value"], 7.5)
        self.assertEqual(values["DECENTRALIZED"]["value"], 3.5)
        self.assertEqual(values["CENTRALIZED"]["calculation_basis"], "Stored calculation basis")
        self.assertEqual(values["CENTRALIZED"]["notes"], "Stored KPI notes")

    def test_cost_values_status_and_blockers_are_unchanged(self):
        response = self.client.get(f"/api/simulation/runs/{self.run.simulation_run_id}/costs")
        self.assertEqual(response.status_code, 200)
        for scenario in response.json()["scenarios"]:
            cost = scenario["costs"][0]
            self.assertEqual(cost["amount"], 123.45)
            self.assertEqual(cost["status"], "READY_PROVISIONAL_MONTHLY_BASELINE")
            self.assertTrue(cost["provisional"])
            self.assertEqual(cost["blocker_message"], "Stored cost blocker")
            self.assertEqual(cost["cost_basis"], "Stored cost basis")
            self.assertEqual(cost["notes"], "Stored cost notes")

    def test_no_completed_simulation_still_returns_404(self):
        self.run.status = "NOT_READY"
        self.db.commit()
        self.assertEqual(self.client.get("/api/simulation/runs/latest").status_code, 404)


if __name__ == "__main__":
    unittest.main()
