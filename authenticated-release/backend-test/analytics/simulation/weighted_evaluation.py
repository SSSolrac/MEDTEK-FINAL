"""Independent seven-criterion weighted evaluation on approved fixed scales.

No scenario-derived bounds, benchmark-derived scales, cost substitution, omitted
criterion, capacity estimation, or redistribution of manuscript weights.
"""
from copy import deepcopy
import hashlib
import json
import math

from analytics.simulation.kpi_contract import KPI_CODE_MAP
from analytics.simulation.scoring_rules import WEIGHTS, DIRECTIONS, BENCHMARKS, manuscript_rule

SCENARIOS = ('CENTRALIZED', 'DECENTRALIZED')


def _number(value):
    import pandas as pd

    if pd.api.types.is_bool(value):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


def _json_safe(value):
    # Nonfinite reference inputs mean unresolved parameters, not scores/zeros.
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def validate_rule(rule):
    if not isinstance(rule, dict):
        raise ValueError('A scoring rule object is required.')
    rule = _json_safe(deepcopy(rule))
    if not isinstance(rule.get('scoring_rule_version'), str) or not rule['scoring_rule_version'].strip():
        raise ValueError('A scoring rule version is required.')
    items = rule.get('items', [])
    if len(items) != 7 or {item.get('kpi_code') for item in items} != set(WEIGHTS):
        raise ValueError('Exactly seven unique manuscript criteria are required.')
    if rule.get('missing_kpi_policy') != 'REQUIRE_ALL_SEVEN_NO_REWEIGHTING':
        raise ValueError('No approved alternative missing-KPI policy is configured.')
    for item in items:
        code = item['kpi_code']
        if item.get('weight') != WEIGHTS[code] or item.get('direction') != DIRECTIONS[code]:
            raise ValueError('Manuscript weights/directions cannot be replaced or redistributed.')
        if item.get('benchmark') != BENCHMARKS.get(code):
            raise ValueError('Manuscript benchmarks must remain separate and unchanged.')
        if item.get('benchmark_provenance') != ('MANUSCRIPT_PROPOSED_BENCHMARK' if code in BENCHMARKS else None):
            raise ValueError('Benchmark provenance must not imply a client-established standard.')
    if not math.isclose(sum(item['weight'] for item in items), 100, abs_tol=1e-9):
        raise ValueError('Manuscript weights must total 100%.')
    return rule


def _normalization(item, rule, *, allow_research=False):
    research = (allow_research and rule.get('status') == 'USER_AUTHORIZED_RESEARCH_ONLY'
                and item.get('normalization_status') == 'USER_AUTHORIZED_RESEARCH_ONLY')
    approved = rule.get('status') == 'APPROVED' and item.get('normalization_status') == 'APPROVED'
    if not (approved or research):
        return None, 'NOT_CONFIGURED' if not item.get('normalization_method') else 'NOT_READY', 'Normalization rule/configuration is not approved.'
    if any(not isinstance(value, str) or not value.strip() for value in
           [rule.get('provenance'), item.get('normalization_provenance')]):
        return None, 'NOT_READY', 'Approved normalization requires explicit provenance.'
    method = item.get('normalization_method')
    parameters = item.get('normalization_parameters', {})
    if not isinstance(parameters, dict):
        return None, 'NOT_READY', 'Normalization parameters must be a fixed reference object.'
    if method == 'FIXED_REFERENCE_LINEAR' and item['direction'] in {'LOWER', 'HIGHER'}:
        lower, upper = (_number(parameters.get(key)) for key in ['lower_bound', 'upper_bound'])
        if lower is None or upper is None or not 0 <= lower < upper or parameters.get('clamp') is not True:
            return None, 'NOT_READY', 'Fixed finite nonnegative lower/upper references and explicit clamping are required.'
        def score(value):
            proportion = (value - lower) / (upper - lower)
            proportion = 1 - proportion if item['direction'] == 'LOWER' else proportion
            return 100 * min(1, max(0, proportion))
        return score, 'READY_RESEARCH_ONLY' if research else 'READY', None
    if method == 'FIXED_TARGET_RANGE' and item['direction'] == 'TARGET_RANGE':
        values = [_number(parameters.get(key)) for key in ['minimum_reference', 'target_lower', 'target_upper', 'maximum_reference']]
        if any(value is None for value in values) or not 0 <= values[0] < values[1] <= values[2] < values[3] or parameters.get('clamp') is not True:
            return None, 'NOT_READY', 'Fixed target band, exterior references and explicit clamping are required.'
        minimum, low, high, maximum = values
        def score(value):
            if low <= value <= high:
                return 100.0
            proportion = (value - minimum) / (low - minimum) if value < low else (maximum - value) / (maximum - high)
            return 100 * min(1, max(0, proportion))
        return score, 'READY_RESEARCH_ONLY' if research else 'READY', None
    return None, 'NOT_READY', 'Unsupported normalization method; scenario min-max is prohibited.'


