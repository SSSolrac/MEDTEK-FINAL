import unittest
from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.routes.forecast import router
from database.database import Base, get_db
from database.models import (
    ForecastDemandAllocation,
    ForecastProductModel,
    ForecastResult,
    ForecastRun,
)


class ForecastAPITests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.run = ForecastRun(model_type="SARIMA_ES_SELECTION", status="READY")
        self.db.add(self.run)
        self.db.flush()
        self.forecast = ForecastResult(
            forecast_run_id=self.run.forecast_run_id,
            product_id="P1",
            forecast_period_start=date(2026, 1, 4),
            forecast_quantity=100,
        )
        self.db.add(self.forecast)
        self.db.add(ForecastProductModel(
            forecast_run_id=self.run.forecast_run_id,
            product_id="P1",
            selected_model="SARIMA",
            final_model_used="SARIMA",
        ))
        self.db.add(ForecastDemandAllocation(
            forecast_run_id=self.run.forecast_run_id,
            product_id="P1",
            region="NCR",
            forecast_week=date(2026, 1, 4),
            product_forecast_quantity=100,
            historical_region_share=0.25,
            regional_forecast_quantity=25,
            simulation_eligible_flag=True,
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

    def get_forecast(self, period="2026", product="All Products", region="All Regions"):
        return self.client.get("/api/forecasts", params={
            "period": period, "product": product, "region": region,
        })

    def test_out_of_range_years_return_400(self):
        for period in ["0", "-1", "10000", "9" * 100]:
            with self.subTest(period=period):
                response = self.get_forecast(period=period)
                self.assertEqual(response.status_code, 400)
                self.assertIn("valid calendar year", response.json()["detail"])

    def test_malformed_years_return_400(self):
        for period in ["", "not-a-year", "2026.5"]:
            with self.subTest(period=period):
                self.assertEqual(self.get_forecast(period=period).status_code, 400)

    def test_unsupported_calendar_years_return_400(self):
        for period in ["1", "2025", "2027", "9999"]:
            with self.subTest(period=period):
                response = self.get_forecast(period=period)
                self.assertEqual(response.status_code, 400)
                self.assertIn("not available", response.json()["detail"])

    def test_supported_year_preserves_forecast_and_eligible_demand(self):
        response = self.get_forecast(product="P1")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["demand"], 100)
        self.assertEqual(data["simulationDemand"], 25)
        self.assertEqual(data["selectedModel"], "SARIMA")
        self.assertEqual(data["series"], [{"period": "2026-01-04", "forecast": 100}])
        self.assertIn("product × week", data["methodology"]["demandBasis"])

    def test_regional_demand_is_identified_as_historical_share_allocation(self):
        response = self.get_forecast(product="P1", region="NCR")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["demand"], 25)
        self.assertEqual(data["selectedModel"], "SARIMA")
        self.assertEqual(data["series"], [{"period": "2026-01-04", "forecast": 25}])
        self.assertIn("historical-share allocation", data["methodology"]["demandBasis"])
        self.assertIn("do not directly forecast regions", data["methodology"]["demandBasis"])

    def test_supported_year_comes_from_stored_forecast_dates(self):
        self.forecast.forecast_period_start = date(2027, 1, 3)
        self.db.commit()
        self.assertEqual(self.get_forecast(period="2027").status_code, 200)
        self.assertEqual(self.get_forecast(period="2026").status_code, 400)
        self.assertEqual(self.client.get("/api/forecast-options").json()["periods"], ["2027"])

    def test_missing_product_in_supported_year_still_returns_null(self):
        response = self.get_forecast(product="missing")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json())

    def test_invalid_year_returns_400_even_without_completed_run(self):
        self.run.status = "NOT_READY"
        self.db.commit()
        self.assertEqual(self.get_forecast(period="0").status_code, 400)
        self.assertEqual(self.get_forecast().status_code, 404)


    def seed_history(self):
        self.run.training_start_date = date(2025, 12, 7)
        self.run.training_end_date = date(2025, 12, 28)
        self.db.execute(text("""CREATE TABLE sales_fact (
            invoice_date TEXT, product_id TEXT, quantity_base TEXT,
            region TEXT, forecast_eligible INTEGER)"""))
        self.db.execute(text("""INSERT INTO sales_fact VALUES
            ('2025-12-01','P1','0.1','NCR',1),
            ('2025-12-07','P1','0.2','NCR',1),
            ('2025-12-07','P1','2','MINDANAO',1),
            ('2025-12-21','P1','0','NCR',1),
            ('2025-12-28','P1','10','NCR',1),
            ('2025-12-29','P1','999','NCR',1),
            ('2025-12-01','P2','999','NCR',1),
            ('2025-12-01','P1','999','NCR',0)"""))
        self.db.commit()

    def get_with_history(self, product="All Products", region="All Regions"):
        return self.client.get("/api/forecasts", params={
            "period": "2026", "product": product, "region": region,
            "include_history": "true",
        })

    def test_optional_history_preserves_forecast_horizon_and_demand(self):
        self.seed_history()
        before = self.get_forecast().json()
        response = self.get_with_history()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["series"][-1], {"period": "2026-01-04", "forecast": 100})
        self.assertEqual(data["series"][:-1], [
            {"period": "2025-12-07", "historical": 2.3},
            {"period": "2025-12-14", "historical": None},
            {"period": "2025-12-21", "historical": 0.0},
            {"period": "2025-12-28", "historical": 10.0},
        ])
        for key in ["id", "filters", "demand", "simulationDemand", "horizon", "performance", "selectedModel", "methodology"]:
            self.assertEqual(data[key], before[key])
        self.assertEqual(data["historicalContext"]["status"], "AVAILABLE")
        self.assertEqual(data["historicalContext"]["productsWithRecords"], 1)
        self.assertNotIn("historicalContext", before)
        self.assertEqual(self.db.execute(text("SELECT count(*) FROM sales_fact")).scalar(), 8)

    def test_history_uses_actual_selected_region_not_forecast_allocation(self):
        self.seed_history()
        data = self.get_with_history(product="P1", region="NCR").json()
        self.assertEqual(data["series"][0]["historical"], 0.3)
        self.assertEqual(data["series"][-1]["forecast"], 25)
        self.assertEqual(data["demand"], 25)
        self.assertEqual(data["historicalContext"]["forecastProducts"], 1)

    def test_missing_history_does_not_hide_the_forecast(self):
        self.run.training_start_date = date(2025, 1, 5)
        self.run.training_end_date = date(2025, 12, 28)
        self.db.commit()
        data = self.get_with_history().json()
        self.assertEqual(data["historicalContext"]["status"], "UNAVAILABLE")
        self.assertEqual(data["series"], self.get_forecast().json()["series"])
        self.assertIn("unavailable", data["historicalContext"]["reason"])

    def test_missing_training_bounds_never_invent_a_historical_window(self):
        data = self.get_with_history().json()
        self.assertEqual(data["historicalContext"]["status"], "UNAVAILABLE")
        self.assertIn("training date range", data["historicalContext"]["reason"])

    def test_history_window_is_limited_to_52_weeks_and_training_cutoff(self):
        self.seed_history()
        self.run.training_start_date = date(2021, 1, 10)
        self.db.commit()
        data = self.get_with_history().json()
        self.assertEqual(len(data["series"]), 53)
        self.assertEqual(data["historicalContext"]["start"], "2025-01-05")
        self.assertEqual(data["historicalContext"]["end"], "2025-12-28")
        self.assertEqual(data["series"][0]["historical"], None)

    def test_invalid_history_is_not_returned_as_partial_totals(self):
        self.seed_history()
        for invalid in ["nan", "-1", "bad", "1e9999"]:
            with self.subTest(invalid=invalid):
                self.db.execute(text("UPDATE sales_fact SET quantity_base=:amount WHERE invoice_date='2025-12-28'"), {"amount": invalid})
                self.db.commit()
                data = self.get_with_history().json()
                self.assertEqual(data["historicalContext"]["status"], "UNAVAILABLE")
                self.assertEqual(data["series"], [{"period": "2026-01-04", "forecast": 100}])

    def test_no_matching_history_is_not_a_zero_series(self):
        self.seed_history()
        self.db.execute(text("DELETE FROM sales_fact WHERE forecast_eligible=1 AND product_id='P1'"))
        self.db.commit()
        data = self.get_with_history().json()
        self.assertEqual(data["historicalContext"]["status"], "UNAVAILABLE")
        self.assertEqual(len(data["series"]), 1)


if __name__ == "__main__":
    unittest.main()
