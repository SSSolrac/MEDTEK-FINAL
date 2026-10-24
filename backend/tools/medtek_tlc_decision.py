"""Audit/cache-only Stage 2; no SimPy execution, invented prices or acceptances."""
from __future__ import annotations
import argparse
import importlib.util
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import zipfile

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.capstone_cost_evidence import (
    SCENARIOS, CENTRAL, HORIZON, file_sha256, validate_pair_record,
    validate_cached_catalog, audit_inventory_exposure, evaluate_cached_financials,
)
from services.prospective_costing import require, conditional_manifest, digest, TABLES
from analytics.simulation.scoring_rules import manuscript_rule


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False, default=str) + '\n')


def normalization_proposal():
    rule = manuscript_rule()
    rule.update(status='PROPOSED', scoring_rule_version='STAGE2_FIXED_COMMON_PROPOSAL_V1',
        tie_policy='EXACT_EQUAL_TOTAL_SCORES', bounds_policy='PRECOMMITTED_COMMON_REFERENCES_NEVER_CANDIDATE_MIN_MAX')
    for item in rule['items']:
        code = item['kpi_code']
        item.update(normalization_status='PROPOSED',
            normalization_provenance='PROPOSAL_FOR_OWNER_ADVISER_REVIEW_NOT_ACCEPTED',
            unit='PHP' if code == 'TOTAL_LOGISTICS_COST' else 'days' if code == 'LEAD_TIME' else '%')
        if code == 'RESOURCE_UTILIZATION':
            item.update(normalization_method='FIXED_TARGET_RANGE', normalization_parameters=dict(
                minimum_reference=0., target_lower=None, target_upper=None, maximum_reference=100., clamp=True))
        else:
            item.update(normalization_method='FIXED_REFERENCE_LINEAR', normalization_parameters=dict(
                lower_bound=0., upper_bound=None if code in {'TOTAL_LOGISTICS_COST', 'LEAD_TIME'} else 100., clamp=True))
    return rule


def accepted_manifest_counts(rows, tables, financial):
    """Count supplied accepted shipments, never forecast rows or event lots."""
    shipments = pd.DataFrame(tables.get('prospective_shipments', []))
    result = []
    for source in rows:
        row = dict(source)
        cost = financial['Scenario_Costs'][row['Scenario']][0]
        if cost['Conditional_TLC_Status'] == 'CONDITIONAL_SCENARIO_COST_READY':
            require({'Scenario', 'Component', 'Shipment_ID'}.issubset(shipments), 'VALIDATED_MANIFEST_TABLE_REQUIRED')
            selected = shipments[shipments.Scenario.eq(row['Scenario']) & shipments.Component.eq(row['Component'])]
            row['Billable_Shipment_Count'] = len(selected)
            row['Status'] = 'ACCEPTED_PROSPECTIVE_SHIPMENT_COUNT_NOT_OBSERVED_BILLS'
        result.append(row)
    return result


