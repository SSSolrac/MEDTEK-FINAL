"""Synthetic methodology regressions only; no production runs or writes."""
from dataclasses import replace
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.direct_supplier_hub_fulfillment import DirectSupplierHubFulfillment
from analytics.simulation.direct_supplier_hub_methodology import (
    CLIENT_RANGES, canonical_workload, validate_methodology_pair, validated_customer_rules, workload_fingerprint,
)
from analytics.simulation.direct_supplier_hub_engine import DirectHubInputError
from analytics.simulation.tests import test_direct_supplier_hub_fulfillment as fixtures
from analytics.simulation.tests import test_comparable_cost as comparable_fixtures
from analytics.simulation.tests.current_fixtures import lead_rules, policy_df, mapping_df
from analytics.simulation.engine import MedTekSimulation
from analytics.simulation import kpi


class DirectHubMethodologyTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        self.inputs = fixture.inputs
        self.inputs['customer_routes'] = self.inputs['customer_routes'].drop(columns=['Transit_Days', 'On_Time_Threshold_Days'])
        self.inputs['fulfillment_policy']['Customer_Mode_Proxy_Approval_Reference'] = 'TEST_ONLY_PROXY_APPROVAL'
        self.inputs.update(delivery_method=CLIENT_RANGES, client_lead_time_rules=lead_rules(), random_seed=42)
        self.comparison = pd.DataFrame([dict(Inventory_State_Scope_Approval_Reference='TEST_ONLY_STATES',
            Opening_Inventory_Approval_Reference='TEST_ONLY_OPENINGS', Replenishment_Plan_Approval_Reference='TEST_ONLY_PLANS',
            Random_Streams_Policy='INDEPENDENT_STREAMS_SAME_DISTRIBUTION', Evidence_Source='TEST_ONLY_METHOD_COMPARISON',
            Approval_Status='APPROVED', Approval_Reference='TEST_ONLY_APPROVAL', Approved_By='TEST_ONLY_APPROVER')])

    def make(self, **changes):
        return DirectSupplierHubFulfillment(**(self.inputs | changes))

    def central(self, **changes):
        kwargs = dict(scenario='CENTRALIZED', demand=self.inputs['demand'], inventory_policy=policy_df(),
                      hub_region_map=mapping_df(), client_lead_time_rules=lead_rules(), random_seed=42)
        simulation = MedTekSimulation(**(kwargs | changes)); simulation.run()
        return simulation

    def failed_input(self, code, **changes):
        with self.assertRaises(DirectHubInputError) as caught:
            self.make(**changes)
        self.assertIn(code, set(caught.exception.report.Check_ID))

    def test_legacy_sampling_and_deadlines_are_reused_without_changing_kpis(self):
        result = self.make().run_isolated()
        delivery = result.events[result.events.Event_Type.eq('DELIVERY_COMPLETED')]
        self.assertTrue(delivery.Transit_Time_Days.between(1, 2).all())
        self.assertTrue(delivery.On_Time_Threshold_Days.eq(2).all())
        self.assertFalse(delivery.Mode_Selection_Basis.eq('EXPLICIT_APPROVED_CUSTOMER_ROUTE').any())
        self.assertAlmostEqual(kpi.calculate_lead_time(result.events).value,
            kpi._logical_customer_orders(result.events).Completion_Lead_Time_Days.mean())
        self.assertAlmostEqual(kpi.calculate_otif(result.events).value,
            100 * kpi._logical_customer_orders(result.events).OTIF_Flag.mean())
        self.assertTrue(result.inventory.Availability_Tracked_Days.eq(14).all())

    def test_seeded_alignment_is_reproducible_and_preserves_demand(self):
        before = self.inputs['demand'].copy(deep=True)
        first = self.make().run_isolated(); second = self.make().run_isolated()
        assert_frame_equal(first.events, second.events)
        assert_frame_equal(before, self.inputs['demand'])
        self.assertEqual(first.events.loc[first.events.Event_Type.eq('DEMAND_ARRIVAL'), 'Quantity'].sum(), 12.)
        self.assertEqual(first.methodology_evidence['Demand_Workload_SHA256'], workload_fingerprint(before))

    def test_pair_alignment_requires_actual_denominators_rules_and_approval(self):
        central, direct = self.central(), self.make().run_isolated()
        result = validate_methodology_pair(central, direct, comparison_policy=self.comparison)
        self.assertEqual(result.status, 'ALIGNED_FOR_ISOLATED_EVALUATION', result.report.to_string())
        self.assertEqual(result.production_status, 'NOT_READY')
        self.assertEqual(direct.readiness['TLC_Status'], 'NOT_READY')
        self.assertEqual(direct.kpi_summary.set_index('KPI').loc['Resource Utilization', 'Status'], 'NOT_READY')

    def test_fixed_route_phase2c_remains_available_but_not_silently_comparable(self):
        fixture = fixtures.DirectHubFulfillmentTests(); fixture.setUp()
        fixed = DirectSupplierHubFulfillment(**fixture.inputs).run_isolated()
        report = validate_methodology_pair(self.central(), fixed, comparison_policy=self.comparison)
        self.assertEqual(report.status, 'NOT_READY')
        self.assertEqual(report.report.set_index('Check_ID').loc['SAME_DELIVERY_METHOD', 'Status'], 'FAIL')

    def test_missing_rule_proxy_approval_or_seed_cannot_use_runtime_defaults(self):
        self.failed_input('CLIENT_RULES_REQUIRED', client_lead_time_rules=None)
        self.failed_input('RANDOM_SEED_REQUIRED', random_seed=None)
        self.failed_input('RANDOM_SEED_REQUIRED', random_seed=1.5)
        policy = self.inputs['fulfillment_policy'].drop(columns='Customer_Mode_Proxy_Approval_Reference')
        self.failed_input('CUSTOMER_MODE_PROXY_APPROVAL', fulfillment_policy=policy)

    def test_unsupported_or_changed_client_rules_block(self):
        for field, value, code in [('Max_Lead_Time_Days', 3., 'CLIENT_RULE_ALIGNMENT'),
                                   ('Status', 'PROPOSED', 'CLIENT_RULE_EVIDENCE'),
                                   ('Direct_Model_Use_Flag', False, 'CLIENT_RULE_EVIDENCE')]:
            rules = lead_rules().astype(object)
            row = rules.index[rules.Movement_Class.eq('MANILA_TO_CUSTOMER') & rules.Transport_Mode.eq('LAND')][0]
            rules.loc[row, field] = value
            self.failed_input(code, client_lead_time_rules=rules)
        rules = lead_rules(); self.failed_input('CLIENT_RULE_COVERAGE', client_lead_time_rules=rules[~rules.Transport_Mode.eq('SEA')])

    def test_fixed_overrides_or_different_modes_cannot_be_silently_ignored(self):
        routes = self.inputs['customer_routes'].copy(); routes['Transit_Days'] = 1.
        self.failed_input('AMBIGUOUS_CUSTOMER_RULE', customer_routes=routes)
        routes = self.inputs['customer_routes'].copy(); routes.loc[routes.Hub_ID.eq('CEBU'), 'Transport_Mode'] = 'SEA'
        self.failed_input('CUSTOMER_MODE_ALIGNMENT', customer_routes=routes)

    def test_workload_and_period_changes_are_comparison_blockers(self):
        direct = self.make().run_isolated()
        for field, value in [('Regional_Forecast_Qty', 5.), ('Forecast_Week', '2026-01-06')]:
            demand = self.inputs['demand'].copy(); demand.loc[0, field] = value
            report = validate_methodology_pair(self.central(demand=demand), direct, comparison_policy=self.comparison)
            self.assertEqual(report.report.set_index('Check_ID').loc['SAME_WORKLOAD', 'Status'], 'FAIL')

    def test_event_duplication_or_shifted_time_blocks_actual_denominators(self):
        direct = self.make().run_isolated()
        duplicate = direct.events[direct.events.Event_Type.eq('DEMAND_ARRIVAL')].iloc[:1]
        bad = replace(direct, events=pd.concat([direct.events, duplicate], ignore_index=True))
        self.assertEqual(validate_methodology_pair(self.central(), bad, comparison_policy=self.comparison).status, 'NOT_READY')
        events = direct.events.copy(); events.loc[events.Event_Type.eq('DEMAND_ARRIVAL'), 'Simulation_Day'] += 1
        bad = replace(direct, events=events)
        report = validate_methodology_pair(self.central(), bad, comparison_policy=self.comparison)
        self.assertEqual(report.report.set_index('Check_ID').loc['DIRECT_TIMESTAMPS', 'Status'], 'FAIL')

    def test_different_partial_or_same_day_rules_require_resolution(self):
        direct = self.make().run_isolated()
        report = validate_methodology_pair(self.central(allow_partial_fulfillment=False), direct, comparison_policy=self.comparison)
        self.assertEqual(report.report.set_index('Check_ID').loc['SAME_PARTIAL_FILL', 'Status'], 'FAIL')
        policy = self.inputs['fulfillment_policy'].copy(); policy['Same_Day_Event_Priority'] = 'DEMAND_BEFORE_RECEIPTS'
        direct = self.make(fulfillment_policy=policy).run_isolated()
        report = validate_methodology_pair(self.central(), direct, comparison_policy=self.comparison)
        self.assertEqual(report.report.set_index('Check_ID').loc['SAME_EVENT_PRIORITY', 'Status'], 'FAIL')

    def test_unapproved_state_opening_or_random_stream_comparison_blocks(self):
        for field in self.comparison.columns:
            policy = self.comparison.copy(); policy[field] = ''
            self.assertEqual(validate_methodology_pair(self.central(), self.make().run_isolated(), comparison_policy=policy).status, 'NOT_READY')

    def test_workload_hash_detects_small_changes_and_duplicate_rows(self):
        demand = self.inputs['demand']; changed = demand.copy(); changed.loc[0, 'Regional_Forecast_Qty'] += 1e-12
        self.assertNotEqual(workload_fingerprint(demand), workload_fingerprint(changed))
        with self.assertRaises(DirectHubInputError):
            canonical_workload(pd.concat([demand, demand.iloc[:1]], ignore_index=True))


class DirectInboundCancellationRegressionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = comparable_fixtures.ComparableCostTests()
        self.fixture.setUp()

    def test_matching_manila_subset_does_not_hide_extra_supplier_hub_movements(self):
        fixture = self.fixture
        frame = fixture.events['DECENTRALIZED']
        extra = frame.assign(Hub_ID='CEBU', Primary_Hub='CEBU', Movement_Class='SUPPLIER_TO_SATELLITE')
        fixture.events['DECENTRALIZED'] = pd.concat([frame, extra], ignore_index=True)
        result = fixture.build()
        self.assertTrue(result.Scenario_Comparable_Status.eq('NOT_READY').all())
        self.assertFalse(result.Common_Supplier_Inbound_Verified.any())
        self.assertTrue(result.TLC_Status.eq('NOT_READY').all())

    def test_direct_topology_cannot_be_relabelled_as_legacy_for_cost_cancellation(self):
        fixture = self.fixture
        fixture.events['DECENTRALIZED']['Topology'] = 'SUPPLIER_DIRECT_TO_HUB'
        self.assertFalse(fixture.build().Common_Supplier_Inbound_Verified.any())
