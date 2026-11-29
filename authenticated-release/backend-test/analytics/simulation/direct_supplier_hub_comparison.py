"""Stronger isolated paired validation bound to actual openings/plans/terminals.

No pipeline registration, execution, KPI formula, cost approval or winner selection.
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd

from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError, _quantity, _require, _schema
from analytics.simulation.direct_supplier_hub_methodology import MethodologyComparison, validate_methodology_pair
from analytics.simulation.direct_supplier_hub_readiness import compare_terminal_scope, quantity_matches
from analytics.simulation.direct_supplier_hub_terminal import adapt_terminal
from analytics.simulation.validation import ValidationCheck

PAIR_EVIDENCE_COLUMNS = (
    'Central_Inputs_SHA256', 'Direct_Inputs_SHA256', 'Opening_Methodology',
    'Supply_Opportunity_Policy', 'Reporting_Boundary_Approval_Reference',
    'Terminal_Scope_Policy', 'Observation_Day', 'Observation_Boundary',
)


def _fingerprint(opening, plan):
    workload = opening.workload.copy()
    workload['Forecast_Week'] = pd.to_datetime(workload.Forecast_Week, format='mixed').dt.strftime('%Y-%m-%d')
    workload['Regional_Forecast_Qty'] = workload.Regional_Forecast_Qty.map(lambda value: float(value).hex())
    frozen_workload = workload[['Product_ID', 'Region', 'Forecast_Week', 'Regional_Forecast_Qty']].sort_values(
        ['Product_ID', 'Region', 'Forecast_Week']).to_dict(orient='records')
    payload = dict(Workload=frozen_workload, Start_Date=opening.start_date.isoformat(), Horizon=opening.horizon_days,
        Opening_States=[(product, hub, float(value).hex()) for (product, hub), value in sorted(opening.states.items())],
        RNG_Initial_State=opening.rng_state, Supplier_Plan=plan)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, allow_nan=False).encode()).hexdigest()


def comparison_input_fingerprints(central, direct, central_opening, direct_opening):
    """Read actual plans only. Approval must bind these exact scenario inputs."""
    _require(central_opening.owner is central and direct_opening.owner is direct,
             'PAIR_OPENING_BINDING', 'Opening captures belong to different engine objects.')
    central_plan = central._supplier_import_plan().to_dict(orient='records')
    direct_plan = [dict(Supplier_Order_ID=order['order_id'], Requirement_ID=order['requirement'].Requirement_ID,
        Product_ID=order['requirement'].Product_ID, Hub_ID=order['requirement'].Receiving_Hub,
        Lane_ID=order['lane'].Lane_ID, Quantity=order['quantity'], Order_Day=order['order_day'], Lead_Days=order['lead'])
        for order in direct._supplier._plan]
    return dict(Central_Inputs_SHA256=_fingerprint(central_opening, central_plan),
                Direct_Inputs_SHA256=_fingerprint(direct_opening, direct_plan))


def validate_engine_pair(central, direct, direct_result, *, central_opening, direct_opening,
                         comparison_policy, observed_day, boundary, capstone_basis: str | None = None):
    """Check two already-executed isolated workflows. Never execute either model.

    Different opening stocks and planned supply are visible approved differences,
    not assumed equivalent or silently normalized. Current direct full-supply
    restriction is retained; cutoff evidence may nevertheless contain backorders.
    """
    if capstone_basis is not None:
        from analytics.simulation.capstone_scenario import SCOPE_REFERENCE
        _require(capstone_basis == SCOPE_REFERENCE and direct._supplier._capstone_service,
                 'PAIR_CAPSTONE_BASIS', 'Documented capstone comparison requires the validated capstone service workflow.')
    baseline = validate_methodology_pair(central, direct_result, comparison_policy=comparison_policy, capstone_basis=capstone_basis)
    checks = [row for row in baseline.report.to_dict(orient='records')
              if capstone_basis is None or row['Check_ID'] != 'UNMET_ORDER_TREATMENT']
    def check(code, passed, details):
        checks.append(ValidationCheck(code, 'ISOLATED_ENGINE_PAIR', 'BLOCKER',
            'PASS' if passed else 'FAIL', details).as_dict())
    try:
        _require(isinstance(comparison_policy, pd.DataFrame), 'PAIR_POLICY_REQUIRED', 'Explicit paired approval evidence required.')
        _schema(comparison_policy, PAIR_EVIDENCE_COLUMNS, 'PAIR_ACTUAL_EVIDENCE')
        _require(len(comparison_policy) == 1, 'PAIR_POLICY_ROW', 'Exactly one paired approval record required.')
        policy = comparison_policy.iloc[0]
        actual = comparison_input_fingerprints(central, direct, central_opening, direct_opening)
        for field, value in actual.items():
            check(field.upper(), policy[field] == value, 'Approval must bind actual opening balances, initial RNG state and supplier plan: ' + value)
        check('OPENING_METHODOLOGY', policy.Opening_Methodology == 'EXPLICIT_TOPOLOGY_SPECIFIC_OPENINGS',
              'Different state sets and opening quantities require explicit approval; no equal-stock proxy is invented.')
        check('SUPPLY_OPPORTUNITY', policy.Supply_Opportunity_Policy == 'TOPOLOGY_SPECIFIC_EXPLICIT_PLANS',
              'Review the fingerprint-bound order timing, destination, lead time and quantities; a generic approval label is insufficient.')
        check('REPORTING_POLICY', _quantity(policy.Observation_Day, 'PAIR_OBSERVATION_DAY') == observed_day
              and policy.Observation_Boundary == boundary
              and bool(str(policy.Reporting_Boundary_Approval_Reference).strip())
              and pd.notna(policy.Reporting_Boundary_Approval_Reference)
              and policy.Terminal_Scope_Policy == 'EVENT_DRAIN_WITH_DECLARED_OBSERVATION',
              f'Actual observation={observed_day}; boundary={boundary}. Future operational cutoff policy remains separately gated.')
        check('SEPARATE_RANDOM_STREAMS', central_opening.rng_state is not None and direct_opening.rng_state is not None
              and central_opening.rng_state != direct_opening.rng_state,
              'Independent-stream policy requires different captured initial RNG states. Different seeds do not establish paired draws or certify statistical independence; replicated design still needs approval.')
        check('DIRECT_RESULT_BINDING', direct_result.events.equals(direct._kernel.logger.to_frame()),
              'Result must match the actual direct workflow log, not another fixture or edited event table.')
        _schema(direct_result.inventory, ('Product_ID', 'Hub_ID', 'Final_On_Hand', 'Final_On_Order',
            'Final_Backorders', 'Availability_Tracked_Days'), 'PAIR_DIRECT_INVENTORY')
        snapshots = direct_result.inventory.set_index(['Product_ID', 'Hub_ID'])
        inventory_binding = snapshots.index.is_unique and set(snapshots.index) == set(direct._kernel.inventory)
        if inventory_binding:
            for key, state in direct._kernel.inventory.items():
                row = snapshots.loc[key]
                inventory_binding = inventory_binding and all(quantity_matches(actual_, stored) for actual_, stored in [
                    (state.on_hand, row.Final_On_Hand), (state.on_order, row.Final_On_Order),
                    (state.backorders, row.Final_Backorders), (state.availability_tracked_days, row.Availability_Tracked_Days)])
        check('DIRECT_INVENTORY_BINDING', inventory_binding,
              'Inventory result must match actual initialized state identities, final balances and tracked days.')
        left = adapt_terminal(central, central_opening, observed_day=observed_day, boundary=boundary)
        right = adapt_terminal(direct, direct_opening, observed_day=observed_day, boundary=boundary)
        if capstone_basis is not None:
            check('UNMET_ORDER_TREATMENT', compare_terminal_scope(left.accounting, right.accounting),
                  'Retained incomplete orders are valid outcomes only with reconciled equivalent terminal accounting; KPI formulas remain unchanged.')
        check('ACTUAL_TERMINAL_SCOPE', compare_terminal_scope(left.accounting, right.accounting),
              'Both ledgers must reconcile the same logical workload, horizon, observation and boundary. Terminal outcome quantities need not be equal.')
        for label, result in [('CENTRAL', left), ('DIRECT', right)]:
            check(label + '_TERMINAL_QUANTITIES', result.accounting.status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY',
                  json.dumps(result.accounting.summary, sort_keys=True))
    except DirectHubInputError as error:
        checks.extend(error.report.to_dict(orient='records'))
    return MethodologyComparison(pd.DataFrame(checks))
