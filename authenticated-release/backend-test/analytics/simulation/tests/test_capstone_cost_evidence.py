"""Synthetic Stage 2 traces and acceptances only; never client evidence."""
from copy import deepcopy
import math

import pandas as pd
import pytest

from services.capstone_cost_evidence import (
    inventory_quantity_days, reconcile_manifest, validate_cached_catalog,
    validate_pair_record, resource_identity_blockers, evaluate_cached_financials,
    tolerance_adjusted_stockout_rate, CENTRAL, DIRECT, SCENARIOS,
)
from services.prospective_costing import CostInputError, cost_event_catalog
from services.capstone_results import validated_resources
from tools.medtek_tlc_decision import normalization_proposal
from analytics.simulation.scoring_rules import WEIGHTS


def edge(day, typ, before, after, qty, product='TEST_PRODUCT', hub='MANILA', **extra):
    return dict(Simulation_Day=day, Event_Type=typ, Product_ID=product, Hub_ID=hub,
        Inventory_Before=before, Inventory_After=after, Quantity=qty,
        Fulfilled_Qty=qty, **extra)


def fixture():
    # Deliberately reverse same-day display order. Day-364 movements have no
    # holding duration; day-400 customer releases still reconcile terminal stock.
    events = pd.DataFrame([
        edge(0., 'FULFILLMENT', 10., 8., 2.),
        edge(100., 'FULFILLMENT', 13., 10., 3.),
        edge(100., 'REPLENISHMENT_RECEIPT', 8., 13., 5.),
        edge(364., 'REPLENISHMENT_RECEIPT', 10., 12., 2.),
        edge(400., 'FULFILLMENT', 12., 11., 1.),
    ])
    opening = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Initial_Inventory=10.)])
    inventory = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Final_On_Hand=11.,
        Availability_Tracked_Days=364., Inventory_Quantity_Day_Area=3440., Average_On_Hand=3440./364.)])
    return events, opening, inventory


def test_independent_area_uses_logged_transitions_and_exact_fixed_boundary():
    result = inventory_quantity_days(*fixture())
    assert result.iloc[0].Inventory_Quantity_Day_Area == 3440.
    assert result.iloc[0].Final_On_Hand == 11.
    assert result.iloc[0].Status == 'RECONCILED_FROM_PHYSICAL_TRANSITIONS'


@pytest.mark.parametrize('kind', ['quantity', 'transition', 'area', 'horizon', 'scope'])
def test_material_exposure_corruption_fails(kind):
    events, opening, inventory = fixture()
    if kind == 'quantity': events.loc[0, 'Fulfilled_Qty'] += .001
    if kind == 'transition': events.loc[1, 'Inventory_Before'] += .001
    if kind == 'area': inventory.loc[0, 'Inventory_Quantity_Day_Area'] += 1.
    if kind == 'horizon': inventory.loc[0, 'Availability_Tracked_Days'] = 365.
    if kind == 'scope': opening.loc[0, 'Hub_ID'] = 'UNKNOWN_TEST_HUB'
    with pytest.raises(CostInputError): inventory_quantity_days(events, opening, inventory)


@pytest.mark.parametrize('initial', [0., 5e-15])
def test_zero_and_positive_tiny_exposure_are_not_conflated(initial):
    opening = pd.DataFrame([dict(Product_ID='P_TEST', Hub_ID='MANILA', Initial_Inventory=initial)])
    inventory = pd.DataFrame([dict(Product_ID='P_TEST', Hub_ID='MANILA', Final_On_Hand=initial,
        Availability_Tracked_Days=364., Inventory_Quantity_Day_Area=initial*364., Average_On_Hand=initial)])
    result = inventory_quantity_days(pd.DataFrame(columns=['Event_Type']), opening, inventory)
    assert result.iloc[0].Inventory_Quantity_Day_Area == initial * 364.
    if initial: assert result.iloc[0].Inventory_Quantity_Day_Area > 0


