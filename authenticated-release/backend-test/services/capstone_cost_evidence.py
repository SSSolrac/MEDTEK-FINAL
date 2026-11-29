"""Cost-phase extraction from immutable executed traces; never runs a simulator.

Diagnostic event lots are not billable shipments. Supplied manifests retain the
existing PROSPECTIVE_COST_V1 schema and must conserve every represented event.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from services.prospective_costing import CostInputError, cost_event_catalog, number, require, same, schema, total

CENTRAL = 'CENTRALIZED'
DIRECT = 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'
SCENARIOS = (CENTRAL, DIRECT)
HORIZON = 364.


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def frame(tables, name):
    """Return a defensive DataFrame copy from the explicit input mapping."""
    value = tables.get(name, [])
    return value.copy(deep=True) if isinstance(value, pd.DataFrame) else pd.DataFrame(value)


def validate_pair_record(summary, result):
    """Reject a stale, edited or unsuccessful paired result before extraction."""
    require(summary['comparison_status'] == result['Comparison_Status'] ==
            'ALIGNED_FOR_ISOLATED_EVALUATION', 'CACHE_PAIR_NOT_ALIGNED')
    checks = result['Comparison_Checks']
    require(len(checks) == 34 and all(row['Status'] == 'PASS' for row in checks), 'CACHE_COMPARISON_CHECK_FAILED')
    require(summary['comparison_check_summary'] == {'PASS': len(checks)}, 'CACHE_CHECK_SUMMARY_MISMATCH')
    require(len(result['Scenarios']) == 2 and
            {r['Scenario_ID'] for r in result['Scenarios']} == set(SCENARIOS), 'CACHE_SCENARIO_SCOPE')
    require(all(r['Accounting_Status'] == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'
                for r in result['Scenarios']), 'CACHE_ACCOUNTING_NOT_RECONCILED')
    require(len(summary['scenarios']) == 2 and
            {r['scenario_id'] for r in summary['scenarios']} == set(SCENARIOS), 'CACHE_SUMMARY_SCOPE')
    for row in summary['scenarios']:
        actual = next(r for r in result['Scenarios'] if r['Scenario_ID'] == row['scenario_id'])
        require(row['accounting_status'] == actual['Accounting_Status'] and
                row['physical_flow_aggregate'] == actual['Physical_Flow'], 'CACHE_SUMMARY_RESULT_MISMATCH')
        require(actual['Physical_Flow']['Demand_Quantity'] == summary['counts']['demand_quantity'],
                'CACHE_FROZEN_QUANTITY_MISMATCH')
    require(summary['counts']['demand_rows'] == 71326 and
            summary['counts']['demand_quantity'] == 316239.8449677472, 'CACHE_UNEXPECTED_2026_WORKLOAD')
    return result['Decision_Evidence']['Input_Fingerprints']


def validate_cached_catalog(events, cached):
    """Recompute event identities from exact JSON, never trust a CSV key alone."""
    catalog = pd.DataFrame(cost_event_catalog(events))
    require(list(cached.columns) == list(catalog.columns) and len(cached) == len(catalog),
            'CACHE_CATALOG_SCOPE_MISMATCH')
    # CSV nulls represent missing event metadata, not the literal string "nan".
    for column in catalog:
        if column in {'Quantity', 'Release_Or_Order_Day', 'Receipt_Day'}:
            require(cached[column].tolist() == catalog[column].tolist(), 'CACHE_CATALOG_QUANTITY_OR_TIME_MISMATCH')
        else:
            a = cached[column].fillna('').astype(str).tolist()
            b = catalog[column].fillna('').astype(str).tolist()
            require(a == b, 'CACHE_CATALOG_IDENTITY_MISMATCH')
    return catalog


def reconcile_manifest(catalog, shipments, lines):
    """A split event may span shipments, but its complete quantity occurs once.

    Multi-leg flows need distinct actual movement events; reusing one customer
    completion for two transport legs duplicates its quantity and is rejected.
    """
    schema(shipments, ('Shipment_ID', 'Component', 'Origin', 'Destination',
        'Release_Or_Order_Day', 'Receipt_Day'), ('Shipment_ID',))
    schema(lines, ('Shipment_ID', 'Event_Key', 'Quantity'), ('Shipment_ID', 'Event_Key'))
    require(set(shipments.Shipment_ID) == set(lines.Shipment_ID), 'MANIFEST_SHIPMENT_IDENTITY_COVERAGE')
    require(not catalog.Event_Key.duplicated().any(), 'DUPLICATE_CATALOG_EVENT')
    require(not catalog.Event_Key.duplicated().any(), 'DUPLICATE_CATALOG_EVENT')
    joined = lines.merge(catalog[['Event_Key', 'Component', 'Origin', 'Destination',
        'Release_Or_Order_Day', 'Receipt_Day', 'Quantity']].rename(columns={'Quantity': 'Event_Quantity'}),
        on='Event_Key', how='left', validate='many_to_one')
    require(joined.Event_Quantity.notna().all(), 'MANIFEST_UNKNOWN_EVENT')
    joined = joined.merge(shipments[['Shipment_ID', 'Component', 'Origin', 'Destination',
        'Release_Or_Order_Day', 'Receipt_Day']].rename(columns={
            col: f'Shipment_{col}' for col in ['Component', 'Origin', 'Destination',
                'Release_Or_Order_Day', 'Receipt_Day']}),
        on='Shipment_ID', how='left', validate='many_to_one')
    require(len(joined) == len(lines), 'MANIFEST_SHIPMENT_IDENTITY_COVERAGE')
    for field in ['Component', 'Origin', 'Destination', 'Release_Or_Order_Day', 'Receipt_Day']:
        left, right = joined[field], joined[f'Shipment_{field}']
        if field in {'Release_Or_Order_Day', 'Receipt_Day'}:
            matched = pd.to_numeric(left, errors='coerce').eq(pd.to_numeric(right, errors='coerce'))
        else:
            matched = left.fillna('').astype(str).eq(right.fillna('').astype(str))
        require(matched.all(), 'MANIFEST_EVENT_LANE_OR_TIMING_MISMATCH')
    quantities = joined.groupby('Event_Key', sort=False).Quantity.agg(lambda values: math.fsum(values))
    require(set(quantities.index) == set(catalog.Event_Key), 'MANIFEST_INCOMPLETE_EVENT_COVERAGE')
    expected = catalog.set_index('Event_Key').Quantity
    require(quantities.reindex(expected.index).eq(expected).all(), 'MANIFEST_EXACT_QUANTITY_RECONCILIATION')
    return dict(Status='EXACT_PHYSICAL_MANIFEST_RECONCILIATION_ONLY',
        Event_Count=len(catalog), Shipment_Count=len(shipments), Manifest_Lines=len(lines),
        Quantity=total(catalog.Quantity), Acceptance='REQUIRES_SEPARATE_COST_CONTRACT_VALIDATION')


def _day_end_stock(stock, edges):
    """Recover the end of a same-time transition chain despite display sorting.

    Euler traversal uses exact logged before/after float identities. Same-day
    ordering does not change quantity-days, but disconnected transitions fail.
    """
    adjacent = defaultdict(list)
    for before, after in edges:
        adjacent[before].append(after)
    stack, trail = [stock], []
    while stack:
        current = stack[-1]
        if adjacent[current]:
            stack.append(adjacent[current].pop())
        else:
            trail.append(stack.pop())
    trail.reverse()
    require(len(trail) == len(edges) + 1, 'EXPOSURE_DISCONNECTED_PHYSICAL_TRANSITIONS')
    # Verify the Euler path, including degree imbalances/branches.
    counts = defaultdict(int)
    for edge in edges:
        counts[edge] += 1
    for edge in zip(trail, trail[1:]):
        require(counts[edge] > 0, 'EXPOSURE_INVALID_TRANSITION_CHAIN')
        counts[edge] -= 1
    require(not any(counts.values()), 'EXPOSURE_UNCONSUMED_PHYSICAL_TRANSITION')
    return trail[-1]


def inventory_quantity_days(events, opening, inventory, horizon=HORIZON):
    """Integrate actual positive stock over [0,364), with post-horizon audit.

    Movement quantities independently reconcile the logged stock transitions;
    delivery completion is not another inventory decrement. Opening balances
    must be supplied from the frozen initialization evidence, never inferred
    from a closing balance. No positive quantity is rounded to zero.
    """
    require(horizon == HORIZON, 'EXPOSURE_REQUIRES_364_DAYS')
    schema(opening, ('Product_ID', 'Hub_ID', 'Initial_Inventory'), ('Product_ID', 'Hub_ID'))
    schema(inventory, ('Product_ID', 'Hub_ID', 'Final_On_Hand', 'Availability_Tracked_Days',
        'Inventory_Quantity_Day_Area', 'Average_On_Hand'), ('Product_ID', 'Hub_ID'))
    keys = ['Product_ID', 'Hub_ID']
    starts = opening.set_index(keys).Initial_Inventory.to_dict()
    snapshots = inventory.set_index(keys).to_dict('index')
    require(set(starts) == set(snapshots), 'EXPOSURE_OPENING_STATE_SCOPE_MISMATCH')
    signs = {'FULFILLMENT': -1, 'BACKORDER_FULFILLMENT': -1,
        'REPLENISHMENT_RECEIPT': 1, 'STOCK_TRANSFER_RECEIPT': 1, 'STOCK_TRANSFER_DISPATCH': -1}
    grouped, signed = defaultdict(lambda: defaultdict(list)), defaultdict(list)
    rounding_bounds = defaultdict(list)
    flow_area_terms = defaultdict(list)
    movement = events[events.Event_Type.isin(signs)]
    for row in movement.to_dict('records'):
        key = (row['Product_ID'], row['Hub_ID'])
        require(key in starts, 'EXPOSURE_UNKNOWN_MOVEMENT_STATE')
        day = number(row['Simulation_Day'])
        qty = number(row['Fulfilled_Qty'] if row['Event_Type'] == 'FULFILLMENT' else row['Quantity'])
        before, after = number(row['Inventory_Before']), number(row['Inventory_After'])
        expected = signs[row['Event_Type']] * qty
        budget = 2 * max(math.ulp(before), math.ulp(after), math.ulp(qty))
        require(abs((after - before) - expected) <= budget, 'EXPOSURE_PHYSICAL_MOVEMENT_MISMATCH')
        if qty == 0:
            require(before == after, 'EXPOSURE_ZERO_MOVEMENT_CHANGED_STOCK')
            continue
        grouped[key][day].append((before, after))
        signed[key].append(expected)
        rounding_bounds[key].append(budget)
        if day < horizon:
            flow_area_terms[key].append(expected * (horizon - day))
    result = []
    for key, initial in starts.items():
        stock, previous, areas = number(initial), 0., []
        for day, edges in sorted(grouped[key].items()):
            end = min(day, horizon)
            if end > previous:
                areas.append(stock * (end - previous))
                previous = end
            stock = _day_end_stock(stock, edges)
        if previous < horizon:
            areas.append(stock * (horizon - previous))
        transition_area = total(areas)
        # Independent flow integral retains every signed movement, including
        # positive quantities below the logged stock float's resolution.
        area = total([initial * horizon, *flow_area_terms[key]])
        require(area >= 0, 'EXPOSURE_NEGATIVE_FLOW_INTEGRAL')
        require(same(area, transition_area), 'EXPOSURE_FLOW_TRANSITION_INTEGRAL_MISMATCH')
        recorded = snapshots[key]
        require(number(recorded['Availability_Tracked_Days']) == horizon, 'EXPOSURE_REPORTING_HORIZON_MISMATCH')
        require(same(stock, number(recorded['Final_On_Hand'])), 'EXPOSURE_CLOSING_STOCK_MISMATCH')
        residual = math.fsum([initial, *signed[key], -stock])
        require(abs(residual) <= total(rounding_bounds[key]), 'EXPOSURE_STOCK_CONSERVATION_MISMATCH')
        require(same(area, number(recorded['Inventory_Quantity_Day_Area'])) and
                same(area / horizon, number(recorded['Average_On_Hand'])), 'EXPOSURE_QUANTITY_DAY_MISMATCH')
        result.append(dict(Product_ID=key[0], Hub_ID=key[1], Initial_Inventory=initial,
            Inventory_Quantity_Day_Area=area, Recorded_Quantity_Days=recorded['Inventory_Quantity_Day_Area'],
            Transition_Quantity_Days=transition_area, Physical_Net_Movement_Qty=math.fsum(signed[key]),
            Ledger_Stock_Residual_Qty=residual, Ledger_Stock_Rounding_Bound=total(rounding_bounds[key]),
            Availability_Tracked_Days=horizon, Average_On_Hand=area / horizon,
            Final_On_Hand=stock, Status='RECONCILED_FROM_PHYSICAL_TRANSITIONS'))
    return pd.DataFrame(result)


def resource_identity_blockers(rows):
    """Hubs cannot silently each claim a shared worker/vehicle's full capacity."""
    if 'Shared_Resource_ID' in rows:
        explicit = rows[rows.Shared_Resource_ID.fillna('').ne('')]
        if explicit.Shared_Resource_ID.duplicated().any():
            return ['SHARED_RESOURCE_CAPACITY_DOUBLE_COUNT_RISK']
    ambiguous = rows[rows.Resource_ID.duplicated(keep=False)]
    if not ambiguous.empty:
        if ('Resource_Identity_Basis' not in ambiguous or
                not ambiguous.Resource_Identity_Basis.eq('DISTINCT_HUB_LOCAL_RESOURCES').all() or
                'Resource_Allocation_Reference' not in ambiguous or
                not ambiguous.Resource_Allocation_Reference.map(lambda v: isinstance(v, str) and bool(v.strip())).all()):
            return ['RESOURCE_IDENTITY_ALLOCATION_REQUIRED']
    return []