def main():
    home = Path.home() / 'Downloads'
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cache', type=Path, default=home / 'MedTek_Local_Closure_Evidence/paired_2026_base')
    ap.add_argument('--output', type=Path, default=home / 'MedTek_TLC_Decision_Evidence')
    ap.add_argument('--inputs', type=Path, help='Genuinely supplied cost/resource/decision CSV tables; never auto-accepted')
    ap.add_argument('--cache-lock', type=Path, help='Previously produced cache_manifest.json to detect any changed trace')
    ap.add_argument('--trial-runner', type=Path, default=home / 'MedTek_Physical_Trial_Kit/run_medtek_trial.py')
    ap.add_argument('--scenario-package', type=Path, default=home / 'MedTek_Scenario_Package.zip')
    ap.add_argument('--cost-references', type=Path, default=home / 'MedTek_Cost_References.zip')
    ap.add_argument('--financial-bridge', type=Path, default=home / 'MedTek_Financial_Trial_Package.zip')
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[2]
    cache, out = args.cache.resolve(), args.output.resolve()
    require(out != repo and repo not in out.parents and out != cache and cache not in out.parents,
            'PRIVATE_OUTPUT_MUST_BE_OUTSIDE_REPOSITORY_AND_CACHE')
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((cache / 'paired_summary.json').read_text())
    baseline = json.loads((cache / 'paired_result.json').read_text())
    fingerprints = validate_pair_record(summary, baseline)
    paths = [cache / name for name in ['paired_summary.json', 'paired_result.json']]
    paths += [cache / scenario / name for scenario in SCENARIOS for name in
              ['private_events.json', 'physical_inventory_exposure.csv', 'event_catalog.csv']]
    lock = {str(path.relative_to(cache)): file_sha256(path) for path in paths}
    if args.cache_lock:
        require(json.loads(args.cache_lock.read_text())['Files_SHA256'] == lock, 'CACHE_FILE_FINGERPRINT_CHANGED')
    print('Cached paired result: both accounting ledgers reconcile; all comparison checks PASS.', flush=True)
    spec = importlib.util.spec_from_file_location('private_kit', args.trial_runner)
    kit = importlib.util.module_from_spec(spec); spec.loader.exec_module(kit)
    tables, hashes = kit.load_tables(args.scenario_package, args.trial_runner.parent / 'exploratory_trials.zip', 'base')
    require(hashes == summary['source_sha256'], 'FROZEN_SOURCE_INPUT_HASH_MISMATCH')
    # Reconstruct the applied in-memory test classification, not an approval.
    require(summary['lane_status_test_only_in_memory'] == 'DOCUMENTED_SCENARIO_INPUT', 'CACHE_CLASSIFICATION_MISMATCH')
    tables['lanes'] = tables['lanes'].assign(Approval_Status=summary['lane_status_test_only_in_memory'])
    engine_binding = {k: fingerprints[k] for k in ['Central_Inputs_SHA256', 'Direct_Inputs_SHA256']}
    original_manifest = conditional_manifest(tables, engine_binding, baseline['Comparison_Status'])
    require(original_manifest == fingerprints, 'CACHE_FROZEN_INPUT_MANIFEST_MISMATCH')
    supplied_paths = []
    allowed = set(TABLES) | {'resource_summary', 'decision_rules', 'decision_acceptance',
                            'sensitivity_cases', 'scoring_sensitivity'}
    if args.inputs:
        for path in sorted(args.inputs.glob('*.csv')):
            require(path.stem in allowed, 'UNSUPPORTED_COST_PHASE_INPUT_TABLE')
            tables[path.stem] = pd.read_csv(path, dtype=object, keep_default_na=False)
            if path.stem == 'decision_acceptance' and 'Incomplete_Order_Lead_Time_Accepted' in tables[path.stem]:
                field = tables[path.stem]['Incomplete_Order_Lead_Time_Accepted']
                tables[path.stem]['Incomplete_Order_Lead_Time_Accepted'] = field.map(
                    lambda v: True if v == 'TRUE' else False if v == 'FALSE' else v)
            supplied_paths.append(path)
    traces, catalogues, exposure_rows, movement_rows, exposure_checks = {}, {}, [], [], {}
    for scenario in SCENARIOS:
        directory = cache / scenario
        print('Checking exact cached catalogue and quantity-days:', scenario, flush=True)
        with (directory / 'private_events.json').open() as stream:
            events = pd.DataFrame(json.load(stream))
        inventory = pd.read_csv(directory / 'physical_inventory_exposure.csv', float_precision='round_trip')
        cached_catalog = pd.read_csv(directory / 'event_catalog.csv', float_precision='round_trip')
        catalog = validate_cached_catalog(events, cached_catalog)
        if scenario == CENTRAL:
            policy = tables['serving_policy']
            truth = lambda col: col.astype(str).str.upper().isin(['TRUE', '1', 'YES'])
            selected = policy.Scenario.eq(CENTRAL) & truth(policy.Policy_Ready_Flag)
            if 'Required_Policy_Flag' in policy:
                selected &= truth(policy.Required_Policy_Flag)
            opening = policy.loc[selected, ['Product_ID', 'Hub_ID', 'Initial_Inventory']].copy()
            opening.Initial_Inventory = opening.Initial_Inventory.map(float)
        else:
            opening = tables['opening_inventory'][['Product_ID', 'Hub_ID', 'Initial_Inventory']].copy()
            opening.Initial_Inventory = opening.Initial_Inventory.map(float)
        exposure, limits, check = audit_inventory_exposure(events, opening, inventory)
        exposure_checks[scenario] = check
        limits.to_csv(out / (scenario + '_private_resolution_limits.csv'), index=False)
        print('Strict cost-exposure audit:', scenario, check['Status'], check['Blockers'], flush=True)
        exposure.insert(0, 'Scenario', scenario)
        exposure.to_csv(out / (scenario + '_private_inventory_quantity_days.csv'), index=False)
        candidate = catalog.copy()
        candidate.insert(0, 'Scenario', scenario)
        candidate['Candidate_Lot_ID'] = [f'EVENT_LOT_{i}' for i in range(len(candidate))]
        candidate['Status'] = 'UNACCEPTED_EVENT_LOT_NOT_BILLABLE_SHIPMENT'
        candidate.to_csv(out / (scenario + '_private_event_lots.csv'), index=False)
        for component in ['SUPPLIER_INBOUND', 'CUSTOMER_DELIVERY', 'STOCK_TRANSFER']:
            selected = catalog[catalog.Component.eq(component)]
            movement_rows.append(dict(Scenario=scenario, Component=component, Event_Count=len(selected),
                Physical_Quantity=math.fsum(selected.Quantity), Candidate_Lots=len(selected),
                Billable_Shipment_Count=None, Status='EXACT_EVENT_COVERAGE_SHIPMENT_RULE_NOT_ACCEPTED',
                Post_Horizon_Completions=int(selected.Receipt_Day.ge(HORIZON).sum()),
                Booked_In_Period=int(selected.Release_Or_Order_Day.lt(HORIZON).sum()),
                Catalogue_SHA256=digest(selected.to_dict('records'))))
        for hub, group in exposure.groupby('Hub_ID'):
            source_states = inventory[inventory.Hub_ID.eq(hub)]
            exposure_rows.append(dict(Scenario=scenario, Hub_ID=hub, Product_States=len(group),
                Positive_States=int(source_states.Inventory_Quantity_Day_Area.gt(0).sum()),
                Quantity_Days=math.fsum(group.Inventory_Quantity_Day_Area) if check['Status'] == 'PASS' else None,
                Recorded_Engine_Quantity_Days=math.fsum(source_states.Inventory_Quantity_Day_Area), Horizon_Days=HORIZON,
                Status='RECONCILED_FROM_PHYSICAL_TRANSITIONS' if check['Status'] == 'PASS' else 'NOT_READY_STRICT_EXPOSURE_AUDIT'))
        catalogues[scenario], traces[scenario] = catalog, (events, inventory)
    pd.DataFrame(movement_rows).to_csv(out / 'event_shipment_manifest_summary.csv', index=False)
    pd.DataFrame(exposure_rows).to_csv(out / 'inventory_quantity_days_summary.csv', index=False)
    write(out / 'cost_exposure_checks.json', exposure_checks)
    print('Applying existing cost, resource and decision contracts; no physical rerun.', flush=True)
    financial = evaluate_cached_financials(tables, traces, baseline,
        exposure_blockers={s: check['Blockers'] for s, check in exposure_checks.items()})
    pd.DataFrame(accepted_manifest_counts(movement_rows, tables, financial)).to_csv(
        out / 'event_shipment_manifest_summary.csv', index=False)
    # Keep the existing service's diagnostic subtotals out of financial output:
    # a legacy "no approved expense" zero is not a complete accepted component.
    def cost_record(row):
        return {key: value for key, value in row.items() if key.startswith('Conditional_') or
                key in {'Scenario', 'TLC_Status', 'Total_Logistics_Cost'}}
    conditional_costs = {scenario: [cost_record(row) for row in rows]
                         for scenario, rows in financial['Scenario_Costs'].items()}
    decision = dict(financial['Decision_Evidence'])
    decision['Financial_Cost_Breakdown'] = [cost_record(row) for row in decision['Financial_Cost_Breakdown']]
    write(out / 'tlc_comparison.json', dict(**financial['Cost_Comparison'],
        Strict_Operational_TLC_Status='NOT_READY', Cost_Exposure_Checks=exposure_checks, Scenario_Costs=conditional_costs))
    write(out / 'decision_comparison.json', dict(Conditional_Weighted_Evaluation=financial['Conditional_Weighted_Evaluation'],
        Strict_Weighted_Evaluation=financial['Strict_Weighted_Evaluation'],
        Decision_Evidence=decision, Resource_Blockers=financial['Resource_Blockers'],
        Manifest_Blockers=financial['Manifest_Blockers'],
        Cost_Exposure_Checks=exposure_checks,
        Final_Operating_Recommendation_Status='NOT_READY'))
    write(out / 'acceptance_bindings.json', dict(**financial['Decision_Evidence']['Input_Fingerprints'],
        Scenario_Cost_Input_SHA256={s: financial['Scenario_Costs'][s][0]['Conditional_Cost_Inputs_SHA256'] for s in SCENARIOS},
        Note='Fingerprint information only. No acceptance status, reference or signer has been generated.'))
    source_lock = dict(Files_SHA256=lock, Frozen_Source_SHA256=hashes, Engine_Fingerprints=engine_binding,
        Additional_Inputs_SHA256={p.name: file_sha256(p) for p in supplied_paths},
        Cost_Phase_Code_SHA256={str(p.relative_to(repo)): file_sha256(p) for p in [
            repo / 'backend/services/capstone_cost_evidence.py', repo / 'backend/services/prospective_costing.py',
            repo / 'backend/services/capstone_results.py', repo / 'backend/services/capstone_decision.py',
            repo / 'backend/analytics/simulation/scoring_rules.py', repo / 'backend/analytics/simulation/weighted_evaluation.py',
            repo / 'backend/tools/medtek_tlc_decision.py']},
        Scope='CHECKED_CACHE_NOT_OPERATIONAL_ATTESTATION')
    write(out / 'cache_manifest.json', source_lock)
    if not (out / 'scoring_rule_proposal.json').exists():
        write(out / 'scoring_rule_proposal.json', normalization_proposal())
    export_readiness(out, cache, args.cost_references, tables, catalogues, traces, financial, source_lock,
                     bridge=args.financial_bridge if args.financial_bridge.exists() else None)
    print('Stage 2 evidence saved:', out, '| TLC:', financial['Cost_Comparison']['Status'],
          '| preference:', financial['Decision_Evidence']['Conditional_Preference']['Status'], flush=True)


