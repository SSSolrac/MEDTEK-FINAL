"""Transparent cost/service dominance and manuscript benchmark evaluation.

No weights or composite score. Required service measures are lead time, OTIF,
stockout event rate, fulfillment, and availability. RU has no approved monotonic
comparison direction and is evaluated against its benchmark when available.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import pandas as pd

from analytics.simulation.kpi_contract import KPI_CODE_MAP

SCENARIOS = ('CENTRALIZED', 'DECENTRALIZED')
# One cent in PHP; service epsilon only addresses floating-point roundoff.
COST_TOLERANCE_PHP = 0.01
SERVICE_TOLERANCE = 1e-6
SERVICE_DIRECTIONS = {
    'LEAD_TIME': 'LOWER',
    'DELIVERY_SERVICE_LEVEL_OTIF': 'HIGHER',
    'STOCKOUT_EVENT_RATE': 'LOWER',
    'ORDER_FULFILLMENT_RATE': 'HIGHER',
    'PRODUCT_AVAILABILITY': 'HIGHER',
}
BENCHMARKS = {
    'DELIVERY_SERVICE_LEVEL_OTIF': (90, 100),
    'STOCKOUT_EVENT_RATE': (0, 5),
    'ORDER_FULFILLMENT_RATE': (95, 100),
    'PRODUCT_AVAILABILITY': (90, 100),
    'RESOURCE_UTILIZATION': (75, 85),
}


def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _cost_evidence(costs):
    required = {'Scenario', 'Scenario_Comparable_Logistics_Cost', 'Scenario_Comparable_Status'}
    if not required.issubset(costs.columns) or len(costs) != 2 or set(costs.Scenario) != set(SCENARIOS):
        return None, 'NOT_READY', None
    frame = costs.set_index('Scenario')
    statuses = frame.Scenario_Comparable_Status
    values = [_finite(frame.loc[scenario, 'Scenario_Comparable_Logistics_Cost']) for scenario in SCENARIOS]
    if not statuses.isin(['READY', 'PROVISIONAL']).all() or any(v is None for v in values):
        return None, 'NOT_READY', None
    difference = values[0] - values[1]
    winner = None if abs(difference) <= COST_TOLERANCE_PHP else SCENARIOS[1 if difference > 0 else 0]
    status = 'PROVISIONAL' if statuses.eq('PROVISIONAL').any() else 'READY'
    return winner, status, difference


def comparable_cost_winner(costs):
    """Compatibility entry point for the existing cost-only caller."""
    winner, status, _ = _cost_evidence(costs)
    return winner, status


def _kpi_records(kpis):
    """Accept stable codes or the current runner's exact CSV names."""
    required = {'Scenario', 'Value', 'Unit', 'Status'}
    if not required.issubset(kpis.columns) or not ({'KPI_Code', 'KPI'} & set(kpis.columns)):
        return {}, ['Service KPI columns are missing.']
    frame = kpis.copy()
    frame['_code'] = frame['KPI_Code'] if 'KPI_Code' in frame else frame['KPI'].map(KPI_CODE_MAP)
    records, issues = {}, []
    for scenario in SCENARIOS:
        for code in [*SERVICE_DIRECTIONS, 'RESOURCE_UTILIZATION']:
            matches = frame[frame.Scenario.eq(scenario) & frame._code.eq(code)]
            value = None
            if len(matches) == 1:
                row = matches.iloc[0]
                value = _finite(row.Value) if row.Status == 'READY' else None
                unit = str(row.Unit).strip().upper()
                valid_unit = unit in {'DAYS', 'DAY'} if code == 'LEAD_TIME' else unit in {'%', 'PERCENT', 'PERCENTAGE'}
                if not valid_unit or (code != 'LEAD_TIME' and value is not None and value > 100):
                    value = None
            if len(matches) > 1:
                issues.append(f'Duplicate {code} records for {scenario}.')
            records[(scenario, code)] = value
    return records, issues


@dataclass
class RecommendationResult:
    status: str
    recommended_scenario: str | None
    cost_winner: str | None
    service_winner: str | None
    recommendation_summary: str
    rationale: str
    cost_comparison_status: str
    service_comparison_status: str
    relative_evidence_direction: str | None
    benchmarks: dict
    service_directions: dict
    limitations: list[str]
    cost_difference_php: float | None

    def as_dict(self):
        return asdict(self)

    def persistence_fields(self):
        fields = ('status', 'recommended_scenario', 'cost_winner', 'service_winner',
                  'recommendation_summary', 'rationale', 'cost_comparison_status', 'service_comparison_status')
        return {name: getattr(self, name) for name in fields}


