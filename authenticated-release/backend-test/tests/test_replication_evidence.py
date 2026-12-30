import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.replication_evidence import parse_evidence, router


def document():
    return {
        "schema": "MEDTEK_REPLICATIONS_V1", "scope": "Synthetic test",
        "unit": "test units", "approval_reference": "synthetic-review",
        "records": [
            {"run_id": f"run-{i}", "workload_hash": "a" * 64, "metric": "test cost",
             "central_seed": 2 * i, "decentral_seed": 2 * i + 1,
             "central_value": str(10 + i), "decentral_value": str(8 + i)}
            for i in range(3)
        ],
    }


def encoded(value):
    raw = json.dumps(value).encode()
    return raw, hashlib.sha256(raw).hexdigest()


def test_pinned_evidence_and_paired_summary():
    raw, digest = encoded(document())
    result = parse_evidence(raw, digest)
    assert result["available"] and result["summary"]["count"] == 3
    assert result["summary"]["paired_central_minus_decentral"]["mean"] == "2"
    with pytest.raises(ValueError):
        parse_evidence(raw, "0" * 64)


def test_missing_approval_or_inconsistent_results_rejected():
    data = document()
    data["approval_reference"] = ""
    with pytest.raises(ValueError):
        parse_evidence(*encoded(data))
    data = document()
    data["records"][1]["central_seed"] = data["records"][0]["central_seed"]
    with pytest.raises(ValueError):
        parse_evidence(*encoded(data))


def test_optional_endpoint_never_fetches_when_unconfigured(monkeypatch):
    for name in ("SHA256", "BYTES", "PATH"):
        monkeypatch.delenv("MEDTEK_REPLICATION_EVIDENCE_" + name, raising=False)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        assert client.get("/api/simulation/replication-evidence").json()["available"] is False


def test_local_endpoint_checks_size_and_pin(monkeypatch, tmp_path):
    raw, digest = encoded(document())
    path = tmp_path / "results.json"
    path.write_bytes(raw)
    monkeypatch.setenv("MEDTEK_EVIDENCE_STORAGE_MODE", "local")
    monkeypatch.setenv("MEDTEK_REPLICATION_EVIDENCE_PATH", str(path))
    monkeypatch.setenv("MEDTEK_REPLICATION_EVIDENCE_SHA256", digest)
    monkeypatch.setenv("MEDTEK_REPLICATION_EVIDENCE_BYTES", str(len(raw)))
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        assert client.get("/api/simulation/replication-evidence").json()["available"]
        monkeypatch.setenv("MEDTEK_REPLICATION_EVIDENCE_SHA256", "0" * 64)
        assert client.get("/api/simulation/replication-evidence").status_code == 503
