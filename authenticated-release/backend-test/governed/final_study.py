"""Scenario-A-only study preparation and permit-bound paired engine dispatch.

Preparation is read-only. Dispatch uses the existing handoff checks and engine;
it cannot enable execution, create approvals, publish KPIs, or select a scenario.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

import pandas as pd

from governed.adapter import Adapter, canonical, frame_hash, identity, ref, sha
from governed.engine_bridge import PairedExperimentEngine
from governed.handoff import DECISIONS, NETWORKS, runtime_projection, validate_binding
from governed.metrics import compute
from governed.service import environment, fingerprint
from services.staging_settings import StagingError, clean_path

A_HASH = '985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9'
A_PACKAGE = 'a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982'
A_TOTAL = 425717.5031884783

# Existing prospective contract columns. Empty event/acceptance tables are
# intentional: preparation never invents movements or acceptance evidence.
CONDITIONAL_COLUMNS = {
    'prospective_cost_scope': ['Component','Hub_ID','Applicability','Included_In_Component','Cost_Items_JSON'],
    'prospective_tariffs': ['Tariff_ID','Component','Origin','Destination','Transport_Mode','Logistics_Provider','Rate_Unit','Unit_Rate','Currency','Min_Quantity','Max_Quantity','Minimum_Charge_PHP','Valid_From_Day','Valid_To_Day','Charge_Boundaries_JSON','Charge_Boundary_References_JSON','Supplier_ID','Supplier_Origin_ID','Valuation_Overlap_Reference','Excess_KG_Rate_PHP'],
    'prospective_shipments': ['Shipment_ID','Charge_ID','Component','Tariff_ID','Origin','Destination','Transport_Mode','Logistics_Provider','Release_Or_Order_Day','Receipt_Day','Chargeable_Quantity','Chargeable_Unit','Volumetric_KG_Per_CBM','Supplier_ID','Supplier_Origin_ID','Chargeable_Quantity_Basis'],
    'prospective_shipment_lines': ['Shipment_ID','Event_Key','Quantity'],
    'prospective_product_values': ['Product_ID','UOM','Unit_Value','Unit','Currency'],
    'prospective_product_physics': ['Product_ID','UOM','Unit_Weight_KG','Unit_CBM','Currency','Unit'],
    'prospective_holding_rates': ['Value','Unit','Currency','Excluded_Cost_Items_JSON'],
    'prospective_expenses': ['Charge_ID','Component','Hub_ID','Cost_Item','Value','Unit','Currency','Quantity','Period_Start_Day','Period_End_Day'],
    'prospective_cost_acceptance': ['Cost_Inputs_SHA256'],
}


def conditional_inputs(adapter, scope='COSTED476'):
    """Build real proposed V1 cost inputs and exact, unaccepted review values.

    No engine, event synthesis, mutation of frozen profiles, approval or scoring.
    Unsupported physical origins/charge boundaries stay null and are enumerated.
    """
    from analytics.simulation.scoring_rules import manuscript_rule
    from services.prospective_costing import METADATA, TRANSPORT
    study = prepare(adapter, scope)
    if scope != 'COSTED476':
        raise ValueError('CONDITIONAL_COSTED476_REQUIRED')
    pair = [adapter.load(n, scope) for n in NETWORKS]
    data = {name: [] for name in CONDITIONAL_COLUMNS}
    capacity_preflight = {}
    missing = []
    def issue(table, field, key, requirement):
        missing.append(dict(Table=table, Field=field, Record=key, Required_Evidence=requirement))
    for t in pair:
        n = t.config['network']
        assumptions = t.config['assumptions']
        value = lambda key: assumptions[key]['value']
        source = {x['Parameter_ID']: x for x in t.provenance}
        allocation = pd.read_csv(ref(adapter.root,t.config['scopes'][scope]['network_projection']['allocation']),float_precision='round_trip')
        positive = allocation[allocation.Projected_Quantity.gt(0)]
        dispatches = len(positive.groupby(['Product_ID','Effective_Hub','Region','Forecast_Week']))
        receipts = len(positive.groupby(['Product_ID','Effective_Hub','Forecast_Week']))
        cap=value('P25_CAPACITY')
        minutes=value('P24_HANDLING_TIME')
        busy=None if minutes is None else (dispatches+receipts)*minutes
        ready_cap=cap and all(cap.get(k) is not None for k in ['days_per_week','hours_per_weekday','teams_per_active_hub'])
        weekdays=sum(day.weekday()<cap['days_per_week'] for day in pd.date_range(t.config['runtime']['start'],periods=364)) if ready_cap else None
        one_team=None if not ready_cap else weekdays*cap['hours_per_weekday']*60*len(t.config['active_hubs'])
        capacity_preflight[n]=dict(status='PROJECTED_ALLOCATION_JOB_COUNTS_NOT_EXECUTED_RESOURCE_KPI',
            projected_dispatch_lines=dispatches,projected_receipt_lines=receipts,projected_busy_minutes=busy,
            available_minutes=None if one_team is None else one_team*cap['teams_per_active_hub'],
            projected_load_pct=None if one_team is None or busy is None else 100*busy/(one_team*cap['teams_per_active_hub']),
            minimum_uniform_teams_for_aggregate_100pct_reference=None if one_team is None or busy is None else math.ceil(busy/one_team),
            source='Pinned network allocation groups; P24 handling minutes; P25 teams/hours/weekdays',
            limitation='Projection only; actual partial deliveries may change job counts. Not observed staffing, enforced queues or a capacity recommendation.')
        def row(parameter, **fields):
            s = source[parameter]
            return dict(Scenario='CENTRALIZED' if n=='CENTRALIZED' else 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB', Evidence_Type=None, Methodology=s['Calculation'],
                        Source_Reference=s['Source'], Acceptance_Status='NOT_APPROVED',
                        Acceptance_Reference=None, Accepted_By=None, Boundary_Reference=None, **fields)
        for comp in sorted(TRANSPORT | {'INVENTORY_HOLDING'}):
            data['prospective_cost_scope'].append(row('P01_SCOPE', Component=comp, Hub_ID='NETWORK',
                Applicability='NOT_APPLICABLE' if comp == 'STOCK_TRANSFER' else 'APPLICABLE',
                Included_In_Component='', Cost_Items_JSON=json.dumps([] if comp == 'STOCK_TRANSFER' else [comp])))
        for hub in t.config['active_hubs']:
            utility = value('P20_UTILITIES').get(hub)
            payroll = value('P22_MANILA_PAYROLL') if hub == 'MANILA' else value('P21_PAYROLL').get(hub)
            other = None if utility is None or payroll is None else (utility+payroll)*value('P23_OTHER_FACILITY')
            for comp, parameter, amount in [('FACILITY_WAREHOUSE','P20_UTILITIES',utility), ('LOGISTICS_LABOUR','P22_MANILA_PAYROLL' if hub=='MANILA' else 'P21_PAYROLL',payroll), ('OTHER_LOGISTICS','P23_OTHER_FACILITY',other)]:
                data['prospective_cost_scope'].append(row(parameter, Component=comp, Hub_ID=hub,
                    Applicability='APPLICABLE', Included_In_Component='', Cost_Items_JSON=json.dumps([comp])))
                data['prospective_expenses'].append(row(parameter, Charge_ID=n+':'+hub+':'+comp,
                    Component=comp, Hub_ID=hub, Cost_Item=comp, Value=amount, Unit='PHP_PER_MONTH',
                    Currency='PHP', Quantity=12., Period_Start_Day=0., Period_End_Day=364.))
                if amount is None:
                    issue('prospective_expenses','Value',n+':'+hub+':'+comp,'Unit-qualified monthly cost reference')
        for sku, product in sorted(t.products.items()):
            data['prospective_product_values'].append(row('P13_UNIT_COST', Product_ID=sku,
                UOM=product['Base_UOM'], Unit_Value=product['Unit_Cost_PHP'], Unit='PHP_PER_SIMULATION_UOM',Currency='PHP'))
            data['prospective_product_physics'].append(row('P14_UNIT_WEIGHT', Product_ID=sku,
                UOM=product['Base_UOM'], Unit_Weight_KG=product['Unit_Weight_KG'], Unit_CBM=None,
                Unit='PER_SIMULATION_UOM',Currency='NOT_MONETARY'))
        issue('prospective_product_physics','Unit_CBM',n+':ALL_476',
              'No verified volume/unit contract in this proposal. Approve explicit ACTUAL_WEIGHT_ONLY basis or provide unit-qualified CBM; never insert zero volume.')
        data['prospective_holding_rates'].append(row('P19_HOLDING', Value=value('P19_HOLDING'),
            Unit='PROPORTION_PER_YEAR', Currency='NOT_MONETARY',
            Excluded_Cost_Items_JSON=json.dumps(['FACILITY_WAREHOUSE','LOGISTICS_LABOUR','TRANSPORT','OTHER_LOGISTICS'])))
        # Candidate tariffs are versioned references, not claims of utilized lanes.
        for hub in t.config['active_hubs']:
            data['prospective_tariffs'].append(row('P15_INBOUND_BUNDLE', Tariff_ID=n+':INBOUND:'+hub,
                Component='SUPPLIER_INBOUND',Origin=None,Destination=hub,Transport_Mode=None,
                Logistics_Provider=None,Rate_Unit='PER_KG',Unit_Rate=value('P15_INBOUND_BUNDLE'),Currency='PHP'))
            issue('prospective_tariffs','Origin/Supplier_ID/Supplier_Origin_ID/Transport_Mode/Logistics_Provider',n+':INBOUND:'+hub,
                  'Physical origin/provider/mode source, or explicitly accepted abstract supplier-lane model; current source has only generic SUPPLIER/IMPORT.')
        for group, rates in sorted(value('P17_CUSTOMER_LAND').items()):
            data['prospective_tariffs'].append(row('P17_CUSTOMER_LAND',Tariff_ID=n+':LAND:'+group,
                Component='CUSTOMER_DELIVERY',Origin=None,Destination=None,Transport_Mode='LAND',
                Logistics_Provider='2GO',Rate_Unit='FIRST_5KG_CEIL_EXCESS_KG',Unit_Rate=rates[0],
                Excess_KG_Rate_PHP=rates[1],Currency='PHP'))
        data['prospective_tariffs'].append(row('P16_CUSTOMER_SEA',Tariff_ID=n+':SEA',
            Component='CUSTOMER_DELIVERY',Origin=None,Destination=None,Transport_Mode='SEA',
            Logistics_Provider=None,Rate_Unit='PER_SHIPMENT',Unit_Rate=value('P16_CUSTOMER_SEA'),Currency='PHP'))
        issue('prospective_tariffs','Origin/Destination/Min_Quantity/Max_Quantity/Minimum_Charge_PHP/validity/charge boundaries',n+':CANDIDATES',
              'Bind only utilized routes to the event-derived manifest; review source tariff scope, valid dates/bands, provider and FREIGHT/DUTIES/BROKERAGE/RECEIVING/TAX plus valuation overlap. Do not infer all-in inclusions.')
        issue('prospective_shipments','ALL',n,'Actual projected simulation movement catalog after authorized execution; not observed company shipments.')
        issue('prospective_shipment_lines','ALL',n,'Exact Event_Key, shipment ID and quantity from executed modeled movement catalog.')
        issue('prospective_cost_acceptance','ALL',n,'Genuine named acceptance of exact Cost_Inputs_SHA256, methodology/source and full cost boundary after trace calculation.')
    # A fixed ex-ante monetary reference from this exact cohort, never a budget
    # obtained by multiplying heterogeneous quantities by a guessed global cost.
    t = pair[0]
    by_sku = t.demand.groupby('Product_ID').Regional_Forecast_Qty.sum()
    purchase_reference = math.fsum(float(q)*t.products[sku]['Unit_Cost_PHP'] for sku,q in by_sku.items())
    rule = manuscript_rule()
    rule.update(scoring_rule_version='SCENARIO_A_COSTED476_FIXED_REFERENCE_PROPOSAL_V1',status='NOT_APPROVED',
        provenance='COSTED476 exact base-UOM purchase-reference exposure; existing manuscript and timing assumptions',
        notes='Proposed normalization scale only, not a company logistics budget or an accepted rule.')
    for item in rule['items']:
        code = item['kpi_code']
        item.update(normalization_status='NOT_APPROVED',normalization_provenance='SCENARIO_A_EX_ANTE_REFERENCE_PROPOSAL')
        if code == 'RESOURCE_UTILIZATION':
            item.update(normalization_method='FIXED_TARGET_RANGE',normalization_parameters=dict(
                minimum_reference=0,target_lower=75,target_upper=85,maximum_reference=100,clamp=True))
        else:
            upper = purchase_reference if code == 'TOTAL_LOGISTICS_COST' else 90 if code == 'LEAD_TIME' else 100
            item.update(normalization_method='FIXED_REFERENCE_LINEAR',normalization_parameters=dict(lower_bound=0,upper_bound=upper,clamp=True))
    tables = {name: pd.DataFrame(data[name],columns=['Scenario',*columns,*METADATA] if name!='prospective_shipment_lines' else ['Scenario',*columns])
              for name,columns in CONDITIONAL_COLUMNS.items()}
    review = dict(schema='SCENARIO_A_CONDITIONAL_REVIEW_V1',scenario_id='A_minus23_018',
        forecast_sha256=A_HASH,scope=scope,accounting=study['accounting'],
        reporting=dict(demand_days=364,financial_days=364,observation_max_days=392,
            policy='ALL_EVENTS_DRAIN; FIXED_364_DAY_INVENTORY_AND_EXPENSES; TRANSPORT_RELEASE_IN_[0,364); OUT_OF_PERIOD_CHARGES_DISCLOSED'),
        conditional_execution=dict(route='/api/simulation/capstone/compare',central_random_seed=101,
            random_seed=202,random_policy='EXISTING_CAPSTONE_DISTINCT_INDEPENDENT_STREAMS_SAME_DISTRIBUTION',
            source='services/capstone_simulation.py:compare_capstone; values from existing proposed seed set',
            status='PROPOSED_NOT_ACCEPTED; NOT_THE_GOVERNED_KEYED_PAIRING_POLICY'),
        modeled_parameters={x.config['network']:dict(effective=x.values,provenance=x.provenance) for x in pair},
        capacity_feasibility_preflight=capacity_preflight,
        normalization_rule=rule,tlc_reference_php=purchase_reference,
        normalization_reference_kind='ONE_ANNUAL_PROPOSED_COHORT_PURCHASE_REFERENCE_NOT_LOGISTICS_BUDGET',
        sensitivity=dict(tlc_reference_multipliers=[.75,1.,1.25],lead_upper_days=[75,90,105],
            holding_rate=[.1,.2,.3],other_facility_ratio=[.1,.25,.4],
            source='Existing proposal ranges; TLC-scale multiples and lead bounds are explicit review-only sensitivity settings.'),
        decisions_required=[
            'Accept exact COSTED476 scope and retained full-758 complement',
            'Accept 364-day financial reporting plus at-most-392-day event drainage',
            'Accept/reject proposed six disjoint cost categories, 20% holding and 25% facility allowance',
            'Accept/reject actual-weight-only shipping or supply valid volume/volumetric inputs',
            'Resolve supplier origins, modes, provider and reviewed charge/valuation boundaries',
            'Accept/revise exact common fixed normalization and sensitivity values',
            'Authorize the exact bound modeled run through the chosen existing route'],
        accepted_by=None,accepted_at=None,status='NOT_APPROVED',execution_enabled=False,
        numerical_results=None,missing_fields=missing,
        source_preparation_sha256=identity(study),source_hashes=study['sources'])
    return tables, review


def capstone_runtime_inputs(adapter):
    """Derive an explicit, unapproved physical packet from pinned projections.

    The aggregate supplier identity is a MODEL abstraction, never a recovered
    company supplier/location. No freight/acceptance or resource busy time is
    manufactured. Both networks explicitly reuse P06 clamp-at-start supply.
    """
    from analytics.simulation.capstone_scenario import capstone_config, build_served_requirements, validate_service_lanes
    from analytics.simulation.direct_supplier_hub_contract import TOPOLOGY
    from analytics.simulation.direct_supplier_hub_engine import ORDER_COLUMNS, COVERAGE_COLUMNS
    from analytics.simulation.direct_supplier_hub_methodology import validated_customer_rules
    tables, review = conditional_inputs(adapter)
    pair = [adapter.load(n, 'COSTED476') for n in NETWORKS]
    central, direct = pair
    policy = pd.read_csv(adapter.root/'inputs/references/policy.csv', float_precision='round_trip')
    policy = policy[policy.Product_ID.isin(central.products)].copy()
    # Preserve all explicit fallback rows and their source status. Replace ONLY
    # ready modeled state quantities with the verified exposure projections.
    for t in pair:
        for r in t.frames['inventory_policy'].to_dict('records'):
            mask = policy.Scenario.eq(t.config['network']) & policy.Product_ID.eq(r['Product_ID']) & policy.Hub_ID.eq(r['Hub_ID'])
            if int(mask.sum()) != 1:
                raise ValueError('RUNTIME_STOCKING_IDENTITY')
            for field in ['Initial_Inventory','Initial_On_Order','Initial_Backorder','Replenishment_Lead_Time_Days','Lead_Time_Source']:
                policy.loc[mask,field] = r[field]
    mapping = direct.frames['hub_region_map'].copy(deep=True)
    requirements, trace = build_served_requirements(direct.demand, mapping, policy)
    products = pd.DataFrame([dict(Product_ID=sku,UOM=x['Base_UOM'],Simulation_Use='INCLUDE_PHYSICAL_SIM',
        Physical_Product_Flag=True,Simulation_Eligible_Flag=True,Unit_Cost=x['Unit_Cost_PHP'],
        Cost_Ready_Flag=False,Cost_Source='PROPOSED_BASE_UOM_REFERENCE_NOT_ACCEPTED') for sku,x in sorted(direct.products.items())])
    origin_id = 'MODEL_AGGREGATE_SUPPLIER_ORIGIN_NOT_OBSERVED'
    supplier_id = 'MODEL_AGGREGATE_SUPPLIER_NOT_OBSERVED'
    lanes=[]
    for hub in direct.config['active_hubs']:
        skus=sorted(direct.frames['inventory_policy'].loc[direct.frames['inventory_policy'].Hub_ID.eq(hub),'Product_ID'])
        if not skus:
            raise ValueError('RUNTIME_HUB_WITHOUT_DOCUMENTED_STOCK')
        lead=direct.config['assumptions']['P07_SUPPLIER_MANILA' if hub=='MANILA' else 'P08_SUPPLIER_REGIONAL']['value']
        lanes.append(dict(Lane_ID='MODEL_SUPPLIER_TO_'+hub,Topology=TOPOLOGY,Origin_Type='SUPPLIER',
            Supplier_ID=supplier_id,Supplier_Origin_ID=origin_id,Receiving_Hub=hub,
            Eligible_Product_IDs_JSON=json.dumps(skus),Eligible_Product_Groups_JSON='[]',Transport_Mode='IMPORT',
            Total_Inbound_Lead_Time_Days=lead,Lead_Time_Boundary='PROCESSING_TRANSPORT_CUSTOMS_TOTAL',
            Supplier_Processing_Days=None,Transport_Days=None,Customs_Days=None,Zero_Lead_Time_Evidence='',
            Lead_Time_Source='MODELED_INCLUSIVE_TOTAL:'+direct.lineage['profile_id'],
            Evidence_Source='PINNED_PROPOSED_MODEL:'+direct.lineage['profile_id'],
            Approval_Status='DOCUMENTED_SCENARIO_INPUT',Method_Acceptance_Status='NOT_APPROVED'))
    lanes=pd.DataFrame(lanes)
    config=capstone_config(direct.config['active_hubs'])
    origins=pd.DataFrame([dict(Supplier_ID=supplier_id,Supplier_Origin_ID=origin_id,
        Origin_Description='Explicit aggregate supply abstraction; physical origin unavailable, not an observed company supplier.')])
    report=validate_service_lanes(config,lanes,supplier_origins=origins,product_master=products).report
    if report.Status.eq('FAIL').any():
        raise ValueError('RUNTIME_LANES_INVALID:'+','.join(report.loc[report.Status.eq('FAIL'),'Check_ID']))
    lead_by_hub=lanes.set_index('Receiving_Hub').Total_Inbound_Lead_Time_Days.to_dict()
    start=pd.to_datetime(direct.demand.Forecast_Week).min()
    orders=[]
    for r in requirements.sort_values('Requirement_ID').itertuples():
        day=float((pd.Timestamp(r.Forecast_Week)-start).days)
        orders.append(dict(Supplier_Order_ID='MODEL_PO_'+identity(r.Requirement_ID),Requirement_ID=r.Requirement_ID,
            Lane_ID='MODEL_SUPPLIER_TO_'+r.Receiving_Hub,Quantity=r.Required_Qty,
            Order_Day=max(0.,day-lead_by_hub[r.Receiving_Hub])))
    coverage=requirements[['Requirement_ID']].assign(Opening_Coverage_Qty=0.)
    # P06 orders the full demand cohort even when modeled opening stock exists;
    # opening stock therefore remains an explicit extra supply buffer, not a
    # reason to subtract demand or silently alter the frozen policy.
    central_plan=central.demand.groupby(['Product_ID','Forecast_Week'],as_index=False).Regional_Forecast_Qty.sum().rename(columns={'Regional_Forecast_Qty':'Planned_Import_Qty'})
    central_plan['Demand_Day']=(pd.to_datetime(central_plan.Forecast_Week)-start).dt.days.astype(float)
    central_plan['Order_Day']=(central_plan.Demand_Day-60.).clip(lower=0.)
    central_plan['Demand_Day']=central_plan.Order_Day+60. # Existing scheduler's receipt timestamp.
    central_plan['Supplier_Order_ID']=central_plan.apply(lambda r:'MODEL_PO_'+hashlib.sha256(
        (str(r.Product_ID)+'|'+str(r.Forecast_Week)+'|'+format(float(r.Planned_Import_Qty),'.17g')).encode()).hexdigest(),axis=1)
    rules=pd.read_csv(adapter.root/'inputs/references/lead_times.csv',float_precision='round_trip')
    validated_customer_rules(rules)
    opening=direct.frames['inventory_policy'][['Product_ID','Hub_ID','Initial_Inventory','Initial_On_Order','Initial_Backorder']].copy()
    states=set(zip(opening.Product_ID,opening.Hub_ID))
    if not set(zip(requirements.Product_ID,requirements.Receiving_Hub)) <= states:
        raise ValueError('RUNTIME_OPENING_COVERAGE')
    tables.update(config=config,lanes=lanes,supplier_origins=origins,product_master=products,
        demand=central.demand.copy(deep=True),hub_region_map=mapping,serving_policy=policy,
        supplier_orders=pd.DataFrame(orders,columns=ORDER_COLUMNS),opening_inventory=opening,
        opening_coverage=coverage.reindex(columns=COVERAGE_COLUMNS),client_lead_time_rules=rules,
        central_supplier_plan=central_plan,
        execution_evidence=pd.DataFrame([dict(Plan_Evidence_Source='MODELED_P06_FORECAST_OFFSET_CLAMP_AT_START:'+direct.lineage['profile_id'],
            Opening_Evidence_Source='MODELED_P04_60_DAY_EXPOSURE:'+direct.lineage['profile_id'],
            Coverage_Evidence_Source='EXPLICIT_ZERO_COVERAGE_P06_FULL_DEMAND_SUPPLY',
            Approval_Scope_Reference='CAPSTONE_SCOPE_CLARIFICATION_2026_10_19',Method_Acceptance_Status='NOT_APPROVED')]))
    review['runtime_preparation']=dict(schema='SCENARIO_A_CAPSTONE_RUNTIME_V1',physical_packet_complete=True,
        official=False,execution_enabled=False,method_acceptance='NOT_APPROVED',
        supplier_identity='EXPLICIT_AGGREGATE_MODEL_NOT_OBSERVED',
        supplier_mode='IMPORT_ABSTRACTION_NOT_OBSERVED_FREIGHT_MODE',
        supplier_orders=len(orders),opening_states=len(opening),requirements=len(requirements),
        explicit_opening_coverage_quantity=0.,source_quantity=central.accounting['source_quantity'],
        modeled_demand_quantity=math.fsum(requirements.Required_Qty),
        supply_policy='P06_FULL_DEMAND_CLAMP_AT_START_PLUS_P04_OPENING_BUFFER_BOTH_NETWORKS',
        lanes_validation=report.to_dict('records'),fallback_allocations=int(trace.Serving_Assumption_ID.ne('').sum()),
        missing_cost_acceptance=True,missing_resource_acceptance=True,missing_scoring_acceptance=True)
    return tables, review


def export_conditional_inputs(adapter, destination, *, runtime=False):
    """Write a new immutable private table bundle; never overwrite source files."""
    destination = clean_path(destination)
    if destination.is_relative_to(Path(__file__).resolve().parents[2]) or destination.is_relative_to(adapter.root):
        raise ValueError('FINAL_STUDY_EXTERNAL_DESTINATION_REQUIRED')
    tables, review = capstone_runtime_inputs(adapter) if runtime else conditional_inputs(adapter)
    contents = {name+'.csv': frame.to_csv(index=False,float_format='%.17g').encode() for name,frame in tables.items()}
    contents['METHODOLOGICAL_DECISION.json'] = canonical(review)
    contents['NORMALIZATION_PROPOSAL.json'] = canonical(review['normalization_rule'])
    import hashlib
    manifest = dict(schema='SCENARIO_A_CONDITIONAL_INPUTS_V1',status='PROPOSED_INCOMPLETE_NOT_ACCEPTED',
                    files={name:hashlib.sha256(data).hexdigest() for name,data in contents.items()},
                    rows={name:len(frame) for name,frame in tables.items()},
                    physical_packet_prepared=runtime,
                    complete_for_execution=False,scenario_id='A_minus23_018',forecast_sha256=A_HASH)
    contents['MANIFEST.json'] = canonical(manifest)
    target = destination / identity(manifest)
    destination.mkdir(parents=True,exist_ok=True)
    if target.exists():
        if any(not (target/name).is_file() or (target/name).read_bytes()!=data for name,data in contents.items()):
            raise ValueError('CONDITIONAL_INPUT_IMMUTABILITY')
        return target
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        work = Path(temp)/'bundle'
        work.mkdir()
        for name,data in contents.items():
            (work/name).write_bytes(data)
            (work/name).chmod(0o444)
        os.rename(work,target)
    return target


def _validate_source(t):
    if (t.lineage['forecast_sha256'] != A_HASH
            or t.config['forecast']['package_id'] != A_PACKAGE
            or t.lineage['company_workload'] is not True
            or t.accounting['source_products'] != 758
            or t.accounting['source_records'] != 39416
            or not math.isclose(t.accounting['source_quantity'], A_TOTAL, abs_tol=1e-8, rel_tol=0)):
        raise ValueError('FINAL_STUDY_SCENARIO_A_IDENTITY')


def prepare(adapter, scope):
    """Validate both projections and preserve every source quantity, without a run."""
    if adapter.fixture:
        raise ValueError('FINAL_STUDY_REQUIRES_VERIFIED_SCENARIO_A_NOT_FIXTURE')
    pair = [adapter.load(network, scope) for network in NETWORKS]
    for t in pair:
        _validate_source(t)
    a, b = pair
    if (frame_hash(a.demand) != frame_hash(b.demand)
            or a.accounting != b.accounting
            or a.values['evaluation_horizon_days'] != b.values['evaluation_horizon_days']
            or set(a.products) != set(b.products)
            or a.products != b.products
            or a.cost_boundary != b.cost_boundary):
        raise ValueError('FINAL_STUDY_PAIR_MISMATCH')
    sensitivity = json.loads(ref(adapter.root, a.config['sensitivity']).read_text())
    sources = {}

    def collect(x):
        if isinstance(x, dict):
            if set(x) == {'path', 'sha256'}:
                p = ref(adapter.root, x)
                sources[str(p)] = x['sha256']
            else:
                for v in x.values():
                    collect(v)
        elif isinstance(x, list):
            for v in x:
                collect(v)

    for t in pair:
        collect(t.config)
        profile = adapter.root / (t.config['network'] + '_EXPERIMENT_PROFILE.json')
        sources[str(profile)] = sha(profile)
        for name, digest in t.config['forecast']['references'].items():
            p = adapter.root / 'inputs' / 'references' / (name + '.csv')
            if sha(p) != digest:
                raise ValueError('FINAL_STUDY_REFERENCE_CHANGED')
            sources[str(p)] = digest
    registry = adapter.root / 'PREPARATION_MANIFEST.json'
    sources[str(registry)] = sha(registry)
    # A source profile may cite B for traceability; it is never translated or run.
    return dict(
        schema='SCENARIO_A_FINAL_STUDY_PREPARATION_V1', scenario_id='A_minus23_018',
        forecast_package_id=A_PACKAGE, forecast_sha256=A_HASH, scope=scope,
        networks=NETWORKS, summaries=[t.summary() for t in pair],
        accounting=a.accounting, comparison_demand_sha256=frame_hash(a.demand),
        simulation_products=len(a.products), proposed_only=True,
        excluded_from_final_evaluation=['B_minus19'], official_selection_changed=False,
        execution_enabled=False, company_workload_executed=False,
        numerical_results=None, weighted_scores=None, final_recommendation=None,
        required_decisions=DECISIONS, normalization_status='NOT_CONFIGURED',
        sensitivity_design=sensitivity, sensitivity_executed=False,
        code_sha256=fingerprint(), environment=environment(), sources=sources)


def export_preparation(adapter, scope, destination):
    """Publish one content-addressed, read-only preparation file outside repositories.

    All quantities and source hashes are preserved; no source is edited or copied
    into Git. Exclusive linking prevents concurrent overwrite of an existing file.
    """
    destination = clean_path(destination)
    repository = Path(__file__).resolve().parents[2]
    if destination.is_relative_to(repository) or destination.is_relative_to(adapter.root):
        raise ValueError('FINAL_STUDY_EXTERNAL_DESTINATION_REQUIRED')
    study = prepare(adapter, scope)
    body = canonical(study)
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / (identity(study) + '.json')
    fd, temp = tempfile.mkstemp(dir=destination)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            if path.read_bytes() != body:
                raise ValueError('FINAL_STUDY_PREPARATION_CONFLICT')
    finally:
        os.unlink(temp)
    return path


def _stock_checks(t, engine, events, snapshot):
    requested = t.demand.groupby(['Product_ID', 'Region']).Regional_Forecast_Qty.sum()
    delivered = events[events.Event_Type.eq('DELIVERY_COMPLETED')].groupby(['Product_ID', 'Region']).Quantity.sum()
    expected, actual = requested.align(delivered, fill_value=0.)
    if (not all(math.isfinite(float(x)) and x >= 0 for x in actual)
            or (expected - actual).abs().gt(1e-8).any()):
        raise ValueError('FINAL_STUDY_DEMAND_COHORT')
    received = events[events.Event_Type.eq('REPLENISHMENT_RECEIPT')].groupby(['Product_ID', 'Hub_ID']).Quantity.sum()
    issued = events[events.Event_Type.isin(['FULFILLMENT', 'BACKORDER_FULFILLMENT'])].groupby(['Product_ID', 'Hub_ID']).Quantity.sum()
    opening = t.frames['inventory_policy'].set_index(['Product_ID', 'Hub_ID']).Initial_Inventory
    if (snapshot.duplicated(['Product_ID', 'Hub_ID']).any()
            or set(zip(snapshot.Product_ID, snapshot.Hub_ID)) != set(opening.index)
            or not events.Simulation_Day.is_monotonic_increasing
            or len(engine._orders) != len(engine.direct_plan)
            or len(engine._receipts) != len(engine.direct_plan)):
        raise ValueError('FINAL_STUDY_STOCK_OR_SHIPMENT_COHORT')
    for x in snapshot.to_dict('records'):
        key = (x['Product_ID'], x['Hub_ID'])
        values = [x[k] for k in ['Final_On_Hand', 'Final_On_Order', 'Final_Backorders']]
        if (any(not math.isfinite(float(v)) or v < 0 for v in values)
                or abs(opening[key] + received.get(key, 0) - issued.get(key, 0) - x['Final_On_Hand']) > 1e-8
                or x['Final_On_Order'] > 1e-8 or x['Final_Backorders'] > 1e-8):
            raise ValueError('FINAL_STUDY_STOCK_BALANCE')


def execute_approved_pair(repo, request):
    """Detached numerical result only after existing approvals and explicit enablement.

    No CLI/API turns enablement on. No database/result/official publication occurs.
    The returned modeled costs do not impersonate accepted PROSPECTIVE_COST_V1
    contracts or strict operational TLC; existing DSS validation remains required.
    """
    checked, pair = runtime_projection(repo, request)
    if len(pair) != 2 or [t.config['network'] for t in pair] != NETWORKS:
        raise ValueError('FINAL_STUDY_NETWORK_PAIR')
    for t in pair:
        _validate_source(t)
    if (frame_hash(pair[0].demand) != frame_hash(pair[1].demand)
            or pair[0].accounting != pair[1].accounting
            or pair[0].products != pair[1].products
            or pair[0].cost_boundary != pair[1].cost_boundary
            or pair[0].values['evaluation_horizon_days'] != pair[1].values['evaluation_horizon_days']):
        raise ValueError('FINAL_STUDY_PAIR_MISMATCH')
    plan = repo.get('governed_handoff_plan', request['plan_id'])
    results = []
    for t in pair:
        # Recheck evidence/expiry immediately before each constructor.
        validate_binding(repo, request)
        engine = PairedExperimentEngine(scenario=t.config['network'], whatif_values=t.values,
                                       demand=t.demand, random_seed=plan['seed'], **t.frames)
        events, snapshot = engine.run()
        _stock_checks(t, engine, events, snapshot)
        metrics = compute(events, snapshot, t, cost_boundary_approved=checked['complete_tlc_claim'])
        for kpi in metrics['kpis']:
            kpi['evidence_origin'] = 'APPROVED_MODELED_SCENARIO_NOT_OBSERVED_COMPANY_OUTCOME'
        records = lambda f: json.loads(f.to_json(orient='records', date_format='iso', double_precision=15))
        results.append(dict(network=t.config['network'], profile_id=t.lineage['profile_id'],
                            events=records(events), inventory=records(snapshot), **metrics))
    validate_binding(repo, request)  # Stale/expired evidence cannot produce a result.
    return dict(schema='SCENARIO_A_APPROVED_PAIRED_RESULT_V1', scenario_id='A_minus23_018',
                forecast_package_id=A_PACKAGE, forecast_sha256=A_HASH, plan_id=request['plan_id'],
                permit_id=request['permit_id'], company_workload_executed=True, official=False,
                accounting=pair[0].accounting, seed=plan['seed'], networks=results,
                final_recommendation=None, dss_publication=False,
                limitation='Detached modeled result; accepted cost contract and approved scoring required by existing Final Recommendation.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--scope', choices=['COSTED476', 'FLOW549'], required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--conditional', action='store_true',help='Prepare nine proposed V1 cost tables; never execute or accept them.')
    parser.add_argument('--runtime', action='store_true',help='Include derived unapproved capstone physical inputs; does not execute.')
    args = parser.parse_args()
    if args.runtime and not args.conditional:
        parser.error('--runtime requires --conditional.')
    if args.conditional and args.scope!='COSTED476':
        parser.error('Conditional costs require COSTED476.')
    print(export_conditional_inputs(Adapter(args.package),args.destination,runtime=args.runtime) if args.conditional else export_preparation(Adapter(args.package), args.scope, args.destination))


if __name__ == '__main__':
    main()
