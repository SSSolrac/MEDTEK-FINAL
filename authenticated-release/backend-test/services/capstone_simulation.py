"""DSS integration for the established capstone alternative, in memory only.

Readiness reads frozen simulation inputs. Evaluation requires explicit supplier
lanes/plans/opening inputs, writes nothing and cannot register production runs.
"""
from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import pandas as pd

from analytics.simulation.capstone_scenario import (
    SCOPE_REFERENCE, SERVING_ASSUMPTION, build_served_requirements, SERVICE_LANE_COLUMNS,
)
from analytics.simulation.direct_supplier_hub_engine import TRUE, ORDER_COLUMNS, _require, _schema
from analytics.simulation.direct_supplier_hub_fulfillment import DirectSupplierHubFulfillment
from analytics.simulation.direct_supplier_hub_methodology import CLIENT_RANGES, validated_customer_rules
from analytics.simulation.engine import MedTekSimulation, EventLogger, CUSTOMER_DELIVERY_MODE_BASIS, QTY_EPS, SimulationInputError
from services.capstone_results import (
    CONTRACT_VERSION, costs_for_scenario, validated_resources, scenario_contract, records, comparison_decision,
)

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
    base = dict(Contract_Version=CONTRACT_VERSION,
        Scenario_IDs=['CENTRALIZED', 'PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB'],
        Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Scope_Reference=SCOPE_REFERENCE, Serving_Assumption=SERVING_ASSUMPTION,
        Production_Runner_Registered=False, TLC_Status='NOT_READY',
        Resource_Utilization_Status='NOT_READY', Final_Recommendation_Status='NOT_READY')
    base['Recommendation'] = dict(Status='NOT_READY', Recommended_Scenario=None,
        Blockers=['Validated execution, all seven supported KPIs and approved scoring rules are required.'])
    base['Scenarios'] = [dict(Scenario_ID=name, Topology=('SUPPLIER_MANILA_CUSTOMER' if name == 'CENTRALIZED'
        else 'SUPPLIER_DIRECT_TO_HUB'), Physical_Flow=None, Accounting_Status='NOT_EVALUATED',
        KPI_Results=[], Cost_Results=[], Evidence_Blockers=['VALIDATED_EXECUTION_INPUTS_REQUIRED'],
        Recommendation=base['Recommendation'].copy()) for name in base['Scenario_IDs']]
    base['Remaining_Evidence'] = [
        dict(Component='Supplier timing', Required='Quantified regional supplier inbound timing; the Manila import total cannot substitute.'),
        dict(Component='Supply plan', Required='Supplier origins/product eligibility, explicit order timing/quantities and opening coverage.'),
        dict(Component='Supplier inbound cost', Required='Dedicated quotes/invoices, physical shipment manifests and reviewed landed-cost boundaries.'),
        dict(Component='Customer delivery cost', Required='Validated weekly-demand-to-shipment conversion, weights and 3PL provenance review.'),
        dict(Component='Holding/facility/payroll', Required='Ready product values, applied approved holding rate, complete facility/payroll costs and allocation scope.'),
        dict(Component='Resource utilization', Required='Approved resource capacities and busy-time evidence bound to the modeled workload and horizon.'),
        dict(Component='Recommendation', Required='All seven supported KPIs, aligned methods and approved common normalization/scoring rules.')]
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
        Precision_Blocked_Requirements=0, Quantity_Accounting='ALL_POSITIVE_V1',
        Precision_Sensitive_Requirements=int(requirements.Required_Qty.le(QTY_EPS).sum()),
        Precision_Blockers=requirements.loc[requirements.Required_Qty.le(QTY_EPS),
            ['Product_ID', 'Region', 'Forecast_Week', 'Receiving_Hub', 'Required_Qty']].to_dict(orient='records'),
        Supplier_Regional_Time_Reference=json.loads(reference.to_json(orient='records')),
        Stocking_Proxy_Reference=json.loads(assumptions[assumptions.Parameter.eq('Fast_Moving_Min_Active_Months')].to_json(orient='records')),
        Required_Service_Inputs=['Quantified direct supplier lane origin/mode/product mapping and complete inbound timing (components or an evidenced total)',
            'Explicit supplier order timing/quantities and documentary or scenario basis',
            'Explicit opening balances/proxies and opening-demand coverage'],
        Supplier_Service_Lane_Columns=list(SERVICE_LANE_COLUMNS),
        Supported_Input_Reuse=['Ready documented serving-policy opening balance proxies',
            'Applied client-provided Supplier-to-Manila importation total (Manila only)'],
        Cost_Blockers=['Dedicated supplier inbound freight and landed-cost boundaries',
            'Customer delivery costing approval/provenance', 'Holding/facility/payroll completeness'])


