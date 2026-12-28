import csv
import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from api.assumptions_evidence import configuration_directory
from api.routes.assumptions import router
from database.database import Base, get_db
from database.models import (
    CostResult, ForecastDemandAllocation, ForecastRun, KPIResult, ScenarioResult, SimulationRun,
)

def write_synthetic_references(directory):
    """Minimal synthetic configuration for API tests, never production evidence."""
    tables = {
        "SIM_ASSUMPTION_REGISTER.csv": (
            ["Parameter", "Value", "Unit", "Status", "Applied_Flag", "Notes"],
            [
                ["Supplier_to_Satellite_Lead_Time_Days", "", "days", "NOT_READY", "False", "Synthetic"],
                ["Target_Service_Level", ".95", "ratio", "PROVISIONAL", "False", "Synthetic"],
                ["Z_Value", "1.645", "number", "PROVISIONAL", "False", "Synthetic"],
                ["Fast_Moving_Min_Active_Months", "9", "months", "MODEL_DESIGN_PROXY", "True", "Synthetic"],
                ["Holding_Cost_Rate_Annual", ".20", "ratio", "NOT_READY", "False", "Synthetic"],
            ],
        ),
        "SIM_CLIENT_LEAD_TIME_RULES.csv": (
            ["Movement_Class", "Transport_Mode", "Min_Lead_Time_Days", "Max_Lead_Time_Days", "Status", "Direct_Model_Use_Flag", "Notes"],
            [["SUPPLIER_TO_MANILA", "IMPORT", "2", "5", "READY", "True", "Synthetic"],
             ["SUPPLIER_TO_SATELLITE", "UNSPECIFIED", "", "", "NOT_READY", "False", "Synthetic"]],
        ),
        "SIM_SCENARIO_CONFIG.csv": (
            ["Scenario", "Network_Flow", "Inventory_Policy", "Manila_Fallback", "Satellite_Stocking_Rule"],
            [["CENTRALIZED", "SUPPLIER->MANILA->CUSTOMER", "Synthetic", "False", "Synthetic"],
             ["DECENTRALIZED", "SUPPLIER->MANILA->SATELLITE->CUSTOMER;MANILA_FALLBACK_FOR_NON_STOCKED_PRODUCTS", "Synthetic", "True", "Synthetic"]],
        ),
        "SIM_HUB_REGION_MAP.csv": (
            ["Scenario", "Region", "Primary_Hub", "Allocation_Share", "Fallback_Hub", "Active_Flag", "Mapping_Status", "Notes"],
            [["CENTRALIZED", "NCR", "Manila", "1", "", "True", "PROVISIONAL", "Synthetic"],
             ["DECENTRALIZED", "NCR", "Manila", "1", "Manila", "True", "PROVISIONAL", "Synthetic"]],
        ),
        "SIM_INVENTORY_POLICY.csv": (
            ["Scenario", "Policy_Type", "Replenishment_Source", "Policy_Status", "Required_Policy_Flag", "Notes"],
            [["CENTRALIZED", "Synthetic", "Manila", "PROVISIONAL", "True", "proxy for simulation initialization"]],
        ),
    }
    for name, (headers, rows) in tables.items():
        with (directory / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(rows)


class AssumptionsAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name) / "references"
        self.directory.mkdir()
        original_directory = Path(self.temp.name) / "original-fixtures"
        original_directory.mkdir()
        write_synthetic_references(original_directory)
        self.original_directory = original_directory
        self.original_hashes = {}
        for original in original_directory.iterdir():
            self.original_hashes[original.name] = hashlib.sha256(original.read_bytes()).hexdigest()
            shutil.copy2(original, self.directory / original.name)
        self.engine = create_engine(f"sqlite:///{Path(self.temp.name) / 'test.db'}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.forecast = ForecastRun(model_type="SARIMA_ES_SELECTION", forecast_frequency="WEEKLY", status="READY")
        self.db.add(self.forecast)
        self.db.flush()
        self.run = SimulationRun(forecast_run_id=self.forecast.forecast_run_id, random_seed=0,
                                 simulation_horizon_days=123, workload_hash="stored-test-hash", status="READY")
        self.db.add(self.run)
        self.db.add(ForecastDemandAllocation(forecast_run_id=self.forecast.forecast_run_id, product_id="P",
                                            region="NCR", forecast_week=date(2027, 1, 3),
                                            product_forecast_quantity=2, historical_region_share=.5, regional_forecast_quantity=1))
        self.db.flush()
        self.blocker = "Supplier->Manila direct transportation cost is unresolved. | States lack ready positive unit cost. | Manila/HQ employee operating cost is missing."
        for name in ["CENTRALIZED", "DECENTRALIZED"]:
            scenario = ScenarioResult(simulation_run_id=self.run.simulation_run_id, scenario_name=name, status="READY")
            self.db.add(scenario)
            self.db.flush()
            for code, status, amount in [
                ("TOTAL_LOGISTICS_COST", "NOT_READY", None),
                ("SUPPLIER_INBOUND_TRANSPORT", "NOT_READY_SUPPORTING_ONLY", None),
                ("CUSTOMER_DELIVERY_TRANSPORT", "READY_PROVISIONAL_MODEL_NEEDS_APPROVAL", 75.25),
            ]:
                self.db.add(CostResult(scenario_result_id=scenario.scenario_result_id, cost_code=code,
                                       cost_name=code, status=status, amount=amount, currency="PHP",
                                       provisional_flag=code == "CUSTOMER_DELIVERY_TRANSPORT",
                                       blocker_message=self.blocker if code == "TOTAL_LOGISTICS_COST" else None,
                                       notes="Exact stored cost notes"))
            self.db.add(KPIResult(scenario_result_id=scenario.scenario_result_id, kpi_code="RESOURCE_UTILIZATION",
                                 kpi_name="Resource Utilization", value=None, status="NOT_READY", unit="%",
                                 notes="No defensible resource-capacity denominator is available."))
        self.db.commit()
        app = FastAPI()
        app.include_router(router)
        def test_db():
            yield self.db
        app.dependency_overrides[get_db] = test_db
        app.dependency_overrides[configuration_directory] = lambda: self.directory
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()
        for name, expected in self.original_hashes.items():
            self.assertEqual(hashlib.sha256((self.original_directory / name).read_bytes()).hexdigest(), expected)
        self.temp.cleanup()

    def get(self):
        response = self.client.get("/api/assumptions", params={"simulation_run_id": self.run.simulation_run_id})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def update_reference(self, filename, edit):
        path = self.directory / filename
        with path.open(newline="") as stream:
            reader = csv.DictReader(stream)
            fields, rows = reader.fieldnames, list(reader)
        for row in rows:
            edit(row)
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_explicit_run_required_and_invalid_runs_rejected(self):
        for value in [None, "0", "-1", "abc"]:
            params = {} if value is None else {"simulation_run_id": value}
            self.assertEqual(self.client.get("/api/assumptions", params=params).status_code, 422)
        self.assertEqual(self.client.get("/api/assumptions?simulation_run_id=99999").status_code, 404)

    def test_response_shape_scopes_and_binding(self):
        data = self.get()
        self.assertEqual(set(data), {"context", "sources", "assumptions", "networks", "costEvidence"})
        self.assertEqual(data["context"], {"simulationRunId": self.run.simulation_run_id, "forecastRunId": self.forecast.forecast_run_id})
        sources = {item["id"]: item for item in data["sources"]}
        self.assertEqual({s["evidenceScope"] for s in sources.values()}, {"STORED_RUN", "CURRENT_CONFIGURATION", "SUPPORTING_REFERENCE"})
        for source in sources.values():
            self.assertEqual(source["runBinding"], source["evidenceScope"] == "STORED_RUN")
        for assumption in data["assumptions"]:
            self.assertIn(assumption["sourceId"], sources)
        for network in data["networks"]:
            self.assertFalse(network["runBinding"])
            self.assertEqual(network["evidenceScope"], "CURRENT_CONFIGURATION")
            for mapping in network["mappings"]:
                self.assertFalse(sources[mapping["sourceId"]]["runBinding"])

    def test_stored_metadata_is_not_hardcoded_and_missing_fields_stay_null(self):
        data = self.get()
        values = {a["id"]: a for a in data["assumptions"]}
        self.assertEqual(values["random_seed"]["value"], 0)
        self.assertEqual(values["simulation_horizon_days"]["value"], 123)
        self.assertEqual(values["workload_hash"]["value"], "stored-test-hash")
        self.assertIsNone(values["completed_at"]["value"])
        self.assertEqual(values["completed_at"]["readiness"], "NOT_READY")
        self.run.random_seed = None
        self.run.simulation_horizon_days = None
        self.forecast.model_type = "UNSUPPLIED_METHOD"
        self.db.commit()
        values = {a["id"]: a for a in self.get()["assumptions"]}
        self.assertIsNone(values["random_seed"]["value"])
        self.assertIsNone(values["simulation_horizon_days"]["value"])
        self.assertEqual(values["model_type"]["value"], "UNSUPPLIED_METHOD")

    def test_regional_allocation_and_methodology_are_from_linked_forecast(self):
        data = self.get()
        values = {a["id"]: a for a in data["assumptions"]}
        self.assertEqual(values["model_type"]["value"], "SARIMA / Exponential Smoothing")
        self.assertIn("PRODUCT × WEEK", values["model_type"]["notes"])
        self.assertIn("not a regional SARIMA/ES forecast", values["regional-allocation"]["notes"])
        self.db.query(ForecastDemandAllocation).delete()
        self.db.commit()
        values = {a["id"]: a for a in self.get()["assumptions"]}
        self.assertIsNone(values["regional-allocation"]["value"])
        self.assertEqual(values["regional-allocation"]["readiness"], "NOT_READY")

    def test_direct_supplier_satellite_stays_supporting_and_unapplied(self):
        data = self.get()
        direct = [a for a in data["assumptions"] if a["id"] in {"register:Supplier_to_Satellite_Lead_Time_Days", "lead:SUPPLIER_TO_SATELLITE:UNSPECIFIED"}]
        self.assertEqual(len(direct), 2)
        for item in direct:
            self.assertIsNone(item["value"])
            self.assertFalse(item["applied"])
            self.assertEqual(item["readiness"], "NOT_READY")
            self.assertTrue(item["sourceId"].endswith("-supporting"))
        self.assertEqual(data["networks"][1]["flow"], "Supplier → Manila → Regional Hub → Customer")
        self.assertIn("Manila also serves", data["networks"][1]["fallbackRules"][0])
        self.update_reference("SIM_SCENARIO_CONFIG.csv", lambda r: r.update(Network_Flow="SUPPLIER->SATELLITE->CUSTOMER"))
        self.assertTrue(all(n["flow"] is None for n in self.get()["networks"]))

    def test_proposed_targets_not_approved_even_if_configuration_flag_changes(self):
        self.update_reference("SIM_ASSUMPTION_REGISTER.csv", lambda r: r.update(Applied_Flag="True") if r["Parameter"] in {"Target_Service_Level", "Z_Value"} else None)
        values = {a["id"]: a for a in self.get()["assumptions"]}
        self.assertEqual(values["register:Target_Service_Level"]["value"], .95)
        self.assertEqual(values["register:Z_Value"]["value"], 1.645)
        for identifier in ["register:Target_Service_Level", "register:Z_Value"]:
            self.assertFalse(values[identifier]["applied"])
            self.assertEqual(values[identifier]["readiness"], "NOT_READY")
            self.assertIn("not an approved MedTek target", values[identifier]["notes"])

    def test_proxy_cutoff_and_initialization_notes_preserved_without_public_provenance_labels(self):
        self.update_reference("SIM_ASSUMPTION_REGISTER.csv", lambda r: r.update(Value="12") if r["Parameter"] == "Fast_Moving_Min_Active_Months" else None)
        data = self.get()
        cutoff = next(a for a in data["assumptions"] if a["id"] == "register:Fast_Moving_Min_Active_Months")
        self.assertEqual(cutoff["value"], 12)
        self.assertEqual(cutoff["readiness"], "PROVISIONAL")
        self.assertIn("Model proxy", cutoff["notes"])
        policy = next(a for a in data["assumptions"] if a["id"].startswith("policy:"))
        self.assertIn("proxy for simulation initialization", policy["notes"])
        self.assertNotIn("ACTUAL_2025", json.dumps(data))
        self.assertNotIn("ACTUAL 2025", json.dumps(data))

    def test_unresolved_inputs_and_exact_cost_evidence(self):
        data = self.get()
        unresolved = [a for a in data["assumptions"] if a["group"] == "UNRESOLVED_INPUTS"]
        labels = {a["parameter"] for a in unresolved}
        self.assertEqual(labels, {"Holding_Cost_Rate_Annual", "Supplier → Manila direct transportation cost",
                                 "Positive unit costs affecting holding cost", "Manila/HQ employee operating-cost baseline",
                                 "Customer-delivery cost model approval", "Resource Utilization capacity denominator"})
        for item in unresolved:
            self.assertEqual(item["readiness"], "NOT_READY")
            # Proposed/unapplied values remain evidence, not approval. The
            # current governed register intentionally records the 20% proposal.
            if item["parameter"] == "Holding_Cost_Rate_Annual":
                self.assertEqual(item["value"], .20)
                self.assertFalse(item["applied"])
            else:
                self.assertIsNone(item["value"])
        self.assertEqual(data["costEvidence"]["status"], "NOT_READY")
        self.assertTrue(all(b["text"] == self.blocker for b in data["costEvidence"]["blockers"]))
        provisional = [a for a in data["assumptions"] if a["group"] == "COST_READINESS" and a["parameter"] == "CUSTOMER_DELIVERY_TRANSPORT"]
        for item in provisional:
            self.assertEqual(item["readiness"], "PROVISIONAL")
            self.assertEqual(item["value"], 75.25)
            self.assertEqual(item["rawStatus"], "READY_PROVISIONAL_MODEL_NEEDS_APPROVAL")

    def test_missing_and_invalid_references_do_not_fabricate_defaults(self):
        shutil.rmtree(self.directory)
        self.directory.mkdir()
        (self.directory / "SIM_CLIENT_LEAD_TIME_RULES.csv").write_text("Bad_Header\nwrong\n")
        data = self.get()
        sources = {item["id"]: item for item in data["sources"]}
        self.assertEqual(sources["lead-times"]["availability"], "INVALID")
        self.assertEqual(sources["scenario-config"]["availability"], "UNAVAILABLE")
        self.assertEqual(data["networks"], [])
        missing = [a for a in data["assumptions"] if a["id"].startswith("missing:")]
        self.assertEqual(len(missing), 5)
        self.assertTrue(all(a["value"] is None and a["readiness"] == "NOT_READY" for a in missing))
        self.assertFalse(any(a["id"] == "register:Target_Service_Level" for a in data["assumptions"]))

    def test_changed_and_invalid_lead_time_bytes_are_read_without_defaults(self):
        self.update_reference("SIM_CLIENT_LEAD_TIME_RULES.csv", lambda r: r.update(Min_Lead_Time_Days="37", Max_Lead_Time_Days="38") if r["Movement_Class"] == "SUPPLIER_TO_MANILA" else None)
        item = next(a for a in self.get()["assumptions"] if a["id"] == "lead:SUPPLIER_TO_MANILA:IMPORT")
        self.assertEqual(item["value"], {"min": 37, "max": 38})
        self.update_reference("SIM_CLIENT_LEAD_TIME_RULES.csv", lambda r: r.update(Min_Lead_Time_Days="NaN", Max_Lead_Time_Days="Infinity") if r["Movement_Class"] == "SUPPLIER_TO_MANILA" else None)
        item = next(a for a in self.get()["assumptions"] if a["id"] == "lead:SUPPLIER_TO_MANILA:IMPORT")
        self.assertIsNone(item["value"])
        self.assertEqual(item["readiness"], "NOT_READY")

    def test_provisional_stored_statuses_are_not_promoted(self):
        self.run.status = "READY_PROVISIONAL_RUN_REVIEW"
        self.forecast.status = "READY_PROVISIONAL_FORECAST_REVIEW"
        self.db.commit()
        values = {a["id"]: a for a in self.get()["assumptions"]}
        self.assertEqual(values["random_seed"]["readiness"], "PROVISIONAL")
        self.assertEqual(values["model_type"]["readiness"], "PROVISIONAL")

    def test_requests_execute_selects_only_and_preserve_all_rows(self):
        def snapshot():
            with self.engine.connect() as connection:
                return {table.name: connection.exec_driver_sql(f'SELECT * FROM "{table.name}" ORDER BY rowid').fetchall()
                        for table in Base.metadata.sorted_tables}
        before = snapshot()
        statements = []
        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)
        event.listen(self.engine, "before_cursor_execute", record)
        try:
            self.get()
            self.get()
        finally:
            event.remove(self.engine, "before_cursor_execute", record)
        self.assertTrue(all(s.lstrip().upper().startswith("SELECT") for s in statements), statements)
        self.assertEqual(before, snapshot())


if __name__ == "__main__":
    unittest.main()
