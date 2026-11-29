"""Accepted prospective costs, in memory only; never operational TLC.

No default prices, acceptance records, shipments or omitted-cost zeros. The
caller supplies a complete component register and manifests against the actual
event catalog. Unsupported tariff/FX/period rules fail closed.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict

import pandas as pd

VERSION = 'PROSPECTIVE_COST_V1'
READY = 'CONDITIONAL_SCENARIO_COST_READY'
ACCEPTED = 'ACCEPTED_FOR_SCENARIO_ANALYSIS'
EVIDENCE_TYPES = {'ACADEMICALLY_ACCEPTED_PROSPECTIVE_ESTIMATE',
                  'SUPPLIER_FREIGHT_INVOICE', 'APPROVED_SUPPLIER_QUOTE',
                  'VERIFIED_HISTORICAL_OPERATING_COST',
                  'USER_DIRECTED_RESEARCH_ASSUMPTION'}
TRANSPORT = {'SUPPLIER_INBOUND', 'CUSTOMER_DELIVERY', 'STOCK_TRANSFER'}
COMPONENTS = TRANSPORT | {'INVENTORY_HOLDING', 'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'}
METADATA = ('Evidence_Type', 'Methodology', 'Source_Reference', 'Acceptance_Status',
            'Acceptance_Reference', 'Accepted_By', 'Boundary_Reference')
TABLES = ('prospective_cost_scope', 'prospective_tariffs', 'prospective_shipments',
          'prospective_shipment_lines', 'prospective_product_values',
          'prospective_product_physics', 'prospective_holding_rates',
          'prospective_expenses', 'prospective_cost_acceptance')


def conditional_cost_comparison(central, direct, methodology):
    """Full amounts remain distinct from their signed incremental difference."""
    ready = (methodology == 'ALIGNED_FOR_ISOLATED_EVALUATION'
             and central.iloc[0].Conditional_TLC_Status == direct.iloc[0].Conditional_TLC_Status == READY)
    left = float(central.iloc[0].Conditional_Total_Logistics_Cost) if ready else None
    right = float(direct.iloc[0].Conditional_Total_Logistics_Cost) if ready else None
    return dict(Status='CONDITIONAL_PAIRED_COSTS_READY' if ready else 'NOT_READY', Currency='PHP',
        Centralized_Full_TLC=left, Proposed_Decentralized_Full_TLC=right,
        Incremental_Decentralized_Minus_Centralized_PHP=right-left if ready else None,
        Cost_Boundary='COMPLETE_FULL_COSTS; DIFFERENCE_IS_INCREMENTAL_ONLY',
        Evidence_Scope='ACCEPTED_SCENARIO_ONLY_NOT_OPERATIONAL')


class CostInputError(ValueError):
    pass


def require(ok, code):
    if not ok:
        raise CostInputError(code)


def frame(tables, name):
    value = tables.get(name, [])
    return value.copy(deep=True) if isinstance(value, pd.DataFrame) else pd.DataFrame(value)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def number(value, *, positive=False):
    require(not pd.api.types.is_bool(value), 'FINITE_NUMERIC_VALUE_REQUIRED')
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise CostInputError('FINITE_NUMERIC_VALUE_REQUIRED') from None
    require(math.isfinite(value) and (value > 0 if positive else value >= 0), 'FINITE_NONNEGATIVE_VALUE_REQUIRED')
    return value


def same(a, b):
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=0.)


def total(values):
    try:
        value = math.fsum(values)
    except OverflowError:
        raise CostInputError('COST_ARITHMETIC_OVERFLOW') from None
    require(math.isfinite(value), 'COST_ARITHMETIC_OVERFLOW')
    return value


def schema(rows, columns, keys=()):
    require(rows.columns.is_unique and set(columns).issubset(rows.columns), 'COST_TABLE_SCHEMA_REQUIRED')
    if keys:
        require(not rows.duplicated(list(keys)).any() and rows[list(keys)].map(text).all().all(),
                'UNIQUE_NONBLANK_COST_IDENTITIES_REQUIRED')


def evidence(row):
    require(all(text(row.get(k)) for k in METADATA), 'COST_METHODOLOGY_SOURCE_ACCEPTANCE_BOUNDARY_REQUIRED')
    require(row['Evidence_Type'] in EVIDENCE_TYPES and row['Acceptance_Status'] == ACCEPTED,
            'EXPLICIT_SUPPORTED_COST_EVIDENCE_ACCEPTANCE_REQUIRED')


def json_value(value, kind):
    try:
        result = json.loads(value)
    except (ValueError, TypeError):
        raise CostInputError('VALID_COST_JSON_REQUIRED') from None
    require(isinstance(result, kind), 'VALID_COST_JSON_REQUIRED')
    return result


def canonical(value):
    """Stable across API records/DataFrames; retains exact represented numbers."""
    if isinstance(value, dict):
        return {str(k): canonical(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    if value is None or pd.api.types.is_scalar(value) and pd.isna(value):
        return None
    if pd.api.types.is_bool(value):
        return bool(value)
    if isinstance(value, str):
        return value
    if pd.api.types.is_number(value):
        require(math.isfinite(float(value)), 'NONFINITE_FINGERPRINT_INPUT')
        return {'number': float(value).hex()}
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    raise CostInputError('UNSUPPORTED_FINGERPRINT_VALUE')


def digest(value):
    return hashlib.sha256(json.dumps(canonical(value), sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def frame_records_digest(rows):
    """Hash ordered records with frame/list scalar equivalence and bounded memory."""
    hasher = hashlib.sha256()
    columns = sorted(rows.columns)
    schema_bytes = json.dumps(dict(columns=columns, records=len(rows), pandas_version=pd.__version__),
        separators=(',', ':'), ensure_ascii=True).encode()
    hasher.update(schema_bytes)
    def stable_cell(value):
        if value is None or value is pd.NA or value is pd.NaT:
            return 'NULL'
        if isinstance(value, (dict, list, tuple, set)):
            return 'JSON:' + json.dumps(canonical(value), sort_keys=True, separators=(',', ':'), allow_nan=False)
        if pd.api.types.is_scalar(value) and pd.isna(value):
            return 'NULL'
        if pd.api.types.is_bool(value):
            return 'BOOL:' + ('1' if bool(value) else '0')
        if isinstance(value, str):
            return 'STR:' + value
        if isinstance(value, pd.Timestamp):
            return 'TIME:' + value.isoformat()
        if pd.api.types.is_number(value):
            numeric = float(value)
            require(math.isfinite(numeric), 'NONFINITE_FINGERPRINT_INPUT')
            return 'NUM:' + numeric.hex()
        raise CostInputError('UNSUPPORTED_FINGERPRINT_VALUE')
    for column in columns:
        hasher.update(column.encode('utf-8'))
        series = rows[column]
        if pd.api.types.is_bool_dtype(series.dtype):
            normalized = series.astype('bool')
        elif pd.api.types.is_numeric_dtype(series.dtype):
            normalized = pd.to_numeric(series, errors='raise').astype('float64')
        elif pd.api.types.is_string_dtype(series.dtype) and series.dtype != object:
            normalized = series.astype('string')
        else:
            from pandas.api.types import infer_dtype
            inferred = infer_dtype(series, skipna=True)
            if inferred in {'integer', 'floating', 'mixed-integer-float', 'empty'}:
                normalized = pd.to_numeric(series, errors='raise').astype('float64')
            elif inferred == 'string':
                normalized = series.astype('string')
            elif inferred == 'boolean':
                normalized = series.astype('bool')
            else:
                normalized = series.map(stable_cell).astype('object')
        hashes = pd.util.hash_pandas_object(normalized, index=False, categorize=False)
        hasher.update(hashes.to_numpy(dtype='uint64', copy=False).tobytes())
    return hasher.hexdigest()


def table_manifest(tables, *, excluded=(), remove_bindings=False):
    result = {}
    for name in sorted(tables):
        if name in excluded:
            continue
        rows = frame(tables, name)
        if remove_bindings and name in {'decision_acceptance', 'prospective_cost_acceptance',
                                       'sensitivity_cases', 'scoring_sensitivity'}:
            rows = rows.drop(columns=[c for c in rows if c.endswith('_SHA256')
                                     or c == 'Conditional_Manifest_Version'])
        # Record order is itself an input (ties/schedules can depend on it).
        result[name] = dict(columns=sorted(rows.columns), records=rows.to_dict('records'))
    return result


def conditional_manifest(tables, fingerprints, methodology):
    """References/statuses included; only self-referential digest cells excluded."""
    streamed_tables = {}
    for name in sorted(tables):
        rows = frame(tables, name)
        if name in {'decision_acceptance', 'prospective_cost_acceptance', 'sensitivity_cases', 'scoring_sensitivity'}:
            rows = rows.drop(columns=[c for c in rows if c.endswith('_SHA256')
                                     or c == 'Conditional_Manifest_Version'])
        streamed_tables[name] = dict(columns=sorted(rows.columns), records=len(rows),
                                     records_sha256=frame_records_digest(rows))
    payload = dict(Version=VERSION, Tables=streamed_tables,
                   Engine_Inputs=fingerprints, Methodology=methodology)
    return dict(**fingerprints, Conditional_Manifest_Version=VERSION,
                Conditional_Inputs_SHA256=digest(payload))


def cost_input_hash(tables, events, inventory, scenario):
    # Decision/sensitivity acceptance follows cost calculation, so cannot be a
    # prerequisite of its digest. The complete paired manifest binds them later.
    streamed_tables = {}
    for name in sorted(tables):
        if name in {'decision_acceptance', 'sensitivity_cases', 'scoring_sensitivity'}:
            continue
        rows = frame(tables, name)
        if name == 'prospective_cost_acceptance':
            rows = rows.drop(columns=[c for c in rows if c.endswith('_SHA256')
                                     or c == 'Conditional_Manifest_Version'])
        streamed_tables[name] = dict(columns=sorted(rows.columns), records=len(rows),
                                     records_sha256=frame_records_digest(rows))
    return digest(dict(Version=VERSION, Scenario=scenario, Tables=streamed_tables,
        Events=dict(columns=sorted(events.columns), records=len(events),
                    records_sha256=frame_records_digest(events)),
        Inventory=dict(columns=sorted(inventory.columns), records=len(inventory),
                       records_sha256=frame_records_digest(inventory))))


def cost_event_catalog(events):
    """Event identity, not forecast-row count, anchors shipment formation.

    Stable movement ordinals plus exact source-trace fingerprints retain the
    movement cohort, including repeated otherwise-identical completions.
    All completed movements, including post-horizon ones, must reconcile. Their
    costs enter the fixed period only when the release/order booking is in [0,H).
    """
    rows = []
    supplier_source = events['Source'].eq('SUPPLIER') if 'Source' in events else pd.Series(False, index=events.index)
    movement_mask = (events.Event_Type.eq('DELIVERY_COMPLETED')
        | events.Event_Type.eq('STOCK_TRANSFER_RECEIPT')
        | (events.Event_Type.eq('REPLENISHMENT_RECEIPT') & supplier_source))
    movement_events = events.loc[movement_mask]
    for movement_ordinal, event in enumerate(movement_events.to_dict('records')):
        typ = event.get('Event_Type')
        if typ == 'DELIVERY_COMPLETED':
            component, origin, destination = 'CUSTOMER_DELIVERY', event.get('Hub_ID'), event.get('Region')
            dispatch = event.get('Release_Day')
        elif typ == 'REPLENISHMENT_RECEIPT' and event.get('Source') == 'SUPPLIER':
            component, origin, destination = 'SUPPLIER_INBOUND', 'SUPPLIER', event.get('Hub_ID')
            # Inclusive order-to-receipt timing needs no fabricated components.
            dispatch = number(event.get('Simulation_Day')) - number(event.get('Lead_Time_Days'))
        elif typ == 'STOCK_TRANSFER_RECEIPT':
            component, origin, destination = 'STOCK_TRANSFER', event.get('Primary_Hub'), event.get('Hub_ID')
            dispatch = number(event.get('Simulation_Day')) - number(event.get('Lead_Time_Days'))
        else:
            continue
        # The full event table is hash-bound by cost_input_hash and checked
        # against each shipment's movement attributes below. A stable ordinal
        # key avoids re-serializing wide event rows for every movement.
        key = f'MOVEMENT:{movement_ordinal:09d}'
        rows.append(dict(Event_Key=key, Component=component, Product_ID=event.get('Product_ID'),
            Origin=origin, Destination=destination, Transport_Mode=event.get('Transport_Mode'),
            Release_Or_Order_Day=number(dispatch), Receipt_Day=number(event.get('Simulation_Day')),
            Quantity=number(event.get('Quantity'), positive=True), Lane_ID=event.get('Lane_ID'),
            Supplier_ID=event.get('Supplier_ID'), Supplier_Origin_ID=event.get('Supplier_Origin_ID')))
    return rows


def calculate_conditional_cost(tables, events, inventory, scenario):
    """Return a withheld amount on ANY unsupported/missing component."""
    result = dict(Conditional_Total_Logistics_Cost=None, Conditional_TLC_Status='NOT_READY',
        Conditional_Cost_Contract_Version=VERSION,
        Conditional_Cost_Evidence_Scope='ACCEPTED_SCENARIO_ONLY_NOT_OPERATIONAL',
        Conditional_Cost_Boundary='FULL_LOGISTICS_COST_NOT_INCREMENTAL',
        Conditional_Cost_Inputs_SHA256=None, Conditional_Cost_Blockers=[], Conditional_Cost_Detail=[])
    if not any(name in tables for name in TABLES):
        result['Conditional_Cost_Blockers'] = ['EXPLICIT_PROSPECTIVE_COST_INPUTS_REQUIRED']
        return result
    try:
        binding = cost_input_hash(tables, events, inventory, scenario)
        result['Conditional_Cost_Inputs_SHA256'] = binding
        schema(inventory, ('Product_ID', 'Hub_ID', 'Availability_Tracked_Days', 'Inventory_Quantity_Day_Area', 'Average_On_Hand'),
               ('Product_ID', 'Hub_ID'))
        horizons = [number(v, positive=True) for v in inventory.Availability_Tracked_Days]
        require(horizons and len(set(horizons)) == 1, 'CONSISTENT_FIXED_COST_HORIZON_REQUIRED')
        horizon = horizons[0]
        require(horizon == 364., 'PROSPECTIVE_COST_REQUIRES_364_DAY_REPORTING_PERIOD')
        if scenario == 'CENTRALIZED':
            hubs = {'MANILA'}
        else:
            config = frame(tables, 'config')
            schema(config, ('Receiving_Hubs_JSON',))
            require(len(config) == 1, 'ONE_RECEIVING_NETWORK_REQUIRED')
            hubs = set(json_value(config.iloc[0].Receiving_Hubs_JSON, list))
        require(set(inventory.Hub_ID).issubset(hubs), 'INVENTORY_RECEIVING_NETWORK_MISMATCH')
        selected = {}
        for name in TABLES:
            rows = frame(tables, name)
            if not rows.empty:
                schema(rows, ('Scenario',))
                require(rows.Scenario.isin({'CENTRALIZED', 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'}).all(),
                        'SUPPORTED_COST_SCENARIO_REQUIRED')
                rows = rows[rows.Scenario.eq(scenario)].copy()
            selected[name] = rows
        acceptance = selected['prospective_cost_acceptance']
        schema(acceptance, ('Cost_Inputs_SHA256', *METADATA))
        require(len(acceptance) == 1, 'ONE_INPUT_BOUND_COST_ACCEPTANCE_REQUIRED')
        evidence(acceptance.iloc[0])
        require(acceptance.iloc[0].Cost_Inputs_SHA256 == binding, 'COST_ACCEPTANCE_INPUT_BINDING_MISMATCH')

        scope = selected['prospective_cost_scope']
        schema(scope, ('Component', 'Hub_ID', 'Applicability', 'Included_In_Component', 'Cost_Items_JSON', *METADATA),
               ('Component', 'Hub_ID'))
        expected = {(c, 'NETWORK') for c in TRANSPORT | {'INVENTORY_HOLDING'}} | {
            (c, h) for c in {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'} for h in hubs}
        require(set(zip(scope.Component, scope.Hub_ID)) == expected, 'COMPLETE_COMPONENT_AND_HUB_SCOPE_REQUIRED')
        scopes, owners = {}, set()
        for row in scope.to_dict('records'):
            evidence(row)
            key = (row['Component'], row['Hub_ID']); scopes[key] = row
            require(row['Applicability'] in {'APPLICABLE', 'NOT_APPLICABLE', 'INCLUDED_IN_COMPONENT'}, 'EXPLICIT_APPLICABILITY_REQUIRED')
            items = json_value(row['Cost_Items_JSON'], list)
            require(all(text(x) for x in items) and len(items) == len(set(items)), 'UNIQUE_COMPONENT_COST_ITEMS_REQUIRED')
            if row['Applicability'] == 'APPLICABLE':
                require(items and not text(row['Included_In_Component']), 'EXPLICIT_COMPONENT_OWNERSHIP_REQUIRED')
                for item in items:
                    require((row['Hub_ID'], item) not in owners, 'DUPLICATE_COMPONENT_COST_OWNERSHIP')
                    owners.add((row['Hub_ID'], item))
        for (component, hub), row in scopes.items():
            if row['Applicability'] == 'INCLUDED_IN_COMPONENT':
                owner = scopes.get((row['Included_In_Component'], hub))
                require(component in {'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'} and owner is not None
                        and owner['Applicability'] == 'APPLICABLE'
                        and bool(json_value(row['Cost_Items_JSON'], list))
                        and set(json_value(row['Cost_Items_JSON'], list)).issubset(json_value(owner['Cost_Items_JSON'], list)),
                        'INCLUDED_COMPONENT_REQUIRES_EXPLICIT_APPLICABLE_OWNER')
            if component in {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'INVENTORY_HOLDING'}:
                require(row['Applicability'] != 'NOT_APPLICABLE', 'REQUIRED_FACILITY_LABOUR_HOLDING_SCOPE')

        catalog = {row['Event_Key']: row for row in cost_event_catalog(events)}
        totals = defaultdict(list); details = []; charge_ids = set()
        def add(component, hub, identity, amount, basis):
            require(identity not in charge_ids, 'DUPLICATE_CHARGE_IDENTITY')
            charge_ids.add(identity)
            amount = number(amount)
            totals[component].append(amount)
            details.append(dict(Component=component, Hub_ID=hub, Charge_ID=identity, Cost_PHP=amount,
                                Calculation_Basis=basis, Evidence_Scope='ACCEPTED_SCENARIO_ONLY'))

        tariffs = selected['prospective_tariffs']
        shipments = selected['prospective_shipments']
        lines = selected['prospective_shipment_lines']
        physics = selected['prospective_product_physics']
        tariff_map, physics_map = {}, {}
        if not tariffs.empty:
            schema(tariffs, ('Tariff_ID', 'Component', 'Origin', 'Destination', 'Transport_Mode', 'Logistics_Provider',
                'Rate_Unit', 'Unit_Rate', 'Currency', 'Min_Quantity', 'Max_Quantity', 'Minimum_Charge_PHP',
                'Valid_From_Day', 'Valid_To_Day', 'Charge_Boundaries_JSON', 'Charge_Boundary_References_JSON',
                'Supplier_ID', 'Supplier_Origin_ID', 'Valuation_Overlap_Reference', *METADATA), ('Tariff_ID',))
            tariff_map = {r['Tariff_ID']: r for r in tariffs.to_dict('records')}
        if not physics.empty:
            schema(physics, ('Product_ID', 'UOM', 'Unit_Weight_KG', 'Unit_CBM', 'Currency', 'Unit', *METADATA), ('Product_ID',))
            for row in physics.to_dict('records'):
                evidence(row)
                require(row['Unit'] == 'PER_SIMULATION_UOM' and row['Currency'] == 'NOT_MONETARY', 'PHYSICAL_UOM_REQUIRED')
                number(row['Unit_Weight_KG'], positive=True)
                # A null volume remains unknown. It is usable only when the
                # accepted shipment explicitly requests actual-weight pricing.
                if not pd.isna(row['Unit_CBM']):
                    number(row['Unit_CBM'], positive=True)
                physics_map[row['Product_ID']] = row
        pm = frame(tables, 'product_master')
        schema(pm, ('Product_ID', 'UOM'))
        uoms = {}
        for product, group in pm.groupby('Product_ID'):
            require(group.UOM.nunique() == 1, 'UNAMBIGUOUS_SIMULATION_UOM_REQUIRED')
            uoms[product] = group.UOM.iloc[0]
        covered = defaultdict(list); used_tariffs = set()
        if not shipments.empty:
            schema(shipments, ('Shipment_ID', 'Charge_ID', 'Component', 'Tariff_ID', 'Origin', 'Destination',
                'Transport_Mode', 'Logistics_Provider', 'Release_Or_Order_Day', 'Receipt_Day', 'Chargeable_Quantity',
                'Chargeable_Unit', 'Volumetric_KG_Per_CBM', 'Supplier_ID', 'Supplier_Origin_ID', *METADATA), ('Shipment_ID',))
            schema(lines, ('Shipment_ID', 'Event_Key', 'Quantity'), ('Shipment_ID', 'Event_Key'))
            require(set(lines.Shipment_ID) == set(shipments.Shipment_ID), 'EXACT_MANIFEST_SHIPMENT_COVERAGE_REQUIRED')
        else:
            require(lines.empty, 'MANIFEST_WITHOUT_SHIPMENT')
        # A manifest is allowed to contain hundreds of thousands of event
        # movements. Filtering the full line table once per shipment is
        # quadratic and made real archived manifests impractical to price.
        # Group once, preserving source row order inside each shipment.
        lines_by_shipment = defaultdict(list)
        for shipment_id, event_key, quantity in lines[['Shipment_ID', 'Event_Key', 'Quantity']].itertuples(
                index=False, name=None):
            lines_by_shipment[shipment_id].append((event_key, quantity))
        for shipment in shipments.to_dict('records'):
            evidence(shipment)
            comp = shipment['Component']; require(comp in TRANSPORT, 'SUPPORTED_MOVEMENT_COMPONENT_REQUIRED')
            require(scopes[(comp, 'NETWORK')]['Applicability'] == 'APPLICABLE', 'MOVEMENT_OUTSIDE_APPLICABLE_SCOPE')
            require(shipment['Tariff_ID'] in tariff_map, 'EXPLICIT_TARIFF_REQUIRED')
            tariff = tariff_map[shipment['Tariff_ID']]; evidence(tariff); used_tariffs.add(tariff['Tariff_ID'])
            require(tariff['Currency'] == 'PHP', 'UNSUPPORTED_COST_CURRENCY')
            aggregate_import = (comp == 'SUPPLIER_INBOUND' and
                                shipment['Transport_Mode'] == 'AGGREGATE_IMPORT_BUNDLE')
            require(shipment['Transport_Mode'] in {'AIR', 'SEA', 'LAND'} or aggregate_import,
                    'EXPLICIT_FREIGHT_MODE_REQUIRED')
            require(all(text(shipment[k]) and shipment[k] == tariff[k] for k in
                        ['Component', 'Origin', 'Destination', 'Transport_Mode', 'Logistics_Provider']), 'TARIFF_APPLICABILITY_MISMATCH')
            boundaries = json_value(tariff['Charge_Boundaries_JSON'], dict)
            boundary_refs = json_value(tariff['Charge_Boundary_References_JSON'], dict)
            require(set(boundaries) == {'FREIGHT', 'DUTIES', 'BROKERAGE', 'RECEIVING', 'TAX'}
                    and boundaries['FREIGHT'] == 'BUNDLED'
                    and set(boundaries.values()).issubset({'BUNDLED', 'NOT_APPLICABLE'})
                    and set(boundary_refs) == set(boundaries) and all(text(v) for v in boundary_refs.values())
                    and text(tariff['Valuation_Overlap_Reference']), 'COMPLETE_REVIEWED_TRANSPORT_CHARGE_BOUNDARIES_REQUIRED')
            dispatch, receipt = number(shipment['Release_Or_Order_Day']), number(shipment['Receipt_Day'])
            require(dispatch <= receipt and number(tariff['Valid_From_Day']) <= dispatch <= number(tariff['Valid_To_Day']),
                    'TARIFF_PERIOD_OR_SHIPMENT_TIMING_INVALID')
            if comp == 'SUPPLIER_INBOUND':
                require(all(shipment[k] == tariff[k] for k in ['Supplier_ID', 'Supplier_Origin_ID']),
                        'TARIFF_PHYSICAL_SUPPLIER_ORIGIN_MISMATCH')
                origins = frame(tables, 'supplier_origins')
                schema(origins, ('Supplier_ID', 'Supplier_Origin_ID', 'Origin_Description'))
                match = origins[origins.Supplier_ID.eq(shipment['Supplier_ID'])
                                & origins.Supplier_Origin_ID.eq(shipment['Supplier_Origin_ID'])]
                require(len(match) == 1 and text(match.iloc[0].Origin_Description), 'EXPLICIT_PHYSICAL_SUPPLIER_ORIGIN_REQUIRED')
            actual_weight_only = shipment.get('Chargeable_Quantity_Basis') == 'ACTUAL_WEIGHT_ONLY'
            require(not actual_weight_only or shipment['Chargeable_Unit'] == 'KG', 'ACTUAL_WEIGHT_BASIS_REQUIRES_KG')
            weights, volumes = [], []
            for event_key, raw_quantity in lines_by_shipment.get(shipment['Shipment_ID'], []):
                require(event_key in catalog, 'UNKNOWN_MOVEMENT_EVENT')
                event = catalog[event_key]; qty = number(raw_quantity, positive=True)
                require(event['Component'] == comp and all(event[k] == shipment[k] for k in ['Origin', 'Destination'])
                        and same(event['Release_Or_Order_Day'], dispatch) and same(event['Receipt_Day'], receipt),
                        'SHIPMENT_EVENT_OR_SPLIT_TIMING_MISMATCH')
                # IMPORT is an inclusive service abstraction, not a freight mode.
                aggregate_supplier_bundle = (
                    comp == 'SUPPLIER_INBOUND'
                    and event['Transport_Mode'] == 'IMPORT'
                    and shipment['Transport_Mode'] in {'AIR', 'SEA', 'LAND', 'AGGREGATE_IMPORT_BUNDLE'}
                ) or (
                    comp == 'SUPPLIER_INBOUND'
                    and shipment['Transport_Mode'] == 'AGGREGATE_IMPORT_BUNDLE'
                    and event['Transport_Mode'] in {'AIR', 'SEA', 'LAND'}
                )
                require(event['Transport_Mode'] == shipment['Transport_Mode'] or aggregate_supplier_bundle,
                        'SHIPMENT_MODE_MISMATCH')
                if comp == 'SUPPLIER_INBOUND':
                    require(all(not text(event[k]) or event[k] == shipment[k]
                                for k in ['Supplier_ID', 'Supplier_Origin_ID']), 'SUPPLIER_MANIFEST_ORIGIN_MISMATCH')
                product = event['Product_ID']; require(product in physics_map, 'PRODUCT_SHIPPING_PHYSICS_REQUIRED')
                phys = physics_map[product]
                require(product in uoms and phys['UOM'] == uoms[product], 'PHYSICAL_PRODUCT_UOM_MISMATCH')
                weights.append(qty * number(phys['Unit_Weight_KG'], positive=True))
                if not actual_weight_only:
                    volumes.append(qty * number(phys['Unit_CBM'], positive=True))
                covered[event_key].append(qty)
            weight, volume = total(weights), total(volumes)
            unit = shipment['Chargeable_Unit']
            require(unit in {'KG', 'CBM'}, 'SUPPORTED_CHARGEABLE_UNIT_REQUIRED')
            quantity = (weight if actual_weight_only else max(weight, volume * number(shipment['Volumetric_KG_Per_CBM'])) if unit == 'KG' else volume)
            require(same(quantity, number(shipment['Chargeable_Quantity'], positive=True)), 'CHARGEABLE_QUANTITY_RECONCILIATION_REQUIRED')
            require(number(tariff['Min_Quantity']) <= quantity <= number(tariff['Max_Quantity'], positive=True), 'TARIFF_QUANTITY_BAND_MISMATCH')
            rate_unit = tariff['Rate_Unit']; require(rate_unit in {'PER_SHIPMENT', 'PER_KG', 'PER_CBM', 'FIRST_5KG_CEIL_EXCESS_KG'}, 'UNSUPPORTED_TARIFF_RULE')
            require(rate_unit == 'PER_SHIPMENT' or rate_unit == 'PER_KG' and unit == 'KG'
                    or rate_unit == 'PER_CBM' and unit == 'CBM'
                    or rate_unit == 'FIRST_5KG_CEIL_EXCESS_KG' and unit == 'KG', 'TARIFF_CHARGEABLE_UNIT_MISMATCH')
            if rate_unit == 'FIRST_5KG_CEIL_EXCESS_KG':
                require(shipment['Transport_Mode'] == 'LAND', 'FIRST5_TARIFF_REQUIRES_LAND')
                amount = number(tariff['Unit_Rate'],positive=True) + math.ceil(max(0.,quantity-5.))*number(tariff.get('Excess_KG_Rate_PHP'),positive=True)
            else:
                amount = number(tariff['Unit_Rate'], positive=True) * (1. if rate_unit == 'PER_SHIPMENT' else quantity)
            amount = max(number(tariff['Minimum_Charge_PHP']),amount)
            # Out-of-period shipments are reconciled and shown, never silently
            # charged to the 364-day inventory/facility reporting period.
            add(comp, shipment['Origin'], shipment['Charge_ID'], amount if dispatch < horizon else 0.,
                dict(Rate_Unit=rate_unit, Chargeable_Quantity=quantity, Release_Or_Order_Day=dispatch,
                     In_Reporting_Period=dispatch < horizon, Unallocated_Cost_PHP=amount))
        require(set(covered) == set(catalog) and all(same(total(covered[k]), e['Quantity']) for k, e in catalog.items()),
                'COMPLETE_MOVEMENT_MANIFEST_QUANTITY_RECONCILIATION_REQUIRED')
        require(used_tariffs == set(tariff_map), 'UNUSED_OR_UNCOVERED_TARIFF_RULE')
        for comp in TRANSPORT:
            exposure = any(e['Component'] == comp for e in catalog.values())
            require(scopes[(comp, 'NETWORK')]['Applicability'] == ('APPLICABLE' if exposure else 'NOT_APPLICABLE'),
                    'TRANSPORT_APPLICABILITY_MUST_MATCH_ACTUAL_EXPOSURE')

        values = selected['prospective_product_values']; rates = selected['prospective_holding_rates']
        schema(values, ('Product_ID', 'UOM', 'Unit_Value', 'Unit', 'Currency', *METADATA), ('Product_ID',))
        schema(rates, ('Value', 'Unit', 'Currency', 'Excluded_Cost_Items_JSON', *METADATA))
        require(len(rates) == 1, 'ONE_EXPLICIT_HOLDING_RATE_REQUIRED'); rate = rates.iloc[0]
        evidence(rate)
        require(rate.Unit == 'PROPORTION_PER_YEAR' and rate.Currency == 'NOT_MONETARY'
                and 0 < number(rate.Value) <= 1, 'VALID_ANNUAL_HOLDING_RATE_REQUIRED')
        excluded = json_value(rate.Excluded_Cost_Items_JSON, list)
        # Facility/labour/transport amounts are separate in the TLC boundary.
        require(set(excluded) >= {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'TRANSPORT', 'OTHER_LOGISTICS'},
                'HOLDING_RATE_DUPLICATE_EXPENSE_BOUNDARY_REVIEW_REQUIRED')
        value_map = {}
        for row in values.to_dict('records'):
            evidence(row)
            require(row['Currency'] == 'PHP' and row['Unit'] == 'PHP_PER_SIMULATION_UOM', 'PRODUCT_VALUE_CURRENCY_OR_UNIT_INVALID')
            require(row['Product_ID'] in uoms and row['UOM'] == uoms[row['Product_ID']], 'PRODUCT_VALUE_UOM_MISMATCH')
            value_map[row['Product_ID']] = number(row['Unit_Value'], positive=True)
        for state in inventory.to_dict('records'):
            area = number(state['Inventory_Quantity_Day_Area'])
            require(same(area / horizon, number(state['Average_On_Hand'])), 'INVENTORY_VALUE_DAY_DENOMINATOR_MISMATCH')
            if area > 0:
                require(state['Product_ID'] in value_map, 'ALL_POSITIVE_INVENTORY_VALUE_EXPOSURES_REQUIRED')
                add('INVENTORY_HOLDING', state['Hub_ID'], 'HOLDING:' + digest([state['Product_ID'], state['Hub_ID']]),
                    area * value_map[state['Product_ID']] * number(rate.Value) / 365.,
                    'ACTUAL_INVENTORY_QUANTITY_DAY_AREA_X_PHP_UNIT_VALUE_X_ANNUAL_RATE_DIV_365')

        expenses = selected['prospective_expenses']; expense_keys = set(); expense_items = defaultdict(set)
        if not expenses.empty:
            schema(expenses, ('Charge_ID', 'Component', 'Hub_ID', 'Cost_Item', 'Value', 'Unit', 'Currency',
                'Quantity', 'Period_Start_Day', 'Period_End_Day', *METADATA), ('Charge_ID',))
        for row in expenses.to_dict('records'):
            evidence(row)
            key = (row['Component'], row['Hub_ID'])
            require(key in scopes and row['Component'] in {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'}
                    and scopes[key]['Applicability'] == 'APPLICABLE', 'EXPENSE_COMPONENT_OWNER_REQUIRED')
            require(row['Cost_Item'] in json_value(scopes[key]['Cost_Items_JSON'], list)
                    and row['Cost_Item'] not in expense_items[key], 'UNIQUE_OWNED_EXPENSE_ITEM_REQUIRED')
            expense_items[key].add(row['Cost_Item']); expense_keys.add(key)
            require(row['Currency'] == 'PHP', 'UNSUPPORTED_COST_CURRENCY')
            require(number(row['Period_Start_Day']) == 0 and number(row['Period_End_Day']) == horizon, 'FULL_FIXED_EXPENSE_PERIOD_REQUIRED')
            unit = row['Unit']; require(unit in {'PHP_PER_WEEK', 'PHP_PER_MONTH', 'PHP_PER_YEAR', 'PHP_PER_HOUR'}, 'SUPPORTED_EXPENSE_UNIT_REQUIRED')
            if unit == 'PHP_PER_HOUR':
                from services.capstone_results import validated_resources
                valid, _ = validated_resources(tables, scenario, frame(tables, 'demand'), horizon, receiving_hubs=hubs)
                require(valid is not None, 'VALIDATED_WORKLOAD_BOUND_EXPENSE_RESOURCE_REQUIRED')
                resources = frame(tables, 'resource_summary')
                schema(resources, ('Scenario', 'Resource_ID', 'Hub_ID', 'Available_Time'))
                require(text(row.get('Resource_ID')), 'EXPLICIT_EXPENSE_RESOURCE_REQUIRED')
                matching = resources[resources.Scenario.eq(scenario) & resources.Hub_ID.eq(row['Hub_ID']) & resources.Resource_ID.eq(row['Resource_ID'])]
                require(len(matching) == 1 and same(number(row['Quantity'], positive=True),
                        number(matching.iloc[0].Available_Time, positive=True)), 'LABOUR_RESOURCE_HOURS_RECONCILIATION_REQUIRED')
                multiplier = number(row['Quantity'], positive=True)
            else:
                multiplier = horizon / 7. * {'PHP_PER_WEEK': 1., 'PHP_PER_MONTH': 12. / 52., 'PHP_PER_YEAR': 1. / 52.}[unit]
                require(same(number(row['Quantity'], positive=True), multiplier), 'EXPENSE_PERIOD_ALLOCATION_RECONCILIATION_REQUIRED')
            add(row['Component'], row['Hub_ID'], row['Charge_ID'], number(row['Value']) * multiplier,
                dict(Unit=unit, Quantity=multiplier))
        required_expenses = {key for key, row in scopes.items() if key[0] in
            {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'} and row['Applicability'] == 'APPLICABLE'}
        require(expense_keys == required_expenses and all(expense_items[k] == set(json_value(scopes[k]['Cost_Items_JSON'], list))
                                                        for k in required_expenses), 'COMPLETE_OWNED_FACILITY_LABOUR_OTHER_EXPENSES_REQUIRED')
        amounts = {c: total(totals[c]) for c in COMPONENTS}
        result.update(Conditional_Total_Logistics_Cost=total(amounts.values()), Conditional_TLC_Status=READY,
                      Conditional_Cost_Components=amounts, Conditional_Cost_Detail=details,
                      Conditional_Cost_Reporting_Horizon_Days=horizon,
                      Conditional_Cost_Period_Policy='RELEASE_OR_ORDER_IN_[0,H);_FIXED_INVENTORY_HORIZON;_EVENT_DRAIN_RECONCILED')
    except (CostInputError, OverflowError) as exc:
        result['Conditional_Cost_Blockers'] = [str(exc) if isinstance(exc, CostInputError) else 'COST_ARITHMETIC_OVERFLOW']
    return result