def _raw_evidence(costs, kpis, scenario, code, cost_evidence_scope='STRICT_OPERATIONAL'):
    if code == 'TOTAL_LOGISTICS_COST':
        conditional = cost_evidence_scope == 'CONDITIONAL_SCENARIO_ONLY'
        value_col, status_col = (('Conditional_Total_Logistics_Cost', 'Conditional_TLC_Status') if conditional
                                 else ('Total_Logistics_Cost', 'TLC_Status'))
        required = {'Scenario', value_col, status_col}
        if not required.issubset(costs.columns):
            return None, 'NOT_READY', 'PHP', 'Complete scoped TOTAL_LOGISTICS_COST record is missing; comparable cost is diagnostic only.'
        matches = costs[costs.Scenario.eq(scenario)]
        unit = 'PHP'
    else:
        if not {'Scenario', 'Value', 'Status', 'Unit'}.issubset(kpis.columns):
            return None, 'NOT_READY', None, 'KPI evidence fields are missing.'
        frame = kpis.copy()
        if 'KPI_Code' in frame:
            frame['_code'] = frame.KPI_Code
        elif 'KPI' in frame:
            frame['_code'] = frame.KPI.map(KPI_CODE_MAP)
        else:
            return None, 'NOT_READY', None, 'Stable KPI code/name is missing.'
        matches = frame[frame.Scenario.eq(scenario) & frame._code.eq(code)]
        value_col, status_col, unit = 'Value', 'Status', None
    if len(matches) != 1:
        return None, 'NOT_READY', unit, 'Exactly one raw evidence record is required.'
    row = matches.iloc[0]
    if code == 'TOTAL_LOGISTICS_COST' and cost_evidence_scope == 'STRICT_OPERATIONAL':
        import pandas as pd

        provisional = row.get('Provisional_Flag', False)
        if pd.isna(provisional) or str(provisional).strip().upper() not in {'FALSE', '0'}:
            return None, 'NOT_READY', 'PHP', 'Provisional or unknown cost evidence cannot establish strict TLC.'
    if code == 'TOTAL_LOGISTICS_COST' and cost_evidence_scope == 'CONDITIONAL_SCENARIO_ONLY':
        binding = row.get('Conditional_Cost_Inputs_SHA256')
        if (row.get('Conditional_Cost_Contract_Version') != 'PROSPECTIVE_COST_V1'
                or row.get('Conditional_Cost_Evidence_Scope') != 'ACCEPTED_SCENARIO_ONLY_NOT_OPERATIONAL'
                or row.get('Conditional_Cost_Boundary') != 'FULL_LOGISTICS_COST_NOT_INCREMENTAL'
                or not isinstance(binding, str) or len(binding) != 64
                or not isinstance(row.get('Conditional_Cost_Blockers'), list)
                or bool(row.get('Conditional_Cost_Blockers'))):
            return None, 'NOT_READY', 'PHP', 'Complete validated conditional cost contract and input binding are required.'
    value, status = _number(row[value_col]), str(row[status_col])
    unit = str(row.get('Currency', 'PHP')) if code == 'TOTAL_LOGISTICS_COST' else str(row.Unit)
    unit_valid = unit.upper() in ({'DAYS', 'DAY'} if code == 'LEAD_TIME' else {'PHP'} if code == 'TOTAL_LOGISTICS_COST' else {'%', 'PERCENT', 'PERCENTAGE'})
    valid_value = value is not None and value >= 0 and (code in {'TOTAL_LOGISTICS_COST', 'LEAD_TIME'} or value <= 100)
    expected_status = ('CONDITIONAL_SCENARIO_COST_READY' if code == 'TOTAL_LOGISTICS_COST'
                       and cost_evidence_scope == 'CONDITIONAL_SCENARIO_ONLY' else 'READY')
    if status != expected_status or not valid_value or not unit_valid:
        reason = 'Raw evidence requires READY status, a valid finite value and the correct unit.'
        if code == 'TOTAL_LOGISTICS_COST':
            reason += ' Scenario-comparable cost never substitutes for strict TLC.'
        if code == 'RESOURCE_UTILIZATION':
            reason += ' A defensible capacity denominator is required; its 5% weight is retained.'
        return value, status, unit, reason
    return value, status, unit, None


