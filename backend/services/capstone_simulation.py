"""DSS integration for the established capstone alternative, in memory only.

Readiness reads frozen simulation inputs. Evaluation requires explicit supplier
lanes/plans/opening inputs, writes nothing and cannot register production runs.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from analytics.simulation.capstone_scenario import (
    SCOPE_REFERENCE, SERVING_ASSUMPTION, build_served_requirements, SERVICE_LANE_COLUMNS,
)
from analytics.simulation.direct_supplier_hub_engine import TRUE, ORDER_COLUMNS, _require, _schema
from analytics.simulation.direct_supplier_hub_fulfillment import DirectSupplierHubFulfillment
from analytics.simulation.direct_supplier_hub_methodology import CLIENT_RANGES, validated_customer_rules
from analytics.simulation.engine import MedTekSimulation, CUSTOMER_DELIVERY_MODE_BASIS, QTY_EPS

INPUTS = Path(__file__).resolve().parents[1] / 'data' / 'outputs' / 'simulation_inputs'


def documented_customer_inputs(requirements, client_rules):
    """Reuse existing fulfillment definitions and client delivery ranges, visibly.

    MODEL_DESIGN geography remains labelled as such; this creates no approver.
    Replenishment timing, opening stock and supplier allocations are not inferred.
    """
    validated_customer_rules(client_rules)
    source = 'analytics/simulation/engine.py:existing_customer_fulfillment'
    policy = pd.DataFrame([dict(Allow_Partial_Fulfillment=True, Backorder_Policy='FIFO',
        Inventory_Allocation_Policy='SHARED_PRODUCT_HUB_FIFO', Opening_Coverage_Policy='PLANNING_ONLY',
        Missing_Eligibility_Policy='BLOCK', Emergency_Transfer_Policy='DISABLED',
        Same_Day_Event_Priority='RECEIPTS_BEFORE_DEMAND', Evidence_Source=source,
        Approval_Status='DOCUMENTED_POLICY_REUSE', Approval_Reference=SCOPE_REFERENCE, Approved_By='',
        Customer_Mode_Proxy_Approval_Reference=CUSTOMER_DELIVERY_MODE_BASIS)])
    routes = []
    for row in requirements[['Product_ID', 'Region', 'Receiving_Hub']].drop_duplicates().itertuples():
        mode, basis = MedTekSimulation._customer_delivery_mode(None, fulfillment_hub=row.Receiving_Hub, region=row.Region)
        routes.append(dict(Product_ID=row.Product_ID, Region=row.Region, Hub_ID=row.Receiving_Hub,
            Transport_Mode=mode, Evidence_Source=basis, Approval_Status='DOCUMENTED_POLICY_REUSE',
            Approval_Reference=SCOPE_REFERENCE, Approved_By=''))
    return policy, pd.DataFrame(routes)


def capstone_readiness(input_directory=INPUTS):
    """Read-only preparation; never forecast or operationally simulate data."""
    directory = Path(input_directory)
    files = ['SIM_DEMAND_INPUT.csv', 'SIM_HUB_REGION_MAP.csv', 'SIM_INVENTORY_POLICY.csv', 'SIM_ASSUMPTION_REGISTER.csv']
    missing = [name for name in files if not (directory / name).is_file()]
    base = dict(Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Scope_Reference=SCOPE_REFERENCE, Serving_Assumption=SERVING_ASSUMPTION,
        Production_Runner_Registered=False, TLC_Status='NOT_READY',
        Resource_Utilization_Status='NOT_READY', Final_Recommendation_Status='NOT_READY')
    if missing:
        return dict(base, Preparation_Status='INPUTS_REQUIRED', Missing_Files=missing)
    try:
        demand, mapping, policy, assumptions = [pd.read_csv(directory / name, dtype=str, keep_default_na=False) for name in files]
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeError):
        _require(False, 'CAPSTONE_INPUT_FORMAT', 'Readiness requires valid nonempty CSV input tables.')
    _schema(demand, ('Simulation_Eligible_Flag',), 'CAPSTONE_DEMAND')
    _schema(assumptions, ('Parameter',), 'CAPSTONE_ASSUMPTIONS')
    eligible = demand[demand.Simulation_Eligible_Flag.str.upper().isin(TRUE)].copy()
    requirements, trace = build_served_requirements(eligible, mapping, policy)
    original = math.fsum(eligible.Regional_Forecast_Qty.astype(float))
    served = math.fsum(requirements.Required_Qty)
    _require(math.isclose(original, served, rel_tol=1e-12, abs_tol=0.), 'CAPSTONE_CONSERVATION', 'Preparation must preserve demand.')
    reference = assumptions[assumptions.Parameter.eq('Supplier_to_Satellite_Lead_Time_Days')]
    return dict(base, Preparation_Status='PREPARED_SERVICE_INPUTS_REQUIRED', Eligible_Demand_Records=len(eligible),
        Original_Allocations=len(trace), Served_Requirements=len(requirements), Total_Quantity=served,
        Manila_Served_Original_Allocations=int(trace.Serving_Assumption_ID.ne('').sum()),
        Reused_Fallback_Product_Hub_Pairs=len(trace[trace.Serving_Assumption_ID.ne('')][['Product_ID', 'Original_Hub']].drop_duplicates()),
        Precision_Blocked_Requirements=int(requirements.Required_Qty.le(QTY_EPS).sum()),
        Precision_Blockers=requirements.loc[requirements.Required_Qty.le(QTY_EPS),
            ['Product_ID', 'Region', 'Forecast_Week', 'Receiving_Hub', 'Required_Qty']].to_dict(orient='records'),
        Supplier_Regional_Time_Reference=json.loads(reference.to_json(orient='records')),
        Stocking_Proxy_Reference=json.loads(assumptions[assumptions.Parameter.eq('Fast_Moving_Min_Active_Months')].to_json(orient='records')),
        Required_Service_Inputs=['Quantified direct supplier lane origin/mode/product mapping and complete inbound timing (components or an evidenced total)',
            'Explicit supplier order timing/quantities and documentary or scenario basis',
            'Explicit opening balances/proxies and opening-demand coverage'],
        Supplier_Service_Lane_Columns=list(SERVICE_LANE_COLUMNS),
        Cost_Blockers=['Dedicated supplier inbound freight and landed-cost boundaries',
            'Customer delivery costing approval/provenance', 'Holding/facility/payroll completeness'])


def _capstone_workflow(tables, *, random_seed):
    """Run only explicitly supplied controlled inputs; return no saved artifacts."""
    required = ['config', 'lanes', 'supplier_origins', 'product_master', 'demand', 'hub_region_map',
        'supplier_orders', 'opening_inventory', 'opening_coverage', 'execution_evidence', 'serving_policy',
        'client_lead_time_rules']
    _require(isinstance(tables, dict), 'CAPSTONE_TABLES_REQUIRED', 'Supply named input tables.')
    _require(all(name in tables for name in required), 'CAPSTONE_TABLES_REQUIRED',
             'Missing tables: ' + ', '.join(name for name in required if name not in tables))
    frames = {}
    for name, value in tables.items():
        _require(isinstance(value, pd.DataFrame) or
                 (isinstance(value, list) and all(isinstance(row, dict) for row in value)),
                 'CAPSTONE_TABLE_SHAPE', 'Each input table must contain records.')
        frame = value.copy(deep=True) if isinstance(value, pd.DataFrame) else pd.DataFrame(value)
        _schema(frame, (), 'CAPSTONE_TABLE')
        _require(all(isinstance(column, str) for column in frame.columns)
                 and frame.map(pd.api.types.is_scalar).all().all(),
                 'CAPSTONE_CELL_SHAPE', 'Table cells must be scalar; encode JSON fields as strings.')
        frames[name] = frame
    products = frames['product_master']
    if 'Simulation_Use' not in products and 'Simulation_Eligible_Flag' in products:
        products['Simulation_Use'] = products.Simulation_Eligible_Flag.map(
            lambda value: 'INCLUDE_PHYSICAL_SIM' if str(value).upper() in TRUE else 'EXCLUDE')
    if frames['supplier_orders'].empty:
        frames['supplier_orders'] = frames['supplier_orders'].reindex(columns=ORDER_COLUMNS)
    requirements, _ = build_served_requirements(frames['demand'], frames['hub_region_map'], frames['serving_policy'])
    policy, routes = documented_customer_inputs(requirements, frames['client_lead_time_rules'])
    arguments = {name: frames[name] for name in required if name != 'client_lead_time_rules'}
    for name in ['product_groups', 'assumption_register']:
        if name in frames:
            arguments[name] = frames[name]
    workflow = DirectSupplierHubFulfillment(**arguments, capstone_service=True,
        fulfillment_policy=policy, customer_routes=routes, delivery_method=CLIENT_RANGES,
        client_lead_time_rules=frames['client_lead_time_rules'], random_seed=random_seed)
    return workflow


def evaluate_capstone(tables, *, random_seed):
    from analytics.simulation.direct_supplier_hub_terminal import capture_opening, adapt_terminal
    workflow = _capstone_workflow(tables, random_seed=random_seed)
    opening = capture_opening(workflow)
    result = workflow.run_isolated()
    terminal = adapt_terminal(workflow, opening, observed_day=float(workflow._kernel.env.now), boundary='INCLUSIVE')
    _require(terminal.status == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY', 'CAPSTONE_TERMINAL_CONSERVATION',
             'Actual customer, stock, supplier and terminal ledgers must reconcile.')
    return result


def compare_capstone(tables, *, random_seed, central_random_seed):
    """Execute an explicit frozen pair in memory; calculate no scenario winner."""
    from analytics.simulation.direct_supplier_hub_terminal import capture_opening
    from analytics.simulation.direct_supplier_hub_comparison import comparison_input_fingerprints, validate_engine_pair
    from analytics.simulation.kpi import build_kpi_summary
    _require(random_seed != central_random_seed, 'CAPSTONE_RANDOM_STREAMS',
             'Use explicit distinct random seeds for the documented separate-stream comparison.')
    direct = _capstone_workflow(tables, random_seed=random_seed)
    frame = lambda name: tables[name].copy(deep=True) if isinstance(tables[name], pd.DataFrame) else pd.DataFrame(tables[name])
    central = MedTekSimulation(scenario='CENTRALIZED', demand=frame('demand'),
        inventory_policy=frame('serving_policy'), hub_region_map=frame('hub_region_map'),
        client_lead_time_rules=frame('client_lead_time_rules'), random_seed=central_random_seed)
    left, right = capture_opening(central), capture_opening(direct)
    central_events, central_inventory = central.run()
    result = direct.run_isolated()
    observation = max(float(central.env.now), float(direct._kernel.env.now), float(left.horizon_days))
    policy = pd.DataFrame([dict(Inventory_State_Scope_Approval_Reference='SUPPLIED_DOCUMENTED_STOCKING_POLICY',
        Opening_Inventory_Approval_Reference=direct._supplier._evidence.Opening_Evidence_Source,
        Replenishment_Plan_Approval_Reference=direct._supplier._evidence.Plan_Evidence_Source,
        Random_Streams_Policy='INDEPENDENT_STREAMS_SAME_DISTRIBUTION', Evidence_Source=SCOPE_REFERENCE,
        Approval_Status='DOCUMENTED_POLICY_REUSE', Approval_Reference=SCOPE_REFERENCE, Approved_By='',
        Opening_Methodology='EXPLICIT_TOPOLOGY_SPECIFIC_OPENINGS',
        Supply_Opportunity_Policy='TOPOLOGY_SPECIFIC_EXPLICIT_PLANS',
        Reporting_Boundary_Approval_Reference='EXISTING_EVENT_DRAIN_AND_FIXED_INVENTORY_HORIZON',
        Terminal_Scope_Policy='EVENT_DRAIN_WITH_DECLARED_OBSERVATION', Observation_Day=observation,
        Observation_Boundary='INCLUSIVE', **comparison_input_fingerprints(central, direct, left, right))])
    comparison = validate_engine_pair(central, direct, result, central_opening=left, direct_opening=right,
        comparison_policy=policy, observed_day=observation, boundary='INCLUSIVE', capstone_basis=SCOPE_REFERENCE)
    central_kpis = build_kpi_summary(central_events, scenario='CENTRALIZED', inventory_snapshot=central_inventory,
                                   cost_summary=pd.DataFrame(), resource_summary=None)
    return dict(Execution_Mode='ISOLATED_IN_MEMORY_PAIR', Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Comparison_Status=comparison.status, Production_Status=comparison.production_status,
        Comparison_Checks=comparison.report.to_dict(orient='records'),
        Centralized_KPIs=json.loads(central_kpis.to_json(orient='records')),
        Decentralized_KPIs=json.loads(result.kpi_summary.to_json(orient='records')),
        TLC_Status='NOT_READY', Resource_Utilization_Status='NOT_READY', Final_Recommendation_Status='NOT_READY')
