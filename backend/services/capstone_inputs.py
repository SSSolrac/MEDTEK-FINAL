"""Explicit opt-in reuse of documented inputs, without new operational policies."""
import math

import pandas as pd

from analytics.simulation.capstone_scenario import build_served_requirements
from analytics.simulation.direct_supplier_hub_contract import _text, _number
from analytics.simulation.direct_supplier_hub_engine import TRUE, FALSE, OPENING_COLUMNS, _require, _schema, _keys

MANILA_IMPORT_BOUNDARY = 'DOCUMENTED_SUPPLIER_TO_MANILA_IMPORTATION_TOTAL'
MANILA_IMPORT_PARAMETER = 'Central_Replenishment_Lead_Time_Days'


def reuse_documented_inputs(frames):
    """Only fill inputs explicitly selected through the input_reuse table.

    Opening quantities remain labelled policy proxies, not physical counts.
    Regional supplier timing, order schedules and opening coverage are NEVER
    inferred. Caller passes deep copies so frozen source tables stay unchanged.
    """
    options = frames.get('input_reuse', pd.DataFrame())
    if options.empty:
        return
    _schema(options, ('Reuse_Policy_Opening_Balances', 'Reuse_Documented_Manila_Lead_Time'), 'INPUT_REUSE')
    _require(len(options) == 1, 'INPUT_REUSE_ROW', 'One explicit input-reuse selection required.')
    flags = options.iloc[0].map(lambda value: _text(value).upper())
    _require(flags.isin(TRUE | FALSE).all(), 'INPUT_REUSE_FLAGS', 'Explicit boolean reuse selections required.')
    if flags.Reuse_Policy_Opening_Balances in TRUE:
        _require('opening_inventory' not in frames, 'OPENING_REUSE_CONFLICT',
                 'Supply explicit openings or request documented policy reuse, never both.')
        requirements, _ = build_served_requirements(frames['demand'], frames['hub_region_map'], frames['serving_policy'])
        policy = frames['serving_policy']
        _schema(policy, tuple(OPENING_COLUMNS) + ('Scenario', 'Policy_Source', 'Required_Policy_Flag', 'Policy_Ready_Flag'),
                'OPENING_POLICY_REUSE')
        policy = policy[policy.Scenario.eq('DECENTRALIZED')].copy()
        _keys(policy, ['Product_ID', 'Hub_ID'], 'OPENING_POLICY_REUSE')
        needed = set(zip(requirements.Product_ID, requirements.Receiving_Hub))
        selected = policy[[key in needed for key in zip(policy.Product_ID, policy.Hub_ID)]].copy()
        _require(set(zip(selected.Product_ID, selected.Hub_ID)) == needed
                 and selected.Required_Policy_Flag.map(lambda v: _text(v).upper() in TRUE).all()
                 and selected.Policy_Ready_Flag.map(lambda v: _text(v).upper() in TRUE).all()
                 and selected.Policy_Source.map(_text).ne('').all(),
                 'OPENING_POLICY_REUSE_COVERAGE', 'Every served Product/Hub needs an existing ready, documented opening policy.')
        frames['opening_inventory'] = selected[list(OPENING_COLUMNS)].copy()
        frames['execution_evidence']['Opening_Evidence_Source'] = 'SIM_INVENTORY_POLICY:INITIAL_BALANCES_POLICY_PROXY'
    if flags.Reuse_Documented_Manila_Lead_Time in TRUE:
        assumptions = frames.get('assumption_register', pd.DataFrame())
        _schema(assumptions, ('Parameter', 'Value', 'Status', 'Applied_Flag', 'Source', 'Unit'), 'MANILA_TIMING_REUSE')
        reference = assumptions[assumptions.Parameter.eq(MANILA_IMPORT_PARAMETER)]
        _require(len(reference) == 1, 'MANILA_TIMING_REFERENCE', 'One documented Manila import lead-time reference required.')
        row = reference.iloc[0]
        value = _number(row.Value)
        _require(value is not None and math.isfinite(value) and value > 0 and row.Status == 'CLIENT_PROVIDED'
                 and _text(row.Applied_Flag).upper() in TRUE and row.Unit == 'DAYS' and bool(_text(row.Source)),
                 'MANILA_TIMING_EVIDENCE', 'Reuse only a quantified, applied client-provided importation lead time in days.')
        lanes = frames['lanes']
        selected = lanes.Receiving_Hub.eq('MANILA')
        _require(selected.any(), 'MANILA_TIMING_LANE', 'A supplier-to-Manila lane must already be explicitly mapped.')
        for field in ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days', 'Total_Inbound_Lead_Time_Days']:
            if field in lanes:
                _require(lanes.loc[selected, field].map(_text).eq('').all(), 'MANILA_TIMING_REUSE_CONFLICT',
                         'Explicit lane timing cannot be overwritten by documentary reuse.')
        lanes.loc[selected, 'Total_Inbound_Lead_Time_Days'] = value
        lanes.loc[selected, 'Lead_Time_Boundary'] = MANILA_IMPORT_BOUNDARY
        lanes.loc[selected, 'Lead_Time_Source'] = f'SIM_ASSUMPTION_REGISTER:{MANILA_IMPORT_PARAMETER}'
