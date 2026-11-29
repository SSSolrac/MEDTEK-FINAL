#!/usr/bin/env python3
"""MedTek exploratory 2026 TLC + seven-KPI preview, never accepted cost evidence.

Pure calculations adapted from the user-supplied MedTek_Proposed_Complete_TLC
package. This read-only service never changes PROSPECTIVE_COST_V1 acceptance,
stored comparisons, or the frozen physical workload.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from collections import defaultdict
from pathlib import Path

C = 'CENTRALIZED'
D = 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'
SCENARIOS = (C, D)
REPORT_DAYS = 364
YEAR_DAYS = 365
COMPONENTS = ('SUPPLIER_INBOUND', 'CUSTOMER_DELIVERY', 'STOCK_TRANSFER',
              'INVENTORY_HOLDING', 'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS')
MANUAL = tuple(x for x in COMPONENTS if x != 'INVENTORY_HOLDING')
WEIGHTS = {'TOTAL_LOGISTICS_COST': 30, 'DELIVERY_SERVICE_LEVEL_OTIF': 20,
           'LEAD_TIME': 15, 'ORDER_FULFILLMENT_RATE': 15,
           'PRODUCT_AVAILABILITY': 10, 'STOCKOUT_EVENT_RATE': 5,
           'RESOURCE_UTILIZATION': 5}
LOWER = {'TOTAL_LOGISTICS_COST', 'LEAD_TIME', 'STOCKOUT_EVENT_RATE'}
HIGHER = {'DELIVERY_SERVICE_LEVEL_OTIF', 'ORDER_FULFILLMENT_RATE', 'PRODUCT_AVAILABILITY'}
CORE_KPIS = tuple(k for k in WEIGHTS if k not in {'TOTAL_LOGISTICS_COST', 'RESOURCE_UTILIZATION'})
BASIS = 'MANUAL_FULL_COMPONENT_PROPOSAL_NOT_SHIPMENT_PRICING'
OUTPUT_SCOPE = 'UNAPPROVED_EXPLORATORY_NOT_ACCEPTED_PROSPECTIVE_COST_V1'


class InvalidInput(ValueError):
    pass


def ensure(condition, message):
    if not condition:
        raise InvalidInput(message)


def numeric(value, *, positive=False):
    ensure(not isinstance(value, bool) and value not in ('', None), 'A finite numeric input is required')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise InvalidInput('A finite numeric input is required') from None
    ensure(math.isfinite(result) and (result > 0 if positive else result >= 0),
           'A finite ' + ('positive' if positive else 'nonnegative') + ' input is required')
    return result


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def load_json(path):
    with Path(path).open(encoding='utf-8-sig') as file:
        return json.load(file)


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False) + '\n', encoding='utf-8')


def rows_csv(path):
    with Path(path).open(newline='', encoding='utf-8-sig') as file:
        return list(csv.DictReader(file))


def write_csv(path, rows, cols):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def normalization_template():
    # References are proposed *before* comparing network outcomes, never
    # derived from the two current scenarios. No source-free cost/time limits.
    return {
        'scope': OUTPUT_SCOPE,
        'method': 'COMMON_FIXED_REFERENCES_NOT_TWO_CANDIDATE_MIN_MAX',
        'basis': 'RESEARCH_TEAM_PROPOSAL_PENDING_ADVISER_REVIEW',
        'rules': {
            code: ({'method': 'TARGET_RANGE', 'minimum_reference': 0,
                    'target_lower': 75, 'target_upper': 85, 'maximum_reference': 100,
                    'reference_basis': 'MANUSCRIPT_PROPOSED_BENCHMARK_NOT_ACCEPTED'}
                   if code == 'RESOURCE_UTILIZATION' else
                   {'method': 'LINEAR', 'lower_bound': 0,
                    'upper_bound': None if code in ('TOTAL_LOGISTICS_COST', 'LEAD_TIME') else 100,
                    'reference_basis': ('PHYSICAL_0_TO_100_PERCENT' if code not in
                                        ('TOTAL_LOGISTICS_COST', 'LEAD_TIME') else '')})
            for code in WEIGHTS}
    }


def validate_exposure_basis(register_rows, exposure_rows):
    """Verify owner review rows still match the independent Stage 2 quantity-day export."""
    def keyed(rows):
        result = {}
        for row in rows:
            key = (row.get('Scenario'), row.get('Product_ID'), row.get('UOM'))
            ensure(key[0] in SCENARIOS and all(nonblank(x) for x in key[1:]),
                   'Invalid independent exposure key')
            ensure(key not in result, 'Duplicate independent exposure identity')
            result[key] = row
        return result
    left, right = keyed(register_rows), keyed(exposure_rows)
    ensure(left.keys() == right.keys(), 'Review register no longer matches Stage 2 exposure product/UOM/scope')
    for key in left:
        a, b = numeric(left[key].get('Quantity_Days'), positive=True), numeric(right[key].get('Quantity_Days'), positive=True)
        ensure(math.isclose(a, b, rel_tol=1e-12, abs_tol=0.0),
               'Review quantity-days changed from validated Stage 2 exposure: '+str(key))
        ensure(right[key].get('Exposure_Readiness') == 'PASS',
               'Stage 2 exposure not independently reconciled for '+str(key))
    return len(left)


def compute_holding(register_rows, overrides, holding_cfg):
    ensure(holding_cfg.get('status') == 'PROPOSED_UNAPPROVED',
           'Holding assumptions must remain explicitly proposed and unapproved')
    details = {s: {'positive_states': 0, 'priced_states': 0, 'unpriced_states': 0,
                   'priced_product_rows': 0, 'quantity_days': 0., 'priced_value_days_php': 0.,
                   'partial_reference_php': None, 'full_holding_php': None,
                   'blockers': []} for s in SCENARIOS}
    override_by_key = {}
    for o in overrides:
        key = (o.get('Scenario'), o.get('Product_ID'), o.get('UOM'))
        ensure(key not in override_by_key, 'Duplicate valuation override key: '+str(key))
        ensure(key[0] in SCENARIOS and all(nonblank(v) for v in key[1:]),
               'Invalid override scenario/product/UOM')
        override_by_key[key] = o
    seen = set()
    qty_terms = defaultdict(list)
    price_terms = defaultdict(list)
    product_prices = defaultdict(list)
    for r in register_rows:
        s = r.get('Scenario')
        ensure(s in SCENARIOS, 'Unsupported valuation scenario')
        key = (s, r.get('Product_ID'), r.get('UOM'))
        ensure(key not in seen, 'Duplicate valuation register product per scenario/UOM: '+str(key))
        seen.add(key)
        qdays = numeric(r.get('Quantity_Days'), positive=True)
        states = int(numeric(r.get('Positive_Exposure_States'), positive=True))
        ensure(float(states) == numeric(r.get('Positive_Exposure_States')), 'Fractional count of exposure states')
        d = details[s]
        d['positive_states'] += states
        qty_terms[s].append(qdays)
        value, source = r.get('Supported_Unit_Value_PHP'), r.get('Source_Reference')
        ov = override_by_key.get(key)
        if ov and ov.get('Proposed_Unit_Value_PHP') not in (None, ''):
            value, source = ov.get('Proposed_Unit_Value_PHP'), ov.get('Source_Reference')
            ensure(nonblank(ov.get('Valuation_Boundary')), 'Override missing valuation boundary for '+str(key))
        try:
            value = numeric(value, positive=True)
            ensure(nonblank(source), 'Missing price source')
            ensure(nonblank(r.get('UOM')), 'Missing UOM')
        except InvalidInput:
            d['unpriced_states'] += states
            continue
        product_prices[(r.get('Product_ID'), r.get('UOM'))].append((s, value))
        d['priced_states'] += states
        d['priced_product_rows'] += 1
        price_terms[s].append(value * qdays)
    ensure(set(override_by_key).issubset(seen), 'An override does not match the input valuation register')
    for item, source_values in product_prices.items():
        if len({scenario for scenario, value in source_values}) > 1:
            first = source_values[0][1]
            ensure(all(math.isclose(value, first, rel_tol=1e-12, abs_tol=0) for _, value in source_values),
                   'One Product/UOM has inconsistent prices across scenarios: '+str(item))
    rate = holding_cfg.get('annual_rate')
    for s, d in details.items():
        d['quantity_days'] = math.fsum(qty_terms[s])
        d['priced_value_days_php'] = math.fsum(price_terms[s])
        if d['unpriced_states']:
            d['blockers'].append(f"{d['unpriced_states']} positive-exposure states have no traceable proposed unit price")
        if rate is None or rate == '':
            d['blockers'].append('Proposed annual holding rate is missing')
            continue
        r = numeric(rate, positive=True)
        ensure(r <= 1, 'Annual holding rate must be a proportion in (0,1]')
        require = {'FACILITY_WAREHOUSE','LOGISTICS_LABOUR','TRANSPORT','OTHER_LOGISTICS'}
        ensure(set(holding_cfg.get('exclusions', [])) >= require,
               'Holding rate excludes must prevent overlap with other cost components')
        ensure(nonblank(holding_cfg.get('reference')) and nonblank(holding_cfg.get('boundary_notes')),
               'Proposed holding rate requires a source and explicit boundary notes')
        d['partial_reference_php'] = d['priced_value_days_php'] * r / YEAR_DAYS
        if not d['blockers']:
            d['full_holding_php'] = d['partial_reference_php']
    return details


def compute_components(cost_rows, holding):
    results = {s: {'components': {}, 'total_php': None, 'blockers': []} for s in SCENARIOS}
    seen = set()
    for r in cost_rows:
        key = (r.get('Scenario'), r.get('Component'))
        ensure(key[0] in SCENARIOS and key[1] in MANUAL, 'Unknown scenario/component in costs')
        ensure(key not in seen, 'Duplicate scenario/component in costs: '+str(key))
        seen.add(key)
        out = results[key[0]]
        if r.get('Amount_PHP') in ('', None):
            out['blockers'].append(key[1]+': proposed full component cost is missing')
            continue
        amount = numeric(r['Amount_PHP'])
        ensure(all(nonblank(r.get(col)) for col in
                   ('Source_Reference','Estimation_Method','Charge_Boundary','Overlap_Review')),
               key[1]+': cost requires source, method, scope and overlap review')
        ensure(r.get('Evidence_Status') == 'PROPOSED_UNAPPROVED',
               'Do not use accepted/approved status in exploratory cost inputs')
        applicability = r.get('Applicability')
        ensure(applicability in ('APPLICABLE','NOT_APPLICABLE'), 'Invalid applicability')
        if applicability == 'NOT_APPLICABLE':
            ensure(amount == 0 and key[1] == 'STOCK_TRANSFER',
                   'Only explicitly out-of-scope stock transfer can be a zero N/A component')
        out['components'][key[1]] = amount
    for s, out in results.items():
        for c in MANUAL:
            if (s, c) not in seen:
                out['blockers'].append(c+': missing component row')
        hc = holding[s]['full_holding_php']
        if hc is None:
            out['blockers'].append('INVENTORY_HOLDING: '+('; '.join(holding[s]['blockers']) or 'incomplete'))
        else:
            out['components']['INVENTORY_HOLDING'] = hc
        if not out['blockers']:
            ensure(set(out['components']) == set(COMPONENTS), 'Incomplete seven-component total')
            out['total_php'] = math.fsum(out['components'].values())
    return results


def compute_utilization(resource_rows):
    output = {s: {'value_percent': None, 'blockers': [], 'resource_count': 0} for s in SCENARIOS}
    grouped = defaultdict(list)
    seen = set()
    for row in resource_rows:
        s = row.get('Scenario')
        ensure(s in SCENARIOS, 'Unsupported resource scenario')
        if any(row.get(f) in ('', None) for f in ('Resource_ID','Busy_Hours','Available_Hours')):
            output[s]['blockers'].append('A resource identity or busy/available HOURS value is missing')
            continue
        key = (s, row.get('Resource_ID'))
        ensure(key not in seen, 'Duplicate resource ID in scenario (shared capacity double count risk)')
        seen.add(key)
        busy = numeric(row['Busy_Hours'])
        available = numeric(row['Available_Hours'], positive=True)
        ensure(busy <= available, 'Resource busy time exceeds available time')
        ensure(numeric(row.get('Window_Days')) == REPORT_DAYS, 'Resource horizon must be 364 days')
        ensure(nonblank(row.get('Hub_ID')) and nonblank(row.get('Source_Reference'))
               and nonblank(row.get('Capacity_Assumption')),
               'Resource requires a hub and clearly identified proposed capacity source')
        ensure(row.get('Status') == 'PROPOSED_UNAPPROVED', 'Resources are not approved in this mode')
        grouped[s].append((busy, available))
    required_hubs = {C: {'MANILA'}, D: {'MANILA', 'CEBU', 'CDO', 'DAVAO'}}
    for s in SCENARIOS:
        actual_hubs = {r.get('Hub_ID') for r in resource_rows if r.get('Scenario') == s}
        if actual_hubs != required_hubs[s]:
            output[s]['blockers'].append('Missing or extra hub scope in resource assumptions: '+str(sorted(required_hubs[s] - actual_hubs)))
        if not grouped[s]:
            output[s]['blockers'].append('No complete proposed busy/available hours supplied')
        if not output[s]['blockers']:
            pairs = grouped[s]
            output[s]['value_percent'] = 100 * math.fsum(a for a,b in pairs) / math.fsum(b for a,b in pairs)
            output[s]['resource_count'] = len(pairs)
    return output


def validate_cache(summary, result):
    ensure(summary.get('counts',{}).get('demand_rows') == 71326 and
           summary.get('counts',{}).get('demand_quantity') == 316239.8449677472,
           'Cached workload differs from the validated 2026 frozen workload')
    ensure(summary.get('comparison_status') == result.get('Comparison_Status') ==
           'ALIGNED_FOR_ISOLATED_EVALUATION', 'Paired physical comparison is not aligned')
    checks = result.get('Comparison_Checks', [])
    ensure(len(checks) == 34 and all(x.get('Status') == 'PASS' for x in checks),
           'All 34 physical comparison checks must pass')
    actual = result.get('Scenarios', [])
    ensure(len(actual) == 2 and {s.get('Scenario_ID') for s in actual} == set(SCENARIOS)
           and all(s.get('Accounting_Status') == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY' for s in actual),
           'Both physical ledgers must reconcile')
    return {'comparison_checks': len(checks), 'demand_rows': summary['counts']['demand_rows'],
            'demand_units': summary['counts']['demand_quantity']}


def extract_service_kpis(result):
    # The actual paired_result stores raw KPI readings in the authoritative
    # seven-KPI evidence. Reuse those readings rather than inventing examples.
    evidence = result.get('Decision_Evidence',{}).get('Seven_KPI_Evidence')
    ensure(isinstance(evidence, list) and len(evidence) == 2,
           'Cached paired result has no two-scenario Seven_KPI_Evidence')
    out = {}
    for record in evidence:
        raw_s = record.get('scenario')
        s = C if raw_s == 'CENTRALIZED' else D if raw_s in ('DECENTRALIZED', D) else None
        ensure(s is not None and s not in out, 'Unexpected/duplicate raw KPI scenario')
        items = record.get('items', [])
        ensure(isinstance(items, list), 'KPI item list required')
        kpis = {}
        for item in items:
            code = item.get('kpi_code')
            if code not in CORE_KPIS:
                continue
            ensure(code not in kpis, 'Duplicate KPI code in cache')
            if item.get('raw_status') != 'READY' or item.get('raw_value') is None:
                kpis[code] = None
                continue
            val = numeric(item['raw_value'])
            if code != 'LEAD_TIME':
                ensure(val <= 100, 'Percentage KPI exceeds 100')
            kpis[code] = val
        out[s] = kpis
    ensure(set(out) == set(SCENARIOS), 'Both KPI scenario results required')
    return out


def normalize(code, value, rule):
    ensure(code in WEIGHTS and rule.get('reference_basis'),
           'A predeclared normalization rule and reference basis are required')
    if code == 'RESOURCE_UTILIZATION':
        ensure(rule.get('method') == 'TARGET_RANGE', 'Resource utilization requires fixed target range')
        minimum, low, high, maximum = (numeric(rule.get(k)) for k in
            ('minimum_reference','target_lower','target_upper','maximum_reference'))
        ensure(minimum < low <= high < maximum, 'Invalid common utilization target bounds')
        return (100 if low <= value <= high else
                100 * max(0., min(1., (value-minimum)/(low-minimum) if value < low else
                                      (maximum-value)/(maximum-high))))
    ensure(rule.get('method') == 'LINEAR', 'Other criteria require fixed linear references')
    lower, upper = numeric(rule.get('lower_bound')), numeric(rule.get('upper_bound'))
    ensure(lower < upper, 'Invalid fixed normalization interval')
    pct = min(1., max(0., (value-lower)/(upper-lower)))
    return 100. * (1. - pct if code in LOWER else pct)


def evaluate(costs, resources, service, scoring):
    result = dict(scope=OUTPUT_SCOPE, status='NOT_READY', preference=None,
                  scores={s: None for s in SCENARIOS}, score_delta_D_minus_C=None,
                  breakdown={s: {} for s in SCENARIOS}, blockers=[])
    ensure(scoring.get('scope') == OUTPUT_SCOPE and
           scoring.get('method') == 'COMMON_FIXED_REFERENCES_NOT_TWO_CANDIDATE_MIN_MAX',
           'Exploratory scoring requires explicitly fixed common rules')
    rules = scoring.get('rules', {})
    ensure(set(rules) == set(WEIGHTS), 'Exactly seven fixed-weight criteria required')
    for s in SCENARIOS:
        values = {'TOTAL_LOGISTICS_COST': costs[s]['total_php'],
                  'RESOURCE_UTILIZATION': resources[s]['value_percent']}
        values.update(service.get(s, {}))
        contributions = {}
        for code, weight in WEIGHTS.items():
            value = values.get(code)
            if value is None:
                result['blockers'].append(f'{s}/{code}: Missing complete scenario evidence')
                continue
            try:
                score = normalize(code, numeric(value), rules[code])
            except InvalidInput as exc:
                result['blockers'].append(f'{s}/{code}: {exc}')
                continue
            contributions[code] = dict(raw_value=value, normalized_score=score,
                                       weighted_contribution=score*weight/100, weight=weight)
        result['breakdown'][s] = contributions
        if len(contributions) == 7:
            result['scores'][s] = math.fsum(v['weighted_contribution'] for v in contributions.values())
    if not result['blockers']:
        c, d = result['scores'][C], result['scores'][D]
        delta = d-c
        result.update(status='EXPLORATORY_SCORING_COMPLETE_UNAPPROVED',
                      preference='TIE' if delta == 0 else D if delta > 0 else C,
                      score_delta_D_minus_C=delta)
    return result


def calculate_exploratory(directory=None):
    """Reload editable local files on every call; never execute or persist a simulation.

    manifest.json pins frozen evidence. Proposal values remain editable and are
    identified by their actual content digest, even if the human version is stale.
    No path is supplied by an HTTP client.
    """
    root = Path(directory or os.environ.get('MEDTEK_EXPLORATORY_INPUT_DIR') or
                Path(__file__).resolve().parents[1] / 'data/exploratory_decision/versions/proposed-v1')
    manifest_file = root / 'manifest.json'
    manifest = load_json(manifest_file)
    ensure(nonblank(manifest.get('version')) and manifest.get('status') == 'PROPOSED_UNAPPROVED',
           'An explicitly unapproved, versioned input manifest is required')
    frozen = root / 'frozen'
    required = {'paired_summary.json', 'paired_result.json', 'valuation_exposure_readiness.csv'}
    ensure(set(manifest.get('frozen_sha256', {})) == required, 'Complete frozen evidence fingerprints required')
    for name in required:
        ensure(sha(frozen/name) == manifest['frozen_sha256'][name], 'Frozen evidence fingerprint mismatch')
    inputs = root / 'proposed_inputs'
    register = root / 'sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv'
    paths = [manifest_file, register] + [inputs/name for name in (
        'component_costs.csv', 'holding_assumption.json', 'missing_valuation_overrides.csv',
        'resource_assumptions.csv', 'normalization_proposal.json')]
    before = {str(p.relative_to(root)): sha(p) for p in paths}
    raw = load_json(frozen/'paired_result.json')
    physical = validate_cache(load_json(frozen/'paired_summary.json'), raw)
    review_rows = rows_csv(register)
    exposure_count = validate_exposure_basis(review_rows, rows_csv(frozen/'valuation_exposure_readiness.csv'))
    cost_rows = rows_csv(inputs/'component_costs.csv')
    holding_cfg = load_json(inputs/'holding_assumption.json')
    normalization = load_json(inputs/'normalization_proposal.json')
    resources_rows = rows_csv(inputs/'resource_assumptions.csv')
    holding = compute_holding(review_rows, rows_csv(inputs/'missing_valuation_overrides.csv'), holding_cfg)
    costs = compute_components(cost_rows, holding)
    resources = compute_utilization(resources_rows)
    service = extract_service_kpis(raw)
    scoring = evaluate(costs, resources, service, normalization)
    # Keep all raw values visible even when a normalization/input gate fails.
    for scenario in SCENARIOS:
        values = dict(service[scenario], TOTAL_LOGISTICS_COST=costs[scenario]['total_php'],
                      RESOURCE_UTILIZATION=resources[scenario]['value_percent'])
        for code, weight in WEIGHTS.items():
            scoring['breakdown'][scenario].setdefault(code, dict(raw_value=values.get(code),
                normalized_score=None, weighted_contribution=None, weight=weight))
    ensure(all(sha(p) == before[str(p.relative_to(root))] for p in paths),
           'Inputs changed during calculation; retry with a stable revision')
    paired_ready = all(costs[s]['total_php'] is not None for s in SCENARIOS)
    difference = costs[D]['total_php'] - costs[C]['total_php'] if paired_ready else None
    fingerprint = hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
    blockers = [f'{s}: {b}' for s in SCENARIOS for b in costs[s]['blockers'] + resources[s]['blockers']]
    blockers += scoring['blockers']
    names = {C: 'Centralized', D: 'Decentralized', 'TIE': 'Tie'}
    if scoring['preference'] is None:
        tradeoff = 'The exploratory comparison is incomplete. Resolve the listed inputs before comparing weighted scores.'
    else:
        cost_side = C if difference > 0 else D if difference < 0 else 'TIE'
        price = f'{names[cost_side]} has PHP {abs(difference):,.2f} lower proposed TLC' if cost_side != 'TIE' else 'Proposed TLC is equal'
        delta_otif = service[D]['DELIVERY_SERVICE_LEVEL_OTIF']-service[C]['DELIVERY_SERVICE_LEVEL_OTIF']
        delta_lead = service[D]['LEAD_TIME']-service[C]['LEAD_TIME']
        preference = ('The weighted comparison is tied' if scoring['preference'] == 'TIE' else
                      f"{names[scoring['preference']]} leads by {abs(scoring['score_delta_D_minus_C']):.4f} points")
        tradeoff = (f'{price}. Decentralized minus Centralized service differences: OTIF {delta_otif:+.2f} percentage points; '
                    f'lead time {delta_lead:+.2f} days. {preference} under the proposed assumptions. '
                    'This is a provisional comparison; the final selection belongs to MedTek stakeholders.')
    result = dict(
        scope=OUTPUT_SCOPE, approval='NONE_RECORDED',
        exploratory_paired_TLC_status='COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED' if paired_ready else 'NOT_READY',
        strict_operational_TLC_status='NOT_READY', accepted_conditional_TLC_status='NOT_READY',
        accepted_conditional_recommendation='NOT_READY',
        assumption_status='PROPOSED_UNAPPROVED', assumption_version=manifest['version'],
        input_revision_sha256=fingerprint, cold_start='UNAPPROVED_EXPLORATORY_COLD_START',
        physical=physical, costs=costs, holding=holding, resource_assumptions=resources,
        actual_cached_service_kpis=service, exploratory_scoring=scoring,
        criteria=[dict(code=code, weight=weight, unit='PHP' if code == 'TOTAL_LOGISTICS_COST' else
                       'days' if code == 'LEAD_TIME' else '%') for code, weight in WEIGHTS.items()],
        exploratory_TLC_difference_D_minus_C_php=difference,
        calculation_readiness='COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED' if not blockers else 'NOT_READY',
        missing_inputs=blockers, tradeoff=tradeoff,
        provenance=dict(source_package=manifest.get('source_package'), source_package_sha256=manifest.get('source_package_sha256'),
            input_files_sha256=before, frozen_files_sha256=manifest['frozen_sha256'], exposure_product_rows=exposure_count,
            calculator_sha256=sha(__file__), reporting_days=REPORT_DAYS, holding_annual_day_denominator=YEAR_DAYS),
        assumption_evidence=dict(component_costs=cost_rows, holding=holding_cfg, resources=resources_rows, normalization=normalization),
        kpi_relationship=dict(
            observed_complement={s: math.isclose(service[s]['DELIVERY_SERVICE_LEVEL_OTIF']+service[s]['STOCKOUT_EVENT_RATE'],100,abs_tol=1e-12) for s in SCENARIOS},
            interpretation='Stockout is an immediate inventory shortage; OTIF is eventual full delivery within the original-order deadline. They are distinct definitions, not a formulaic complement. The frozen pair produces complementary rates. With the proposed 0–100 linear scales their normalized scores coincide, assigning 25% combined weight to the same observed ordering. This is correlated decision weight, not duplicated monetary cost; manuscript weights remain unchanged.',
            definition_sources=['analytics/simulation/kpi.py:_logical_demand_events', 'analytics/simulation/kpi.py:_logical_customer_orders']),
        limitations=['Component transport totals are proposed consolidated-cost proxies, not verified shipment tariffs or accepted PROSPECTIVE_COST_V1 evidence.',
                     'Proposed resource hours are workload/standard-time estimates, not measured utilization.',
                     'The five service KPIs describe the frozen unapproved cold-start experiment.',
                     'Adviser review is required for price proxies, operating-cost allocation, overlap boundaries and shared normalization references.'])
    # Fail before API serialization for overflow in any derived sum/product.
    try:
        json.dumps(result, allow_nan=False)
    except (ValueError, OverflowError) as exc:
        raise InvalidInput('Calculated output is nonfinite') from exc
    return result