def movement_catalog():
    return pd.DataFrame([
        dict(Event_Key='TEST_TRANSFER', Component='STOCK_TRANSFER', Product_ID='P_TEST',
            Origin='MANILA', Destination='CEBU', Quantity=4., Release_Or_Order_Day=0., Receipt_Day=1.),
        dict(Event_Key='TEST_DELIVERY_A', Component='CUSTOMER_DELIVERY', Product_ID='P_TEST',
            Origin='CEBU', Destination='TEST_REGION', Quantity=1., Release_Or_Order_Day=363., Receipt_Day=365.),
        dict(Event_Key='TEST_DELIVERY_B', Component='CUSTOMER_DELIVERY', Product_ID='P_TEST',
            Origin='CEBU', Destination='TEST_REGION', Quantity=3., Release_Or_Order_Day=365., Receipt_Day=366.),
    ])


def manifest():
    catalog = movement_catalog()
    shipments = catalog.drop(columns=['Event_Key','Product_ID','Quantity']).assign(Shipment_ID=['S1','S2','S3'])
    lines = pd.DataFrame([dict(Shipment_ID=f'S{i+1}', Event_Key=r.Event_Key, Quantity=r.Quantity)
                          for i,r in enumerate(catalog.itertuples())])
    return catalog, shipments, lines


def test_multileg_partial_deliveries_keep_distinct_physical_events():
    result = reconcile_manifest(*manifest())
    assert result['Shipment_Count'] == result['Event_Count'] == 3
    assert result['Quantity'] == 8.  # Four units across two actual transport legs.
    assert result['Acceptance'] == 'REQUIRES_SEPARATE_COST_CONTRACT_VALIDATION'


@pytest.mark.parametrize('kind', ['double_count', 'missing', 'material', 'unknown', 'period', 'leg'])
def test_manifest_malicious_or_incomplete_lines_fail(kind):
    catalog, shipments, lines = manifest()
    if kind == 'double_count': lines = pd.concat([lines, lines.iloc[[0]]], ignore_index=True)
    if kind == 'missing': lines = lines.iloc[:-1]
    if kind == 'material': lines.loc[0, 'Quantity'] += .001
    if kind == 'unknown': lines.loc[0, 'Event_Key'] = 'UNKNOWN_TEST_EVENT'
    if kind == 'period': shipments.loc[1, 'Release_Or_Order_Day'] = 364.
    if kind == 'leg': shipments.loc[0, 'Component'] = 'CUSTOMER_DELIVERY'
    with pytest.raises(CostInputError): reconcile_manifest(catalog, shipments, lines)


def test_split_event_between_two_shipments_conserves_exact_quantity():
    catalog, shipments, lines = manifest()
    shipments = pd.concat([shipments, shipments.iloc[[0]].assign(Shipment_ID='S4')], ignore_index=True)
    lines.loc[0, 'Quantity'] = 1.
    lines = pd.concat([lines, pd.DataFrame([dict(Shipment_ID='S4', Event_Key='TEST_TRANSFER', Quantity=3.)])])
    assert reconcile_manifest(catalog, shipments, lines)['Shipment_Count'] == 4


def test_resource_identity_rejects_double_claimed_shared_capacity():
    rows = pd.DataFrame([dict(Resource_ID='SHARED_TEST_WORKER', Hub_ID=hub) for hub in ['MANILA','CEBU']])
    assert resource_identity_blockers(rows) == ['RESOURCE_IDENTITY_ALLOCATION_REQUIRED']
    rows['Resource_Identity_Basis'] = 'DISTINCT_HUB_LOCAL_RESOURCES'
    rows['Resource_Allocation_Reference'] = 'TEST_ONLY_EXPLICIT_DISTINCT_POOLS'
    assert resource_identity_blockers(rows) == []
    rows['Shared_Resource_ID'] = 'TEST_SINGLE_VEHICLE'
    assert resource_identity_blockers(rows) == ['SHARED_RESOURCE_CAPACITY_DOUBLE_COUNT_RISK']