def _capstone_workflow(tables, *, random_seed):
    """Run only explicitly supplied controlled inputs; return no saved artifacts."""
    required = ['config', 'lanes', 'supplier_origins', 'product_master', 'demand', 'hub_region_map',
        'supplier_orders', 'opening_inventory', 'opening_coverage', 'execution_evidence', 'serving_policy',
        'client_lead_time_rules']
    _require(isinstance(tables, dict), 'CAPSTONE_TABLES_REQUIRED', 'Supply named input tables.')
    _require(all(name in tables for name in required if name != 'opening_inventory'), 'CAPSTONE_TABLES_REQUIRED',
             'Missing tables: ' + ', '.join(name for name in required if name not in tables and name != 'opening_inventory'))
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
    from services.capstone_inputs import reuse_documented_inputs
    reuse_documented_inputs(frames)
    _require('opening_inventory' in frames, 'CAPSTONE_TABLES_REQUIRED', 'Missing tables: opening_inventory')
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
    costs = costs_for_scenario(tables, result.events, result.inventory, result.readiness['Scenario_ID'])
    resources, _ = validated_resources(tables, result.readiness['Scenario_ID'], pd.DataFrame(tables['demand']),
        workflow._kernel.simulation_horizon_days, receiving_hubs=result.inventory.Hub_ID.unique())
    return replace(result, integrated_costs=costs, integrated_resources=resources)


class _PositiveQuantityLogger(EventLogger):
    def log(self, **kwargs):
        super().log(**(kwargs | {'Quantity_Accounting': 'ALL_POSITIVE_V1'}))