def build_recommendation(costs: pd.DataFrame, kpis: pd.DataFrame) -> RecommendationResult:
    cost_winner, cost_status, difference = _cost_evidence(costs)
    records, limitations = _kpi_records(kpis)
    benchmarks = {scenario: {} for scenario in SCENARIOS}
    for scenario in SCENARIOS:
        for code, (minimum, maximum) in BENCHMARKS.items():
            value = records.get((scenario, code))
            outcome = 'NOT_EVALUATED' if value is None else (
                'PASS' if minimum - SERVICE_TOLERANCE <= value <= maximum + SERVICE_TOLERANCE else 'FAIL')
            benchmarks[scenario][code] = {'status': outcome, 'value': value,
                                          'minimum': minimum, 'maximum': maximum, 'unit': '%'}
    missing = [code for code in SERVICE_DIRECTIONS
               if any(records.get((scenario, code)) is None for scenario in SCENARIOS)]
    if missing:
        limitations.append('Required shared READY service evidence unavailable: ' + ', '.join(missing) + '.')
    ru_values = [records.get((scenario, 'RESOURCE_UTILIZATION')) for scenario in SCENARIOS]
    if all(value is None for value in ru_values):
        limitations.append('Resource Utilization is NOT_EVALUATED in both scenarios; valid capacity evidence is unavailable. It is not counted as pass or fail.')
    elif any(value is None for value in ru_values):
        limitations.append('Resource Utilization is available in only one scenario; capacity evidence is not comparable.')
        missing.append('RESOURCE_UTILIZATION')
    directions = {}
    for code, direction in SERVICE_DIRECTIONS.items():
        central, decentral = [records.get((scenario, code)) for scenario in SCENARIOS]
        if central is None or decentral is None:
            directions[code] = 'NOT_EVALUATED'
        elif abs(central - decentral) <= SERVICE_TOLERANCE:
            directions[code] = 'TIE'
        else:
            better_central = central < decentral if direction == 'LOWER' else central > decentral
            directions[code] = SCENARIOS[0 if better_central else 1]
    service_status = 'NOT_READY' if missing or any('Duplicate' in issue for issue in limitations) else 'READY'
    service_winner = None
    if service_status == 'READY':
        for scenario in SCENARIOS:
            if all(v in {scenario, 'TIE'} for v in directions.values()) and scenario in directions.values():
                service_winner = scenario
    relative = cost_winner if cost_winner is not None and cost_winner == service_winner else None
    recommended = None
    if cost_status == 'NOT_READY' or service_status == 'NOT_READY':
        status = 'NOT_READY'
        reason = 'Required cost or service comparison evidence is unavailable.'
    elif cost_status == 'PROVISIONAL':
        status = 'PROVISIONAL'
        reason = 'Scenario-comparable cost still depends on provisional assumptions/models and pending approvals.'
    elif relative is None:
        status = 'PROVISIONAL'
        reason = ('Cost and service results indicate a trade-off; no approved weighting rule resolves it.'
                  if cost_winner is not None and service_winner is not None else
                  'A cost tie or mixed/tied service results provide no single supported cost-service winner; no weighted score is used.')
    else:
        winning_benchmarks = benchmarks[relative]
        required_pass = all(winning_benchmarks[code]['status'] == 'PASS'
                            for code in BENCHMARKS if code != 'RESOURCE_UTILIZATION')
        ru_acceptable = winning_benchmarks['RESOURCE_UTILIZATION']['status'] != 'FAIL'
        if required_pass and ru_acceptable:
            status, recommended = 'READY', relative
            reason = 'Required measurable service benchmarks are satisfied under the modeled conditions.'
        else:
            status = 'PROVISIONAL'
            reason = 'The stronger relative cost-service profile does not yet satisfy all applicable service benchmarks.'
    if recommended:
        summary = f'{recommended.title()} is recommended under the modeled conditions.'
    elif relative:
        summary = f'{relative.title()} currently shows the stronger relative cost-service profile. A final recommendation is withheld. ' + reason
    else:
        summary = 'No final scenario recommendation is issued; cost-service evidence is incomplete, tied, or indicates a trade-off.'
    details = [reason]
    if difference is not None:
        details.append('Comparable costs tie within PHP 0.01.' if cost_winner is None else
                       f'{cost_winner.title()} has lower {cost_status.lower()} scenario-comparable cost by PHP {abs(difference):,.2f}.')
    if relative and any(item['status'] == 'FAIL' for item in benchmarks[relative].values()):
        details.append('The relative winner does not meet all applicable service benchmarks.')
    if service_winner:
        details.append(f'{service_winner.title()} dominates the five required measurable service KPIs.')
    elif service_status == 'READY':
        details.append('Service measures are mixed or tied; neither scenario dominates.')
    labels = {'DELIVERY_SERVICE_LEVEL_OTIF': 'DSL', 'STOCKOUT_EVENT_RATE': 'Stockout rate',
              'ORDER_FULFILLMENT_RATE': 'OFR', 'PRODUCT_AVAILABILITY': 'Availability', 'RESOURCE_UTILIZATION': 'RU'}
    for scenario in SCENARIOS:
        details.append(scenario.title() + ' benchmarks: ' + ', '.join(
            f'{labels[code]} {outcome["status"]}' for code, outcome in benchmarks[scenario].items()) + '.')
    details.extend(limitations)
    return RecommendationResult(status, recommended, cost_winner, service_winner, summary,
        ' '.join(details), cost_status, service_status, relative, benchmarks, directions, limitations, difference)


