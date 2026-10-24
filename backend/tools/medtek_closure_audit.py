"""Run the supplied private trial kit and retain closure evidence outside Git.

No acceptance is generated. Candidate manifests use ONE_COMPLETED_EVENT_PER_LOT:
each completed movement event is one diagnostic lot, including split deliveries.
A lot is not an evidenced billable shipment; consolidation/provider/package rules
must be supplied and accepted before prospective costing can use any manifest.
"""
from __future__ import annotations
import argparse
import ast
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import traceback


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False, default=str) + '\n')


def contract_columns(costing):
    """Extract schema requirements directly from the current cost contract."""
    tree = ast.parse(Path(costing.__file__).read_text())
    columns = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'schema':
            if len(node.args) < 2 or not isinstance(node.args[0], ast.Name):
                continue
            name = node.args[0].id
            try:
                value = eval(compile(ast.Expression(node.args[1]), '<schema>', 'eval'),
                             {'__builtins__': {}, 'METADATA': costing.METADATA})
            except (NameError, TypeError):
                continue
            columns[name] = sorted(set(columns.get(name, []) + list(value)))
    names = dict(acceptance='prospective_cost_acceptance', scope='prospective_cost_scope',
        tariffs='prospective_tariffs', shipments='prospective_shipments', lines='prospective_shipment_lines',
        physics='prospective_product_physics', values='prospective_product_values',
        rates='prospective_holding_rates', expenses='prospective_expenses')
    return {table: ['Scenario', *columns[name]] for name, table in names.items()}


