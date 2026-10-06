import unittest
from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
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


if __name__ == "__main__":
    unittest.main()
