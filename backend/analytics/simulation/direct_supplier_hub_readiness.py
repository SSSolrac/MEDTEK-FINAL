"""Inactive, in-memory Phase 2E-A coverage and terminal-accounting checks.

These functions never choose suppliers, redirect demand, execute an engine, or
approve costs. Legacy stocking policies are evidence, not direct-import approval.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import hashlib
import json

import pandas as pd

from analytics.simulation.direct_supplier_hub_engine import (
    TRUE, _keys, _quantity, _require, _schema, _sum_finite, build_direct_hub_requirements,
)
from analytics.simulation.direct_supplier_hub_contract import _text
from analytics.simulation.engine import QTY_EPS


ASSIGNMENT_COLUMNS = (
    'Product_ID', 'Hub_ID', 'Fulfillment_Mode', 'Evidence_Source',
    'Approval_Status', 'Client_Approval_Reference', 'Adviser_Approval_Reference',
)


def quantity_matches(left, right):
    """Relative reconciliation only: a missing tiny quantity is never zero.

    This validates ledgers; it does not change engine or KPI tolerances.
    """
    return (math.isfinite(float(left)) and math.isfinite(float(right))
            and math.isclose(float(left), float(right), rel_tol=1e-12, abs_tol=0.))


@dataclass(frozen=True)
class CoverageEvidence:
    allocations: pd.DataFrame
    source_reconciliation: pd.DataFrame
    product_hubs: pd.DataFrame

    @property
    def status(self):
        # Coverage is diagnostic; Phase 2A and operating-policy gates still apply.
        return 'NOT_READY'


def audit_demand_coverage(demand, hub_region_map, inventory_policy, *, assignments=None):
    """Trace every positive eligible source row without filtering or rounding.

    ``assignments`` is an explicit approval index, not a substitute for Phase 2A
    validated lanes. Manila-served assignments are recognized only at MANILA;
    a regional allocation cannot be redirected by this checker.
    """
    requirements = build_direct_hub_requirements(demand, hub_region_map)
    _schema(inventory_policy, ('Scenario', 'Product_ID', 'Hub_ID', 'Required_Policy_Flag',
                             'Policy_Ready_Flag', 'Policy_Status'), 'STOCKING_POLICY')
    policy = inventory_policy[inventory_policy.Scenario.eq('DECENTRALIZED')].copy()
    _keys(policy, ['Product_ID', 'Hub_ID'], 'STOCKING_POLICY')
    policy = policy[['Product_ID', 'Hub_ID', 'Required_Policy_Flag', 'Policy_Ready_Flag', 'Policy_Status']]
    allocation = requirements.rename(columns={'Receiving_Hub': 'Hub_ID'}).merge(
        policy, on=['Product_ID', 'Hub_ID'], how='left', validate='many_to_one', indicator=True)
    truth = lambda series: series.map(lambda value: _text(value).upper() in TRUE)
    ready = truth(allocation.Required_Policy_Flag) & truth(allocation.Policy_Ready_Flag)
    allocation['Stocking_Policy_Classification'] = 'POLICY_PRESENT_NOT_REQUIRED_OR_NOT_READY'
    allocation.loc[allocation._merge.eq('left_only'), 'Stocking_Policy_Classification'] = 'MISSING_POLICY_ROW'
    allocation.loc[allocation.Policy_Status.eq('MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE'),
                   'Stocking_Policy_Classification'] = 'LEGACY_MANILA_FALLBACK_ONLY'
    allocation.loc[ready, 'Stocking_Policy_Classification'] = 'LEGACY_REQUIRED_READY'
    allocation['Required_Ready_Policy'] = ready
    allocation['Precision_Status'] = allocation.Required_Qty.map(
        lambda value: 'BLOCKED_CUSTOMER_QUANTITY_TOLERANCE' if value <= QTY_EPS else 'SUPPORTED')
    allocation['Assignment_Status'] = 'MISSING_APPROVED_ASSIGNMENT'
    if assignments is not None:
        _schema(assignments, ASSIGNMENT_COLUMNS, 'FULFILLMENT_ASSIGNMENTS')
        _keys(assignments, ['Product_ID', 'Hub_ID'], 'FULFILLMENT_ASSIGNMENTS')
        assignments = assignments.copy()
        needed = set(zip(allocation.Product_ID, allocation.Hub_ID))
        _require(set(zip(assignments.Product_ID, assignments.Hub_ID)).issubset(needed),
                 'ASSIGNMENT_REFERENCE', 'Assignments must reference demanded Product/Hub pairs.')
        for row in assignments.itertuples():
            valid = row.Approval_Status == 'APPROVED' and all(_text(getattr(row, field)) for field in
                ('Evidence_Source', 'Client_Approval_Reference', 'Adviser_Approval_Reference'))
            status = 'UNAPPROVED_ASSIGNMENT'
            if valid and row.Fulfillment_Mode == 'SUPPLIER_DIRECT':
                status = 'APPROVED_DIRECT_ASSIGNMENT_LANE_VALIDATION_STILL_REQUIRED'
            elif valid and row.Fulfillment_Mode == 'MANILA_SERVED':
                status = 'APPROVED_MANILA_SERVED' if row.Hub_ID == 'MANILA' else 'BLOCKED_REDIRECTION_REQUIRES_APPROVED_MAPPING'
            elif valid:
                status = 'UNSUPPORTED_FULFILLMENT_MODE'
            allocation.loc[allocation.Product_ID.eq(row.Product_ID) & allocation.Hub_ID.eq(row.Hub_ID),
                           'Assignment_Status'] = status
    # Legacy policy readiness never establishes direct lane eligibility. Even
    # explicit assignment approvals still require the unchanged Phase 2A gate.
    allocation['Execution_Coverage_Status'] = 'NOT_READY_LANE_AND_POLICY_VALIDATION_REQUIRED'
    allocation.loc[allocation.Precision_Status.ne('SUPPORTED'), 'Execution_Coverage_Status'] = 'NOT_READY_PRECISION'
    allocation = allocation.drop(columns='_merge')
    source = demand.copy()
    source['Forecast_Week'] = pd.to_datetime(source.Forecast_Week, format='mixed').dt.strftime('%Y-%m-%d')
    for field in ['Product_ID', 'Region']:
        source[field] = source[field].map(_text)
    totals = allocation.groupby(['Product_ID', 'Region', 'Forecast_Week']).Required_Qty.agg(math.fsum)
    reconciliation = source.merge(totals.rename('Allocated_Qty'), on=['Product_ID', 'Region', 'Forecast_Week'], how='left')
    reconciliation['Allocated_Qty'] = reconciliation.Allocated_Qty.fillna(0.)
    reconciliation['Conserved'] = [quantity_matches(float(a), b) for a, b in zip(
        reconciliation.Regional_Forecast_Qty, reconciliation.Allocated_Qty)]
    _require(reconciliation.Conserved.all(), 'ALLOCATION_CONSERVATION',
             'Every source quantity must reconcile without absolute-tolerance erasure or share renormalization.')
    pairs = allocation.groupby(['Product_ID', 'Hub_ID', 'Stocking_Policy_Classification',
                                'Required_Ready_Policy', 'Assignment_Status'], dropna=False).agg(
        Allocation_Rows=('Requirement_ID', 'size'), Allocated_Qty=('Required_Qty', math.fsum)).reset_index()
    return CoverageEvidence(allocation, reconciliation, pairs)


ORDER_BALANCE_COLUMNS = ('Order_ID', 'Product_ID', 'Hub_ID', 'Demand_Qty', 'Released_Qty', 'Delivered_Qty', 'Backorder_Qty', 'In_Transit_Qty')
INVENTORY_BALANCE_COLUMNS = ('Product_ID', 'Hub_ID', 'Opening_Qty', 'Supplier_Received_Qty',
    'Transfer_In_Qty', 'Transfer_Out_Qty', 'Customer_Released_Qty', 'Final_On_Hand', 'Final_Backorders', 'Final_On_Order', 'Final_Transfer_On_Order')
SUPPLY_BALANCE_COLUMNS = ('Supplier_Order_ID', 'Product_ID', 'Hub_ID', 'Ordered_Qty', 'Received_Qty', 'Outstanding_Qty')


@dataclass(frozen=True)
class TerminalEvidence:
    report: pd.DataFrame
    summary: dict
    workload: tuple

    @property
    def status(self):
        return 'RECONCILED_ISOLATED_ACCOUNTING_ONLY' if self.report.Passed.all() else 'NOT_READY'


def validate_terminal_accounting(orders, inventory, supply, *, horizon_days, observed_day, boundary,
                                 opening_transfer_in_transit_qty, transfer_in_transit_qty):
    """Validate explicit normalized snapshots for either topology, without running it.

    All three ledgers must cover the same observation instant and the supplied
    boundary (EXCLUSIVE or INCLUSIVE). Adapters must supply actual snapshot
    balances, including undelivered releases and separate transfer commitments;
    completed-delivery events alone
    cannot reconstruct in-transit stock. No balances default to zero. This is
    quantity reconciliation, not proof of source completeness or approval.
    Demand and supply ledgers must include any opening commitments in scope;
    adapters must block anonymous or unscheduled opening pipelines.
    """
    horizon = _quantity(horizon_days, 'TERMINAL_HORIZON', positive=True)
    observed = _quantity(observed_day, 'TERMINAL_OBSERVATION_DAY')
    opening_transfer_transit = _quantity(opening_transfer_in_transit_qty, 'OPENING_TRANSFER_TRANSIT')
    transfer_transit = _quantity(transfer_in_transit_qty, 'TERMINAL_TRANSFER_TRANSIT')
    _require(boundary in {'EXCLUSIVE', 'INCLUSIVE'}, 'TERMINAL_BOUNDARY', 'Declare the exact observation boundary.')
    tables = []
    for name, frame, columns, keys in [
        ('CUSTOMER_TERMINAL', orders, ORDER_BALANCE_COLUMNS, ['Order_ID', 'Product_ID', 'Hub_ID']),
        ('INVENTORY_TERMINAL', inventory, INVENTORY_BALANCE_COLUMNS, ['Product_ID', 'Hub_ID']),
        ('SUPPLY_TERMINAL', supply, SUPPLY_BALANCE_COLUMNS, ['Supplier_Order_ID']),
    ]:
        _schema(frame, columns, name)
        _keys(frame, keys, name)
        table = frame.copy(deep=True)
        for column in set(columns) - {'Order_ID', 'Supplier_Order_ID', 'Product_ID', 'Hub_ID'}:
            table[column] = table[column].map(lambda value: _quantity(value, name + '_QUANTITY'))
        tables.append(table)
    orders, inventory, supply = tables
    _require(not orders.empty and not inventory.empty, 'TERMINAL_SCOPE_REQUIRED', 'Customer and inventory scope must be explicit and nonempty.')
    _require(orders.Demand_Qty.gt(0).all() and supply.Ordered_Qty.gt(0).all(),
             'TERMINAL_POSITIVE_IDENTITIES', 'Customer and supplier order identities require positive quantities.')
    checks = []
    def check(code, passed):
        checks.append(dict(Check_ID=code, Passed=bool(passed)))
    def total(frame, field):
        values = frame[field].tolist()
        try:
            value = math.fsum(values)
        except OverflowError:
            value = float('inf')
        _require(math.isfinite(value), 'TERMINAL_OVERFLOW', 'Ledger totals must be finite.')
        return value
    states = set(zip(inventory.Product_ID, inventory.Hub_ID))
    _require(set(zip(orders.Product_ID, orders.Hub_ID)).issubset(states)
             and set(zip(supply.Product_ID, supply.Hub_ID)).issubset(states),
             'TERMINAL_STATE_REFERENCES', 'Customer and supplier balances require explicit inventory states.')
    for row in orders.itertuples():
        check('CUSTOMER_DEMAND:' + str(row.Order_ID), quantity_matches(row.Demand_Qty, row.Released_Qty + row.Backorder_Qty))
        check('CUSTOMER_TRANSIT:' + str(row.Order_ID), quantity_matches(row.Released_Qty, row.Delivered_Qty + row.In_Transit_Qty))
    for row in inventory.itertuples():
        check('STOCK:' + str((row.Product_ID, row.Hub_ID)), quantity_matches(
            math.fsum([row.Opening_Qty, row.Supplier_Received_Qty, row.Transfer_In_Qty]),
            math.fsum([row.Final_On_Hand, row.Customer_Released_Qty, row.Transfer_Out_Qty])))
    for row in supply.itertuples():
        check('SUPPLY:' + str(row.Supplier_Order_ID), quantity_matches(row.Ordered_Qty, row.Received_Qty + row.Outstanding_Qty))
    for state in inventory.itertuples():
        customer = orders[orders.Product_ID.eq(state.Product_ID) & orders.Hub_ID.eq(state.Hub_ID)]
        inbound = supply[supply.Product_ID.eq(state.Product_ID) & supply.Hub_ID.eq(state.Hub_ID)]
        label = str((state.Product_ID, state.Hub_ID))
        check('STATE_RELEASE:' + label, quantity_matches(total(customer, 'Released_Qty'), state.Customer_Released_Qty))
        check('STATE_BACKORDER:' + label, quantity_matches(total(customer, 'Backorder_Qty'), state.Final_Backorders))
        check('STATE_RECEIPT:' + label, quantity_matches(total(inbound, 'Received_Qty'), state.Supplier_Received_Qty))
        check('STATE_SUPPLY:' + label, quantity_matches(
            total(inbound, 'Outstanding_Qty') + state.Final_Transfer_On_Order, state.Final_On_Order))
    check('TRANSFER_PIPELINE', quantity_matches(
        opening_transfer_transit + total(inventory, 'Transfer_Out_Qty'),
        total(inventory, 'Transfer_In_Qty') + transfer_transit))
    check('RELEASE_LEDGER_LINK', quantity_matches(total(orders, 'Released_Qty'), total(inventory, 'Customer_Released_Qty')))
    check('BACKORDER_LEDGER_LINK', quantity_matches(total(orders, 'Backorder_Qty'), total(inventory, 'Final_Backorders')))
    check('RECEIPT_LEDGER_LINK', quantity_matches(total(supply, 'Received_Qty'), total(inventory, 'Supplier_Received_Qty')))
    check('ON_ORDER_LEDGER_LINK', quantity_matches(total(supply, 'Outstanding_Qty') + total(inventory, 'Final_Transfer_On_Order'), total(inventory, 'Final_On_Order')))
    logical = orders.groupby(['Order_ID', 'Product_ID'])[['Demand_Qty', 'Delivered_Qty']].agg(
        lambda values: _sum_finite(values, 'TERMINAL_LOGICAL_OVERFLOW'))
    workload = tuple(sorted((str(order), str(product), float(row.Demand_Qty))
                            for (order, product), row in logical.iterrows()))
    summary = dict(Reporting_Horizon_Days=horizon, Observed_Day=observed, Boundary=boundary,
        Post_Horizon_Observation=observed > horizon, Logical_Order_Count=len(logical),
        Workload_SHA256=hashlib.sha256(json.dumps(sorted(
            (order, product, quantity.hex()) for order, product, quantity in workload)).encode()).hexdigest(),
        Fully_Delivered_Order_Count=sum(quantity_matches(r.Demand_Qty, r.Delivered_Qty) for r in logical.itertuples()),
        Transfer_In_Transit_Qty=transfer_transit,
        Transfer_Outstanding_Qty=total(inventory, 'Final_Transfer_On_Order'),
        Backorder_Qty=total(orders, 'Backorder_Qty'), In_Transit_Qty=total(orders, 'In_Transit_Qty'),
        Outstanding_Supply_Qty=total(supply, 'Outstanding_Qty'), Final_On_Hand=total(inventory, 'Final_On_Hand'),
        Operational_Status='NOT_READY', TLC_Status='NOT_READY', Resource_Utilization_Status='NOT_READY',
        Final_Recommendation_Status='NOT_READY')
    return TerminalEvidence(pd.DataFrame(checks), summary, workload)


def compare_terminal_scope(left: TerminalEvidence, right: TerminalEvidence):
    """Same accounting scope is required; network outcomes need not be equal."""
    return (left.status == right.status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'
            and all(left.summary[key] == right.summary[key] for key in
                    ['Reporting_Horizon_Days', 'Observed_Day', 'Boundary'])
            and len(left.workload) == len(right.workload)
            and all(a[:2] == b[:2] and quantity_matches(a[2], b[2])
                    for a, b in zip(left.workload, right.workload)))


def delivery_horizon_evidence(events, *, horizon_days):
    """Partition recorded completions; never infer an undelivered order as zero.

    At-boundary rows are separate so no inclusive/exclusive policy is invented.
    This evidence must accompany, not truncate, legacy KPI inputs.
    """
    _schema(events, ('Event_Type', 'Order_ID', 'Simulation_Day', 'Quantity'), 'TERMINAL_EVENTS')
    horizon = _quantity(horizon_days, 'TERMINAL_HORIZON', positive=True)
    deliveries = events[events.Event_Type.eq('DELIVERY_COMPLETED')].copy(deep=True)
    deliveries['Simulation_Day'] = deliveries.Simulation_Day.map(lambda value: _quantity(value, 'DELIVERY_DAY'))
    deliveries['Quantity'] = deliveries.Quantity.map(lambda value: _quantity(value, 'DELIVERY_QUANTITY', positive=True))
    deliveries['Reporting_Position'] = deliveries.Simulation_Day.map(
        lambda day: 'BEFORE_HORIZON' if day < horizon else 'AT_HORIZON' if day == horizon else 'AFTER_HORIZON')
    return deliveries
