"""Collect verified local checkpoints into a compact exploratory summary."""
import argparse
import json
import math
from pathlib import Path
import re

if __package__:
    from .run_exploratory_replications import identity, sha, summarize, write_new, NETWORKS, ROOT
else:
    from run_exploratory_replications import identity, sha, summarize, write_new, NETWORKS, ROOT

METRICS = {'DELIVERY_SERVICE_LEVEL_OTIF', 'LEAD_TIME', 'ORDER_FULFILLMENT_RATE',
           'PRODUCT_AVAILABILITY', 'RESOURCE_UTILIZATION', 'STOCKOUT_OCCURRENCE', 'TOTAL_LOGISTICS_COST'}


def collect(parts):
    pairs, plans, common = [], [], None
    for folder, count in parts:
        folder = Path(folder)
        plan = json.loads((folder / 'plan.json').read_bytes())
        if not 1 <= count <= plan['pairs']:
            raise ValueError('Invalid checkpoint count')
        comparable = {k: v for k, v in plan.items() if k not in ('pairs', 'seed_start')}
        if common is None:
            common = comparable
        elif common != comparable:
            raise ValueError('Incompatible experiment plans')
        plans.append(identity(plan))
        for i in range(count):
            record = json.loads((folder / f'pair-{i:02d}.json').read_bytes())
            result = record['result']
            if (record['plan_id'] != identity(plan) or record['result_sha256'] != identity(result)
                    or result['seed'] != plan['seed_start'] + i):
                raise ValueError('Invalid checkpoint identity')
            pairs.append(result)
    seeds = [p['seed'] for p in pairs]
    if len(seeds) != 30 or sorted(seeds) != list(range(42000, 42030)):
        raise ValueError('Exactly 30 distinct planned seeds are required')
    pairs.sort(key=lambda p: p['seed'])
    for pair in pairs:
        networks = pair.get('networks')
        if not isinstance(networks, list) or [n.get('network') for n in networks] != list(NETWORKS):
            raise ValueError('Invalid paired network order')
        for network in networks:
            metrics = network.get('metrics')
            if (network.get('stock_checks') != 'PASS' or not isinstance(metrics, dict) or set(metrics) != METRICS
                    or any(v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v < 0)
                           for v in metrics.values())
                    or any(not re.fullmatch(r'[0-9a-f]{64}', str(network.get(k, '')))
                           for k in ('demand_hash', 'boundary_hash'))):
                raise ValueError('Invalid network evidence')
    workload = {n['demand_hash'] for p in pairs for n in p['networks']}
    boundary = {n['boundary_hash'] for p in pairs for n in p['networks']}
    if len(workload) != 1 or len(boundary) != 1 or any(len(p['networks']) != 2 for p in pairs):
        raise ValueError('Inconsistent workload or boundary')
    return dict(schema='MEDTEK_EXPLORATORY_SUMMARY_V1', official=False, baseline_replaced=False,
                pairs=len(pairs), scope=common['scope'], seed_start=min(seeds), seed_end=max(seeds),
                distribution=common['distribution'], manifest_sha256=common['manifest_sha256'],
                code_sha256=common['code_sha256'], plan_ids=plans,
                supplemental_source_sha256=identity({name: sha(ROOT / name) for name in (
                    'backend-test/analytics/simulation/kpi_contract.py',
                    'backend-test/services/scenario_repository.py', 'backend-test/requirements.runtime.txt')}),
                workload_hash=next(iter(workload)), boundary_hash=next(iter(boundary)),
                metrics=summarize(pairs),
                limitations=['Modeled customer transit and operating assumptions',
                             'Releases with the same SKU, region and demand day share a transit draw within each run',
                             'Capacity is reported, not enforced',
                             'Cost and service are conditional on the 476-SKU scope',
                             'No operational recommendation or company approval established'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--part', nargs=2, action='append', metavar=('DIRECTORY', 'COUNT'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = collect([(p, int(n)) for p, n in args.part])
    write_new(args.output, result)
    print('Verified 30 paired exploratory checkpoints')


if __name__ == '__main__':
    main()
