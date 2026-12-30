import hashlib
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from api import forecast_context as context
from database.database import get_db


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def hosted(monkeypatch):
    unit = ("Product_ID,Source_Revised_Forecast_SHA256,Selected_2025_Base_UOMs,Simulation_UOMs,"
            "Unique_Base_UOM_Master_Row,Master_UOM_Or_Physical_Flag_Conflict\n"
            f'A,{context.FORECAST_SHA256},"[""EA""]","[""EA""]",True,False\n').encode()
    category = b"Product_ID,Category,Approval_Reference\nA,Devices,owner-record-1\n"
    conversion = b"Product_ID,Base_Unit,Target_Unit,Factor,Approval_Reference\nA,EA,BOX,0.1,owner-record-2\n"
    files = {digest(raw): raw for raw in (unit, category, conversion)}
    monkeypatch.setattr(context, "UNIT_SHA", digest(unit))
    import supabase_private_evidence
    calls = []
    def read(token, sha, size):
        calls.append((token, sha))
        assert token == "test-user-token"
        assert len(files[sha]) == size
        return files[sha]
    monkeypatch.setattr(supabase_private_evidence, "read_verified_bytes", read)
    weeks = [(date(2026, 1, 4) + timedelta(weeks=i)).isoformat() for i in range(52)]
    products = {"A": [{"Forecast_Week": week, "Forecast_Qty": "10"} for week in weeks]}
    metrics = {"A": {"Selection_Reason": "test", "Backtest_Folds": "2", "Backtest_Observations": "10",
                     "ES_MAPE": "1", "SARIMA_MAPE": ""}}
    monkeypatch.setattr(context, "evidence", lambda token: ([], products, weeks, metrics, {"A": {"NCR": Decimal("0.5")}}))
    monkeypatch.setattr(context, "observed", lambda *args: pytest.fail("Hosted adapter queried local history"))
    app = FastAPI()
    app.dependency_overrides[get_db] = lambda: None
    @app.middleware("http")
    async def token(request: Request, call_next):
        request.state.medtek_storage_access_token = "test-user-token"
        return await call_next(request)
    context.install_forecast_context(app, hosted=True, unit_pin=(digest(unit), len(unit)),
        category_pin=(digest(category), len(category)), conversion_pin=(digest(conversion), len(conversion)))
    return app, calls


def test_hosted_scopes_and_private_references(hosted):
    app, calls = hosted
    with TestClient(app) as client:
        response = client.get("/api/forecast-context", params={"product": "All Products", "period": "2026",
            "region": "NCR", "category": "Devices", "target_unit": "BOX"})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["total"] == 260 and data["unit"] == "EA"
        assert data["categoryStatuses"] == ["Verified"]
        assert data["conversion"]["total"] == "26.00"
        assert data["historyAvailable"] is False and data["history"] == []
        assert client.get("/api/forecast-context", params={"product": "All Products", "period": "2026",
            "region": "NCR", "category": "Unknown"}).status_code == 404
    assert len(calls) >= 3


def test_private_failure_is_closed(hosted, monkeypatch):
    import supabase_private_evidence
    def fail(*args):
        raise RuntimeError("unavailable")
    monkeypatch.setattr(supabase_private_evidence, "read_verified_bytes", fail)
    with TestClient(hosted[0]) as client:
        response = client.get("/api/forecast-context", params={"product": "All Products", "period": "2026", "region": "NCR"})
        assert response.status_code == 503


def test_hosted_install_requires_explicit_configuration(monkeypatch):
    monkeypatch.delenv("MEDTEK_FORECAST_UNIT_EVIDENCE_BYTES", raising=False)
    app = FastAPI()
    assert context.install_hosted_forecast_context(app) is False
    monkeypatch.setenv("MEDTEK_FORECAST_UNIT_EVIDENCE_BYTES", "100")
    monkeypatch.setenv("MEDTEK_FORECAST_CATEGORY_SHA256", "bad")
    with pytest.raises(ValueError):
        context.install_hosted_forecast_context(app)


def test_hosted_provisional_category_is_not_verified_and_requires_private_read(monkeypatch):
    raw = b'Product_ID,Category,Status,Source_Labels\nA,Devices,Provisional,"[""Devices""]"\n'
    calls = []
    def read(token, sha, size, name):
        calls.append((token, sha, size, name))
        return raw
    import supabase_private_evidence
    monkeypatch.setattr(supabase_private_evidence, "read_verified_bytes_at_path", read)
    assert context.private_provisional_bytes("user-token", (digest(raw), len(raw))) == raw
    assert calls == [("user-token", digest(raw), len(raw), "medtek-provisional-categories.csv")]
    from api.review_mappings import provisional_categories
    assert provisional_categories(raw, digest(raw), {"A": {}})["A"]["status"] == "Provisional"