def audit_inventory_exposure(events, opening, inventory):
    """Retain exact blockers and source integrals when strict replay is blocked."""
    kinds = {'FULFILLMENT', 'BACKORDER_FULFILLMENT', 'REPLENISHMENT_RECEIPT',
             'STOCK_TRANSFER_DISPATCH', 'STOCK_TRANSFER_RECEIPT'}
    limits = []
    selected = events.loc[events.Event_Type.isin(kinds)].reindex(columns=['Event_Type', 'Simulation_Day',
        'Product_ID', 'Hub_ID', 'Order_ID', 'Quantity', 'Fulfilled_Qty', 'Inventory_Before', 'Inventory_After'])
    for row in selected.itertuples():
        qty = number(row.Fulfilled_Qty if row.Event_Type == 'FULFILLMENT' else row.Quantity)
        before, after = number(row.Inventory_Before), number(row.Inventory_After)
        if qty > 0 and before == after:
            limits.append(dict(Cache_Row=row.Index, Event_Type=row.Event_Type, Simulation_Day=row.Simulation_Day,
                Product_ID=row.Product_ID, Hub_ID=row.Hub_ID, Order_ID=row.Order_ID,
                Physical_Movement_Qty=qty, Inventory_Before=before, Inventory_After=after,
                Balance_ULP=math.ulp(before)))
    limit_frame = pd.DataFrame(limits, columns=['Cache_Row', 'Event_Type', 'Simulation_Day', 'Product_ID',
        'Hub_ID', 'Order_ID', 'Physical_Movement_Qty', 'Inventory_Before', 'Inventory_After', 'Balance_ULP'])
    try:
        exposure = inventory_quantity_days(events, opening, inventory)
        blockers = []
    except CostInputError as exc:
        blockers = [str(exc)]
        # Keep the model's reported area explicitly labelled; do not substitute
        # it for a successful independent flow-resolution audit.
        exposure = inventory[['Product_ID', 'Hub_ID', 'Inventory_Quantity_Day_Area',
            'Availability_Tracked_Days', 'Average_On_Hand', 'Final_On_Hand']].copy()
        exposure = exposure.rename(columns={'Inventory_Quantity_Day_Area': 'Recorded_Quantity_Days',
                                            'Average_On_Hand': 'Recorded_Average_On_Hand'})
        exposure['Inventory_Quantity_Day_Area'] = None
        exposure['Average_On_Hand'] = None
        exposure['Status'] = 'NOT_READY_STRICT_EXPOSURE_AUDIT'
    return exposure, limit_frame, dict(Status='NOT_READY' if blockers else 'PASS', Blockers=blockers,
        Diagnostics=['FLOAT_BALANCE_RESOLUTION_EVENT_QUANTITIES_RETAINED'] if limits else [],
        Resolution_Limited_Events=len(limits),
        Positive_Event_Quantity=math.fsum(row['Physical_Movement_Qty'] for row in limits),
        Event_Quantities_Preserved=True, Original_Paired_Status_Unchanged=True)


