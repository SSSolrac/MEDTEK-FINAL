"""Client-required capstone topology and traceable documented serving policies.

Service evaluation does not certify costs or invent approval signatures. Legacy
engines and the strict Phase 2A/inbound-cost validator keep their original gates.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

import pandas as pd

from analytics.simulation.direct_supplier_hub_contract import (
    SCENARIO_ID, TOPOLOGY, CAPSTONE_SCOPE_REFERENCE, _ids, _number, _text, _false,
)
from analytics.simulation.direct_supplier_hub_engine import (
    TRUE, _keys, _require, _schema, build_direct_hub_requirements,
)
from analytics.simulation.validation import ACTIVE_LOGISTICS_HUBS, ValidationCheck

SCOPE_REFERENCE = CAPSTONE_SCOPE_REFERENCE
SERVING_ASSUMPTION = 'DOCUMENTED_NONSTOCKED_PRODUCTS_SERVED_FROM_MANILA'
SERVICE_LANE_COLUMNS = (
    'Lane_ID', 'Topology', 'Origin_Type', 'Supplier_ID', 'Supplier_Origin_ID',
    'Receiving_Hub', 'Eligible_Product_IDs_JSON', 'Eligible_Product_Groups_JSON',
    'Transport_Mode', 'Supplier_Processing_Days', 'Transport_Days', 'Customs_Days',
    'Zero_Lead_Time_Evidence', 'Evidence_Source', 'Approval_Status',
)
DOCUMENTED = {'APPROVED', 'CLIENT_APPROVED', 'MEDTEK_APPROVED', 'CLIENT_PROVIDED', 'DOCUMENTED_SCENARIO_INPUT'}


def capstone_config(receiving_hubs):
    return pd.DataFrame([dict(Scenario_ID=SCENARIO_ID, Topology=TOPOLOGY, Active_Flag=False,
        Receiving_Hubs_JSON=json.dumps(list(receiving_hubs)), Scenario_Basis_Reference=SCOPE_REFERENCE)])


@dataclass(frozen=True)
class ServiceContract:
    report: pd.DataFrame

    @property
    def contract_status(self):
        return 'NOT_READY' if self.report.Status.eq('FAIL').any() else 'COMPLETE'


def validate_service_lanes(config, lanes, *, supplier_origins, product_master, product_groups=None):
    """Validate inputs needed for physical flow; freight remains separately gated."""
    checks = []
    def check(code, passed, details):
        checks.append(ValidationCheck(code, 'CAPSTONE_SERVICE_INPUT', 'BLOCKER',
            'PASS' if passed else 'FAIL', details).as_dict())
    _schema(config, ('Scenario_ID', 'Topology', 'Active_Flag', 'Receiving_Hubs_JSON', 'Scenario_Basis_Reference'), 'CAPSTONE_CONFIG')
    time_fields = ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']
    _schema(lanes, tuple(field for field in SERVICE_LANE_COLUMNS if field not in time_fields), 'SERVICE_LANES')
    _schema(supplier_origins, ('Supplier_ID', 'Supplier_Origin_ID', 'Origin_Description'), 'SERVICE_ORIGINS')
    _schema(product_master, ('Product_ID', 'Simulation_Use'), 'SERVICE_PRODUCTS')
    _require(len(config) == 1, 'CAPSTONE_CONFIG_ROW', 'One explicit scenario configuration required.')
    row = config.iloc[0]
    hubs = _ids(row.Receiving_Hubs_JSON)
    check('CAPSTONE_IDENTITY', row.Scenario_ID == SCENARIO_ID and row.Topology == TOPOLOGY
          and row.Scenario_Basis_Reference == SCOPE_REFERENCE, 'Topology is the established client-defined capstone alternative.')
    check('PRODUCTION_DISCONNECTED', _false(row.Active_Flag), 'Service workflow remains separate from production execution.')
    check('RECEIVING_HUBS', hubs is not None and 'MANILA' in hubs and bool(set(hubs) - {'MANILA'})
          and set(hubs).issubset(ACTIVE_LOGISTICS_HUBS), 'Declare Manila and designated active receiving hubs.')
    _keys(lanes, ['Lane_ID'], 'SERVICE_LANES')
    _keys(supplier_origins, ['Supplier_ID', 'Supplier_Origin_ID'], 'SERVICE_ORIGINS')
    _keys(product_master, ['Product_ID'], 'SERVICE_PRODUCTS')
    known = set(product_master.loc[product_master.Simulation_Use.eq('INCLUDE_PHYSICAL_SIM'), 'Product_ID'])
    origins = set(zip(supplier_origins.Supplier_ID, supplier_origins.Supplier_Origin_ID))
    check('ORIGIN_DESCRIPTIONS', supplier_origins.Origin_Description.map(_text).ne('').all(), 'Physical supplier origins require evidence.')
    groups = {}
    if product_groups is not None:
        _schema(product_groups, ('Product_Group_ID', 'Product_ID'), 'SERVICE_GROUPS')
        _keys(product_groups, ['Product_Group_ID', 'Product_ID'], 'SERVICE_GROUPS')
        check('GROUP_PRODUCTS', set(product_groups.Product_ID).issubset(known), 'Group members require eligible physical products.')
        groups = product_groups.groupby('Product_Group_ID').Product_ID.agg(set).to_dict()
    covered = set()
    selections = []
    for lane in lanes.itertuples():
        prefix = 'SERVICE_LANE:' + _text(lane.Lane_ID) + ':'
        check(prefix + 'ORIGIN', lane.Topology == TOPOLOGY and lane.Origin_Type == 'SUPPLIER'
              and (lane.Supplier_ID, lane.Supplier_Origin_ID) in origins, 'Supplier origin must be explicit; Manila transfers cannot stand in for supplier inbound.')
        check(prefix + 'HUB', hubs is not None and lane.Receiving_Hub in hubs, 'Receiving hub must be designated.')
        covered.add(lane.Receiving_Hub)
        products, selected_groups = _ids(lane.Eligible_Product_IDs_JSON), _ids(lane.Eligible_Product_Groups_JSON)
        selected = set(products or [])
        group_valid = selected_groups is not None and set(selected_groups).issubset(groups)
        for group in selected_groups or []:
            selected.update(groups.get(group, set()))
        check(prefix + 'PRODUCTS', products is not None and group_valid and bool(selected)
              and selected.issubset(known), 'Explicit lane/product eligibility required; no wildcard.')
        check(prefix + 'MODE', lane.Transport_Mode in {'AIR', 'SEA', 'LAND'} or
              (lane.Transport_Mode == 'IMPORT' and (_number(getattr(lane, 'Total_Inbound_Lead_Time_Days', None)) or 0) > 0
               and getattr(lane, 'Lead_Time_Boundary', '') in {'PROCESSING_TRANSPORT_CUSTOMS_TOTAL',
                   'DOCUMENTED_SUPPLIER_TO_MANILA_IMPORTATION_TOTAL'}),
              'Explicit mode required; the existing IMPORT abstraction is usable only with an evidenced inclusive total, without inferring freight.')
        source = _text(lane.Evidence_Source)
        check(prefix + 'EVIDENCE', bool(source) and lane.Approval_Status in DOCUMENTED
              and not any(term in source.upper().replace('-', '_').replace(' ', '_') for term in
                          ['STOCK_TRANSFER', 'STOCKTRANSFER', 'MANILA_TO_SATELLITE', 'ROUTE_PARAMETER_MASTER']),
              'Documented supplier-lane evidence required; no fresh topology signature or transfer-rate substitution.')
        total = _number(getattr(lane, 'Total_Inbound_Lead_Time_Days', None))
        boundary = getattr(lane, 'Lead_Time_Boundary', '')
        total_basis = boundary == 'PROCESSING_TRANSPORT_CUSTOMS_TOTAL' or (
            boundary == 'DOCUMENTED_SUPPLIER_TO_MANILA_IMPORTATION_TOTAL' and lane.Receiving_Hub == 'MANILA'
            and getattr(lane, 'Lead_Time_Source', '') == 'SIM_ASSUMPTION_REGISTER:Central_Replenishment_Lead_Time_Days')
        values = {field: _number(getattr(lane, field, None)) for field in time_fields}
        if total is not None or total_basis:
            check(prefix + 'TOTAL_LEAD_TIME', total is not None and total > 0 and total_basis,
                  'A quantified total may be used only with explicit processing/transport/customs boundary evidence.')
            if any(value is not None for value in values.values()):
                check(prefix + 'COMPONENT_TIMES', all(value is not None and (value > 0 if field == 'Transport_Days' else value >= 0)
                      for field, value in values.items()), 'Timing components cannot contain negative or invalid values.')
                check(prefix + 'TIME_BOUNDARY_CONSISTENCY', all(value is not None for value in values.values())
                      and total is not None and math.isclose(math.fsum(values.values()), total, rel_tol=1e-12, abs_tol=0.),
                      'Provided total and component times must describe the same complete timing boundary.')
        else:
            for field, value in values.items():
                check(prefix + field, value is not None and (value > 0 if field == 'Transport_Days' else value >= 0),
                      'Quantified supplier-lane timing required; unquantified supporting references cannot run.')
                if value == 0:
                    check(prefix + field + '_ZERO_EVIDENCE', bool(_text(lane.Zero_Lead_Time_Evidence)), 'Explicit zero timing requires supporting evidence.')
        signature = (lane.Supplier_ID, lane.Supplier_Origin_ID, lane.Receiving_Hub, lane.Transport_Mode)
        for prior_signature, prior_products in selections:
            check(prefix + 'NONOVERLAP:' + str(len(checks)), signature != prior_signature or not selected.intersection(prior_products),
                  'Overlapping lane/product choices need an explicit allocation rule.')
        selections.append((signature, selected))
    check('SERVICE_LANES_REQUIRED', not lanes.empty and hubs is not None and set(hubs).issubset(covered),
          'Quantified supplier lanes are required for every designated receiving location.')
    return ServiceContract(pd.DataFrame(checks))


def build_served_requirements(demand, hub_region_map, inventory_policy):
    """Preserve source allocations and apply the documented nonstocked serving rule.

    Only explicit legacy fallback rows permit Manila service. Missing/contradictory
    policies still block. Consolidate split allocations sharing the SAME final
    product/region/week/hub; no regional share or forecast quantity is edited.
    """
    requirements = build_direct_hub_requirements(demand, hub_region_map)
    _schema(inventory_policy, ('Scenario', 'Product_ID', 'Hub_ID', 'Required_Policy_Flag',
        'Policy_Ready_Flag', 'Satellite_Eligible_Flag', 'Policy_Status', 'Policy_Source'), 'CAPSTONE_STOCKING_POLICY')
    dec = inventory_policy[inventory_policy.Scenario.map(_text).eq('DECENTRALIZED')].copy()
    for column in ['Product_ID', 'Hub_ID']:
        dec[column] = dec[column].map(_text)
    _keys(dec, ['Product_ID', 'Hub_ID'], 'CAPSTONE_STOCKING_POLICY')
    policies = dec.set_index(['Product_ID', 'Hub_ID']).to_dict(orient='index')
    mappings = hub_region_map[hub_region_map.Scenario.map(_text).eq('DECENTRALIZED') &
        hub_region_map.Active_Flag.map(lambda value: _text(value).upper() in TRUE)]
    shares = {(_text(row.Region), _text(row.Primary_Hub)): float(row.Allocation_Share) for row in mappings.itertuples()}
    records = []
    for requirement in requirements.itertuples():
        original = requirement.Receiving_Hub
        serving, assumption, policy_source = original, '', ''
        if original != 'MANILA':
            policy = policies.get((requirement.Product_ID, original))
            _require(policy is not None, 'SERVING_POLICY_MISSING', f'No documented policy for {requirement.Product_ID}/{original}.')
            yes = lambda field: _text(policy[field]).upper() in TRUE
            stocked = yes('Required_Policy_Flag') and yes('Policy_Ready_Flag') and yes('Satellite_Eligible_Flag') and _text(policy['Policy_Status']).startswith('READY_')
            fallback = all(_false(policy[field]) for field in ['Required_Policy_Flag', 'Policy_Ready_Flag', 'Satellite_Eligible_Flag']) and policy['Policy_Status'] == 'MANILA_FALLBACK_NOT_STOCKED_AT_SATELLITE'
            _require(bool(_text(policy['Policy_Source'])) and (stocked or fallback), 'SERVING_POLICY_UNSUPPORTED',
                     f'Unresolved/contradictory stocking assignment {requirement.Product_ID}/{original}.')
            policy_source = policy['Policy_Source']
            if fallback:
                serving, assumption = 'MANILA', SERVING_ASSUMPTION
        records.append(dict(Product_ID=requirement.Product_ID, Region=requirement.Region,
            Forecast_Week=requirement.Forecast_Week, Receiving_Hub=serving, Required_Qty=requirement.Required_Qty,
            Original_Hub=original, Original_Requirement_ID=requirement.Requirement_ID,
            Original_Allocation_Share=shares[(requirement.Region, original)],
            Serving_Assumption_ID=assumption, Policy_Source=policy_source, Scope_Reference=SCOPE_REFERENCE))
    trace = pd.DataFrame(records)
    _require(not trace.empty, 'CAPSTONE_DEMAND_REQUIRED', 'Positive frozen demand required.')
    groups = {}
    for record in records:
        key = tuple(record[field] for field in ['Product_ID', 'Region', 'Forecast_Week', 'Receiving_Hub'])
        groups.setdefault(key, []).append(record)
    rows = []
    for key, group in sorted(groups.items()):
        product, region, week, hub = key
        rows.append(dict(Requirement_ID=json.dumps(list(key), separators=(',', ':')),
            Product_ID=product, Region=region, Forecast_Week=week, Receiving_Hub=hub,
            Required_Qty=math.fsum(item['Required_Qty'] for item in group),
            Allocation_Share=math.fsum(item['Original_Allocation_Share'] for item in group),
            Serving_Assumption_ID=SERVING_ASSUMPTION if any(item['Serving_Assumption_ID'] for item in group) else '',
            Original_Allocations_JSON=json.dumps(group, allow_nan=False, separators=(',', ':'))))
    return pd.DataFrame(rows), trace
