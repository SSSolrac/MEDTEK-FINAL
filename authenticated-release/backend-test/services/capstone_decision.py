"""Decision evidence and analytic sensitivity, isolated from operational runners."""
import json
import math

import pandas as pd

from analytics.simulation.kpi import _logical_customer_orders, calculate_stockout_occurrence
from services.capstone_cost_evidence import tolerance_adjusted_stockout_rate
from analytics.simulation.scoring_rules import WEIGHTS
from analytics.simulation.weighted_evaluation import build_weighted_evaluation

ALIGNED = 'ALIGNED_FOR_ISOLATED_EVALUATION'
DIMENSIONS = ('SUPPLIER_LEAD_TIME', 'INBOUND_FREIGHT', 'CUSTOMER_DELIVERY_COST',
              'HOLDING_COST', 'FACILITY_COST', 'RESOURCE_CAPACITY', 'SCORING')


def scoring_rule(tables):
    rows = pd.DataFrame(tables.get('decision_rules', []))
    if rows.empty:
        return None
    if len(rows) != 1 or set(rows.columns) != {'Rule_JSON'}:
        raise ValueError('decision_rules requires exactly one Rule_JSON record.')
    rule = json.loads(rows.iloc[0].Rule_JSON)
    if not isinstance(rule, dict):
        raise ValueError('Rule_JSON must encode a scoring rule object.')
    return rule


def order_diagnostics(events):
    orders = _logical_customer_orders(events)
    count = len(orders)
    complete = int(orders.In_Full_Flag.sum()) if count else 0
    lead_sample = int((orders.In_Full_Flag & orders.Completion_Lead_Time_Days.notna()).sum()) if count else 0
    stockouts, raw_rate = calculate_stockout_occurrence(events)
    adjusted = tolerance_adjusted_stockout_rate(events)
    return dict(Logical_Orders=count, Completed_Orders=complete, Incomplete_Orders=count-complete,
        Lead_Time_Sampled_Orders=lead_sample, Lead_Time_Denominator='COMPLETED_LOGICAL_ORDERS_ONLY', OTIF_Denominator='ALL_LOGICAL_ORDERS',
        Lead_Time_Selection_Risk='INCOMPLETE_ORDERS_EXCLUDED' if complete < count else 'NONE_OBSERVED',
        Stockout_Logical_Count=stockouts.value,
        Stockout_Logical_Rate=adjusted['Stockout_Event_Rate_Percent'],
        Stockout_Logical_Rate_Tolerance=adjusted['Quantity_Tolerance'],
        Raw_Stockout_Logical_Rate=raw_rate.value,
        Tolerance_Adjusted_Stockout_Count=adjusted['Stockout_Logical_Count_Tolerance_Adjusted'],
        Logical_Order_Denominator=adjusted['Logical_Order_Denominator'],
        Stockout_Scoring_Criterion='STOCKOUT_EVENT_RATE',
        Stockout_Definition='Existing logical-order stockout rate; the count remains a separate KPI.',
        Fulfillment_Definition='Existing immediate fulfilled quantity / requested quantity; later backorder release does not rewrite this KPI.')


