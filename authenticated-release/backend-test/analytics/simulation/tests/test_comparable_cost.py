import json
from analytics.simulation.scoring_rules import manuscript_rule
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.comparable_cost import build_scenario_comparable_cost
from analytics.simulation.costing import _holding_cost, build_cost_summary
from database.import_simulation_outputs import COST_DEFINITIONS, comparable_cost_winner
from api.routes.simulation import get_simulation_costs
from database.models import CostResult, ScenarioResult, SimulationRun


class ComparableCostTests(unittest.TestCase):
    def setUp(self):
        self.register = pd.DataFrame([dict(Parameter='Holding_Cost_Rate_Annual', Value=.2,
            Unit='PROPORTION_PER_YEAR', Source='CAPSTONE_PROPOSED_ASSUMPTION',
            Status='PROPOSED_PENDING_ADVISER_APPROVAL', Applied_Flag=False)])
        self.pm = pd.DataFrame([dict(Product_ID='KNOWN', Unit_Cost=100, Cost_Ready_Flag=True),
                                dict(Product_ID='UNKNOWN', Unit_Cost=np.nan, Cost_Ready_Flag=False)])
        self.details, self.events, summaries = {}, {}, []
        for scenario in ['CENTRALIZED', 'DECENTRALIZED']:
            snapshot = pd.DataFrame([dict(Product_ID='KNOWN', Hub_ID='MANILA', Average_On_Hand=10,
                                         Availability_Tracked_Days=364)])
            hubs = [('MANILA', 4)] if scenario == 'CENTRALIZED' else [('MANILA', 1), ('CEBU', 3)]
            snapshot = pd.concat([snapshot, pd.DataFrame([dict(Product_ID='UNKNOWN', Hub_ID=hub,
                Average_On_Hand=qty, Availability_Tracked_Days=364) for hub, qty in hubs])], ignore_index=True)
            strict = _holding_cost(inventory_snapshot=snapshot, product_master=self.pm,
                                  assumption_register=self.register, scenario=scenario)
            self.assertIsNone(strict[0]); self.assertEqual(strict[3], 'NOT_READY')
            self.details[scenario] = pd.DataFrame(strict[4])
            self.events[scenario] = pd.DataFrame([dict(Scenario=scenario, Event_Type=event,
                Product_ID='KNOWN', Simulation_Day=day, Event_Date=date, Quantity=5.0,
                Hub_ID='MANILA', Primary_Hub='MANILA', Movement_Class='SUPPLIER_TO_MANILA',
                Transport_Mode='IMPORT', Source='SUPPLIER', Lead_Time_Days=60)
                for event, day, date in [('REPLENISHMENT_ORDER', 0, '2026-01-01'),
                                         ('REPLENISHMENT_RECEIPT', 60, '2026-03-02')]])
            summaries.append(dict(Scenario=scenario, Simulation_Horizon_Days=364,
                Average_Inventory_Value=strict[1], Inventory_Holding_Cost=strict[0],
                Inventory_Holding_Status=strict[3], Holding_Cost_Rate_Annual=strict[2],
                Total_Logistics_Cost=np.nan, TLC_Status='NOT_READY', TLC_Blockers='strict blockers',
                Customer_Delivery_Transportation_Cost=np.nan,
                Customer_Delivery_Transportation_Cost_Provisional=1000 if scenario=='CENTRALIZED' else 800,
                Customer_Delivery_Transport_Status='PROVISIONAL_CUSTOMER_COST_MODEL_NEEDS_APPROVAL',
                Stock_Transfer_Transportation_Cost=0 if scenario=='CENTRALIZED' else 50,
                Stock_Transfer_Status='READY_NOT_APPLICABLE' if scenario=='CENTRALIZED' else 'READY_HISTORICAL_ROUTE_COST',
                Other_Approved_Logistics_Cost=0, Other_Approved_Logistics_Status='READY_NO_OTHER_APPROVED_COMPONENT',
                Facility_Warehouse_Cost=np.nan, Facility_Warehouse_Cost_Provisional=999999))
        self.costs = pd.DataFrame(summaries)

    def build(self):
        return build_scenario_comparable_cost(self.costs, cost_details=self.details,
            scenario_events=self.events, assumption_register=self.register)

    def assert_blocked(self, result, text):
        self.assertTrue(result.Scenario_Comparable_Status.eq('NOT_READY').all())
        self.assertTrue(result.Scenario_Comparable_Logistics_Cost.isna().all())
        self.assertIn(text, result.iloc[0].Scenario_Comparable_Blockers)

    def test_proposed_rate_and_symmetric_exposure_keep_strict_costs_unchanged(self):
        before = self.costs.copy(deep=True)
        result = self.build()
        assert_frame_equal(before, self.costs)
        assert_frame_equal(before, result[before.columns])
        self.assertTrue(result.Scenario_Comparable_Status.eq('PROVISIONAL').all())
        self.assertTrue(result.Unresolved_Holding_Exposure_Symmetric.all())
        self.assertTrue(result.Common_Supplier_Inbound_Verified.all())
        self.assertAlmostEqual(result.iloc[0].Scenario_Comparable_Holding_Cost, 1000 * .2 * 364 / 365)
        self.assertFalse(self.register.iloc[0].Applied_Flag)
        unresolved = self.details['CENTRALIZED'].query("Cost_Layer == 'INVENTORY_HOLDING_UNRESOLVED'")
        self.assertTrue(unresolved.Cost_PHP.isna().all())

    def test_asymmetric_unresolved_quantity_blocks_both_scenarios(self):
        detail = self.details['DECENTRALIZED']
        detail.loc[detail.Cost_Layer.eq('INVENTORY_HOLDING_UNRESOLVED'), 'Average_On_Hand'] += .01
        self.assert_blocked(self.build(), 'asymmetric')

    def test_different_unresolved_product_set_blocks(self):
        detail = self.details['DECENTRALIZED']
        detail.loc[detail.Cost_Layer.eq('INVENTORY_HOLDING_UNRESOLVED'), 'Product_ID'] = 'OTHER'
        self.assert_blocked(self.build(), 'asymmetric')

    def test_missing_holding_evidence_blocks(self):
        self.details['DECENTRALIZED'] = pd.DataFrame()
        self.assert_blocked(self.build(), 'live holding detail')

    def test_missing_invalid_or_unapproved_rate_blocks(self):
        original = self.register.copy()
        for value, status in [(np.nan, 'PROPOSED_PENDING_ADVISER_APPROVAL'),
                              (0, 'PROPOSED_PENDING_ADVISER_APPROVAL'),
                              (1.1, 'PROPOSED_PENDING_ADVISER_APPROVAL'),
                              (.2, 'REJECTED')]:
            with self.subTest(value=value, status=status):
                self.register = original.assign(Value=value, Status=status)
                self.assert_blocked(self.build(), 'holding rate')
        self.register = pd.DataFrame()
        self.assert_blocked(self.build(), 'holding rate')

    def test_provisional_delivery_prevents_ready_with_approved_rate(self):
        self.register = self.register.assign(Applied_Flag=True, Status='APPROVED')
        self.assertTrue(self.build().Scenario_Comparable_Status.eq('PROVISIONAL').all())

    def test_all_approved_components_allow_ready(self):
        self.register = self.register.assign(Applied_Flag=True, Status='APPROVED')
        self.costs['Customer_Delivery_Transportation_Cost'] = [1000, 800]
        self.costs['Customer_Delivery_Transport_Status'] = 'READY'
        result = self.build()
        self.assertTrue(result.Scenario_Comparable_Status.eq('READY').all())
        self.assertTrue(result.TLC_Status.eq('NOT_READY').all())

    def test_facility_and_payroll_never_enter_comparable_amount(self):
        before = self.build()
        self.costs['Facility_Warehouse_Cost'] = 1e12
        self.costs['Facility_Warehouse_Cost_Provisional'] = 2e12
        after = self.build()
        pd.testing.assert_series_equal(before.Scenario_Comparable_Logistics_Cost,
                                       after.Scenario_Comparable_Logistics_Cost)
        self.assertAlmostEqual(after.iloc[0].Scenario_Comparable_Logistics_Cost, 1000 + 1000 * .2 * 364 / 365)

    def test_inbound_quantity_date_or_event_count_mismatch_blocks(self):
        original = self.events['DECENTRALIZED'].copy()
        for change in ['quantity', 'date', 'split']:
            with self.subTest(change=change):
                frame = original.copy()
                if change == 'quantity': frame.loc[0, 'Quantity'] += .01
                if change == 'date': frame.loc[0, 'Event_Date'] = '2026-01-02'
                if change == 'split':
                    frame.loc[0, 'Quantity'] = 2.5
                    frame = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
                self.events['DECENTRALIZED'] = frame
                self.assert_blocked(self.build(), 'Supplier->Manila')

    def test_missing_inbound_evidence_blocks(self):
        self.events['DECENTRALIZED'] = pd.DataFrame()
        self.assert_blocked(self.build(), 'Supplier->Manila')

    def test_missing_components_and_horizon_block(self):
        original = self.costs.copy()
        for column in ['Customer_Delivery_Transportation_Cost_Provisional',
                       'Stock_Transfer_Transportation_Cost', 'Other_Approved_Logistics_Cost',
                       'Simulation_Horizon_Days', 'Average_Inventory_Value']:
            with self.subTest(column=column):
                self.costs = original.copy(); self.costs.loc[0, column] = np.nan
                self.assertEqual(self.build().iloc[0].Scenario_Comparable_Status, 'NOT_READY')
                self.assertTrue(pd.isna(self.build().iloc[0].Scenario_Comparable_Logistics_Cost))

    def test_single_scenario_cannot_claim_common_costs(self):
        self.costs = self.costs.iloc[[0]]
        self.assert_blocked(self.build(), 'Supplier->Manila')

    def test_strict_build_stays_not_ready_with_proposed_rate(self):
        snapshot = pd.DataFrame([dict(Product_ID='KNOWN', Hub_ID='MANILA', Average_On_Hand=10,
                                     Availability_Tracked_Days=364)])
        built = build_cost_summary(scenario='CENTRALIZED', events=self.events['CENTRALIZED'],
            inventory_snapshot=snapshot, product_master=self.pm, route_master=pd.DataFrame(),
            operating_cost_reference=pd.DataFrame(), assumption_register=self.register)
        row = built.summary.iloc[0]
        self.assertEqual(row.TLC_Status, 'NOT_READY')
        self.assertEqual(row.Inventory_Holding_Status, 'NOT_READY')
        self.assertTrue(pd.isna(row.Inventory_Holding_Cost))
        self.assertTrue(pd.isna(row.Total_Logistics_Cost))

    def test_cost_only_winner_and_tie(self):
        result = self.build()
        self.assertEqual(comparable_cost_winner(result), ('DECENTRALIZED', 'PROVISIONAL'))
        result['Scenario_Comparable_Status'] = 'READY'
        self.assertEqual(comparable_cost_winner(result), ('DECENTRALIZED', 'READY'))
        result['Scenario_Comparable_Logistics_Cost'] = 100
        self.assertEqual(comparable_cost_winner(result), (None, 'READY'))
        result.loc[0, 'Scenario_Comparable_Status'] = 'NOT_READY'
        self.assertEqual(comparable_cost_winner(result), (None, 'NOT_READY'))

    def test_mocked_persistence_preserves_blockers_and_final_placeholder(self):
        # Exercise the importer using mocked storage, with no database or run inserted.
        from database.import_simulation_outputs import import_simulation_outputs
        from analytics.simulation.runner import demand_workload_hash
        from database.models import Recommendation
        demand = pd.DataFrame([dict(Product_ID='KNOWN', Region='NCR',
            Forecast_Week='2026-01-04', Regional_Forecast_Qty=1, Simulation_Eligible_Flag=True)])
        workload_hash = demand_workload_hash(demand)
        summary = pd.DataFrame([dict(Scenario=scenario, Random_Seed=42,
            Demand_Workload_SHA256=workload_hash) for scenario in ['CENTRALIZED', 'DECENTRALIZED']])
        kpis = pd.DataFrame([dict(Scenario=scenario, KPI='Lead Time', Value=1,
            Status='READY', Unit='DAYS') for scenario in ['CENTRALIZED', 'DECENTRALIZED']])
        for blocked in [False, True]:
            with self.subTest(blocked=blocked):
                costs = self.build()
                if blocked:
                    costs['Scenario_Comparable_Status'] = 'NOT_READY'
                    costs['Scenario_Comparable_Logistics_Cost'] = np.nan
                    costs['Scenario_Comparable_Blockers'] = 'inbound mismatch'
                frames = {'run_summary': summary, 'kpi_comparison': kpis,
                          'cost_comparison': costs, 'demand_input': demand}
                bundle = MagicMock()
                bundle.content.side_effect = lambda key: json.dumps(manuscript_rule()).encode() if key=="scoring_rule" else frames[key].to_csv(index=False).encode()
                db = MagicMock()
                session = MagicMock(); session.__enter__.return_value = db
                transaction = MagicMock()
                with patch('database.import_simulation_outputs.ensure_evaluation_schema'), \
                     patch('database.import_simulation_outputs.checked_database_path'), \
                     patch('database.import_simulation_outputs.snapshot_bundle', return_value=bundle), \
                     patch('database.import_simulation_outputs.import_transaction', return_value=transaction), \
                     patch('database.import_simulation_outputs.Session', return_value=session), \
                     patch('database.import_simulation_outputs.validate_forecast_link'), \
                     patch('database.import_simulation_outputs.find_import', return_value=None), \
                     patch('database.import_simulation_outputs.register_import'):
                    import_simulation_outputs(database_path='unused', forecast_run_id=1,
                        summary_path='unused', kpi_path='unused', cost_path='unused',
                        demand_path='unused', archive_dir='unused')
                records = [call.args[0] for call in db.add.call_args_list]
                comparable = [r for r in records if isinstance(r, CostResult)
                              and r.cost_code == 'SCENARIO_COMPARABLE_LOGISTICS_COST']
                self.assertEqual(len(comparable), 2)
                for record in comparable:
                    self.assertEqual(record.status, 'NOT_READY' if blocked else 'PROVISIONAL')
                    self.assertEqual(record.blocker_message, 'inbound mismatch' if blocked else None)
                    self.assertEqual(record.provisional_flag, not blocked)
                    self.assertTrue(record.notes)
                    if blocked: self.assertIsNone(record.amount)
                recommendation = next(r for r in records if isinstance(r, Recommendation))
                self.assertIsNone(recommendation.recommended_scenario)
                self.assertEqual(recommendation.status, 'NOT_READY')
                self.assertEqual(recommendation.cost_winner, None if blocked else 'DECENTRALIZED')
                self.assertEqual(recommendation.cost_comparison_status, 'NOT_READY' if blocked else 'PROVISIONAL')
                self.assertTrue(any(isinstance(r, CostResult) and r.cost_code=='TOTAL_LOGISTICS_COST' for r in records))

    def test_generic_api_returns_new_cost_code_without_database_run(self):
        definition = next(d for d in COST_DEFINITIONS if d['code']=='SCENARIO_COMPARABLE_LOGISTICS_COST')
        self.assertEqual(definition['amount'], 'Scenario_Comparable_Logistics_Cost')
        cost = CostResult(cost_code=definition['code'], cost_name=definition['name'], amount=123,
                          currency='PHP', status='PROVISIONAL', provisional_flag=True,
                          blocker_message=None, notes='Pending approval')
        scenario = ScenarioResult(scenario_result_id=7, scenario_name='CENTRALIZED', status='READY')
        run = SimulationRun(simulation_run_id=9, status='READY')
        db = MagicMock()
        def query(model):
            mock = MagicMock()
            if model is SimulationRun: mock.filter.return_value.first.return_value = run
            if model is ScenarioResult: mock.filter.return_value.order_by.return_value.all.return_value = [scenario]
            if model is CostResult: mock.filter.return_value.order_by.return_value.all.return_value = [cost]
            return mock
        db.query.side_effect = query
        response = get_simulation_costs(9, db)
        self.assertEqual(response['scenarios'][0]['costs'][0]['code'], definition['code'])
        self.assertEqual(response['scenarios'][0]['costs'][0]['status'], 'PROVISIONAL')


if __name__ == '__main__':
    unittest.main()
