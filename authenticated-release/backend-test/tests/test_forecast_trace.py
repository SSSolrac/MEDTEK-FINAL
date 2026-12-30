from decimal import Decimal

import pytest

from api.forecast_trace import trace_candidates


PRODUCTS = {
    "A": [
        {"Forecast_Week": "2026-01-04", "Forecast_Qty": "100.4", "Final_Model_Used": "SARIMA"},
        {"Forecast_Week": "2026-01-11", "Forecast_Qty": "228.7", "Final_Model_Used": "SARIMA"},
        {"Forecast_Week": "2026-02-01", "Forecast_Qty": "329", "Final_Model_Used": "SARIMA"},
    ],
    "B": [{"Forecast_Week": "2026-01-04", "Forecast_Qty": "658", "Final_Model_Used": "ES"}],
}
SHARES = {"A": {"NCR": Decimal("0.5")}}


def search(**kwargs):
    return trace_candidates(PRODUCTS, SHARES, **{
        "product": "All Products", "region": "All Regions", "year": "2026",
        "view": "monthly", "quantity": "329", **kwargs,
    })


def test_monthly_rounding_and_exact_match_are_distinguished():
    result = search()
    assert result["matchCount"] == 2
    assert result["matches"][0]["period"] == "2026-02"
    assert result["matches"][0]["exact"] is True
    assert result["matches"][1]["period"] == "2026-01"
    assert result["matches"][1]["exact"] is False
    assert Decimal(result["matches"][1]["quantity"]) == Decimal("329.1")
    assert result["matches"][1]["sourceWeeks"] == 2


def test_region_and_scope_never_invent_missing_allocations():
    result = search(region="NCR", quantity="165", view="weekly")
    assert result["matchCount"] == 1
    assert result["matches"][0]["product"] == "A"
    assert Decimal(result["matches"][0]["quantity"]) == Decimal("164.5")
    assert search(region="NCR", product="B", quantity="329")["matchCount"] == 0
    assert search(view="annual", quantity="658")["matches"][0]["product"] == "B"


def test_truncation_and_precision():
    result = search(limit=1)
    assert result["truncated"] and len(result["matches"]) == 1
    assert search(quantity="329.1", precision=1)["matchCount"] == 1


def test_category_and_unit_scope_excludes_nonmembers_without_changing_product_validation():
    assert search(allowed_products={"B"})["matchCount"] == 0
    assert search(product="A", allowed_products={"B"})["matchCount"] == 0
    assert search(allowed_products={"A"})["matchCount"] == 2


@pytest.mark.parametrize("quantity", ["NaN", "-1", "1e99", "329.12", ""])
def test_rejects_invalid_quantities(quantity):
    with pytest.raises(ValueError):
        search(quantity=quantity, precision=1)


def test_trace_route_uses_saved_evidence_and_rejects_invalid_scope(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import active_forecast

    calls = []
    def evidence(token):
        calls.append(token)
        return [], PRODUCTS, ["2026-01-04"], {}, SHARES

    monkeypatch.setattr(active_forecast, "evidence", evidence)
    app = FastAPI()
    app.include_router(active_forecast.router)
    app.state.forecast_trace_metadata = lambda token, products: {
        "A": {"unit": "KIT", "category": "Laboratory", "categoryStatus": "Provisional"},
        "B": {"unit": "PC", "category": "Other", "categoryStatus": "Provisional"},
    }
    with TestClient(app) as client:
        params = {"period": "2026", "product": "All Products", "region": "All Regions",
                  "quantity": "329", "view": "monthly"}
        response = client.get("/api/forecast-trace", params=params)
        assert response.status_code == 200
        assert response.json()["matchCount"] == 2
        assert response.json()["forecastSha256"] == active_forecast.FORECAST_SHA256
        scoped = client.get("/api/forecast-trace", params={**params, "category": "Laboratory", "unit": "KIT"})
        assert scoped.status_code == 200
        assert scoped.json()["matchCount"] == 2
        assert all(row["product"] == "A" for row in scoped.json()["matches"])
        assert scoped.json()["matches"][0]["unit"] == "KIT"
        assert scoped.json()["scope"]["category"] == "Laboratory"
        assert client.get("/api/forecast-trace", params={**params, "region": "Unknown"}).status_code == 400
        assert client.get("/api/forecast-trace", params={**params, "product": "Unknown"}).status_code == 404
        assert client.get("/api/forecast-trace", params={**params, "quantity": "1e9"}).status_code == 400
    assert len(calls) == 5