def test_reconciled_reference_uses_exact_private_object(monkeypatch):
    import supabase_private_evidence
    calls = []
    raw = b"test reference"
    def read(token, sha, size, name):
        calls.append((token, sha, size, name))
        return raw
    monkeypatch.setattr(supabase_private_evidence, "read_verified_bytes_at_path", read)
    assert context.private_provisional_bytes("user-token", (digest(raw), len(raw)), "medtek-reconciled-categories.csv") == raw
    assert calls == [("user-token", digest(raw), len(raw), "medtek-reconciled-categories.csv")]


def test_reconciled_reference_replaces_older_provisional_read(monkeypatch):
    raw = b'Product_ID,Category,Status,Basis,Sales_Labels,Master_Labels\nA,Devices,Provisional,Product master only,[],"[""Devices""]"\n'
    calls = []
    def read(token, pin, name="medtek-provisional-categories.csv"):
        calls.append(name)
        return raw
    monkeypatch.setattr(context, "private_provisional_bytes", read)
    app = FastAPI()
    context.install_forecast_context(app, hosted=True, provisional_pin=("0" * 64, 1),
                                     reconciled_pin=(digest(raw), len(raw)))
    result = app.state.forecast_categories("user-token", {"A": {}})
    assert result["A"]["status"] == "Provisional"
    assert calls == ["medtek-reconciled-categories.csv"]


def test_trace_metadata_uses_confirmed_unit_and_reviewed_category(hosted, monkeypatch):
    app, _ = hosted
    import supabase_private_evidence
    original = supabase_private_evidence.read_verified_bytes
    monkeypatch.setattr(supabase_private_evidence, "read_verified_bytes", original)
    metadata = app.state.forecast_trace_metadata("test-user-token", {"A": {}})
    assert metadata["A"] == {"unit": "EA", "category": "Devices", "categoryStatus": "Verified"}


def test_hosted_observed_preview_uses_scoped_private_file(monkeypatch):
    import supabase_private_evidence
    unit = ("Product_ID,Source_Revised_Forecast_SHA256,Selected_2025_Base_UOMs,Simulation_UOMs,"
            "Unique_Base_UOM_Master_Row,Master_UOM_Or_Physical_Flag_Conflict\n"
            f'A,{context.FORECAST_SHA256},"[""EA""]","[""EA""]",True,False\n'
            f'B,{context.FORECAST_SHA256},"[""EA""]","[""EA""]",True,False\n').encode()
    raw = ("Product_ID,Base_Unit,Transaction_Unit,Observed_Base_Per_Transaction_Unit,"
           "Distinct_Invoice_Count,Status,Sales_SHA256,Units_SHA256\n"
           "A,EA,BOX,10,2,OBSERVED_NOT_APPROVED,803ba38671a6b82581cb5788fc55583c6713a73cb5d42f92f4b55abe5242a257,"
           "63d38c6ad939111076e02417f885c18300fc5c426603f56e2fdb44ac76e486e5\n").encode()
    monkeypatch.setattr(context, 'UNIT_SHA', digest(unit))
    monkeypatch.setattr(supabase_private_evidence, 'read_verified_bytes', lambda token, sha, size: unit)
    calls = []
    def read(token, sha, size, name):
        calls.append((token, name))
        return raw
    monkeypatch.setattr(supabase_private_evidence, 'read_verified_bytes_at_path', read)
    weeks = [(date(2026, 1, 4) + timedelta(weeks=i)).isoformat() for i in range(52)]
    products = {sku: [{'Forecast_Week': week, 'Forecast_Qty': '10'} for week in weeks] for sku in ('A', 'B')}
    metrics = {sku: {'ES_MAPE': '1', 'SARIMA_MAPE': ''} for sku in products}
    monkeypatch.setattr(context, 'evidence', lambda token: ([], products, weeks, metrics, {}))
    app = FastAPI()
    app.dependency_overrides[get_db] = lambda: None
    @app.middleware('http')
    async def token(request, call_next):
        request.state.medtek_storage_access_token = 'test-user-token'
        return await call_next(request)
    context.install_forecast_context(app, hosted=True, unit_pin=(digest(unit), len(unit)),
                                     observed_conversion_pin=(digest(raw), len(raw)))
    with TestClient(app) as client:
        response = client.get('/api/forecast-context', params={'product': 'All Products', 'period': '2026',
                             'region': 'All Regions', 'observed_target': 'BOX'})
        assert response.status_code == 200, response.text
        result = response.json()['observedConversionPreview']
        assert Decimal(result['subtotal']) == 52 and result['covered'] == 1 and result['excluded'] == 1
        assert client.get('/api/forecast-context', params={'product': 'All Products', 'period': '2026',
                          'region': 'All Regions', 'observed_target': 'UNKNOWN'}).status_code == 400
    assert calls and all(call == ('test-user-token', 'medtek-observed-conversions.csv') for call in calls)