def tolerance_adjusted_stockout_rate(events, quantity_epsilon=1e-9):
    """Score logical-order shortfalls only when they exceed engine quantity precision.

    The original count KPI remains untouched; this helper supplies the separate
    percentage criterion and preserves all demand rows in its denominator.
    """
    require(math.isfinite(float(quantity_epsilon)) and quantity_epsilon >= 0,
            'STOCKOUT_TOLERANCE_INVALID')
    demand = events[events.Event_Type.eq('DEMAND_ARRIVAL')]
    requested = defaultdict(list)
    for row in demand.to_dict('records'):
        if row.get('Order_ID') is not None and not pd.isna(row.get('Order_ID')):
            requested[str(row['Order_ID'])].append(number(row.get('Requested_Qty')))
    fulfilled = defaultdict(list)
    immediate = events[events.Event_Type.eq('FULFILLMENT')]
    for row in immediate.to_dict('records'):
        if row.get('Order_ID') is not None and not pd.isna(row.get('Order_ID')):
            fulfilled[str(row['Order_ID'])].append(number(row.get('Fulfilled_Qty')))
    orders = {key: total(values) for key, values in requested.items() if total(values) > 0}
    require(bool(orders), 'STOCKOUT_LOGICAL_ORDER_DENOMINATOR_REQUIRED')
    misses = sum(max(0., quantity - total(fulfilled.get(key, []))) > quantity_epsilon
                 for key, quantity in orders.items())
    return dict(Stockout_Logical_Count_Tolerance_Adjusted=misses,
        Logical_Order_Denominator=len(orders),
        Stockout_Event_Rate_Percent=100. * misses / len(orders),
        Quantity_Tolerance=quantity_epsilon,
        Raw_Stockout_Event_Count=int((events.Event_Type == 'STOCKOUT').sum()))


