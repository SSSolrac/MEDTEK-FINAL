"""In-memory result contracts; reuse costing/KPI gates without approving evidence."""
from __future__ import annotations

import json
import math

import pandas as pd

from analytics.simulation.costing import build_cost_summary
from analytics.simulation.comparable_cost import _comparison_rate
from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
from analytics.simulation.direct_supplier_inbound_costing import build_direct_supplier_inbound_cost
from analytics.simulation.kpi import build_kpi_summary

CONTRACT_VERSION = 'CAPSTONE_V1'


def scenario_a_advisory_binding(tables, package_id):
    """Optional publication binds the exact revised physical cohort, never old runs."""
    from governed.final_study import A_PACKAGE, A_HASH
    from governed.adapter import Adapter, frame_hash
    from governed.service import PACKAGE
    if package_id != A_PACKAGE:
        raise ValueError('ADVISORY_REQUIRES_EXACT_SCENARIO_A_PACKAGE')
    source = Adapter(PACKAGE).load('CENTRALIZED','COSTED476')
    demand = table(tables,'demand')
    columns = ['Product_ID','Forecast_Week','Region','Regional_Forecast_Qty','Base_UOM']
    if not set(columns).issubset(demand) or frame_hash(demand[columns]) != frame_hash(source.demand[columns]):
        raise ValueError('ADVISORY_SCENARIO_A_DEMAND_OR_BASE_UOM_MISMATCH')
    master=table(tables,'product_master')
    if not {'Product_ID','UOM'}.issubset(master):
        raise ValueError('ADVISORY_CANONICAL_PRODUCT_UOM_REQUIRED')
    for sku,product in source.products.items():
        rows=master[master.Product_ID.eq(sku)]
        if len(rows)!=1 or rows.iloc[0].UOM!=product['Base_UOM']:
            raise ValueError('ADVISORY_CANONICAL_PRODUCT_UOM_MISMATCH')
    return dict(forecast_package_id=A_PACKAGE,forecast_sha256=A_HASH,scope='COSTED476',
                products=476,demand_sha256=frame_hash(demand[columns]),accounting=source.accounting)


def publish_conditional_advisory(tables, result, binding, *, random_seed=None,central_random_seed=None):
    """Append accepted advisory evidence only; no strict/official result import."""
    from services.scenario_repository import ScenarioRepository
    from services.staging_settings import StagingSettings
    from services.staging_run_context import code_environment
    from services.prospective_costing import digest, table_manifest
    pref=result.get('Decision_Evidence',{}).get('Conditional_Preference',{})
    evaluation=result.get('Conditional_Weighted_Evaluation',{})
    if (pref.get('Status')!='CONDITIONAL_SCENARIO_PREFERENCE' or evaluation.get('evaluation_status')!='READY'
            or result.get('Conditional_Cost_Comparison',{}).get('Status')!='CONDITIONAL_PAIRED_COSTS_READY'):
        return None
    if any(type(seed) is not int or seed<0 for seed in [random_seed,central_random_seed]):
        raise ValueError('ADVISORY_REPRODUCIBLE_SEEDS_REQUIRED')
    requested=binding['accounting']['proposed_quantity']
    scenarios=result.get('Scenarios',[])
    if len(scenarios)!=2 or {s.get('Scenario_ID') for s in scenarios}!={'CENTRALIZED','PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'} or any(
        not math.isclose(float(s.get('Physical_Flow',{}).get('Demand_Quantity',float('nan'))),requested,rel_tol=0,abs_tol=1e-8) for s in scenarios):
        raise ValueError('ADVISORY_EXECUTED_DEMAND_COHORT_MISMATCH')
    repo=ScenarioRepository(StagingSettings.from_env())
    from services.scenario_repository import canonical
    inputs=table_manifest(tables)
    for name,entry in inputs.items():
        entry['records']=records(table(tables,name)) # Preserve unknowns as JSON null, never NaN/zero.
    record=dict(schema='SCENARIO_A_CONDITIONAL_ADVISORY_V1',**binding,result=result,
                input_tables_sha256=digest(inputs),input_tables_artifact=repo.blob(canonical(inputs).encode()),
                random_seed=random_seed,central_random_seed=central_random_seed,
                executed_demand_quantity=requested,
                code_sha256=code_environment()['code_sha256'],
                official=False,origin='VALIDATED_CAPSTONE_COMPARE_NOT_HISTORICAL_RESULTS')
    return repo.put('conditional_advisory',record)