def build_weighted_evaluation(costs, kpis, *, scoring_rule=None, cost_evidence_scope='STRICT_OPERATIONAL'):
    if cost_evidence_scope not in {'STRICT_OPERATIONAL', 'CONDITIONAL_SCENARIO_ONLY'}:
        raise ValueError('Explicit supported cost evidence scope required.')
    rule = validate_rule(manuscript_rule() if scoring_rule is None else scoring_rule)
    result = {
        'evaluation_status': 'NOT_READY', 'scoring_rule_version': rule['scoring_rule_version'],
        'cost_evidence_scope': cost_evidence_scope,
        'scoring_rule': rule, 'scoring_rule_sha256': hashlib.sha256(json.dumps(rule, sort_keys=True, allow_nan=False).encode()).hexdigest(),
        'missing_kpi_policy': rule['missing_kpi_policy'], 'scenarios': [],
        'centralized_score': None, 'decentralized_score': None, 'score_difference': None,
        'evaluation_blockers': [], 'missing_evidence': [], 'normalization_blockers': [],
    }
    for scenario in SCENARIOS:
        items = []
        for definition in rule['items']:
            code = definition['kpi_code']
            value, raw_status, unit, raw_blocker = _raw_evidence(costs, kpis, scenario, code, cost_evidence_scope)
            normalize, normalization_status, normalization_blocker = _normalization(
                definition, rule, allow_research=cost_evidence_scope == 'CONDITIONAL_SCENARIO_ONLY')
            benchmark = definition['benchmark']
            benchmark_status = 'NOT_APPLICABLE' if benchmark is None else 'NOT_EVALUATED'
            if benchmark is not None and raw_blocker is None:
                passed = ('minimum' not in benchmark or value >= benchmark['minimum']) and ('maximum' not in benchmark or value <= benchmark['maximum'])
                benchmark_status = 'PASS' if passed else 'FAIL'
            blockers = [reason for reason in [raw_blocker, normalization_blocker] if reason]
            if raw_blocker:
                result['missing_evidence'].append({'scenario': scenario, 'kpi_code': code, 'reason': raw_blocker})
            if normalization_blocker:
                result['normalization_blockers'].append({'scenario': scenario, 'kpi_code': code, 'reason': normalization_blocker})
            score = normalize(value) if not blockers else None
            item = {**deepcopy(definition), 'raw_value': value, 'raw_status': raw_status, 'unit': unit,
                'normalization_status': normalization_status, 'normalized_score': score,
                'weighted_contribution': score * definition['weight'] / 100 if score is not None else None,
                'benchmark_status': benchmark_status, 'blocker': ' | '.join(blockers) or None,
                'evidence_source': (('CONDITIONAL_SCENARIO_TOTAL_LOGISTICS_COST' if cost_evidence_scope == 'CONDITIONAL_SCENARIO_ONLY'
                                    else 'STRICT_TOTAL_LOGISTICS_COST') if code == 'TOTAL_LOGISTICS_COST' else 'SIMULATION_KPI_RECORD'),
                'evaluation_item_status': 'READY' if not blockers else 'NOT_READY'}
            items.append(item)
            result['evaluation_blockers'].extend(f'{scenario}/{code}: {reason}' for reason in blockers)
        complete = all(item['evaluation_item_status'] == 'READY' for item in items)
        result['scenarios'].append({'scenario': scenario, 'evaluation_status': 'READY' if complete else 'NOT_READY',
                                   'items': items, 'overall_score': sum(item['weighted_contribution'] for item in items) if complete else None})
    if all(scenario['evaluation_status'] == 'READY' for scenario in result['scenarios']):
        result['evaluation_status'] = 'READY'
        result['centralized_score'], result['decentralized_score'] = [scenario['overall_score'] for scenario in result['scenarios']]
        # Positive means Decentralized scored higher; no inverted cost semantics.
        result['score_difference'] = result['decentralized_score'] - result['centralized_score']
    return result
