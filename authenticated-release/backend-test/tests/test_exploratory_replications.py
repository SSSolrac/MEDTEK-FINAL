import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.exploratory_replications import METRICS, parse_summary, router


def document():
    stats = dict(count=30, mean=2, sample_sd=1, standard_error=0.2, minimum=1, maximum=3)
    metrics = {key: dict(unavailable_pairs=0, centralized=stats.copy(), decentralized=stats.copy(),
                         paired_central_minus_decentral=stats.copy()) for key in METRICS}
    return dict(schema='MEDTEK_EXPLORATORY_SUMMARY_V1', official=False, baseline_replaced=False,
                pairs=30, seed_start=42000, seed_end=42029, scope='COSTED476', metrics=metrics,
                manifest_sha256='a' * 64, code_sha256='b' * 64, workload_hash='c' * 64, boundary_hash='d' * 64)


def encoded(doc):
    raw = json.dumps(doc).encode()
    return raw, hashlib.sha256(raw).hexdigest()


def test_summary_only_returns_allowlisted_aggregates():
    doc = document()
    doc['private_raw_rows'] = ['not returned']
    doc['metrics']['LEAD_TIME']['centralized']['private'] = 'not returned'
    raw, digest = encoded(doc)
    result = parse_summary(raw, digest)
    assert 'private_raw_rows' not in result and 'private' not in result['metrics']['LEAD_TIME']['centralized']
    assert result['official'] is False and result['pairs'] == 30


def test_reject_tampering_nonfinite_and_wrong_scope():
    doc = document()
    raw, digest = encoded(doc)
    with pytest.raises(ValueError):
        parse_summary(raw, '0' * 64)
    doc['metrics']['LEAD_TIME']['centralized']['mean'] = float('nan')
    with pytest.raises(ValueError):
        parse_summary(*encoded(doc))
    doc = document()
    doc['official'] = True
    with pytest.raises(ValueError):
        parse_summary(*encoded(doc))


def test_optional_local_pin_and_invalid_file(tmp_path, monkeypatch):
    for key in ('MEDTEK_EXPLORATORY_SUMMARY_SHA256', 'MEDTEK_EXPLORATORY_SUMMARY_BYTES',
                'MEDTEK_EXPLORATORY_SUMMARY_PATH', 'MEDTEK_EVIDENCE_STORAGE_MODE'):
        monkeypatch.delenv(key, raising=False)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        assert client.get('/api/simulation/exploratory-replications').json() == {'available': False}
        raw, digest = encoded(document())
        path = tmp_path / 'summary.json'
        path.write_bytes(raw)
        monkeypatch.setenv('MEDTEK_EXPLORATORY_SUMMARY_PATH', str(path))
        monkeypatch.setenv('MEDTEK_EXPLORATORY_SUMMARY_SHA256', digest)
        monkeypatch.setenv('MEDTEK_EXPLORATORY_SUMMARY_BYTES', str(len(raw)))
        response = client.get('/api/simulation/exploratory-replications')
        assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
        path.write_bytes(raw[:-1] + b' ')
        assert client.get('/api/simulation/exploratory-replications').status_code == 503