def read_conditional_advisory():
    """Read only an explicitly configured result ID; never choose a latest/old run."""
    import os
    from governed.final_study import A_PACKAGE, A_HASH
    from governed.adapter import sha
    from governed.service import PACKAGE
    from services.scenario_repository import ScenarioRepository
    from services.staging_settings import StagingSettings, StagingError
    from services.staging_run_context import code_environment
    key=os.getenv('MEDTEK_CONDITIONAL_ADVISORY_ID','')
    if not key:
        raise StagingError('ADVISORY_UNAVAILABLE','No accepted Scenario A advisory result is configured.',404)
    repo=ScenarioRepository(StagingSettings.from_env())
    record=repo.get('conditional_advisory',key)
    if not (PACKAGE/'inputs/SCENARIO_A_FORECAST.csv').is_file():
        raise StagingError('ADVISORY_EVIDENCE_UNAVAILABLE','Private forecast evidence must be configured.',503)
    if (record.get('schema')!='SCENARIO_A_CONDITIONAL_ADVISORY_V1' or record.get('forecast_package_id')!=A_PACKAGE
            or record.get('forecast_sha256')!=A_HASH or record.get('scope')!='COSTED476' or record.get('official') is not False
            or record.get('origin')!='VALIDATED_CAPSTONE_COMPARE_NOT_HISTORICAL_RESULTS'
            or record.get('code_sha256')!=code_environment()['code_sha256']
            or sha(PACKAGE/'inputs/SCENARIO_A_FORECAST.csv')!=A_HASH):
        raise StagingError('ADVISORY_LINEAGE','Advisory origin, forecast or implementation changed.',409)
    # The immutable advisory record binds the semantic table-manifest hash,
    # while the blob ID binds its serialized bytes. Verify the large blob via
    # ScenarioRepository's streaming SHA-256 check; reparsing a 500+ MB table
    # manifest on every page read duplicated memory and exceeded client timeouts.
    repo.artifact(record['input_tables_artifact'])
    if not isinstance(record.get('input_tables_sha256'),str) or len(record['input_tables_sha256'])!=64:
        raise StagingError('ADVISORY_INPUTS_CHANGED','Archived advisory input identity is missing.',409)
    result=record.get('result',{})
    if (result.get('Decision_Evidence',{}).get('Conditional_Preference',{}).get('Status')!='CONDITIONAL_SCENARIO_PREFERENCE'
            or result.get('Conditional_Weighted_Evaluation',{}).get('evaluation_status')!='READY'
            or result.get('Conditional_Cost_Comparison',{}).get('Status')!='CONDITIONAL_PAIRED_COSTS_READY'):
        raise StagingError('ADVISORY_NOT_ACCEPTED','Incomplete result cannot be displayed as completed.',409)
    return dict(record,advisory_id=key)