def test_normalization_is_common_proposed_fixed_and_keeps_seven_weights():
    proposal = normalization_proposal()
    assert proposal['status'] == 'PROPOSED'
    assert {r['kpi_code']:r['weight'] for r in proposal['items']} == WEIGHTS
    assert all(r['normalization_status'] == 'PROPOSED' for r in proposal['items'])
    util = next(r for r in proposal['items'] if r['kpi_code']=='RESOURCE_UTILIZATION')
    assert util['direction'] == 'TARGET_RANGE'
    assert util['normalization_parameters']['target_lower'] is None
    assert util['normalization_parameters']['target_upper'] is None


def test_catalog_cache_tampering_cannot_preserve_original_event_identity():
    events = pd.DataFrame([dict(Event_Type='DELIVERY_COMPLETED', Hub_ID='CEBU', Region='TEST_REGION',
        Product_ID='P_TEST', Release_Day=363., Simulation_Day=365., Quantity=4., Transport_Mode='LAND')])
    catalog = pd.DataFrame(cost_event_catalog(events))
    assert len(validate_cached_catalog(events, catalog)) == 1
    events.loc[0, 'Quantity'] += .001
    with pytest.raises(CostInputError): validate_cached_catalog(events, catalog)


@pytest.fixture(scope='module')
def costing_fixture():
    from analytics.simulation.tests.test_prospective_costing import ProspectiveCostingTests
    ProspectiveCostingTests.setUpClass()
    return ProspectiveCostingTests


def test_cached_ready_path_reuses_complete_contract_without_simulator_rerun(costing_fixture):
    from unittest.mock import patch
    from analytics.simulation.engine import MedTekSimulation
    fixture = costing_fixture(); fixture.setUp()
    fixture.tables['resource_summary']['Resource_Identity_Basis'] = 'DISTINCT_HUB_LOCAL_RESOURCES'
    fixture.tables['resource_summary']['Resource_Allocation_Reference'] = 'TEST_ONLY_NOT_CLIENT'
    fixture.bind_costs(); fixture.bind_pair()
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    with patch.object(MedTekSimulation, 'run', side_effect=AssertionError('CACHED_COST_PHASE_MUST_NOT_RUN_SIMULATION')):
        result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    assert result['Cost_Comparison']['Status'] == 'CONDITIONAL_PAIRED_COSTS_READY'
    assert result['Conditional_Weighted_Evaluation']['evaluation_status'] == 'READY'
    assert result['Decision_Evidence']['Conditional_Preference']['Status'] == 'CONDITIONAL_SCENARIO_PREFERENCE'
    assert result['Strict_Operational_TLC_Status'] == result['Final_Operating_Recommendation_Status'] == 'NOT_READY'


