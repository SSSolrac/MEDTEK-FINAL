"""Verify hosted forecast behavior with local copies of the pinned private references.

No network requests, database writes, or product-level output are made.
"""
import argparse
from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend-test')]


def verify(runtime, references):
    os.environ['MEDTEK_EVIDENCE_STORAGE_MODE'] = 'local'
    os.environ['MEDTEK_ACTIVE_FORECAST_PATH'] = str(runtime / 'prepared-inputs/inputs/SCENARIO_A_FORECAST.csv')
    from api.active_forecast import FORECAST_SHA256, SELECTION_SHA256, evidence, router
    os.environ['MEDTEK_ACTIVE_SELECTION_PATH'] = str(runtime / 'state/blobs/sha256' / SELECTION_SHA256)
    os.environ['MEDTEK_REGIONAL_SHARES_PATH'] = str(runtime / 'prepared-inputs/inputs/references/shares.csv')
    from api import forecast_context as context
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    unit = (runtime / 'prepared-inputs/inputs/references/base_uom_evidence.csv').read_bytes()
    display = (references / 'medtek-product-display.csv').read_bytes()
    categories = (references / 'medtek-reconciled-categories.csv').read_bytes()
    pin = lambda raw: (hashlib.sha256(raw).hexdigest(), len(raw))
    blobs = {pin(unit): unit, pin(display): display}
    app = FastAPI()
    app.include_router(router)
    context.install_forecast_context(app, hosted=True, unit_pin=pin(unit),
                                     display_pin=pin(display), reconciled_pin=pin(categories))
    with patch.object(context, 'private_bytes', side_effect=lambda token, p: blobs[p]), \
         patch.object(context, 'private_provisional_bytes', return_value=categories), TestClient(app) as client:
        options = client.get('/api/forecast-options', params={'include_default_forecast': 'true'})
        options.raise_for_status()
        options = options.json()
        catalog = options['salesCategories']
        _, products, _, _, _ = evidence()
        units = context.unit_mapping(unit, products)
        assert len(catalog) == 758
        statuses = Counter(row['status'] for row in catalog.values())
        assert statuses == {'Provisional': 724, 'Unclassified': 33, 'Conflicting': 1}, statuses
        for group in sorted({row['group'] for row in catalog.values()}):
            response = client.get('/api/forecast-context', params=dict(product='All Products', period='2026',
                                  region='All Regions', category=group))
            if response.status_code == 400:
                assert not any(units[sku] for sku in catalog if catalog[sku]['group'] == group)
                continue
            response.raise_for_status()
            data = response.json()
            assert all(catalog[sku]['group'] == group for sku in data['members'])
            assert len(data['series']) == 52
            assert math.isclose(data['total'], sum(row['forecast'] for row in data['series']), rel_tol=1e-10)
        for view in ('weekly', 'monthly', 'annual'):
            response = client.get('/api/forecast-trace', params=dict(product='All Products', period='2026',
                                  region='All Regions', quantity='329', view=view))
            response.raise_for_status()
            data = response.json()
            assert all(row['category'] == catalog[row['product']]['group'] for row in data['matches'])
        export = client.get('/api/forecasts/export')
        export.raise_for_status()
        assert hashlib.sha256(export.content).hexdigest() == FORECAST_SHA256
    print('PASS: reconciled categories, unit-safe totals, trace views and forecast export')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--references', type=Path, required=True)
    args = parser.parse_args()
    verify(args.runtime.resolve(), args.references.resolve())