def build_manuscript_recommendation(costs, kpis, *, evaluation=None):
    """Authoritative final recommendation gated by weighted evaluation.

    build_recommendation remains the original diagnostic cost/service comparison.
    Its winners, benchmarks, directions and limitations are retained unchanged.
    """
    from dataclasses import replace
    from analytics.simulation.weighted_evaluation import build_weighted_evaluation
    diagnostic = build_recommendation(costs, kpis)
    if evaluation is None:
        evaluation = build_weighted_evaluation(costs, kpis)
    elif evaluation.get('evaluation_status') == 'READY':
        # A READY label alone cannot authorize a winner from another workload
        # or from edited scores. Reuse the established scorer on these inputs.
        try:
            checked = build_weighted_evaluation(costs, kpis,
                scoring_rule=evaluation['scoring_rule'],
                cost_evidence_scope=evaluation.get('cost_evidence_scope', 'STRICT_OPERATIONAL'))
            matches = all(evaluation.get(key) == value for key, value in checked.items())
        except (ValueError, KeyError, TypeError):
            matches = False
        if not matches:
            from copy import deepcopy
            evaluation = deepcopy(evaluation)
            evaluation['evaluation_status'] = 'NOT_READY'
    winner = None
    status = 'NOT_READY'
    reason = 'Final manuscript-weighted recommendation is withheld: strict TLC, all seven KPI inputs and approved fixed normalization scales are required.'
    if evaluation['evaluation_status'] == 'READY' and evaluation.get('cost_evidence_scope', 'STRICT_OPERATIONAL') == 'STRICT_OPERATIONAL':
        difference = evaluation['score_difference']
        if abs(difference) <= SERVICE_TOLERANCE:
            status = 'PROVISIONAL'
            reason = 'Approved weighted scores tie; no final scenario is selected.'
        else:
            candidate = 'DECENTRALIZED' if difference > 0 else 'CENTRALIZED'
            scenario = next(s for s in evaluation['scenarios'] if s['scenario'] == candidate)
            acceptable = all(item['benchmark_status'] in {'PASS', 'NOT_APPLICABLE'} for item in scenario['items'])
            if acceptable:
                winner, status = candidate, 'READY'
                reason = f'{candidate.title()} is recommended under the modeled conditions using the approved manuscript-weighted rule.'
            else:
                status = 'PROVISIONAL'
                reason = 'The weighted leading scenario fails one or more manuscript-proposed service benchmarks; no final recommendation is issued.'
    evidence = (f'{diagnostic.relative_evidence_direction.title()} has the stronger diagnostic relative cost-service profile. '
                if diagnostic.relative_evidence_direction else 'Diagnostic cost/service evidence remains separate from weighted evaluation. ')
    decision = replace(diagnostic, status=status, recommended_scenario=winner,
        recommendation_summary=evidence + reason,
        rationale=diagnostic.rationale + ' ' + reason,
        limitations=diagnostic.limitations + ([reason] if status != 'READY' else []))
    return decision
