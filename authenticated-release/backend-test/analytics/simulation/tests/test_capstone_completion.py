"""Precision and supported-evidence integration; controlled fixtures only."""
import json
import math
import unittest

import pandas as pd

from analytics.simulation import kpi
from analytics.simulation.capstone_scenario import capstone_config
from analytics.simulation.direct_supplier_hub_contract import SCENARIO_ID
from analytics.simulation.direct_supplier_hub_engine import ORDER_COLUMNS
from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
from analytics.simulation.tests import test_capstone_scenario as fixtures
from analytics.simulation.tests import test_direct_supplier_inbound_costing as inbound_fixtures
from services.capstone_simulation import evaluate_capstone, compare_capstone
from services.capstone_results import records, validated_resources, costs_for_scenario


class CapstoneCompletionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.CapstoneTests()
        self.fixture.setUp()
        self.tables = self.fixture.tables

    def tiny_workload(self):
        # Exact regression magnitudes for the two split orders (four residual
        # allocations). Synthetic product identity and opening/supply fixtures.
        self.tables['demand'] = pd.DataFrame([
            dict(Product_ID='P1', Region='MINDANAO', Forecast_Week='2026-07-12',
                 Regional_Forecast_Qty=1.3339439349930414e-9, Simulation_Eligible_Flag=True),
            dict(Product_ID='P1', Region='MINDANAO', Forecast_Week='2026-09-06',
                 Regional_Forecast_Qty=1.520351974744786e-9, Simulation_Eligible_Flag=True)])
        mapping = self.tables['hub_region_map']
        mapping.loc[mapping.Primary_Hub.eq('CDO'), 'Allocation_Share'] = .5143567783603802
        mapping.loc[mapping.Primary_Hub.eq('DAVAO'), 'Allocation_Share'] = .4856432216396198
        self.tables['config'] = capstone_config(['MANILA', 'CDO', 'DAVAO'])
        base = self.tables['lanes'].iloc[[1]]
        self.tables['lanes'] = pd.concat([self.tables['lanes'].iloc[[0]],
            base.assign(Lane_ID='L_TEST_CDO', Receiving_Hub='CDO'),
            base.assign(Lane_ID='L_TEST_DAVAO', Receiving_Hub='DAVAO')], ignore_index=True)
        base = self.tables['opening_inventory'].iloc[[0]]
        self.tables['opening_inventory'] = pd.concat([base.assign(Hub_ID=hub, Initial_Inventory=0.)
            for hub in ['MANILA', 'CDO', 'DAVAO']], ignore_index=True)
        requirements = self.fixture.replan()[0]
        self.tables['supplier_orders']['Order_Day'] = [0., 1., 56., 57.]
        return requirements

    def test_all_four_precision_allocations_receipt_backorder_delivery_and_kpis(self):
        required = self.tiny_workload()
        expected = [6.861231049163892e-10, 6.478208300766523e-10,
                    7.820033437035703e-10, 7.383486310412158e-10]
        self.assertEqual(len(required), 4)
        self.assertTrue(all(0 < value <= 1e-9 for value in required.Required_Qty))
        for actual, reference in zip(sorted(required.Required_Qty), sorted(expected)):
            self.assertTrue(math.isclose(actual, reference, rel_tol=1e-15, abs_tol=0))
        result = evaluate_capstone(self.tables, random_seed=73)
        delivered = result.events[result.events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertEqual(len(delivered), 4)
        for row in required.itertuples():
            actual = delivered.loc[delivered.Requirement_ID.eq(row.Requirement_ID), 'Quantity'].sum()
            self.assertEqual(actual, row.Required_Qty)
        self.assertEqual(math.fsum(delivered.Quantity), math.fsum(self.tables['demand'].Regional_Forecast_Qty))
        self.assertTrue(result.inventory.Final_Backorders.eq(0).all())
        self.assertTrue(result.inventory.Final_On_Hand.eq(0).all())
        orders = kpi._logical_customer_orders(result.events)
        self.assertEqual(len(orders), 2)
        self.assertTrue(orders.In_Full_Flag.all())
        self.assertEqual(kpi.calculate_order_fulfillment_rate(result.events).value, 0.)
        self.assertEqual(kpi.calculate_otif(result.events).value, 0.)
        self.assertEqual(kpi.calculate_stockout_occurrence(result.events)[0].value, 2.)

    def test_precision_pair_is_aligned_without_modifying_legacy_filter(self):
        from analytics.simulation.engine import MedTekSimulation
        self.tiny_workload()
        pair = compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        self.assertEqual(pair['Comparison_Status'], 'ALIGNED_FOR_ISOLATED_EVALUATION', pair['Comparison_Checks'])
        self.assertTrue(all(item['Accounting_Status'] == 'RECONCILED_ISOLATED_ACCOUNTING_ONLY'
                            for item in pair['Scenarios']))
        self.assertEqual(MedTekSimulation.quantity_epsilon, 1e-9)
        for scenario in pair['Scenarios']:
            self.assertEqual(scenario['Physical_Flow']['Demand_Quantity'],
                             math.fsum(self.tables['demand'].Regional_Forecast_Qty))

    def test_tiny_partial_shortage_is_never_falsely_full_or_discarded(self):
        self.tables['demand'] = self.tables['demand'].iloc[:1].assign(Regional_Forecast_Qty=5e-10)
        self.fixture.replan()
        self.tables['supplier_orders'] = pd.DataFrame(columns=ORDER_COLUMNS)
        self.tables['opening_inventory']['Initial_Inventory'] = 0.
        self.tables['opening_inventory'].loc[self.tables['opening_inventory'].Hub_ID.eq('MANILA'), 'Initial_Inventory'] = 2.5e-10
        result = evaluate_capstone(self.tables, random_seed=73)
        self.assertEqual(result.inventory.Final_Backorders.sum(), 2.5e-10)
        self.assertEqual(result.inventory.Customer_Released_Qty.sum(), 2.5e-10)
        self.assertEqual(result.events.loc[result.events.Event_Type.eq('DELIVERY_COMPLETED'), 'Quantity'].sum(), 2.5e-10)
        self.assertFalse(kpi._logical_customer_orders(result.events).In_Full_Flag.any())
        self.assertEqual(kpi.calculate_order_fulfillment_rate(result.events).value, 50.)
        self.assertEqual(kpi.calculate_otif(result.events).value, 0.)
        self.assertEqual(kpi.calculate_stockout_occurrence(result.events)[0].value, 1.)

    def test_json_contract_keeps_arbitrarily_small_positive_values(self):
        value = 4e-25
        self.assertEqual(json.loads(json.dumps(records(pd.DataFrame([dict(Value=value)]))))[0]['Value'], value)

    def test_validated_manifest_cost_is_integrated_once_but_not_strict_tlc(self):
        fixture = inbound_fixtures.DirectSupplierInboundCostTests()
        fixture.setUp()
        tables = self.tables | {key: fixture.supplier_inputs[key] for key in
            ['lanes', 'supplier_origins', 'product_master', 'product_groups', 'assumption_register']}
        tables.update(inbound_shipments=fixture.shipments, inbound_manifest_lines=fixture.lines,
                      inbound_costing_rules=fixture.rules)
        result = evaluate_capstone(tables, random_seed=73)
        row = result.cost_summary.iloc[0]
        self.assertEqual(row.Supplier_Inbound_Transportation_Cost, 441.)
        self.assertEqual(row.Stock_Transfer_Transportation_Cost, 0.)
        self.assertEqual(row.Replenishment_Transportation_Cost, 441.)
        self.assertEqual(row.Known_Provisional_Logistics_Cost_Subtotal, 441.)
        self.assertEqual(row.Supplier_Inbound_Status, 'VALIDATED_ISOLATED_INBOUND_ESTIMATE')
        self.assertEqual(row.TLC_Status, 'NOT_READY')
        self.assertTrue(pd.isna(row.Total_Logistics_Cost))
        tables['inbound_manifest_lines'] = pd.concat([fixture.lines, fixture.lines.iloc[:1]])
        blocked = evaluate_capstone(tables, random_seed=73)
        self.assertTrue(pd.isna(blocked.cost_summary.Supplier_Inbound_Transportation_Cost.iloc[0]))
        self.assertIn('MANIFEST_KEYS', blocked.cost_summary.TLC_Blockers.iloc[0])

    def test_capacity_is_only_used_when_approved_and_bound_to_workload(self):
        fingerprint = workload_fingerprint(self.tables['demand'], quantity_epsilon=0)
        resources = pd.DataFrame([dict(Scenario=SCENARIO_ID, Resource_ID=f'TEST_RESOURCE_{hub}',
            Hub_ID=hub, Busy_Time=8., Available_Time=10., Time_Unit='HOURS', Window_Start_Day=0.,
            Window_End_Day=14., Demand_Workload_SHA256=fingerprint,
            Evidence_Source='TEST_ONLY_RESOURCE_RECORD', Approval_Status='APPROVED',
            Approval_Reference='TEST_ONLY_RESOURCE_APPROVAL', Approved_By='TEST_ONLY_APPROVER') for hub in ['MANILA', 'CEBU']])
        self.tables['resource_summary'] = resources
        result = evaluate_capstone(self.tables, random_seed=73)
        ru = result.kpi_summary[result.kpi_summary.KPI.eq('Resource Utilization')].iloc[0]
        self.assertEqual(ru.Status, 'READY')
        self.assertEqual(ru.Value, 80.)
        self.assertEqual(result.readiness['Resource_Utilization_Status'], 'READY')
        for field, value in [('Approval_Status', 'PENDING'), ('Demand_Workload_SHA256', 'OTHER_WORKLOAD'),
                             ('Window_End_Day', 7.), ('Busy_Time', -1.), ('Available_Time', 0.),
                             ('Busy_Time', True)]:
            with self.subTest(field=field):
                malformed = resources.astype(object).copy(); malformed.loc[0, field] = value
                usable, blockers = validated_resources(self.tables | {'resource_summary': malformed},
                    SCENARIO_ID, self.tables['demand'], 14.)
                self.assertIsNone(usable)
                self.assertTrue(blockers)

    def test_explicit_opening_policy_reuse_preserves_documented_quantities(self):
        del self.tables['opening_inventory']
        self.tables['input_reuse'] = pd.DataFrame([dict(Reuse_Policy_Opening_Balances=True,
                                                       Reuse_Documented_Manila_Lead_Time=False)])
        result = evaluate_capstone(self.tables, random_seed=73)
        policy = self.tables['serving_policy']
        expected = policy[policy.Scenario.eq('DECENTRALIZED')].set_index('Hub_ID').Initial_Inventory
        for row in result.inventory.itertuples():
            self.assertEqual(row.Initial_Inventory, expected.loc[row.Hub_ID])
        self.assertNotIn('opening_inventory', self.tables)

    def test_documented_manila_total_time_never_fills_regional_time(self):
        self.tables['input_reuse'] = pd.DataFrame([dict(Reuse_Policy_Opening_Balances=False,
                                                       Reuse_Documented_Manila_Lead_Time=True)])
        self.tables['assumption_register'] = pd.DataFrame([dict(Parameter='Central_Replenishment_Lead_Time_Days',
            Value=60., Unit='DAYS', Status='CLIENT_PROVIDED', Applied_Flag=True, Source='TEST_ONLY_CLIENT_REFERENCE')])
        fields = ['Supplier_Processing_Days', 'Transport_Days', 'Customs_Days']
        self.tables['lanes'].loc[self.tables['lanes'].Receiving_Hub.eq('MANILA'), fields] = None
        result = evaluate_capstone(self.tables, random_seed=73)
        receipts = result.events[result.events.Event_Type.eq('REPLENISHMENT_RECEIPT')]
        self.assertTrue(receipts.loc[receipts.Hub_ID.eq('MANILA'), 'Lead_Time_Days'].eq(60.).all())
        self.assertTrue(receipts.loc[receipts.Hub_ID.eq('MANILA'), 'Lead_Time_Source'].eq(
            'SIM_ASSUMPTION_REGISTER:Central_Replenishment_Lead_Time_Days').all())
        self.assertTrue(receipts.loc[receipts.Hub_ID.eq('CEBU'), 'Lead_Time_Days'].eq(12.).all())
        self.tables['lanes'].loc[self.tables['lanes'].Receiving_Hub.eq('CEBU'), 'Transport_Days'] = None
        from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
        with self.assertRaises(DirectHubInputError):
            evaluate_capstone(self.tables, random_seed=73)

    def test_provisional_rate_estimate_never_becomes_strict_holding_cost(self):
        self.tables['product_master']['Unit_Cost'] = 10.
        self.tables['product_master']['Cost_Ready_Flag'] = True
        self.tables['product_master']['Cost_Source'] = 'TEST_ONLY_LANDED_COST'
        self.tables['assumption_register'] = pd.DataFrame([dict(Parameter='Holding_Cost_Rate_Annual',
            Value=.2, Unit='PROPORTION_PER_YEAR', Status='PROPOSED_PENDING_ADVISER_APPROVAL',
            Applied_Flag=False, Source='TEST_ONLY_PROPOSED_RATE')])
        result = evaluate_capstone(self.tables, random_seed=73)
        row = result.cost_summary.iloc[0]
        self.assertGreater(row.Inventory_Holding_Cost_Provisional, 0.)
        self.assertTrue(pd.isna(row.Inventory_Holding_Cost))
        self.assertEqual(row.TLC_Status, 'NOT_READY')


class ExplicitCentralSupplyTests(unittest.TestCase):
    """Disposable two-week pair: full-demand supply plus opening buffer."""
    def setUp(self):
        fixture=fixtures.CapstoneTests();fixture.setUp();self.tables=fixture.tables

    def explicit_plan(self):
        f=self.tables['demand'].groupby(['Product_ID','Forecast_Week'],as_index=False).Regional_Forecast_Qty.sum()
        f=f.rename(columns={'Regional_Forecast_Qty':'Planned_Import_Qty'})
        day=(pd.to_datetime(f.Forecast_Week)-pd.to_datetime(f.Forecast_Week).min()).dt.days
        f['Order_Day']=(day-60.).clip(lower=0.)
        f['Demand_Day']=f.Order_Day+60.
        import hashlib
        f['Supplier_Order_ID']=f.apply(lambda r:'MODEL_PO_'+hashlib.sha256((str(r.Product_ID)+'|'+str(r.Forecast_Week)+'|'+format(float(r.Planned_Import_Qty),'.17g')).encode()).hexdigest(),axis=1)
        self.tables['serving_policy'].loc[self.tables['serving_policy'].Scenario.eq('CENTRALIZED'),'Replenishment_Lead_Time_Days']=60.
        return f

    def test_explicit_plan_is_demand_bound_and_does_not_receipt_before_lead(self):
        from services.capstone_inputs import validated_central_supply_plan
        plan=self.explicit_plan();self.tables['central_supplier_plan']=plan
        validated=validated_central_supply_plan(self.tables)
        self.assertTrue(validated.Demand_Day.eq(60.).all())
        self.assertEqual(validated.Planned_Import_Qty.sum(),self.tables['demand'].Regional_Forecast_Qty.sum())
        self.tables['central_supplier_plan'].loc[0,'Demand_Day']=0.
        from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
        with self.assertRaisesRegex(DirectHubInputError,'CENTRAL_SUPPLY_POLICY'):
            validated_central_supply_plan(self.tables)

    def test_changed_cohort_or_quantity_blocked(self):
        from services.capstone_inputs import validated_central_supply_plan
        from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
        plan=self.explicit_plan()
        for changed in [plan.assign(Planned_Import_Qty=999.),plan.assign(Product_ID='UNRELATED')]:
            with self.subTest():
                with self.assertRaises(DirectHubInputError):
                    validated_central_supply_plan(self.tables|{'central_supplier_plan':changed})
        self.assertIsNone(validated_central_supply_plan(self.tables))

    def test_explicit_pair_drains_late_receipts_and_preserves_old_default(self):
        plan=self.explicit_plan()
        result=compare_capstone(self.tables|{'central_supplier_plan':plan},random_seed=73,central_random_seed=42)
        central=result['Scenarios'][0]
        self.assertEqual(central['Physical_Flow']['Supplier_Receipt_Quantity'],self.tables['demand'].Regional_Forecast_Qty.sum())
        self.assertEqual(central['Accounting_Status'],'RECONCILED_ISOLATED_ACCOUNTING_ONLY')
        self.assertEqual(central['Physical_Flow']['Final_On_Order'],0.)
        self.assertEqual(central['Physical_Flow']['Final_Backorders'],0.)
        self.assertEqual(central['Physical_Flow']['Delivered_Quantity'],self.tables['demand'].Regional_Forecast_Qty.sum())