def _withhold_conditional_cost(cost, blockers):
    cost.at[cost.index[0], 'Conditional_TLC_Status'] = 'NOT_READY'
    cost.at[cost.index[0], 'Conditional_Total_Logistics_Cost'] = None
    cost.at[cost.index[0], 'Conditional_Cost_Blockers'] = list(dict.fromkeys(
        cost.iloc[0].Conditional_Cost_Blockers + blockers))
    cost.at[cost.index[0], 'Conditional_Cost_Detail'] = []
    if 'Conditional_Cost_Components' in cost:
        cost.at[cost.index[0], 'Conditional_Cost_Components'] = {}


def evaluate_cached_financials(tables, traces, baseline, *, exposure_blockers=None):
    """Reuse the established costing, resource, scoring and acceptance gates."""
    from services.capstone_results import costs_for_scenario, validated_resources, comparison_decision, records
    from services.capstone_decision import decision_evidence, scoring_rule
    from services.prospective_costing import conditional_cost_comparison
    from analytics.simulation.kpi import build_kpi_summary
    costs, kpis, resources, resource_blockers, event_map = [], [], {}, {}, {}
    manifest_blockers = {}
    acceptance = frame(tables, 'decision_acceptance')
    research_capacity_reference = None
    if (len(acceptance) == 1 and 'Authorization_Scope' in acceptance
            and acceptance.iloc[0].Authorization_Scope == 'USER_DIRECTED_RESEARCH_ONLY'
            and acceptance.iloc[0].Status == 'ACCEPTED_FOR_SCENARIO_ANALYSIS'):
        reference = acceptance.iloc[0].get('Acceptance_Reference')
        if isinstance(reference, str) and reference.startswith('USER_TASK_DIRECTIVE_SHA256:'):
            research_capacity_reference = reference
    for scenario in SCENARIOS:
        events, inventory = traces[scenario]
        catalog = pd.DataFrame(cost_event_catalog(events))
        shipments = pd.DataFrame(tables.get('prospective_shipments', []))
        lines = pd.DataFrame(tables.get('prospective_shipment_lines', []))
        manifest_blockers[scenario] = []
        if not shipments.empty or not lines.empty:
            try:
                require('Scenario' in shipments and 'Scenario' in lines, 'MANIFEST_SCENARIO_REQUIRED')
                reconcile_manifest(catalog, shipments[shipments.Scenario.eq(scenario)], lines[lines.Scenario.eq(scenario)])
            except CostInputError as exc:
                manifest_blockers[scenario].append(str(exc))
        cost = costs_for_scenario(tables, events, inventory, scenario)
        if manifest_blockers[scenario]:
            _withhold_conditional_cost(cost, manifest_blockers[scenario])
        if (exposure_blockers or {}).get(scenario):
            _withhold_conditional_cost(cost, exposure_blockers[scenario])
        resource, blockers = validated_resources(tables, scenario, tables['demand'], HORIZON,
            receiving_hubs=inventory.Hub_ID.unique(),
            research_authorization_reference=research_capacity_reference)
        if resource is not None:
            identity_blockers = resource_identity_blockers(resource)
            if identity_blockers:
                resource, blockers = None, identity_blockers
                expenses = pd.DataFrame(tables.get('prospective_expenses', []))
                if {'Scenario', 'Unit'}.issubset(expenses) and (
                        expenses.Scenario.eq(scenario) & expenses.Unit.eq('PHP_PER_HOUR')).any():
                    _withhold_conditional_cost(cost, ['HOURLY_LABOUR_SHARED_RESOURCE_ALLOCATION_REQUIRED'])
        resources[scenario], resource_blockers[scenario] = resource, blockers
        costs.append(cost)
        summary = build_kpi_summary(events, scenario=scenario, inventory_snapshot=inventory,
            cost_summary=cost, resource_summary=resource)
        adjusted = tolerance_adjusted_stockout_rate(events)
        mask = summary.KPI.eq('Stockout Event Rate')
        summary.loc[mask, 'Value'] = adjusted['Stockout_Event_Rate_Percent']
        summary.loc[mask, 'Status'] = 'READY'
        summary.loc[mask, 'Notes'] = (
            f"Weighted scoring uses {adjusted['Stockout_Logical_Count_Tolerance_Adjusted']} / "
            f"{adjusted['Logical_Order_Denominator']} logical orders above {adjusted['Quantity_Tolerance']} base-UOM tolerance. "
            f"The separately reported raw stockout diagnostic count is {adjusted['Raw_Stockout_Event_Count']}."
        )
        kpis.append(summary)
        event_map[scenario] = events
    _, service, strict = comparison_decision(*costs, *kpis, baseline['Comparison_Status'], scoring_rule=scoring_rule(tables))
    _, _, conditional = comparison_decision(*costs, *kpis, baseline['Comparison_Status'],
        scoring_rule=scoring_rule(tables), cost_evidence_scope='CONDITIONAL_SCENARIO_ONLY')
    binding = baseline['Decision_Evidence']['Input_Fingerprints']
    engine_binding = {k: binding[k] for k in ['Central_Inputs_SHA256', 'Direct_Inputs_SHA256']}
    evidence = decision_evidence(tables, weighted=strict, comparison_status=baseline['Comparison_Status'],
        fingerprints=engine_binding, scenario_events=event_map, cost_frames=costs,
        service_comparison=service, conditional_weighted=conditional,
        applied_assumptions=baseline['Decision_Evidence']['Applied_Assumptions']['Actual_Execution_Sources'])
    comparison = conditional_cost_comparison(*costs, baseline['Comparison_Status'])
    evidence['Conditional_Cost_Service_Tradeoff'] = dict(
        Status='READY' if comparison['Status'] == 'CONDITIONAL_PAIRED_COSTS_READY' else 'NOT_READY',
        Cost_Comparison=comparison, Service=service,
        Evidence_Scope='ACCEPTED_SCENARIO_COSTS_AND_EXPLORATORY_SERVICE_NOT_OBSERVED_OPERATIONS')
    return dict(Cost_Comparison=comparison,
        Scenario_Costs={s: records(c) for s, c in zip(SCENARIOS, costs)},
        Resource_Blockers=resource_blockers, Manifest_Blockers=manifest_blockers, Strict_Weighted_Evaluation=strict,
        Conditional_Weighted_Evaluation=conditional, Decision_Evidence=evidence,
        Strict_Operational_TLC_Status='NOT_READY', Final_Operating_Recommendation_Status='NOT_READY')