def compare_capstone(tables, *, random_seed, central_random_seed):
    """Execute an explicit frozen pair in memory; calculate no scenario winner."""
    from analytics.simulation.direct_supplier_hub_terminal import capture_opening
    from analytics.simulation.direct_supplier_hub_comparison import comparison_input_fingerprints, validate_engine_pair
    from analytics.simulation.kpi import build_kpi_summary
    _require(random_seed != central_random_seed, 'CAPSTONE_RANDOM_STREAMS',
             'Use explicit distinct random seeds for the documented separate-stream comparison.')
    direct = _capstone_workflow(tables, random_seed=random_seed)
    frame = lambda name: tables[name].copy(deep=True) if isinstance(tables[name], pd.DataFrame) else pd.DataFrame(tables[name])
    # Override the numerical dust threshold only for this isolated pair. The
    # production engine's defaults, planning rules and KPI definitions remain.
    from services.capstone_inputs import validated_central_supply_plan
    central_plan = validated_central_supply_plan({name: frame(name) for name in tables})
    overrides = {'quantity_epsilon': 0.0}
    if central_plan is not None:
        overrides['_supplier_import_plan'] = lambda self: central_plan.copy(deep=True)
        def planned_order(self, *, delay_days, product_id, quantity, demand_day, supplier_order_id):
            yield self.env.timeout(float(delay_days))
            state=self.inventory[(str(product_id).strip(),'MANILA')]
            before=state.on_hand
            self._change_supplier_commitments(state,float(quantity))
            self._log_inventory_event(event_type='REPLENISHMENT_ORDER',state=state,region=None,
                quantity=float(quantity),requested_qty=None,fulfilled_qty=None,unfulfilled_qty=None,
                inventory_before=before,lead_time_days=60.,movement_class='SUPPLIER_TO_MANILA',
                transport_mode='IMPORT',source='SUPPLIER',notes='Forecast-driven explicit P06 order, clamped at simulation start; receipt is 60 days later.',
                primary_hub='MANILA',fallback_flag=False)
            self.logger.rows[-1]['Supplier_Order_ID']=supplier_order_id
        def planned_receipt(self, *, delay_days, product_id, quantity, supplier_order_id):
            yield self.env.timeout(float(delay_days))
            state=self.inventory[(str(product_id).strip(),'MANILA')]
            before=state.on_hand
            self._change_supplier_commitments(state,-float(quantity))
            if state.on_order < -1e-7: raise SimulationInputError('CAPSTONE_SUPPLIER_NEGATIVE_COMMITMENT')
            if abs(state.on_order)<=self.quantity_epsilon: state.on_order=0.
            self._advance_availability_clock(state);state.on_hand+=float(quantity)
            self._log_inventory_event(event_type='REPLENISHMENT_RECEIPT',state=state,region=None,
                quantity=float(quantity),requested_qty=None,fulfilled_qty=None,unfulfilled_qty=None,
                inventory_before=before,lead_time_days=60.,movement_class='SUPPLIER_TO_MANILA',
                transport_mode='IMPORT',source='SUPPLIER',notes='Forecast-driven explicit P06 receipt linked by stable supplier order identity.',
                primary_hub='MANILA',fallback_flag=False)
            self.logger.rows[-1]['Supplier_Order_ID']=supplier_order_id
            self._fulfill_inventory_backorders(state=state,source='SUPPLIER_RECEIPT')
        def schedule(self):
            for row in self._supplier_import_plan().to_dict('records'):
                common=dict(product_id=str(row['Product_ID']).strip(),quantity=float(row['Planned_Import_Qty']))
                self.env.process(self._planned_supplier_receipt_event(delay_days=float(row['Demand_Day']),
                    supplier_order_id=row['Supplier_Order_ID'],**common))
            for row in self._supplier_import_plan().to_dict('records'):
                common=dict(product_id=str(row['Product_ID']).strip(),quantity=float(row['Planned_Import_Qty']))
                self.env.process(self._planned_supplier_order_event(delay_days=float(row['Order_Day']),
                    demand_day=float(row['Demand_Day']),supplier_order_id=row['Supplier_Order_ID'],**common))
        overrides.update(_planned_supplier_order_event=planned_order,
            _planned_supplier_receipt_event=planned_receipt,schedule_supplier_import_plan=schedule)
    central_type = type('CapstoneCentralSimulation', (MedTekSimulation,), overrides)
    central = central_type(scenario='CENTRALIZED', demand=frame('demand'),
        inventory_policy=frame('serving_policy'), hub_region_map=frame('hub_region_map'),
        client_lead_time_rules=frame('client_lead_time_rules'), random_seed=central_random_seed)
    central.logger = _PositiveQuantityLogger(central.start_date)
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
    central_costs = costs_for_scenario(tables, central_events, central_inventory, 'CENTRALIZED')
    direct_costs = costs_for_scenario(tables, result.events, result.inventory, result.readiness['Scenario_ID'])
    central_resources, central_blockers = validated_resources(tables, 'CENTRALIZED', frame('demand'), left.horizon_days,
        receiving_hubs=central_inventory.Hub_ID.unique())
    direct_resources, direct_blockers = validated_resources(tables, result.readiness['Scenario_ID'], frame('demand'), right.horizon_days,
        receiving_hubs=result.inventory.Hub_ID.unique())
    result = replace(result, integrated_costs=direct_costs, integrated_resources=direct_resources)
    central_kpis = build_kpi_summary(central_events, scenario='CENTRALIZED', inventory_snapshot=central_inventory,
                                   cost_summary=central_costs, resource_summary=central_resources)
    from analytics.simulation.direct_supplier_hub_terminal import adapt_terminal
    central_terminal = adapt_terminal(central, left, observed_day=observation, boundary='INCLUSIVE')
    direct_terminal = adapt_terminal(direct, right, observed_day=observation, boundary='INCLUSIVE')
    from services.capstone_decision import decision_evidence, scoring_rule
    recommendation, service_comparison, weighted = comparison_decision(central_costs, direct_costs, central_kpis,
        result.kpi_summary, comparison.status, scoring_rule=scoring_rule(tables))
    _, _, conditional_weighted = comparison_decision(central_costs, direct_costs, central_kpis,
        result.kpi_summary, comparison.status, scoring_rule=scoring_rule(tables),
        cost_evidence_scope='CONDITIONAL_SCENARIO_ONLY')
    resource_status = ('READY' if central_resources is not None and direct_resources is not None else 'NOT_READY')
    from services.prospective_costing import conditional_cost_comparison
    return dict(Contract_Version=CONTRACT_VERSION,
        Scenarios=[scenario_contract('CENTRALIZED', central_events, central_inventory, central_costs, central_kpis,
            accounting_status=central_terminal.status, blockers=central_blockers),
            scenario_contract(result.readiness['Scenario_ID'], result.events, result.inventory, direct_costs, result.kpi_summary,
                accounting_status=direct_terminal.status, blockers=direct_blockers)],
        Recommendation=recommendation, Provisional_Service_Comparison=service_comparison,
        Weighted_Evaluation=weighted,
        Conditional_Weighted_Evaluation=conditional_weighted,
        Conditional_Cost_Comparison=conditional_cost_comparison(central_costs, direct_costs, comparison.status),
        Decision_Evidence=decision_evidence(tables, weighted=weighted, comparison_status=comparison.status,
            fingerprints=comparison_input_fingerprints(central, direct, left, right),
            scenario_events={'CENTRALIZED': central_events, result.readiness['Scenario_ID']: result.events},
            cost_frames=[central_costs, direct_costs], service_comparison=service_comparison,
            conditional_weighted=conditional_weighted,
            applied_assumptions=dict(Opening_Evidence_Source=direct._supplier._evidence.Opening_Evidence_Source,
                Supplier_Plan_Evidence_Source=direct._supplier._evidence.Plan_Evidence_Source)),
        Execution_Mode='ISOLATED_IN_MEMORY_PAIR', Topology_Definition_Status='CLIENT_DEFINED_CAPSTONE_REQUIREMENT',
        Comparison_Status=comparison.status, Production_Status=comparison.production_status,
        Comparison_Checks=comparison.report.to_dict(orient='records'),
        Centralized_KPIs=records(central_kpis),
        Decentralized_KPIs=records(result.kpi_summary),
        TLC_Status='NOT_READY', Resource_Utilization_Status=resource_status, Final_Recommendation_Status='NOT_READY')