def conditional_advisory_response(record):
    """Expose a completed research decision without implying company approval.

    The archived evaluation preserves its strict operational statuses verbatim.
    This top-level view names the independently computed research readiness and
    keeps official activation as a separate, explicit state.
    """
    result=record.get('result',{})
    evaluation=result.get('Conditional_Weighted_Evaluation',{})
    preference=result.get('Decision_Evidence',{}).get('Conditional_Preference',{})
    costs=result.get('Conditional_Cost_Comparison',{})
    scores={
        'centralized':evaluation.get('centralized_score'),
        'decentralized':evaluation.get('decentralized_score'),
    }
    if (record.get('official') is not False
            or evaluation.get('evaluation_status')!='READY'
            or preference.get('Status')!='CONDITIONAL_SCENARIO_PREFERENCE'
            or preference.get('Preferred_Scenario') not in {'CENTRALIZED','DECENTRALIZED'}
            or costs.get('Status')!='CONDITIONAL_PAIRED_COSTS_READY'
            or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in scores.values())):
        raise ValueError('CONDITIONAL_RESEARCH_EVALUATION_NOT_COMPLETE')
    cost_comparison=costs
    scenario_evidence={}
    expected_costs={'CENTRALIZED':cost_comparison['Centralized_Full_TLC'],
                    'DECENTRALIZED':cost_comparison['Proposed_Decentralized_Full_TLC']}
    for scenario in evaluation.get('scenarios',[]):
        name=scenario.get('scenario')
        if name not in expected_costs or name in scenario_evidence:
            raise ValueError('CONDITIONAL_SCENARIO_EVIDENCE_IDENTITY_INVALID')
        cost_item=next((item for item in scenario.get('items',[]) if item.get('kpi_code')=='TOTAL_LOGISTICS_COST'),None)
        raw=cost_item.get('raw_value') if cost_item else None
        if not isinstance(raw,(int,float)) or not math.isclose(raw,expected_costs[name],rel_tol=0,abs_tol=1e-7):
            raise ValueError('CONDITIONAL_SCENARIO_COST_EVIDENCE_MISMATCH')
        scenario_evidence[name]=scenario
    if set(scenario_evidence)!={'CENTRALIZED','DECENTRALIZED'}:
        raise ValueError('CONDITIONAL_SCENARIO_EVIDENCE_PAIR_INCOMPLETE')
    return {
        **record,
        'evaluation_status':'READY',
        'evaluation_scope':'RESEARCH_SCENARIO_ONLY',
        'official_approval_status':'NOT_GRANTED',
        'final_recommendation':{
            'status':'READY',
            'distribution_model':preference['Preferred_Scenario'],
            'basis':'EXISTING_WEIGHTED_EVALUATION',
        },
        'weighted_scores':scores,
        'scenario_evidence':scenario_evidence,
        'research_sensitivity':record.get('research_sensitivity'),
        'official':False,
    }