def test_cached_missing_costs_resources_and_acceptance_never_produces_winner(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    for name in list(fixture.tables):
        if name.startswith('prospective_') or name in ['resource_summary','decision_acceptance']:
            fixture.tables.pop(name)
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    assert result['Cost_Comparison']['Centralized_Full_TLC'] is None
    assert result['Cost_Comparison']['Proposed_Decentralized_Full_TLC'] is None
    assert result['Cost_Comparison']['Incremental_Decentralized_Minus_Centralized_PHP'] is None
    assert result['Conditional_Weighted_Evaluation']['score_difference'] is None
    assert result['Decision_Evidence']['Conditional_Preference']['Preferred_Scenario'] is None


def test_zero_explicit_facility_expense_is_valid_but_missing_is_not(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    expenses = fixture.tables['prospective_expenses']
    expenses.loc[expenses.Component.eq('FACILITY_WAREHOUSE'), 'Value'] = 0.
    fixture.bind_costs(); fixture.bind_pair()
    result = fixture.calculate()
    assert result['Conditional_TLC_Status'] == 'CONDITIONAL_SCENARIO_COST_READY'
    assert result['Conditional_Cost_Components']['FACILITY_WAREHOUSE'] == 0.
    fixture.tables['prospective_expenses'] = expenses[expenses.Component.ne('FACILITY_WAREHOUSE')]
    fixture.bind_costs(); fixture.bind_pair()
    result = fixture.calculate()
    assert result['Conditional_TLC_Status'] == 'NOT_READY'
    assert result['Conditional_Total_Logistics_Cost'] is None


def test_facility_sensitivity_uses_only_accepted_input_bound_complete_cost_equation():
    from services.capstone_decision import sensitivity_support
    binding = dict(Central_Inputs_SHA256='test_c', Direct_Inputs_SHA256='test_d')
    row = dict(Dimension='FACILITY_COST', Range_Min=0., Range_Max=100., Delta_Intercept_PHP=-10.,
        Delta_Slope_PHP_Per_Unit=.5, Parameter_Unit='TEST_PHP_PER_DAY', Evidence_Source='TEST_ONLY',
        Acceptance_Reference='TEST_ONLY', Status='ACCEPTED_FOR_SCENARIO_ANALYSIS',
        Cost_Boundary='COMPLETE_PAIRED_LOGISTICS_COSTS', **binding)
    result = next(r for r in sensitivity_support([row], 'ALIGNED_FOR_ISOLATED_EVALUATION', binding)
                  if r['Dimension']=='FACILITY_COST')
    assert result['Status'] == 'SUPPORTED_ANALYTIC_COST_RANGE'
    assert result['Switching_Threshold'] == 20.
    assert result['Overall_Recommendation_Status'] == 'NOT_READY'
    row['Direct_Inputs_SHA256'] = 'STALE_TEST_BINDING'
    blocked = next(r for r in sensitivity_support([row], 'ALIGNED_FOR_ISOLATED_EVALUATION', binding)
                   if r['Dimension']=='FACILITY_COST')
    assert blocked['Status'] == 'NOT_READY'
    assert blocked['Switching_Threshold'] is None


def test_multileg_inventory_area_does_not_decrement_again_at_delivery():
    events = pd.DataFrame([
        edge(0., 'STOCK_TRANSFER_DISPATCH', 10., 6., 4., product='P_TEST'),
        edge(1., 'STOCK_TRANSFER_RECEIPT', 0., 4., 4., product='P_TEST', hub='CEBU'),
        edge(2., 'FULFILLMENT', 4., 0., 4., product='P_TEST', hub='CEBU'),
        edge(3., 'DELIVERY_COMPLETED', 0., 0., 4., product='P_TEST', hub='CEBU'),
    ])
    opening = pd.DataFrame([dict(Product_ID='P_TEST', Hub_ID=h, Initial_Inventory=q)
                            for h,q in [('MANILA',10.),('CEBU',0.)]])
    inventory = pd.DataFrame([dict(Product_ID='P_TEST', Hub_ID=h, Final_On_Hand=q,
        Availability_Tracked_Days=364., Inventory_Quantity_Day_Area=a, Average_On_Hand=a/364.)
        for h,q,a in [('MANILA',6.,2184.),('CEBU',0.,4.)]])
    result = inventory_quantity_days(events, opening, inventory).set_index('Hub_ID')
    assert result.loc['CEBU', 'Inventory_Quantity_Day_Area'] == 4.
    assert result.loc['MANILA', 'Inventory_Quantity_Day_Area'] == 2184.


def test_unsuccessful_or_edited_cached_pair_cannot_supply_cost_readiness():
    summary = dict(comparison_status='NOT_READY')
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION')
    with pytest.raises(CostInputError, match='CACHE_PAIR_NOT_ALIGNED'):
        validate_pair_record(summary, baseline)
    summary['comparison_status'] = 'ALIGNED_FOR_ISOLATED_EVALUATION'
    baseline['Comparison_Checks'] = [dict(Status='FAIL')]
    with pytest.raises(CostInputError, match='CACHE_COMPARISON_CHECK_FAILED'):
        validate_pair_record(summary, baseline)


def test_incomplete_supplied_manifest_returns_blocked_amounts_instead_of_a_winner(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    fixture.tables['prospective_shipment_lines'].loc[0, 'Quantity'] += .001
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    assert result['Cost_Comparison']['Status'] == 'NOT_READY'
    assert result['Cost_Comparison']['Centralized_Full_TLC'] is None
    assert any(result['Manifest_Blockers'].values())
    assert result['Decision_Evidence']['Conditional_Preference']['Preferred_Scenario'] is None


def test_exports_keep_owner_edits_and_distinguish_real_ready_resource_inputs(costing_fixture, tmp_path):
    import zipfile
    from tools.medtek_tlc_decision import export_readiness
    fixture = costing_fixture(); fixture.setUp()
    fixture.tables['resource_summary']['Resource_Identity_Basis'] = 'DISTINCT_HUB_LOCAL_RESOURCES'
    fixture.tables['resource_summary']['Resource_Allocation_Reference'] = 'TEST_ONLY'
    fixture.bind_costs(); fixture.bind_pair()
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    refs = tmp_path / 'test_only_references.zip'
    with zipfile.ZipFile(refs, 'w') as z:
        for name, data in {
            'SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv': 'Product_ID\nP_TEST\n',
            'SIM_PRODUCT_MASTER.csv': 'Product_ID,UOM\nP_TEST,TEST_UNIT\n',
            'SIM_OPERATING_COST_REFERENCE.csv': 'Hub_ID\nMANILA\nCEBU\n',
            'SIM_2GO_RATE_REFERENCE.csv': 'Rate_Card\nTEST_CARD\n',
            'SIM_INBOUND_COST_REFERENCE.csv': 'Reference_Level\nTEST_ONLY\n',
        }.items(): z.writestr(name, data)
    output = tmp_path / 'output'; output.mkdir()
    catalogues = {s:pd.DataFrame(cost_event_catalog(v[0])) for s,v in fixture.captured.items()}
    lock = dict(Files_SHA256={'TEST_TRACE':'TEST_ONLY'})
    args = (output, tmp_path, refs, fixture.tables, catalogues, fixture.captured, result, lock)
    export_readiness(*args)
    coverage = pd.read_csv(output / 'resource_coverage.csv')
    assert coverage.Status.eq('VALIDATED_SUPPLIED_RESOURCE_SUMMARY').all()
    assert coverage.Busy_Time.eq(80.).all()
    assert coverage.Available_Time.eq(100.).all()
    requests = pd.read_csv(output / 'valuation_acceptance_request.csv')
    assert requests.Acceptance_Status.isna().all()
    assert requests.Supported_Unit_Value_PHP.isna().all()
    sentinel = output / 'input_templates/prospective_cost_acceptance.csv'
    sentinel.write_text('TEST_OWNER_EDITS_MUST_SURVIVE\n')
    export_readiness(*args)
    assert sentinel.read_text() == 'TEST_OWNER_EDITS_MUST_SURVIVE\n'


def test_exact_manifest_gate_survives_rebinding_and_withholds_precomputed_components(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    lines = fixture.tables['prospective_shipment_lines']
    lines.loc[0, 'Quantity'] = math.nextafter(float(lines.loc[0, 'Quantity']), math.inf)
    fixture.bind_costs(); fixture.bind_pair()
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    scenario = lines.iloc[0].Scenario
    assert 'MANIFEST_EXACT_QUANTITY_RECONCILIATION' in result['Manifest_Blockers'][scenario]
    cost = result['Scenario_Costs'][scenario][0]
    assert cost['Conditional_Total_Logistics_Cost'] is None
    assert cost['Conditional_Cost_Detail'] == []
    assert cost.get('Conditional_Cost_Components', {}) == {}


def test_accepted_hourly_payroll_cannot_double_count_ambiguous_shared_capacity(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    expenses = fixture.tables['prospective_expenses']
    hourly = expenses.Component.eq('LOGISTICS_LABOUR')
    expenses.loc[hourly, 'Unit'] = 'PHP_PER_HOUR'
    expenses.loc[hourly, 'Quantity'] = 100.
    expenses['Resource_ID'] = 'TEST_WORKER'
    fixture.bind_costs(); fixture.bind_pair()
    assert fixture.calculate()['Conditional_TLC_Status'] == 'CONDITIONAL_SCENARIO_COST_READY'
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline)
    assert result['Cost_Comparison']['Status'] == 'NOT_READY'
    blocked = result['Scenario_Costs'][DIRECT][0]
    assert 'HOURLY_LABOUR_SHARED_RESOURCE_ALLOCATION_REQUIRED' in blocked['Conditional_Cost_Blockers']
    assert blocked['Conditional_Total_Logistics_Cost'] is None


def test_tiny_positive_movement_is_retained_in_independent_flow_ledger():
    events = pd.DataFrame([edge(0., 'FULFILLMENT', 1e20, 1e20, 5e-10)])
    opening = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Initial_Inventory=1e20)])
    inventory = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Final_On_Hand=1e20,
        Availability_Tracked_Days=364., Inventory_Quantity_Day_Area=364e20, Average_On_Hand=1e20)])
    result = inventory_quantity_days(events, opening, inventory)
    assert result.iloc[0].Physical_Net_Movement_Qty == -5e-10
    assert result.iloc[0].Ledger_Stock_Residual_Qty == -5e-10
    assert result.iloc[0].Inventory_Quantity_Day_Area == 364e20


