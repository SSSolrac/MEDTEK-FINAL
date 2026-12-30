"""Optional, read-only exploratory summary. Never changes the saved baseline."""
import hashlib
import json
import math
import os
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter(prefix='/api')
MAX_BYTES = 1024 * 1024
METRICS = {'DELIVERY_SERVICE_LEVEL_OTIF', 'LEAD_TIME', 'ORDER_FULFILLMENT_RATE',
           'PRODUCT_AVAILABILITY', 'RESOURCE_UTILIZATION', 'STOCKOUT_OCCURRENCE', 'TOTAL_LOGISTICS_COST'}


def parse_summary(raw, digest):
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('Invalid summary identity')
    doc = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite value')))
    if (not isinstance(doc, dict) or doc.get('schema') != 'MEDTEK_EXPLORATORY_SUMMARY_V1'
            or doc.get('official') is not False or doc.get('baseline_replaced') is not False
            or doc.get('pairs') != 30 or doc.get('seed_start') != 42000 or doc.get('seed_end') != 42029
            or doc.get('scope') != 'COSTED476'):
        raise ValueError('Invalid exploratory scope')
    for key in ('manifest_sha256', 'code_sha256', 'workload_hash', 'boundary_hash'):
        if not isinstance(doc.get(key), str) or not re.fullmatch(r'[0-9a-f]{64}', doc[key]):
            raise ValueError('Invalid evidence lineage')
    metrics = doc.get('metrics')
    if not isinstance(metrics, dict) or set(metrics) != METRICS:
        raise ValueError('Invalid metric set')
    clean_metrics = {}
    for metric, row in metrics.items():
        if (not isinstance(row, dict) or type(row.get('unavailable_pairs')) is not int
                or not 0 <= row['unavailable_pairs'] <= 30):
            raise ValueError('Invalid metric count')
        count = 30 - row['unavailable_pairs']
        clean_row = {'unavailable_pairs': row['unavailable_pairs']}
        for key in ('centralized', 'decentralized', 'paired_central_minus_decentral'):
            stats = row.get(key)
            if count == 0 and stats is None:
                clean_row[key] = None
                continue
            if (not isinstance(stats, dict) or stats.get('count') != count or count < 2
                    or any(type(stats.get(k)) not in (int, float) or not math.isfinite(stats[k])
                           for k in ('mean', 'sample_sd', 'standard_error', 'minimum', 'maximum'))
                    or stats['sample_sd'] < 0 or stats['standard_error'] < 0
                    or not stats['minimum'] <= stats['mean'] <= stats['maximum']):
                raise ValueError('Invalid metric statistics')
            clean_row[key] = {k: stats[k] for k in ('count', 'mean', 'sample_sd', 'standard_error', 'minimum', 'maximum')}
        clean_metrics[metric] = clean_row
    return {'available': True, 'official': False, 'baseline_replaced': False, 'pairs': 30,
            'scope': 'COSTED476', 'seed_start': 42000, 'seed_end': 42029,
            'manifest_sha256': doc['manifest_sha256'], 'code_sha256': doc['code_sha256'],
            'workload_hash': doc['workload_hash'], 'boundary_hash': doc['boundary_hash'],
            'metrics': clean_metrics, 'sha256': digest}


@router.get('/simulation/exploratory-replications')
def exploratory_replications(request: Request, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    digest = os.getenv('MEDTEK_EXPLORATORY_SUMMARY_SHA256', '').strip()
    size = os.getenv('MEDTEK_EXPLORATORY_SUMMARY_BYTES', '').strip()
    path = os.getenv('MEDTEK_EXPLORATORY_SUMMARY_PATH', '').strip()
    if not digest and not size and not path:
        return {'available': False}
    try:
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or not size.isdecimal() or not 0 < int(size) <= MAX_BYTES:
            raise ValueError('Invalid pin')
        if os.getenv('MEDTEK_EVIDENCE_STORAGE_MODE', '').strip().lower() == 'supabase':
            from supabase_private_evidence import read_verified_bytes_at_path
            raw = read_verified_bytes_at_path(getattr(request.state, 'medtek_storage_access_token', None),
                                              digest, int(size), 'medtek-exploratory-replications.json')
        else:
            with Path(path).open('rb') as stream:
                raw = stream.read(MAX_BYTES + 1)
        if len(raw) != int(size):
            raise ValueError('Invalid size')
        return parse_summary(raw, digest)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, ArithmeticError):
        raise HTTPException(503, 'Exploratory evidence is unavailable or invalid.',
                            headers={'Cache-Control': 'no-store'}) from None