def records(frame):
    """JSON-safe numbers; unavailable values are null, never substituted zeros."""
    # pandas.to_json decimal-place rounding can erase sub-1e-15 positives.
    def safe(value):
        if isinstance(value, dict):
            return {key: safe(v) for key, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [safe(v) for v in value]
        return None if value is None or pd.isna(value) or isinstance(value, float) and not math.isfinite(value) else value
    return [safe(row) for row in frame.to_dict(orient='records')]


def table(tables, name):
    value = tables.get(name, [])
    return value.copy(deep=True) if isinstance(value, pd.DataFrame) else pd.DataFrame(value)


def costs_for_scenario(tables, events, inventory, scenario):
    # Bind caller inputs before recovery adds derived lineage in private copies.
    from services.prospective_costing import calculate_conditional_cost
    conditional = calculate_conditional_cost(tables, events, inventory, scenario)
    from services.capstone_evidence import recover_evidence
    tables, recovery = recover_evidence(tables)
    # Pricing adapters use legacy scenario labels only to select the proper
    # facility/route boundary. Direct supplier movements are NEVER transfers.
    pricing_scenario = 'CENTRALIZED' if scenario == 'CENTRALIZED' else 'DECENTRALIZED'
    priced_events, priced_inventory = events.copy(deep=True), inventory.copy(deep=True)
    priced_events['Scenario'] = pricing_scenario
    priced_inventory['Scenario'] = pricing_scenario
    routes = table(tables, 'route_master')
    route_fields = ['Movement_Type', 'Origin', 'Destination', 'Transport_Mode', 'Typical_Cost', 'Cost_Ready_Flag']
    # Missing references remain empty/unknown; the costing layer records the
    # resulting blockers without preventing an unrelated physical evaluation.
    routes = routes.reindex(columns=list(dict.fromkeys([*routes.columns, *route_fields])))
    assumptions = table(tables, 'assumption_register')
    rate, approved_rate = _comparison_rate(assumptions)
    costing_assumptions = assumptions.copy(deep=True)
    if not approved_rate and 'Parameter' in costing_assumptions:
        costing_assumptions.loc[costing_assumptions.Parameter.eq('Holding_Cost_Rate_Annual'), 'Applied_Flag'] = False
    active_hubs = ({'MANILA'} if scenario == 'CENTRALIZED' else
                   set(json.loads(table(tables, 'config').Receiving_Hubs_JSON.iloc[0])))
    result = build_cost_summary(scenario=pricing_scenario, events=priced_events,
        inventory_snapshot=priced_inventory, product_master=table(tables, 'product_master'),
        route_master=routes, operating_cost_reference=table(tables, 'operating_cost_reference'),
        assumption_register=costing_assumptions,
        inbound_cost_reference=table(tables, 'inbound_cost_reference'),
        two_go_rates=table(tables, 'two_go_rates'), two_go_land_map=table(tables, 'two_go_land_map'),
        two_go_port_cluster_map=table(tables, 'two_go_port_cluster_map'),
        shipping_weights=table(tables, 'shipping_weights'), allow_provisional_customer_transport=True,
        quantity_epsilon=0.0, active_hubs=active_hubs)
    summary = result.summary.copy(deep=True)
    summary['Scenario'] = scenario
    summary['Inventory_Holding_Cost_Provisional'] = float('nan')
    if rate is not None and pd.notna(summary.Average_Inventory_Value.iloc[0]) and not approved_rate:
        estimate = summary.Average_Inventory_Value * rate * summary.Simulation_Horizon_Days / 365.
        summary['Inventory_Holding_Cost_Provisional'] = estimate
        summary['Known_Provisional_Logistics_Cost_Subtotal'] += estimate
        summary['Provisional_Holding_Basis'] = 'KNOWN_INVENTORY_VALUE_ONLY_PENDING_RATE_APPROVAL'
    blockers = []
    if scenario == SCENARIO_ID and any(name in tables for name in
            ['inbound_shipments', 'inbound_manifest_lines', 'inbound_costing_rules']):
        inbound = build_direct_supplier_inbound_cost(**{key: table(tables, key) for key in
            ['config', 'lanes', 'supplier_origins', 'product_master', 'product_groups', 'assumption_register']},
            events=events, shipments=table(tables, 'inbound_shipments'),
            manifest_lines=table(tables, 'inbound_manifest_lines'), costing_rules=table(tables, 'inbound_costing_rules'))
        summary['Supplier_Inbound_Transportation_Cost'] = inbound.amount_php
        summary['Supplier_Inbound_Status'] = inbound.status
        blockers = inbound.report.loc[inbound.report.Status.eq('FAIL'), 'Check_ID'].tolist()
        if inbound.amount_php is not None:
            summary['Known_Provisional_Logistics_Cost_Subtotal'] += inbound.amount_php
            summary['Replenishment_Transportation_Cost'] = (
                summary.Stock_Transfer_Transportation_Cost + inbound.amount_php)
            summary['TLC_Blockers'] = summary.TLC_Blockers.str.replace(
                'Supplier->Manila direct transportation cost is unresolved; supporting inbound charges cannot be silently inserted.',
                'Supplier inbound is reconciled in isolation; strict all-component reconciliation remains required.', regex=False)
    # The existing customer cost layer explicitly requires shipment conversion
    # and provenance review. A computed subtotal cannot bypass that safeguard.
    summary['Total_Logistics_Cost'] = float('nan')
    summary['TLC_Status'] = 'NOT_READY'
    for field in ['Product_Cost_Sources_Recovered', 'Currency_Readiness_Blocked', 'Route_Provenance_Rows_Recovered']:
        summary[field] = recovery[field]
    if recovery['Blockers']:
        summary['TLC_Blockers'] += ' | Evidence recovery: ' + ', '.join(recovery['Blockers'])
    if blockers:
        summary['TLC_Blockers'] += ' | Supplier inbound: ' + ', '.join(blockers)
    for key, value in conditional.items():
        summary[key] = pd.Series([value], index=summary.index, dtype=object)
    return summary


def validated_resources(tables, scenario, demand, horizon, *, receiving_hubs=None,
                        research_authorization_reference=None):
    """Use explicitly approved, workload/window-bound capacity-time evidence only."""
    resources = table(tables, 'resource_summary')
    columns = {'Scenario', 'Resource_ID', 'Hub_ID', 'Busy_Time', 'Available_Time', 'Time_Unit',
        'Window_Start_Day', 'Window_End_Day', 'Demand_Workload_SHA256', 'Evidence_Source',
        'Approval_Status', 'Approval_Reference', 'Approved_By'}
    if resources.empty:
        return None, ['RESOURCE_CAPACITY_AND_BUSY_TIME_EVIDENCE_REQUIRED']
    if not columns.issubset(resources.columns):
        return None, ['RESOURCE_EVIDENCE_FIELDS_REQUIRED']
    rows = resources[resources.Scenario.eq(scenario)].copy()
    if rows.empty or rows.duplicated(['Resource_ID', 'Hub_ID']).any():
        return None, ['RESOURCE_SCENARIO_OR_UNIQUE_IDENTITIES_REQUIRED']
    allowed_hubs = (set(receiving_hubs) if receiving_hubs is not None else
                    {'MANILA'} if scenario == 'CENTRALIZED' else set(table(tables, 'opening_inventory').Hub_ID))
    if set(rows.Hub_ID) != allowed_hubs:
        return None, ['RESOURCE_HUB_SCOPE_MISMATCH']
    for field in ['Busy_Time', 'Available_Time', 'Window_Start_Day', 'Window_End_Day']:
        if rows[field].map(lambda value: isinstance(value, bool)).any():
            return None, ['RESOURCE_NUMERIC_VALUES_REQUIRED']
        rows[field] = pd.to_numeric(rows[field], errors='coerce')
        if not rows[field].map(lambda v: math.isfinite(v) and v >= 0).all():
            return None, ['RESOURCE_FINITE_NONNEGATIVE_VALUES_REQUIRED']
    if (not rows.Available_Time.gt(0).all() or not rows.Busy_Time.le(rows.Available_Time).all()
            or not rows.Window_Start_Day.eq(0).all() or not rows.Window_End_Day.eq(horizon).all()
            or not rows.Time_Unit.eq('HOURS').all()):
        return None, ['RESOURCE_DENOMINATOR_OR_REPORTING_WINDOW_INVALID']
    approved = rows.Approval_Status.eq('APPROVED')
    research_authorized = (
        isinstance(research_authorization_reference, str)
        and bool(research_authorization_reference.strip())
        and rows.Approval_Status.eq('USER_AUTHORIZED_RESEARCH_ONLY').all()
        and rows.Approval_Reference.eq(research_authorization_reference).all()
        and rows.Evidence_Source.eq('USER_DIRECTED_RESEARCH_CAPACITY_ASSUMPTION').all()
    )
    if (not (approved.all() or research_authorized)
            or not rows.Demand_Workload_SHA256.eq(workload_fingerprint(demand, quantity_epsilon=0)).all()
            or not rows[['Resource_ID', 'Hub_ID', 'Evidence_Source', 'Approval_Reference', 'Approved_By']]
                .fillna('').astype(str).apply(lambda col: col.str.strip().ne('')).all().all()):
        return None, ['RESOURCE_APPROVAL_OR_WORKLOAD_BINDING_REQUIRED']
    try:
        totals = [math.fsum(rows[field]) for field in ['Busy_Time', 'Available_Time']]
    except OverflowError:
        return None, ['RESOURCE_AGGREGATE_TIME_OVERFLOW']
    if not all(math.isfinite(value) for value in totals):
        return None, ['RESOURCE_AGGREGATE_TIME_OVERFLOW']
    return rows, []


def scenario_contract(scenario, events, inventory, costs, kpis, *, accounting_status, blockers=()):
    def total(event, field='Quantity'):
        return math.fsum(pd.to_numeric(events.loc[events.Event_Type.eq(event), field], errors='coerce').dropna())
    missing = list(blockers)
    for row in kpis.itertuples():
        if row.Status != 'READY':
            missing.append(f'{row.KPI}: {row.Notes}')
    missing.append('Definitive weighted recommendation requires seven supported KPIs and approved scoring rules.')
    return dict(Scenario_ID=scenario, Topology=('SUPPLIER_MANILA_CUSTOMER' if scenario == 'CENTRALIZED'
        else 'SUPPLIER_DIRECT_TO_HUB'), Execution_Mode='ISOLATED_IN_MEMORY',
        Quantity_Accounting='ALL_POSITIVE_V1', Accounting_Status=accounting_status,
        Physical_Flow=dict(Demand_Quantity=total('DEMAND_ARRIVAL'),
            Supplier_Receipt_Quantity=total('REPLENISHMENT_RECEIPT'),
            Immediate_Release_Quantity=total('FULFILLMENT', 'Fulfilled_Qty'),
            Backorder_Release_Quantity=total('BACKORDER_FULFILLMENT'),
            Delivered_Quantity=total('DELIVERY_COMPLETED'),
            Final_On_Hand=math.fsum(inventory.Final_On_Hand),
            Final_Backorders=math.fsum(inventory.Final_Backorders),
            Final_On_Order=math.fsum(inventory.Final_On_Order)),
        KPI_Results=records(kpis), Cost_Results=records(costs),
        Conditional_Cost_Readiness=dict(Status=costs.iloc[0].Conditional_TLC_Status,
            Blockers=costs.iloc[0].Conditional_Cost_Blockers,
            Evidence_Scope='ACCEPTED_SCENARIO_ONLY_NOT_OPERATIONAL'),
        Evidence_Blockers=list(dict.fromkeys(missing)),
        Recommendation=dict(Status='NOT_READY', Recommended_Scenario=None, Blockers=list(dict.fromkeys(missing))))


def comparison_decision(central_costs, direct_costs, central_kpis, direct_kpis, comparison_status, *, scoring_rule=None,
                        cost_evidence_scope='STRICT_OPERATIONAL'):
    """Use the existing fixed seven-criterion gates; show service deltas separately."""
    from analytics.simulation.weighted_evaluation import build_weighted_evaluation
    costs = pd.concat([central_costs, direct_costs], ignore_index=True)
    kpis = pd.concat([central_kpis, direct_kpis], ignore_index=True)
    # Existing scorer vocabulary is mapped explicitly; these rows represent
    # the proposed direct topology, never a historical Manila-first run.
    costs['Scenario'] = costs.Scenario.replace({SCENARIO_ID: 'DECENTRALIZED'})
    kpis['Scenario'] = kpis.Scenario.replace({SCENARIO_ID: 'DECENTRALIZED'})
    weighted = build_weighted_evaluation(costs, kpis, scoring_rule=scoring_rule, cost_evidence_scope=cost_evidence_scope)
    weighted['scenario_id_aliases'] = {'CENTRALIZED': 'CENTRALIZED', 'DECENTRALIZED': SCENARIO_ID}
    blockers = list(weighted['evaluation_blockers'])
    weighted['pair_methodology_status'] = comparison_status
    if comparison_status != 'ALIGNED_FOR_ISOLATED_EVALUATION':
        blockers.insert(0, 'SCENARIO_METHODOLOGY_NOT_ALIGNED')
        weighted['evaluation_status'] = 'NOT_READY'
        weighted['evaluation_blockers'].insert(0, 'SCENARIO_METHODOLOGY_NOT_ALIGNED')
        for key in ['centralized_score', 'decentralized_score', 'score_difference']:
            weighted[key] = None
        for scenario in weighted['scenarios']:
            scenario['evaluation_status'] = 'NOT_READY'
            scenario['overall_score'] = None
    deltas = []
    if comparison_status == 'ALIGNED_FOR_ISOLATED_EVALUATION':
        right = direct_kpis.set_index('KPI')
        for row in central_kpis.itertuples():
            other = right.loc[row.KPI]
            if row.Status == 'READY' and other.Status == 'READY' and row.Unit == other.Unit:
                deltas.append(dict(KPI=row.KPI, Unit=row.Unit, Centralized=row.Value,
                    Proposed_Decentralized=other.Value, Decentralized_Minus_Centralized=other.Value - row.Value))
    from analytics.simulation.recommendation import build_manuscript_recommendation
    final=build_manuscript_recommendation(costs,kpis,evaluation=weighted)
    choice=final.recommended_scenario
    if choice=='DECENTRALIZED':choice=SCENARIO_ID
    return dict(Status=final.status, Recommended_Scenario=choice,
        Blockers=list(dict.fromkeys(blockers+final.limitations)) if choice is None else [],
        Summary=final.recommendation_summary, Rationale=final.rationale), dict(
        Status='DESCRIPTIVE_ONLY' if deltas else 'NOT_READY', Metrics=deltas,
        Basis='READY paired KPI values only; no weighted winner or missing-cost substitution.'), weighted