def test_exposure_audit_retains_resolution_limited_positive_event_as_diagnostic():
    from services.capstone_cost_evidence import audit_inventory_exposure
    events = pd.DataFrame([edge(0., 'FULFILLMENT', 1e20, 1e20, 5e-10)])
    opening = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Initial_Inventory=1e20)])
    inventory = pd.DataFrame([dict(Product_ID='TEST_PRODUCT', Hub_ID='MANILA', Final_On_Hand=1e20,
        Availability_Tracked_Days=364., Inventory_Quantity_Day_Area=364e20, Average_On_Hand=1e20)])
    exposure, limits, check = audit_inventory_exposure(events, opening, inventory)
    assert check['Status'] == 'PASS'
    assert check['Blockers'] == []
    assert check['Diagnostics'] == ['FLOAT_BALANCE_RESOLUTION_EVENT_QUANTITIES_RETAINED']
    assert check['Resolution_Limited_Events'] == 1
    assert limits.iloc[0].Physical_Movement_Qty == 5e-10
    assert exposure.iloc[0].Physical_Net_Movement_Qty == -5e-10
    assert exposure.iloc[0].Recorded_Quantity_Days == 364e20


def test_exposure_audit_passes_checked_transitions_without_changing_inputs():
    from services.capstone_cost_evidence import audit_inventory_exposure
    events, opening, inventory = fixture()
    before = events.copy(deep=True)
    exposure, limits, check = audit_inventory_exposure(events, opening, inventory)
    assert check['Status'] == 'PASS' and limits.empty
    assert exposure.iloc[0].Inventory_Quantity_Day_Area == 3440.
    pd.testing.assert_frame_equal(events, before)


