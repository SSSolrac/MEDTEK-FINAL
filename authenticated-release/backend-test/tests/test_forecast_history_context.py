from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from api.forecast_history_context import router
from database.database import get_db


def test_history_context_preserves_scope_and_missing_weeks():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE mart_sales_daily_coverage (invoice_date TEXT, source_record_count INTEGER)"))
        connection.execute(text("CREATE TABLE mart_sales_daily_by_region_category (invoice_date TEXT, region TEXT, eligible_units TEXT, eligible_record_count INTEGER)"))
        connection.execute(text("INSERT INTO mart_sales_daily_coverage VALUES ('2025-01-06', 2), ('2025-01-13', 1)"))
        connection.execute(text("""INSERT INTO mart_sales_daily_by_region_category VALUES
            ('2025-01-06', 'NCR', '10.5', 1), ('2025-01-06', 'MINDANAO', '3', 1),
            ('2025-01-13', 'NCR', '0', 1)"""))
    app = FastAPI()
    app.include_router(router)
    def session():
        with engine.connect() as connection:
            yield connection
    app.dependency_overrides[get_db] = session
    with TestClient(app) as client:
        result = client.get("/api/forecast-history-context", params={"period": "2026", "region": "NCR"})
        assert result.status_code == 200
        body = result.json()
        assert body["context"]["cohortMatched"] is False
        assert body["context"]["status"] == "AVAILABLE"
        assert body["context"]["totalQuantity"] == 10.5
        values = {row["period"]: row["historical"] for row in body["series"]}
        assert values["2025-01-05"] == 10.5
        assert values["2025-01-12"] == 0
        assert values["2025-01-19"] is None
        assert client.get("/api/forecast-history-context", params={"period": "2025"}).status_code == 400
        assert client.get("/api/forecast-history-context", params={"period": "2026", "region": "unknown"}).status_code == 400
    engine.dispose()
