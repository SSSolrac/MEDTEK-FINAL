"""Run explicitly authorized, local exploratory paired simulations.

Reads the pinned COSTED476 projection. Never writes the source package, a
database, an official result, or the deployed advisory. Outputs compact local
checkpoints so an interrupted run can resume with the same plan.
"""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import sys
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend-test')]

from governed.adapter import Adapter, canonical, identity, sha
from governed.engine_bridge import PairedExperimentEngine
from governed.metrics import compute
from research.sensitivity import compare, validate_fixture_events

MANIFEST_SHA = '13a01408000b0ba8a8f4ce81c2f6db4880962629f0b4f636ceb01aebb6bc53d4'
NETWORKS = ('CENTRALIZED', 'DECENTRALIZED')


def code_identity():
    files = [Path(__file__).resolve(), *sorted((ROOT / 'backend-test/governed').glob('*.py')),
             ROOT / 'backend-test/research/sensitivity.py', ROOT / 'backend-test/whatif/engine.py',
             ROOT / 'backend-test/compliance/direct_engine.py',
             ROOT / 'backend-test/analytics/simulation/engine.py',
             ROOT / 'backend-test/analytics/simulation/kpi.py']
    return identity({str(p.relative_to(ROOT)): sha(p) for p in files})


def run_pair(translations, seed):
    pair = []
    for source in translations:
        t = copy.deepcopy(source)
        refs = copy.deepcopy(t.frames)
        # The inherited engine requires APPROVED for an executable edge. This
        # transient adapter flag permits this explicitly authorized experiment
        # only. The source routes and all company approval states remain unchanged.
        if not refs['supplier_routes'].Status.eq('PENDING_APPROVAL').all():
            raise ValueError('Unexpected supplier route provenance')
        refs['supplier_routes']['Status'] = 'APPROVED'
        engine = PairedExperimentEngine(scenario=t.config['network'], whatif_values=t.values,
                                        demand=t.demand, random_seed=seed, **refs)
        events, snapshot = engine.run()
        validate_fixture_events(t, engine, events, snapshot)
        metrics = compute(events, snapshot, t, cost_boundary_approved=False)
        values = {x['code']: x['value'] for x in metrics['kpis']}
        components = metrics['cost_components']
        modeled_cost = (math.fsum(x['value'] for x in components)
                        if all(x['value'] is not None for x in components) else None)
        pair.append(dict(network=t.config['network'], profile_id=t.lineage['profile_id'],
                         demand_hash=t.lineage['engine_demand_sha256'],
                         boundary_hash=identity(t.cost_boundary),
                         period_days=t.values['evaluation_horizon_days'], metrics=values,
                         modeled_cost_subtotal=metrics['partial_cost_subtotal'],
                         complete_modeled_cost=modeled_cost,
                         cost_components={x['code']: x['value'] for x in components},
                         capacity=metrics['resource'], stock_checks='PASS'))
    if pair[0]['demand_hash'] != pair[1]['demand_hash'] or pair[0]['boundary_hash'] != pair[1]['boundary_hash']:
        raise ValueError('Paired workload or cost boundary differs')
    return dict(seed=seed, networks=pair, comparison=compare(*pair))


def summarize(pairs):
    def describe(values):
        if not values:
            return None
        sd = stdev(values) if len(values) > 1 else None
        return dict(count=len(values), mean=mean(values), sample_sd=sd,
                    standard_error=None if sd is None else sd / math.sqrt(len(values)),
                    minimum=min(values), maximum=max(values))
    result = {}
    codes = sorted({k for p in pairs for n in p['networks'] for k in n['metrics']})
    for code in codes:
        rows = [(p['networks'][0]['metrics'].get(code), p['networks'][1]['metrics'].get(code)) for p in pairs]
        usable = [(a, b) for a, b in rows if a is not None and b is not None]
        result[code] = dict(centralized=describe([a for a, _ in usable]),
                            decentralized=describe([b for _, b in usable]),
                            paired_central_minus_decentral=describe([a-b for a, b in usable]),
                            unavailable_pairs=len(rows)-len(usable))
    return result


def write_new(path, value):
    raw = canonical(value)
    with path.open('xb') as stream:
        stream.write(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--authorize-exploratory', action='store_true', required=True)
    parser.add_argument('--pairs', type=int, default=30, choices=range(1, 31))
    parser.add_argument('--seed-start', type=int, default=42000)
    args = parser.parse_args()
    package = args.package.resolve(strict=True)
    output = args.output.resolve()
    if output == package or package in output.parents:
        parser.error('Output must be outside the source package')
    if not 0 <= args.seed_start <= 2**32 - args.pairs:
        parser.error('Invalid seed range')
    if sha(package / 'PREPARATION_MANIFEST.json') != MANIFEST_SHA:
        raise ValueError('Preparation manifest identity mismatch')
    from governed.service import environment
    plan = dict(schema='MEDTEK_EXPLORATORY_PAIRED_V1', scope='COSTED476',
                manifest_sha256=MANIFEST_SHA, code_sha256=code_identity(),
                environment=environment(), python=platform.python_version(), pairs=args.pairs,
                seed_start=args.seed_start, authorization='USER_AUTHORIZED_LOCAL_EXPLORATORY',
                distribution='Existing modeled uniform customer transit; paired common random numbers',
                official=False, baseline_replaced=False)
    plan_id = identity(plan)
    output.mkdir(parents=True, exist_ok=True)
    plan_file = output / 'plan.json'
    if plan_file.exists():
        if json.loads(plan_file.read_bytes()) != plan:
            raise ValueError('Existing output belongs to a different plan')
    else:
        write_new(plan_file, plan)
    adapter = Adapter(package)
    translations = [adapter.load(n, 'COSTED476') for n in NETWORKS]
    if translations[0].lineage['engine_demand_sha256'] != translations[1].lineage['engine_demand_sha256']:
        raise ValueError('Source workload mismatch')
    pairs = []
    for index in range(args.pairs):
        seed = args.seed_start + index
        path = output / f'pair-{index:02d}.json'
        if path.exists():
            checkpoint = json.loads(path.read_bytes())
            if checkpoint['plan_id'] != plan_id or checkpoint['result']['seed'] != seed or identity(checkpoint['result']) != checkpoint['result_sha256']:
                raise ValueError('Checkpoint identity mismatch')
            result = checkpoint['result']
        else:
            result = run_pair(translations, seed)
            write_new(path, dict(plan_id=plan_id, result_sha256=identity(result), result=result))
        pairs.append(result)
        print(f'Completed paired repetition {index+1}/{args.pairs}', flush=True)
    summary = dict(plan_id=plan_id, pairs=len(pairs), metrics=summarize(pairs),
                   interpretation='Exploratory modeled variability only; not observed operations or approved decision evidence')
    path = output / 'summary.json'
    if path.exists():
        if json.loads(path.read_bytes()) != summary:
            raise ValueError('Existing summary mismatch')
    else:
        write_new(path, summary)
    print('Summary saved locally', flush=True)


if __name__ == '__main__':
    main()