def test_complete_financial_acceptance_cannot_bypass_failed_cost_exposure_audit(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    fixture.tables['resource_summary']['Resource_Identity_Basis'] = 'DISTINCT_HUB_LOCAL_RESOURCES'
    fixture.tables['resource_summary']['Resource_Allocation_Reference'] = 'TEST_ONLY'
    fixture.bind_costs(); fixture.bind_pair()
    baseline = dict(Comparison_Status='ALIGNED_FOR_ISOLATED_EVALUATION', Decision_Evidence=dict(
        Input_Fingerprints=fixture.engine_binding, Applied_Assumptions=dict(Actual_Execution_Sources={})))
    result = evaluate_cached_financials(fixture.tables, fixture.captured, baseline,
        exposure_blockers={DIRECT: ['EXPOSURE_QUANTITY_DAY_MISMATCH']})
    assert result['Cost_Comparison']['Status'] == 'NOT_READY'
    assert result['Scenario_Costs'][DIRECT][0]['Conditional_Total_Logistics_Cost'] is None
    assert result['Decision_Evidence']['Conditional_Preference']['Preferred_Scenario'] is None


def test_shipment_count_uses_only_complete_accepted_manifests_not_event_counts():
    from tools.medtek_tlc_decision import accepted_manifest_counts
    rows = [dict(Scenario=CENTRAL, Component='CUSTOMER_DELIVERY', Event_Count=3,
                 Candidate_Lots=3, Billable_Shipment_Count=None, Status='NOT_ACCEPTED')]
    tables = dict(prospective_shipments=pd.DataFrame([dict(Scenario=CENTRAL,
        Component='CUSTOMER_DELIVERY', Shipment_ID='TEST_CONSOLIDATED_SHIPMENT')]))
    financial = dict(Scenario_Costs={CENTRAL:[dict(Conditional_TLC_Status='NOT_READY')]})
    assert accepted_manifest_counts(rows, tables, financial)[0]['Billable_Shipment_Count'] is None
    financial['Scenario_Costs'][CENTRAL][0]['Conditional_TLC_Status'] = 'CONDITIONAL_SCENARIO_COST_READY'
    assert accepted_manifest_counts(rows, tables, financial)[0]['Billable_Shipment_Count'] == 1
    assert rows[0]['Billable_Shipment_Count'] is None


def test_tolerance_adjusted_stockout_rate_uses_logical_order_percentage():
    events = pd.DataFrame([
        dict(Event_Type='DEMAND_ARRIVAL', Order_ID='A', Requested_Qty=10.),
        dict(Event_Type='FULFILLMENT', Order_ID='A', Fulfilled_Qty=10. - 5e-10),
        dict(Event_Type='DEMAND_ARRIVAL', Order_ID='B', Requested_Qty=10.),
        dict(Event_Type='FULFILLMENT', Order_ID='B', Fulfilled_Qty=10. - 2e-9),
        dict(Event_Type='DEMAND_ARRIVAL', Order_ID='C', Requested_Qty=5.),
        dict(Event_Type='FULFILLMENT', Order_ID='C', Fulfilled_Qty=5.),
        dict(Event_Type='STOCKOUT', Order_ID='A'),
        dict(Event_Type='STOCKOUT', Order_ID='B'),
    ])
    result = tolerance_adjusted_stockout_rate(events)
    assert result['Logical_Order_Denominator'] == 3
    assert result['Stockout_Logical_Count_Tolerance_Adjusted'] == 1
    assert result['Stockout_Event_Rate_Percent'] == pytest.approx(100 / 3)
    assert result['Raw_Stockout_Event_Count'] == 2


def test_user_directed_resource_capacity_requires_exact_research_reference(costing_fixture):
    fixture = costing_fixture(); fixture.setUp()
    tables = fixture.tables
    scenario = CENTRAL
    rows = tables['resource_summary'].Scenario.eq(scenario)
    reference = 'USER_TASK_DIRECTIVE_SHA256:' + 'a' * 64
    tables['resource_summary'].loc[rows, 'Approval_Status'] = 'USER_AUTHORIZED_RESEARCH_ONLY'
    tables['resource_summary'].loc[rows, 'Approval_Reference'] = reference
    tables['resource_summary'].loc[rows, 'Evidence_Source'] = 'USER_DIRECTED_RESEARCH_CAPACITY_ASSUMPTION'
    demand = tables['demand']
    hubs = fixture.captured[scenario][1].Hub_ID.unique()
    accepted, blockers = validated_resources(tables, scenario, demand, 364., receiving_hubs=hubs,
        research_authorization_reference=reference)
    assert blockers == [] and accepted is not None
    strict, blockers = validated_resources(tables, scenario, demand, 364., receiving_hubs=hubs)
    assert strict is None and blockers == ['RESOURCE_APPROVAL_OR_WORKLOAD_BINDING_REQUIRED']
    rejected, blockers = validated_resources(tables, scenario, demand, 364., receiving_hubs=hubs,
        research_authorization_reference='USER_TASK_DIRECTIVE_SHA256:' + 'b' * 64)
    assert rejected is None and blockers == ['RESOURCE_APPROVAL_OR_WORKLOAD_BINDING_REQUIRED']