def export_readiness(out, cache, references, tables, catalogues, traces, financial, source_lock, bridge=None):
    """Source-qualified coverage and blank acceptance request sheets."""
    from tools.medtek_closure_audit import contract_columns
    from services import prospective_costing
    phase_checks = json.loads((out / 'cost_exposure_checks.json').read_text()) if (out / 'cost_exposure_checks.json').exists() else {}
    with zipfile.ZipFile(references) as archive:
        ref = {}
        for suffix in ['SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv', 'SIM_PRODUCT_MASTER.csv',
                       'SIM_OPERATING_COST_REFERENCE.csv', 'SIM_2GO_RATE_REFERENCE.csv', 'SIM_INBOUND_COST_REFERENCE.csv']:
            name = next(n for n in archive.namelist() if n.endswith(suffix))
            data = archive.read(name)
            ref[suffix] = pd.read_csv(io.BytesIO(data), keep_default_na=False, float_precision='round_trip')
            source_lock.setdefault('Reference_Members_SHA256', {})[name] = hashlib.sha256(data).hexdigest()
    if bridge is not None:
        with zipfile.ZipFile(bridge) as archive:
            source_lock['Financial_Bridge_Members_SHA256'] = {
                name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist() if not name.endswith('/')}
            if 'READ_ME_FIRST.md' in archive.namelist():
                (out / 'financial_bridge_source_notes.md').write_bytes(archive.read('READ_ME_FIRST.md'))
        source_lock['Financial_Bridge_Classification'] = 'PROVISIONAL_UNAPPROVED_WHAT_IF_NOT_ACCEPTED_TARIFFS'
    write(out / 'cache_manifest.json', source_lock)
    templates = out / 'input_templates'; templates.mkdir(exist_ok=True)
    for name, columns in contract_columns(prospective_costing).items():
        if not (templates / (name + '.csv')).exists():
            pd.DataFrame(columns=columns).to_csv(templates / (name + '.csv'), index=False)
    resource_fields = ['Scenario', 'Resource_ID', 'Hub_ID', 'Busy_Time', 'Available_Time', 'Time_Unit',
        'Window_Start_Day', 'Window_End_Day', 'Demand_Workload_SHA256', 'Evidence_Source',
        'Approval_Status', 'Approval_Reference', 'Approved_By']
    if not (templates / 'resource_summary.csv').exists():
        pd.DataFrame(columns=resource_fields).to_csv(templates / 'resource_summary.csv', index=False)
    bindings = ['Central_Inputs_SHA256', 'Direct_Inputs_SHA256',
                'Conditional_Manifest_Version', 'Conditional_Inputs_SHA256']
    decision_templates = {
        'decision_rules': ['Rule_JSON'],
        'decision_acceptance': [*bindings, 'Assumptions_Reference', 'Acceptance_Reference',
                                'Accepted_By', 'Status', 'Incomplete_Order_Lead_Time_Accepted'],
        'sensitivity_cases': ['Dimension', 'Range_Min', 'Range_Max', 'Delta_Intercept_PHP',
            'Delta_Slope_PHP_Per_Unit', 'Parameter_Unit', 'Evidence_Source', 'Acceptance_Reference',
            'Status', 'Cost_Boundary', *bindings],
        'scoring_sensitivity': ['Variant_ID', 'Rule_JSON', 'Acceptance_Reference', *bindings],
    }
    for name, columns in decision_templates.items():
        if not (templates / (name + '.csv')).exists():
            pd.DataFrame(columns=columns).to_csv(templates / (name + '.csv'), index=False)
    rates, hubs, resources, components = [], [], [], []
    for scenario in SCENARIOS:
        catalog, inventory = catalogues[scenario], traces[scenario][1]
        accepted_cost = financial['Scenario_Costs'][scenario][0]['Conditional_TLC_Status'] == prospective_costing.READY
        lane_coverage = catalog.groupby(['Component', 'Origin', 'Destination', 'Transport_Mode',
            'Supplier_ID', 'Supplier_Origin_ID', 'Lane_ID'], dropna=False).agg(
                Events=('Event_Key', 'count'), Physical_Quantity=('Quantity', math.fsum),
                First_Booking_Day=('Release_Or_Order_Day', 'min'), Last_Booking_Day=('Release_Or_Order_Day', 'max'),
                Last_Completion_Day=('Receipt_Day', 'max')).reset_index()
        for row in lane_coverage.to_dict('records'):
            tariffs = pd.DataFrame(tables.get('prospective_tariffs', []))
            applicable = tariffs[tariffs.Scenario.eq(scenario) & tariffs.Component.eq(row['Component'])] if not tariffs.empty else tariffs
            rates.append(dict(Scenario=scenario, **row, Currency='PHP' if accepted_cost else None,
                Applicable_Accepted_Rate=None, Tariff_IDs_JSON=json.dumps(applicable.Tariff_ID.tolist()) if 'Tariff_ID' in applicable else None,
                Supplied_Rate_Rules_JSON=json.dumps(applicable[['Tariff_ID', 'Rate_Unit', 'Unit_Rate']].to_dict('records'), default=str)
                    if {'Tariff_ID', 'Rate_Unit', 'Unit_Rate'}.issubset(applicable) else None,
                Status='VALIDATED_BY_COMPLETE_COST_CONTRACT' if accepted_cost else 'NOT_READY', Source='Actual event catalogue; historical rates are reference only',
                Missing='' if accepted_cost else 'Physical provider/origin/mode, valid 2026 PHP tariff, KG/CBM and UOM, shipment consolidation, five charge boundaries',
                Acceptance='VALIDATED_BY_EXISTING_CONTRACT' if accepted_cost else 'NOT_VALIDATED'))
        for hub in sorted(inventory.Hub_ID.unique()):
            operating = ref['SIM_OPERATING_COST_REFERENCE.csv']
            available = operating[operating.Hub_ID.eq(hub)]
            detail = financial['Scenario_Costs'][scenario][0].get('Conditional_Cost_Detail', [])
            hub_total = math.fsum(r['Cost_PHP'] for r in detail if r['Hub_ID'] == hub and
                r['Component'] in {'FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'OTHER_LOGISTICS'}) if accepted_cost else None
            hubs.append(dict(Scenario=scenario, Hub_ID=hub, Reference_Rows=len(available),
                Currency='PHP' if accepted_cost else None, Supported_364_Day_Cost=hub_total,
                Status='VALIDATED_BY_COMPLETE_COST_CONTRACT' if accepted_cost else 'NOT_READY',
                Source='SIM_OPERATING_COST_REFERENCE.csv; financial bridge warns currency/date/payroll/scope incomplete',
                Missing='' if accepted_cost else 'Confirmed currency/period, complete facility/payroll/other scope, common/incremental and no overlap',
                Acceptance='VALIDATED_BY_EXISTING_CONTRACT' if accepted_cost else 'NOT_SUPPLIED'))
            if financial['Resource_Blockers'][scenario]:
                resources.append(dict(Scenario=scenario, Hub_ID=hub, Busy_Time=None, Available_Time=None,
                    Resource_ID=None, Status='NOT_READY', Missing_Fields=';'.join(resource_fields),
                    Blockers=';'.join(financial['Resource_Blockers'][scenario]),
                    Source='No validated resource processing/capacity schedules', Acceptance='NOT_VALIDATED'))
            else:
                supplied = pd.DataFrame(tables['resource_summary'])
                selected = supplied[supplied.Scenario.eq(scenario) & supplied.Hub_ID.eq(hub)]
                for resource in selected.to_dict('records'):
                    resources.append(dict(Scenario=scenario, Hub_ID=hub, Resource_ID=resource['Resource_ID'],
                        Busy_Time=float(resource['Busy_Time']), Available_Time=float(resource['Available_Time']),
                        Time_Unit=resource['Time_Unit'], Window_Start_Day=float(resource['Window_Start_Day']),
                        Window_End_Day=float(resource['Window_End_Day']), Status='VALIDATED_SUPPLIED_RESOURCE_SUMMARY',
                        Missing_Fields='', Blockers='', Source=resource['Evidence_Source'],
                        Acceptance=resource['Approval_Reference']))
        amounts = financial['Scenario_Costs'][scenario][0]
        for comp in sorted(prospective_costing.COMPONENTS):
            is_transport = comp in prospective_costing.TRANSPORT
            count = int(catalog.Component.eq(comp).sum()) if is_transport else None
            components.append(dict(Scenario=scenario, Component=comp, Currency='PHP',
                Physical_Event_Count=count,
                Quantity=math.fsum(catalog.loc[catalog.Component.eq(comp), 'Quantity']) if is_transport else
                    math.fsum(inventory.Inventory_Quantity_Day_Area) if comp == 'INVENTORY_HOLDING' else HORIZON,
                Quantity_Unit='SIMULATION_UOM_MOVEMENTS' if is_transport else 'UOM_DAYS' if comp == 'INVENTORY_HOLDING' else 'DAYS', Rate=None,
                Quantity_Basis='RECORDED_ENGINE_INTEGRAL; SEE_COST_EXPOSURE_CHECKS' if comp == 'INVENTORY_HOLDING' else 'ACTUAL_EVENT_OR_REPORT_PERIOD',
                Amount_PHP=amounts.get('Conditional_Cost_Components', {}).get(comp),
                Coverage='Actual event identities and quantities checked' if is_transport else
                    'Strict flow audit: ' + phase_checks.get(scenario, {}).get('Status', 'NOT_AUDITED')
                    if comp == 'INVENTORY_HOLDING' else 'Incomplete hub references',
                Source='Cached actual events/inventory; PROSPECTIVE_COST_V1',
                Missing='' if accepted_cost else 'Accepted NOT_APPLICABLE scope' if is_transport and count == 0 else
                    'Complete genuinely accepted component inputs; see exact schemas and coverage files',
                Acceptance='NOT_SUPPLIED' if amounts['Conditional_TLC_Status'] != prospective_costing.READY else 'VALIDATED_BY_EXISTING_CONTRACT',
                Status=amounts['Conditional_TLC_Status'],
                Blocker=';'.join(amounts['Conditional_Cost_Blockers']),
                Physical_Input_SHA256=digest(source_lock['Files_SHA256'])))
    pd.DataFrame(rates).to_csv(out / 'rate_coverage.csv', index=False)
    pd.DataFrame(hubs).to_csv(out / 'hub_operating_cost_coverage.csv', index=False)
    pd.DataFrame(resources).to_csv(out / 'resource_coverage.csv', index=False)
    pd.DataFrame(components).to_csv(out / 'component_evidence.csv', index=False)
    products = tables['product_master'][['Product_ID', 'UOM']].drop_duplicates()
    require(not products.Product_ID.duplicated().any(), 'UNAMBIGUOUS_OWNER_REQUEST_UOM_REQUIRED')
    requests = []
    for scenario in SCENARIOS:
        inventory = traces[scenario][1]
        positive = inventory[inventory.Inventory_Quantity_Day_Area.gt(0)]
        request = positive.groupby('Product_ID', as_index=False).agg(
            Positive_Exposure_States=('Hub_ID', 'count'),
            Quantity_Days=('Inventory_Quantity_Day_Area', math.fsum))
        request = request.merge(products, on='Product_ID', how='left', validate='one_to_one')
        request['UOM_Status'] = request.UOM.map(lambda v: 'SOURCE_UOM' if isinstance(v, str) and v.strip()
                                             else 'MISSING_BASE_UOM_REQUIRES_OWNER_CONFIRMATION')
        request.insert(0, 'Scenario', scenario)
        request['Exposure_Readiness'] = phase_checks.get(scenario, {}).get('Status', 'NOT_AUDITED')
        request['Quantity_Day_Basis'] = 'RECORDED_ENGINE_INTEGRAL; SEE_STRICT_COST_EXPOSURE_CHECKS'
        for field in ['Supported_Unit_Value_PHP', 'Valuation_Boundary_Reference',
                      'Source_Reference', 'Acceptance_Status', 'Acceptance_Reference', 'Accepted_By']:
            request[field] = ''
        requests.append(request)
    if not (out / 'valuation_acceptance_request.csv').exists():
        pd.concat(requests, ignore_index=True).to_csv(out / 'valuation_acceptance_request.csv', index=False)
    pd.concat(requests, ignore_index=True)[['Scenario', 'Product_ID', 'UOM', 'Quantity_Days',
        'Exposure_Readiness', 'Quantity_Day_Basis']].to_csv(out / 'valuation_exposure_readiness.csv', index=False)
    if not (out / 'holding_rate_acceptance_request.json').exists():
        write(out / 'holding_rate_acceptance_request.json', dict(Value=None,
        Unit='PROPORTION_PER_YEAR', Currency='NOT_MONETARY',
        Required_Excluded_Components=['FACILITY_WAREHOUSE', 'LOGISTICS_LABOUR', 'TRANSPORT', 'OTHER_LOGISTICS'],
            Methodology='', Source_Reference='', Acceptance_Status='', Acceptance_Reference='', Accepted_By=''))
    cards = ref['SIM_2GO_RATE_REFERENCE.csv'].copy()
    cards['V1_Compatibility_Status'] = 'BLOCKED_PENDING_ACCEPTED_INCLUSIVE_EQUIVALENT_OR_EXPLICIT_TIERED_MODEL'
    cards['Blocker'] = ('V1 executes one inclusive PER_SHIPMENT/PER_KG/PER_CBM rate. '
        'Threshold/excess bands, minimum CBM, pickup/delivery/security, valuation, VAT and stamp charges '
        'cannot be silently flattened; require actual accepted packages and charge boundaries.')
    cards.to_csv(out / 'tariff_model_compatibility.csv', index=False)
    # Private reference candidates remain separate from contract input templates.
    for suffix, frame in ref.items():
        frame.to_csv(out / ('reference_only_' + suffix), index=False)
    missing = ['# Missing inputs for acceptance', '',
        'These are data/review requests. Blank acceptance fields must be completed only by the actual owner/adviser.', '',
        '1. Product_ID, base UOM, supported PHP unit value and valuation boundary for every positive quantity-day exposure; approved annual holding rate excluding facility, labour, transportation and other logistics.',
        '2. Complete per-event physical shipment mapping/consolidation rule and quantities, provider, physical supplier origin, AIR/SEA/LAND mode, package KG/CBM and chargeable-unit conversion.',
        '3. Applicable 2026 PHP tariffs and explicit FREIGHT/DUTIES/BROKERAGE/RECEIVING/TAX boundaries plus landed-value overlap review. Existing tiered 2GO cards cannot be silently flattened into V1 flat/kg/CBM tariffs.',
        '4. Scenario/hub facility, payroll and other expenses over 364 days, with complete inclusion/ownership and common versus incremental allocations. Explicitly review fleet/carrier duplication. No missing expense is zero.',
        '5. Resource identities and supported staffing/vehicle/dock schedules, actual busy and available HOURS over days 0–364, workload hash and genuine approval. Shared capacity must not be allocated twice.',
        '6. One fixed common normalization: propose natural 0–100 percentage domains, but cost/lead-time upper references and utilization target must be supplied before approval. Equal scores tie; invalid/missing evidence blocks all scores; weights remain 30/20/15/15/10/5/5.',
        '7. Genuine PROSPECTIVE_COST_V1 input-bound cost acceptance and paired decision acceptance, including cold-start, hypothetical origins/timing/modes and incomplete-order lead-time selection. Use acceptance_bindings.json; never auto-sign it.',
        '8. Accepted input-bound sensitivity ranges/responses for regional inbound, customer delivery, holding, facility and supplier timing. Supplier timing requires supported response traces, not a price-only equation.', '',
        '9. Review cost_exposure_checks.json and numerical diagnostics. Every positive movement stays in the signed flow ledger, even below stock-float resolution. The independent flow integral, transition integral and recorded snapshot must reconcile under the existing contract. Material movement, horizon, balance or integral mismatches block cost; no positive quantity is erased and no tolerance is increased.', '',
        'Shortest action: return the owner-reviewed product/UOM PHP valuation register and holding-rate boundary against the exported exposure list. This unlocks holding arithmetic without freight quotes.']
    (out / 'MISSING_INPUTS_FOR_ACCEPTANCE.md').write_text('\n'.join(missing) + '\n')
    matrix = ['# Conditional TLC readiness', '',
        'Cached exploratory cold-start pair: both accounting ledgers reconcile, all 34 comparison checks pass; 71,326 rows and 316,239.8449677472 demand units remain unchanged. No simulation rerun.', '',
        '| Scenario | Component | Status | Missing |', '|---|---|---|---|']
    matrix += [f"| {r['Scenario']} | {r['Component']} | {r['Status']} | {r['Missing']} |" for r in components]
    matrix += ['', 'Physical event quantities remain available. Independent quantity-day audit results are scenario-specific; a recorded engine integral does not replace a blocked strict flow audit. Billable shipment counts, full scenario TLC, TLC delta, utilization and weighted scores remain null until their evidence gates pass. Inventory purchase value is excluded from TLC.', '',
        'Reference candidates and blank input templates are separate. Missing inputs are never assigned zero. See component_evidence.csv, rate_coverage.csv, resource_coverage.csv and MISSING_INPUTS_FOR_ACCEPTANCE.md.']
    if phase_checks:
        matrix += ['', '| Strict cost-exposure audit | Status | Resolution-limited positive events | Event quantity retained |',
                   '|---|---|---:|---:|']
        matrix += [f"| {s} | {check['Status']} | {check['Resolution_Limited_Events']} | {check['Positive_Event_Quantity']} |"
                   for s, check in phase_checks.items()]
    (out / 'READINESS_MATRIX.md').write_text('\n'.join(matrix) + '\n')
    (out / 'REPRODUCE.md').write_text('''# Reproduce cached Stage 2\n\nFrom the closure worktree, using the medtek-dss Python environment:\n\n```sh\npython backend/tools/medtek_tlc_decision.py --cache "$HOME/Downloads/MedTek_Local_Closure_Evidence/paired_2026_base" --output "$HOME/Downloads/MedTek_TLC_Decision_Evidence"\n```\n\nFor subsequent reads add `--cache-lock /path/to/cache_manifest.json`. Genuinely supplied CSV tables can be passed with `--inputs /path/to/complete_inputs`. Templates contain headers only; copying them does not supply evidence or acceptance. Additional inputs cannot replace the frozen demand/routing tables. No simulator is executed. Existing operating readiness is unchanged.\n\nCandidate consolidation: one completed physical event per diagnostic lot, split completions retained, with no assertion of billable shipment count. Supplied real shipment lines must conserve exact event quantities, identity, component, origin/destination and booking/completion time. Pricing remains subject to the complete V1 tariff, physics, period, scope and acceptance validators. Booking in [0,364) determines report-period transport charges even if completion is later; all completions reconcile.\n\nQuantity-days integrate exact before/after physical transitions over [0,364), recovering same-day transition chains from the display-sorted cache. Delivery completion is not an additional inventory decrement. Frozen explicit openings anchor the replay; terminal stock and recorded quantity-day areas must reconcile independently.\n''')


if __name__ == '__main__':
    main()