def conditional_preference(weighted, comparison_status, acceptance, fingerprints, diagnostics):
    """Never relabel provisional costs, unknown capacity or KPI values as READY.

    Even a complete scored pair is conditional on explicit acceptance of its
    actual input fingerprints and assumptions; strict recommendation is separate.
    """
    blockers = []
    if comparison_status != ALIGNED:
        blockers.append('SCENARIO_METHODOLOGY_NOT_ALIGNED')
    if weighted['evaluation_status'] != 'READY':
        blockers.append('ALL_SEVEN_SUPPORTED_KPIS_AND_ACCEPTED_FIXED_SCALES_REQUIRED')
    if weighted.get('cost_evidence_scope') == 'CONDITIONAL_SCENARIO_ONLY':
        from services.prospective_costing import VERSION
        if (fingerprints.get('Conditional_Manifest_Version') != VERSION
                or not isinstance(fingerprints.get('Conditional_Inputs_SHA256'), str)
                or len(fingerprints['Conditional_Inputs_SHA256']) != 64):
            blockers.append('VERSIONED_CONDITIONAL_INPUT_MANIFEST_REQUIRED')
    rows = pd.DataFrame(acceptance)
    required = {'Central_Inputs_SHA256', 'Direct_Inputs_SHA256', 'Assumptions_Reference',
                'Acceptance_Reference', 'Accepted_By', 'Status', 'Incomplete_Order_Lead_Time_Accepted'}
    if len(rows) != 1 or not required.issubset(rows.columns):
        blockers.append('FINGERPRINT_BOUND_SCENARIO_ASSUMPTION_ACCEPTANCE_REQUIRED')
    else:
        row = rows.iloc[0]
        if row.Status != 'ACCEPTED_FOR_SCENARIO_ANALYSIS' or any(
            not isinstance(row[k], str) or not row[k].strip()
            for k in ['Assumptions_Reference', 'Acceptance_Reference', 'Accepted_By']):
            blockers.append('EXPLICIT_SCENARIO_ASSUMPTION_ACCEPTANCE_REQUIRED')
        if any(row.get(k) != fingerprints[k] for k in fingerprints):
            blockers.append('SCENARIO_ACCEPTANCE_INPUT_BINDING_MISMATCH')
        if any(d['Incomplete_Orders'] for d in diagnostics.values()) and not (pd.api.types.is_bool(row.Incomplete_Order_Lead_Time_Accepted) and bool(row.Incomplete_Order_Lead_Time_Accepted)):
            blockers.append('INCOMPLETE_ORDER_LEAD_TIME_SELECTION_MUST_BE_ACCEPTED')
    delta = weighted['score_difference']
    choice = None if blockers else ('TIE' if delta == 0 else 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB' if delta > 0 else 'CENTRALIZED')
    return dict(Status='NOT_READY' if blockers else 'CONDITIONAL_SCENARIO_PREFERENCE',
                Preferred_Scenario=choice, Blockers=blockers,
                Evidence_Scope='SUPPLIED_SCENARIO_ONLY; NEVER_VERIFIED_OPERATIONAL_EVIDENCE',
                Strict_Recommendation_Status='NOT_READY')


def _finite(value):
    if pd.api.types.is_bool(value):
        raise ValueError('Sensitivity quantities must be finite numbers, not booleans.')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Sensitivity quantities must be finite.')
    return result


def sensitivity_support(cases, comparison_status, fingerprints=None):
    """Explicit affine cost-difference model only; no guessed ranges or reruns.

    Delta(x) = intercept + slope*x, decentralized minus centralized PHP.
    The accepted equation must cover complete paired cost boundaries. Holding
    slope can be supplied as delta inventory value * horizon / 365, supported by
    the cited inventory evidence. These are cost switches, never overall winners.
    """
    rows = pd.DataFrame(cases)
    if not rows.empty and ('Dimension' not in rows or not rows.Dimension.isin(DIMENSIONS).all()):
        raise ValueError('Sensitivity cases require a recognized dimension.')
    outputs = []
    for dimension in DIMENSIONS:
        selected = rows[rows.Dimension.eq(dimension)] if 'Dimension' in rows else pd.DataFrame()
        result = dict(Dimension=dimension, Status='NOT_READY', Blockers=[], Switching_Threshold=None,
                      Preferred_Scenario_Changes=None, Scope='ANALYTIC_COST_ONLY')
        if selected.empty:
            result['Blockers'].append('SUPPORTED_RANGE_AND_RESPONSE_EVIDENCE_REQUIRED')
        elif dimension not in {'INBOUND_FREIGHT', 'CUSTOMER_DELIVERY_COST', 'HOLDING_COST', 'FACILITY_COST'}:
            result['Blockers'].append('VALIDATED_PAIRED_RESPONSE_OR_APPROVED_SCORING_VARIANTS_REQUIRED')
        elif comparison_status != ALIGNED:
            result['Blockers'].append('SCENARIO_METHODOLOGY_NOT_ALIGNED')
        else:
            required = {'Range_Min', 'Range_Max', 'Delta_Intercept_PHP', 'Delta_Slope_PHP_Per_Unit',
                'Parameter_Unit', 'Evidence_Source', 'Acceptance_Reference', 'Status', 'Cost_Boundary'}
            if len(selected) != 1 or not required.issubset(selected.columns):
                result['Blockers'].append('ONE_COMPLETE_SUPPORTED_RANGE_EQUATION_REQUIRED')
            else:
                row = selected.iloc[0]
                try:
                    if fingerprints is None or any(row.get(k) != value for k, value in fingerprints.items()):
                        raise ValueError('Sensitivity equation must bind the actual paired inputs.')
                    low, high, intercept, slope = [_finite(row[k]) for k in
                        ['Range_Min', 'Range_Max', 'Delta_Intercept_PHP', 'Delta_Slope_PHP_Per_Unit']]
                    if low < 0 or low >= high or row.Status != 'ACCEPTED_FOR_SCENARIO_ANALYSIS' or row.Cost_Boundary != 'COMPLETE_PAIRED_LOGISTICS_COSTS' or any(
                            not isinstance(row[k], str) or not row[k].strip() for k in ['Parameter_Unit', 'Evidence_Source', 'Acceptance_Reference']):
                        raise ValueError('Accepted range, equation and complete cost boundary are required.')
                    endpoints = [intercept + slope*x for x in (low, high)]
                    if not all(math.isfinite(x) for x in endpoints):
                        raise ValueError('Nonfinite sensitivity result.')
                    root = -intercept / slope if slope else None
                    result.update(Status='SUPPORTED_ANALYTIC_COST_RANGE', Range_Min=low, Range_Max=high,
                        Parameter_Unit=row.Parameter_Unit, Delta_Cost_PHP_At_Range_Ends=endpoints,
                        Switching_Threshold=root if root is not None and math.isfinite(root) and low <= root <= high else None,
                        Preferred_Scenario_Changes=min(endpoints) < 0 < max(endpoints),
                        Cost_Preference_At_Range_Ends=['TIE' if x == 0 else 'CENTRALIZED' if x > 0 else
                            'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB' for x in endpoints],
                        Equation='Delta_PHP = intercept_PHP + slope_PHP_per_unit * parameter',
                        Evidence_Status='ACCEPTED_EQUATION_NOT_VERIFIED_OPERATIONAL',
                        Overall_Recommendation_Status='NOT_READY')
                except (ValueError, TypeError, OverflowError):
                    result['Blockers'].append('INVALID_OR_UNACCEPTED_RANGE_EQUATION')
        outputs.append(result)
    return outputs


def decision_evidence(tables, *, weighted, comparison_status, fingerprints, scenario_events, cost_frames, service_comparison,
                      applied_assumptions=None, conditional_weighted=None):
    diagnostics = {name: order_diagnostics(events) for name, events in scenario_events.items()}
    from services.prospective_costing import conditional_manifest
    fingerprints = conditional_manifest(tables, fingerprints, comparison_status)
    decision_weighted = conditional_weighted if conditional_weighted is not None else weighted
    from services.capstone_results import records
    costs = pd.concat(cost_frames, ignore_index=True).copy()
    kpis = pd.DataFrame([dict(Scenario=row['scenario'], KPI_Code=item['kpi_code'], Value=item['raw_value'],
        Status=item['raw_status'], Unit=item['unit']) for row in weighted['scenarios'] for item in row['items']])
    costs['Scenario'] = costs.Scenario.map(lambda name: 'CENTRALIZED' if name == 'CENTRALIZED' else 'DECENTRALIZED')
    scoring = scoring_sensitivity(tables.get('scoring_sensitivity', []), costs=costs, kpis=kpis,
        baseline=decision_weighted, comparison_status=comparison_status, fingerprints=fingerprints)
    sensitivities = sensitivity_support(tables.get('sensitivity_cases', []), comparison_status, fingerprints)
    sensitivities[-1] = dict(Dimension='SCORING', Scope='SCORING_DIAGNOSTIC_ONLY', **scoring)
    return dict(Seven_KPI_Evidence=weighted['scenarios'], Weights_Percent=dict(WEIGHTS), Methodology_Status=comparison_status,
        Conditional_Seven_KPI_Evidence=decision_weighted['scenarios'],
        Input_Fingerprints=fingerprints, Order_Diagnostics=diagnostics,
        Financial_Cost_Breakdown=[item for frame in cost_frames for item in records(frame)],
        Cost_Service_Tradeoff=dict(Service=service_comparison, Cost_Status='NOT_READY',
            Explanation='Service deltas do not establish a cost-service winner while strict TLC is unresolved.'),
        Applied_Assumptions=dict(Actual_Execution_Sources=applied_assumptions or {}, Serving_Policy='DOCUMENTED_REGIONAL_STOCKING_WITH_MANILA_SERVING_NONSTOCKED_PRODUCTS',
            Opening_And_Lead_Time_Reuse='ONLY_EXPLICIT_INPUT_REUSE; POLICY_OPENING_IS_A_PROXY; MANILA_60_DAYS_NEVER_APPLIES_TO_REGIONAL_IMPORTS',
            Acceptance_Provided=bool(len(pd.DataFrame(tables.get('decision_acceptance', []))))),
        Conditional_Preference=conditional_preference(decision_weighted, comparison_status,
            tables.get('decision_acceptance', []), fingerprints, diagnostics),
        Scoring_Sensitivity=scoring, Sensitivity=sensitivities,
        Recommendation_Explanation='All seven supported KPIs, aligned accounting and accepted common fixed scales are required. No weight redistribution, scenario min-max, subtotal substitution or conditional-to-strict promotion.')


def scoring_sensitivity(variants, *, costs, kpis, baseline, comparison_status, fingerprints):
    """Re-score unchanged paired values on supplied accepted fixed scales only."""
    rows = pd.DataFrame(variants)
    if rows.empty:
        return dict(Status='NOT_READY', Variants=[], Blockers=['ACCEPTED_FIXED_SCORING_VARIANTS_REQUIRED'])
    required = {'Variant_ID', 'Rule_JSON', 'Acceptance_Reference', 'Central_Inputs_SHA256', 'Direct_Inputs_SHA256'}
    if not required.issubset(rows.columns) or rows.Variant_ID.duplicated().any():
        raise ValueError('Scoring sensitivity requires unique, complete, input-bound variants.')
    outputs = []
    for row in rows.to_dict('records'):
        blocked = (comparison_status != ALIGNED or any(row.get(k) != value for k, value in fingerprints.items())
            or not isinstance(row['Acceptance_Reference'], str) or not row['Acceptance_Reference'].strip())
        if blocked:
            outputs.append(dict(Variant_ID=row['Variant_ID'], Status='NOT_READY', Blockers=['ALIGNED_INPUT_BOUND_ACCEPTANCE_REQUIRED']))
            continue
        rule = json.loads(row['Rule_JSON'])
        result = build_weighted_evaluation(costs, kpis, scoring_rule=rule,
            cost_evidence_scope=baseline.get('cost_evidence_scope', 'STRICT_OPERATIONAL'))
        valid = result['evaluation_status'] == baseline['evaluation_status'] == 'READY'
        def preferred(delta):
            return 'TIE' if delta == 0 else 'CENTRALIZED' if delta < 0 else 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'
        outputs.append(dict(Variant_ID=row['Variant_ID'], Status='SUPPORTED_SCORING_VARIANT' if valid else 'NOT_READY',
            Centralized_Score=result['centralized_score'], Decentralized_Score=result['decentralized_score'],
            Preferred_Scenario=preferred(result['score_difference']) if valid else None,
            Preferred_Scenario_Changes=(preferred(result['score_difference']) != preferred(baseline['score_difference'])) if valid else None,
            Blockers=result['evaluation_blockers'] + ([] if baseline['evaluation_status']=='READY' else ['BASELINE_SEVEN_KPI_EVALUATION_REQUIRED']),
            Scoring_Rule_SHA256=result['scoring_rule_sha256'], Scope='SCORING_DIAGNOSTIC_ONLY; STRICT_RECOMMENDATION_NOT_READY'))
    return dict(Status='SUPPORTED_SCORING_VARIANTS' if all(r['Status']=='SUPPORTED_SCORING_VARIANT' for r in outputs) else 'NOT_READY',
                Variants=outputs)