def retain_seven_kpis(summary):
    names = {'TOTAL_LOGISTICS_COST': 'Total Logistics Cost',
        'OTIF': 'Delivery Service Level / OTIF', 'LEAD_TIME': 'Lead Time',
        'ORDER_FULFILLMENT_RATE': 'Order Fulfillment Rate',
        'PRODUCT_AVAILABILITY': 'Product Availability',
        'STOCKOUT_EVENT_RATE': 'Stockout Event Rate', 'RESOURCE_UTILIZATION': 'Resource Utilization'}
    for scenario in summary['scenarios']:
        rows = scenario.pop('kpis_including_unsupported', None)
        if rows is None:
            continue
        by_name = {row['KPI']: row for row in rows}
        scenario['seven_kpis'] = {code: {field: by_name[name][field]
            for field in ['Value', 'Unit', 'Status']} for code, name in names.items()}
    summary['preferred_network'] = None
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--trial-runner', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--scenario-package', type=Path, required=True, help='Authorized scenario ZIP at any local path')
    ap.add_argument('--validate-inputs-only', action='store_true', help='Validate CLI paths and ZIP without importing the trial runner or executing simulation')
    ap.add_argument('--variant', choices=['base', 'favorable', 'adverse'], default='base')
    ap.add_argument('--exploratory-test', action='store_true', required=True)
    args = ap.parse_args()
    import zipfile
    args.scenario_package=args.scenario_package.expanduser().resolve()
    if not args.scenario_package.is_file() or not zipfile.is_zipfile(args.scenario_package):
        ap.error('--scenario-package must identify a readable scenario ZIP file')
    args.trial_runner=args.trial_runner.expanduser().resolve()
    if not args.trial_runner.is_file():
        ap.error('--trial-runner must identify the supplied trial runner Python file')
    if args.validate_inputs_only:
        print('Physical audit input paths validated; no simulation executed.')
        return
    repo = Path(__file__).resolve().parents[2]
    out = args.output.expanduser().resolve()
    # Generated evidence can include private event identities, never write in Git.
    if out == repo or repo in out.parents:
        ap.error('--output must be outside the repository')
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(repo / 'backend'))
    spec = importlib.util.spec_from_file_location('private_trial', args.trial_runner.expanduser())
    kit = importlib.util.module_from_spec(spec); spec.loader.exec_module(kit)
    import pandas as pd
    from services import capstone_simulation as simulation, prospective_costing as costing
    tables, hashes = kit.load_tables(args.scenario_package,
        args.trial_runner.expanduser().parent / 'exploratory_trials.zip', args.variant)
    counts = kit.preflight(tables)
    write_json(out / 'cost_contract_columns.json', contract_columns(costing))
    captures = {}
    original = simulation.costs_for_scenario

    def capture(inputs, events, inventory, scenario):
        directory = out / scenario
        directory.mkdir(exist_ok=True)
        # Private events are deliberately local only; preserve nested V1 links.
        def clean(value):
            if isinstance(value, list):
                return [clean(v) for v in value]
            if isinstance(value, dict):
                return {k: clean(v) for k, v in value.items()}
            return None if value is None or pd.isna(value) else value
        with (directory / 'private_events.json').open('w') as stream:
            stream.write('[')
            for index, values in enumerate(events.itertuples(index=False, name=None)):
                if index:
                    stream.write(',\n')
                # Python JSON retains float round-trip precision.
                json.dump(clean(dict(zip(events.columns, values))), stream, allow_nan=False, default=str)
            stream.write(']\n')
        inventory.to_csv(directory / 'physical_inventory_exposure.csv', index=False)
        catalog = pd.DataFrame(costing.cost_event_catalog(events))
        catalog.to_csv(directory / 'event_catalog.csv', index=False)
        candidate = catalog.copy()
        candidate['Candidate_Lot_ID'] = [f'DIAGNOSTIC_LOT_{i}' for i in range(len(candidate))]
        candidate['Status'] = 'UNACCEPTED_EVENT_LOT_NOT_BILLABLE_SHIPMENT'
        candidate.to_csv(directory / 'candidate_event_lots.csv', index=False)
        candidate[['Candidate_Lot_ID', 'Event_Key', 'Quantity', 'Status']].to_csv(
            directory / 'candidate_manifest_lines.csv', index=False)
        positive = inventory[inventory.Inventory_Quantity_Day_Area.gt(0)].copy()
        # Actual accepted-table coverage, not a reference bridge's provisional values.
        for table, label, products in [
            ('prospective_product_values', 'missing_accepted_positive_exposure_values', positive),
            ('prospective_product_physics', 'missing_accepted_shipping_physics', catalog),
        ]:
            supplied = pd.DataFrame(inputs.get(table, []))
            accepted = supplied[supplied.Scenario.eq(scenario)] if not supplied.empty else supplied
            ids = set(accepted.Product_ID) if 'Product_ID' in accepted else set()
            products[~products.Product_ID.isin(ids)].to_csv(directory / (label + '.csv'), index=False)
        cost = original(inputs, events, inventory, scenario)
        write_json(directory / 'cost_readiness.json', simulation.records(cost))
        components = []
        for component in sorted(costing.COMPONENTS):
            components.append(dict(Component=component, Status='NOT_READY', Validated_Cost_PHP=None,
                Physical_Event_Count=int(catalog.Component.eq(component).sum()) if component in costing.TRANSPORT else None,
                Required=('Accepted NOT_APPLICABLE component scope because no physical movement events occurred'
                          if component in costing.TRANSPORT and not catalog.Component.eq(component).any() else
                          'Accepted event manifests, physical origins/modes/providers, KG/CBM, PHP tariffs and charge boundaries'
                          if component in costing.TRANSPORT else
                          'Every positive quantity-day exposure valued in PHP plus accepted annual holding rate and exclusions'
                          if component == 'INVENTORY_HOLDING' else
                          'Scenario/hub scope, complete 364-day allocation, common/incremental and overlap boundaries'),
                Missing_Tables=[n for n in costing.TABLES if n not in inputs]))
        write_json(directory / 'component_readiness.json', components)
        captures[scenario] = dict(Event_Count=len(events), Movement_Events=len(catalog),
            Movement_Quantity=math.fsum(catalog.Quantity),
            Candidate_Lots=len(candidate), Candidate_Manifest_Line_Count=len(candidate),
            Event_Identity_Coverage_Exact=(candidate.Event_Key.tolist() == catalog.Event_Key.tolist()),
            Event_Quantity_Coverage_Exact=(candidate.Quantity.tolist() == catalog.Quantity.tolist()),
            Positive_Inventory_States=len(positive), Positive_Inventory_Products=positive.Product_ID.nunique(),
            Quantity_Days=math.fsum(positive.Inventory_Quantity_Day_Area),
            Manifest_Status='UNACCEPTED_EVENT_LOTS_ONLY',
            Booking_In_Period=int(catalog.Release_Or_Order_Day.lt(364).sum()),
            Completions_Post_Horizon=int(catalog.Receipt_Day.ge(364).sum()))
        return cost

    simulation.costs_for_scenario = capture
    kit_args = argparse.Namespace(repo=repo, direct_seed=73, central_seed=42)
    result = None
    try:
        result, pending, checks = kit.run_trial(kit_args, tables)
        write_json(out / 'paired_result.json', result)
        kit.check(result['Comparison_Status'] == 'ALIGNED_FOR_ISOLATED_EVALUATION',
                  'Paired methodology/accounting comparison did not pass')
        kit.check(all(row['Status'] == 'PASS' for row in result['Comparison_Checks']),
                  'Comparison contains failed or unevaluated checks')
        kit.check(all(row['Accounting_Status'] == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'
                      for row in result['Scenarios']), 'Scenario accounting did not reconcile')
        summary = retain_seven_kpis(kit.summary(result, args.variant, counts, hashes, pending, checks))
        summary['comparison_checks'] = result['Comparison_Checks']
        from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
        summary['canonical_demand_workload_sha256'] = workload_fingerprint(tables['demand'], quantity_epsilon=0)
        summary['code_revision'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        summary['working_diff_sha256'] = __import__('hashlib').sha256(
            subprocess.check_output(['git', 'diff', '--', 'backend/analytics/simulation'], cwd=repo)).hexdigest()
        write_json(out / 'paired_summary.json', summary)
        write_json(out / 'exposure_reconciliation.json', captures)
        print('Accounting/comparison evidence saved locally:', out, flush=True)
    except Exception as exc:
        (out / 'private_error.txt').write_text(traceback.format_exc())
        write_json(out / 'paired_blocker.json', dict(Status='BLOCKED', Error_Type=type(exc).__name__,
            Source_SHA256=hashes, Counts=counts, Diagnosis='See private_error.txt locally',
            Checks=exc.report.to_dict('records') if hasattr(exc, 'report') else (result or {}).get('Comparison_Checks', []),
            Accounting_Statuses=[dict(Scenario_ID=s['Scenario_ID'], Accounting_Status=s['Accounting_Status'])
                for s in (result or {}).get('Scenarios', [])],
            Total_Logistics_Cost=None, Preferred_Network=None, Recommendation_Status='NOT_READY'))
        raise
    finally:
        simulation.costs_for_scenario = original


if __name__ == '__main__':
    main()
