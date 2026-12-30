import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.collect_exploratory_replications import collect, METRICS
from ops.run_exploratory_replications import identity, summarize, write_new, NETWORKS


def make_part(folder, start, count):
    folder.mkdir()
    plan = dict(pairs=count, seed_start=start, scope='COSTED476', manifest_sha256='a' * 64,
                code_sha256='b' * 64, distribution='test')
    write_new(folder / 'plan.json', plan)
    for i in range(count):
        networks = [dict(network=network, demand_hash='c' * 64, boundary_hash='d' * 64,
                         stock_checks='PASS', metrics={key: x for key in METRICS})
                    for network, x in zip(NETWORKS, (i + 1, i + 2))]
        result = dict(seed=start + i, networks=networks)
        write_new(folder / f'pair-{i:02d}.json', dict(plan_id=identity(plan),
                  result_sha256=identity(result), result=result))
    return folder


def test_collect_distinct_pairs_and_preserve_baseline(tmp_path):
    a = make_part(tmp_path / 'a', 42000, 10)
    b = make_part(tmp_path / 'b', 42010, 20)
    result = collect([(a, 10), (b, 20)])
    assert result['pairs'] == 30 and not result['official'] and not result['baseline_replaced']
    assert result['metrics']['LEAD_TIME']['paired_central_minus_decentral']['mean'] == -1
    assert result['metrics']['LEAD_TIME']['centralized']['sample_sd'] > 0


def test_reject_tampered_checkpoint_and_duplicate_seeds(tmp_path):
    a = make_part(tmp_path / 'a', 42000, 15)
    b = make_part(tmp_path / 'b', 42000, 15)
    with pytest.raises(ValueError, match='distinct'):
        collect([(a, 15), (b, 15)])
    path = a / 'pair-00.json'
    record = json.loads(path.read_bytes())
    record['result']['networks'][0]['metrics']['LEAD_TIME'] = 999
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='identity'):
        collect([(a, 15), (b, 15)])


def test_missing_metrics_are_not_treated_as_zero():
    result = summarize([dict(networks=[dict(metrics={'cost': None}), dict(metrics={'cost': 10})])])
    assert result['cost']['centralized'] is None
    assert result['cost']['unavailable_pairs'] == 1
