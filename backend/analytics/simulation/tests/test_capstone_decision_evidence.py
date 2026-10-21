"""Synthetic evidence recovery/decision fixtures; no operational data writes."""
import json
import math
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from services.capstone_evidence import recover_evidence
from services.capstone_decision import conditional_preference, sensitivity_support, ALIGNED
from services.capstone_simulation import compare_capstone, evaluate_capstone
from services.capstone_results import comparison_decision
from analytics.simulation.tests import test_capstone_scenario as scenario_fixtures
from analytics.simulation.tests import test_weighted_evaluation as score_fixtures
from analytics.simulation.weighted_evaluation import build_weighted_evaluation


BINDING = dict(Central_Inputs_SHA256='synthetic-central', Direct_Inputs_SHA256='synthetic-direct')


class RecoveryTests(unittest.TestCase):
    def products(self):
        return pd.DataFrame([dict(Product_ID='SYNTHETIC', UOM='BOX', Unit_Cost=12., Cost_Source=None, Cost_Ready_Flag=True)])

    def reference(self):
        return pd.DataFrame([{'New Product Id':'SYNTHETIC', 'UOM':'BOX', 'Landed Cost':12., 'Landed_Cost_Status':'VALID'}])

    def test_exact_product_uom_value_recovery_is_copy_only_and_idempotent(self):
        products = self.products()
        tables = dict(product_master=products, product_cost_reference=self.reference())
        recovered, audit = recover_evidence(tables)
        self.assertEqual(audit['Product_Cost_Sources_Recovered'], 1)
        self.assertEqual(recovered['product_master'].iloc[0].Cost_Source, 'PRODUCT_MASTER_LANDED_COST')
        self.assertIsNone(products.iloc[0].Cost_Source)
        again, audit = recover_evidence(recovered)
        self.assertEqual(audit['Product_Cost_Sources_Recovered'], 0)
        assert_frame_equal(again['product_master'], recovered['product_master'])

    def test_wrong_uom_value_or_ambiguous_source_never_recovers(self):
        for reference in [self.reference().assign(UOM='PC'), self.reference().assign(**{'Landed Cost':13.}),
                          pd.concat([self.reference(), self.reference()])]:
            _, audit = recover_evidence(dict(product_master=self.products(), product_cost_reference=reference))
            self.assertEqual(audit['Product_Cost_Sources_Recovered'], 0)

    def test_unknown_or_foreign_generic_purchase_currency_blocks_only_cost(self):
        for currency, ready in [(None, False), ('USD', False), ('PHP', True)]:
            product = self.products().assign(Cost_Source='PRODUCT_MASTER_READY_PURCHASE_PRICE',
                Source_Purchase_Currency=currency, Simulation_Eligible_Flag=True)
            recovered, _ = recover_evidence(dict(product_master=product))
            row = recovered['product_master'].iloc[0]
            self.assertEqual(row.Cost_Ready_Flag, ready)
            self.assertEqual(row.Unit_Cost, 12.)
            self.assertTrue(row.Simulation_Eligible_Flag)
            self.assertTrue(product.iloc[0].Cost_Ready_Flag)

    def billing(self):
        rows=[]
        for document, value, used in [('Sales Invoice', 10., True), ('Stock Transfer', 20., True),
            ('Sales Invoice / Transfer', 30., True), (None, 40., True), ('Sales Invoice', 999., False)]:
            rows.append(dict(Route_ID='SYNTHETIC_ROUTE', Origin_Normalized='MANILA', Destination_Normalized='CEBU',
                Transport_Mode_Normalized='AIR', Logistics_Provider_Normalized='SYNTHETIC_PROVIDER',
                Cost_Reference_Use_Flag=used, Document_Type=document, Billing_Amount=value, Shipment_Quantity=1.,
                Actual_Weight=1., Volumetric_Weight_or_CBM=1., Air_Chargeable_Weight_Reference=1.,
                Air_Cost_Per_Chargeable_Weight=value, Shipment_Date=pd.Timestamp('2025-01-01')))
        return pd.DataFrame(rows)

    def routes(self):
        return pd.DataFrame([dict(Movement_Type='DELIVERY_FREIGHT', Origin='MANILA', Destination='CEBU',
            Transport_Mode='AIR', Logistics_Provider='SYNTHETIC_PROVIDER', Historical_Shipment_Count=4,
            Typical_Cost=25., Cost_Ready_Flag=True)])

    def test_four_document_categories_no_rate_replacement_or_approval(self):
        routes = self.routes()
        recovered, audit = recover_evidence(dict(route_master=routes, billing_transactions=self.billing()))
        row = recovered['route_master'].iloc[0]
        self.assertEqual(audit['Route_Provenance_Rows_Recovered'], 1)
        for field in ['Sales_Only_Record_Count', 'Transfer_Only_Record_Count',
                      'Mixed_Document_Record_Count', 'Other_Unclassified_Record_Count']:
            self.assertEqual(row[field], 1)
        self.assertEqual(row.Sales_Only_Median_Billing_Amount, 10.)
        self.assertEqual(row.Typical_Cost, 25.)
        self.assertTrue(row.Customer_Delivery_Evidence_Review_Status.startswith('REVIEW_REQUIRED'))
        self.assertNotIn('Sales_Only_Record_Count', routes)
        _, again = recover_evidence(recovered)
        self.assertEqual(again['Route_Provenance_Rows_Recovered'], 0)

    def test_stale_route_or_transfer_never_recovers_delivery_evidence(self):
        for routes in [self.routes().assign(Typical_Cost=24.), self.routes().assign(Movement_Type='TRANSFER_REPLENISHMENT')]:
            _, audit = recover_evidence(dict(route_master=routes, billing_transactions=self.billing()))
            self.assertEqual(audit['Route_Provenance_Rows_Recovered'], 0)

    def test_only_one_ulp_representation_difference_is_accepted(self):
        routes = self.routes().assign(Typical_Cost=math.nextafter(25., math.inf))
        recovered, summary = recover_evidence(dict(route_master=routes, billing_transactions=self.billing()))
        self.assertEqual(summary['Route_Provenance_Rows_Recovered'], 1)
        self.assertEqual(recovered['route_master'].Typical_Cost.iloc[0], routes.Typical_Cost.iloc[0])
        routes['Typical_Cost'] = math.nextafter(routes.Typical_Cost.iloc[0], math.inf)
        _, summary = recover_evidence(dict(route_master=routes, billing_transactions=self.billing()))
        self.assertEqual(summary['Route_Provenance_Rows_Recovered'], 0)



class DecisionTests(unittest.TestCase):
    def setUp(self):
        fixture = score_fixtures.WeightedEvaluationTests(); fixture.setUp()
        self.costs, self.kpis = fixture.costs, fixture.kpis
        self.rule = score_fixtures.approved_test_rule()
        self.acceptance = [dict(**BINDING, Assumptions_Reference='SYNTHETIC_POLICY', Acceptance_Reference='TEST_ONLY',
            Accepted_By='SYNTHETIC_ADVISER', Status='ACCEPTED_FOR_SCENARIO_ANALYSIS', Incomplete_Order_Lead_Time_Accepted=True)]
        self.diagnostics = {'CENTRALIZED':dict(Incomplete_Orders=1), 'DECENTRALIZED':dict(Incomplete_Orders=0)}

    def weighted(self):
        return build_weighted_evaluation(self.costs, self.kpis, scoring_rule=self.rule)

    def test_conditional_complete_pair_never_promotes_strict_recommendation(self):
        result = conditional_preference(self.weighted(), ALIGNED, self.acceptance, BINDING, self.diagnostics)
        self.assertEqual(result['Status'], 'CONDITIONAL_SCENARIO_PREFERENCE')
        self.assertEqual(result['Strict_Recommendation_Status'], 'NOT_READY')
        self.assertIn('DECENTRALIZED', result['Preferred_Scenario'])
        original = self.costs.copy(deep=True)
        self.costs.loc[0, 'TLC_Status'] = 'NOT_READY'
        result = conditional_preference(self.weighted(), ALIGNED, self.acceptance, BINDING, self.diagnostics)
        self.assertEqual(result['Status'], 'NOT_READY')
        self.assertEqual(original.loc[0, 'TLC_Status'], 'READY')

    def test_missing_kpi_normalization_alignment_and_assumptions_block(self):
        complete = self.weighted()
        for status, acceptance, binding in [('INCOMPATIBLE', self.acceptance, BINDING),
                (ALIGNED, [], BINDING), (ALIGNED, self.acceptance, BINDING | {'Direct_Inputs_SHA256':'wrong'})]:
            result = conditional_preference(complete, status, acceptance, binding, self.diagnostics)
            self.assertEqual(result['Status'], 'NOT_READY')
        self.acceptance[0]['Incomplete_Order_Lead_Time_Accepted'] = False
        self.assertEqual(conditional_preference(complete, ALIGNED, self.acceptance, BINDING, self.diagnostics)['Status'], 'NOT_READY')
        self.kpis = self.kpis[self.kpis.KPI_Code.ne('RESOURCE_UTILIZATION')]
        self.assertEqual(self.weighted()['evaluation_status'], 'NOT_READY')
        self.rule['items'][0]['normalization_method'] = 'TWO_SCENARIO_MIN_MAX'
        self.assertEqual(self.weighted()['evaluation_status'], 'NOT_READY')

    def test_incompatible_pair_cannot_expose_ready_weighted_totals(self):
        left = self.costs[self.costs.Scenario.eq('CENTRALIZED')]
        right = self.costs[self.costs.Scenario.eq('DECENTRALIZED')]
        rec, service, weighted = comparison_decision(left, right,
            self.kpis[self.kpis.Scenario.eq('CENTRALIZED')],
            self.kpis[self.kpis.Scenario.eq('DECENTRALIZED')],
            'INCOMPATIBLE', scoring_rule=self.rule)
        self.assertEqual(weighted['evaluation_status'], 'NOT_READY')
        self.assertIsNone(weighted['score_difference'])
        self.assertTrue(all(s['overall_score'] is None for s in weighted['scenarios']))
        self.assertIn('SCENARIO_METHODOLOGY_NOT_ALIGNED', rec['Blockers'])
        self.assertEqual(service['Status'], 'NOT_READY')

    def case(self, **changes):
        return dict(Dimension='INBOUND_FREIGHT', Range_Min=0., Range_Max=20., Delta_Intercept_PHP=-10.,
            Delta_Slope_PHP_Per_Unit=1., Parameter_Unit='PHP_PER_SHIPMENT', Evidence_Source='SYNTHETIC_ONLY',
            Acceptance_Reference='SYNTHETIC_ONLY', Status='ACCEPTED_FOR_SCENARIO_ANALYSIS',
            Cost_Boundary='COMPLETE_PAIRED_LOGISTICS_COSTS', **BINDING) | changes

    def test_supported_cost_switch_and_missing_other_ranges(self):
        results = sensitivity_support([self.case()], ALIGNED, BINDING)
        inbound = next(r for r in results if r['Dimension']=='INBOUND_FREIGHT')
        self.assertEqual(inbound['Switching_Threshold'], 10.)
        self.assertTrue(inbound['Preferred_Scenario_Changes'])
        self.assertEqual(inbound['Delta_Cost_PHP_At_Range_Ends'], [-10., 10.])
        self.assertEqual(inbound['Overall_Recommendation_Status'], 'NOT_READY')
        self.assertTrue(all(r['Status']=='NOT_READY' for r in results if r is not inbound))

    def test_invalid_ranges_unknown_boundary_unbound_and_overflow_block(self):
        for change in [dict(Range_Min=20.), dict(Range_Max=float('inf')), dict(Range_Min=True),
            dict(Cost_Boundary='KNOWN_SUBTOTAL'), dict(Direct_Inputs_SHA256='wrong'),
            dict(Delta_Slope_PHP_Per_Unit=1e308), dict(Acceptance_Reference='')]:
            result = sensitivity_support([self.case(**change)], ALIGNED, BINDING)[1]
            self.assertEqual(result['Status'], 'NOT_READY')
            self.assertIsNone(result['Switching_Threshold'])

    def test_no_switch_flat_equation_and_boundary_tie(self):
        flat = sensitivity_support([self.case(Delta_Slope_PHP_Per_Unit=0.)], ALIGNED, BINDING)[1]
        self.assertFalse(flat['Preferred_Scenario_Changes'])
        self.assertIsNone(flat['Switching_Threshold'])
        boundary = sensitivity_support([self.case(Range_Max=10.)], ALIGNED, BINDING)[1]
        self.assertEqual(boundary['Switching_Threshold'], 10.)
        self.assertFalse(boundary['Preferred_Scenario_Changes'])

    def test_scoring_variants_preserve_weights_and_require_same_inputs(self):
        from services.capstone_decision import scoring_sensitivity
        variant = dict(Variant_ID='SYNTHETIC_FIXED_SCALE', Rule_JSON=json.dumps(self.rule),
                       Acceptance_Reference='TEST_ONLY', **BINDING)
        result = scoring_sensitivity([variant], costs=self.costs, kpis=self.kpis,
            baseline=self.weighted(), comparison_status=ALIGNED, fingerprints=BINDING)
        self.assertEqual(result['Status'], 'SUPPORTED_SCORING_VARIANTS')
        self.assertFalse(result['Variants'][0]['Preferred_Scenario_Changes'])
        variant['Direct_Inputs_SHA256'] = 'wrong'
        result = scoring_sensitivity([variant], costs=self.costs, kpis=self.kpis,
            baseline=self.weighted(), comparison_status=ALIGNED, fingerprints=BINDING)
        self.assertEqual(result['Status'], 'NOT_READY')

    def test_blank_normalization_provenance_and_boolean_bounds_block(self):
        self.rule['items'][0]['normalization_provenance'] = ' '
        self.assertEqual(self.weighted()['evaluation_status'], 'NOT_READY')
        self.rule = score_fixtures.approved_test_rule()
        self.rule['items'][0]['normalization_parameters']['lower_bound'] = False
        self.assertEqual(self.weighted()['evaluation_status'], 'NOT_READY')



class PairedIntegrationTests(unittest.TestCase):
    def setUp(self):
        fixture = scenario_fixtures.CapstoneTests(); fixture.setUp()
        self.tables = fixture.tables

    def test_pair_diagnostics_approved_scales_and_missing_costs_keep_not_ready(self):
        from analytics.simulation.engine import MedTekSimulation
        snapshots = {k:v.copy(deep=True) for k,v in self.tables.items()}
        self.tables['decision_rules'] = pd.DataFrame([dict(Rule_JSON=json.dumps(score_fixtures.approved_test_rule()))])
        pair = compare_capstone(self.tables, random_seed=73, central_random_seed=42)
        evidence = pair['Decision_Evidence']
        self.assertEqual(pair['Final_Recommendation_Status'], 'NOT_READY')
        self.assertEqual(pair['Weighted_Evaluation']['normalization_blockers'], [])
        self.assertEqual(evidence['Conditional_Preference']['Status'], 'NOT_READY')
        self.assertEqual(len(evidence['Financial_Cost_Breakdown']), 2)
        self.assertEqual(sum(evidence['Weights_Percent'].values()), 100)
        for row in evidence['Order_Diagnostics'].values():
            self.assertEqual(row['Completed_Orders']+row['Incomplete_Orders'], row['Logical_Orders'])
            self.assertEqual(row['Stockout_Scoring_Criterion'], 'STOCKOUT_EVENT_RATE')
        for key, snapshot in snapshots.items():
            assert_frame_equal(self.tables[key], snapshot)
        self.assertEqual(MedTekSimulation.quantity_epsilon, 1e-9)

    def test_recovery_is_used_by_evaluation_costing_without_changing_demand(self):
        self.tables['product_master'] = self.tables['product_master'].assign(UOM='BOX', Unit_Cost=12.,
            Cost_Source='PRODUCT_MASTER_READY_PURCHASE_PRICE', Cost_Ready_Flag=True, Source_Purchase_Currency=None)
        result = evaluate_capstone(self.tables, random_seed=73)
        self.assertGreater(int(result.integrated_costs.Currency_Readiness_Blocked.iloc[0]), 0)
        self.assertEqual(result.integrated_costs.TLC_Status.iloc[0], 'NOT_READY')
        self.assertTrue(self.tables['product_master'].Cost_Ready_Flag.all())


    def test_product_lineage_recovery_does_not_add_or_duplicate_costs(self):
        product = self.tables['product_master'].assign(UOM='BOX', Unit_Cost=12., Cost_Source=None, Cost_Ready_Flag=True)
        self.tables['product_master'] = product
        before = evaluate_capstone(self.tables, random_seed=73)
        self.tables['product_cost_reference'] = pd.DataFrame([{'New Product Id': row.Product_ID, 'UOM':'BOX',
            'Landed Cost':12., 'Landed_Cost_Status':'VALID'} for row in product.itertuples()])
        after = evaluate_capstone(self.tables, random_seed=73)
        self.assertEqual(after.integrated_costs.Product_Cost_Sources_Recovered.iloc[0], len(product))
        for column in before.integrated_costs:
            if column not in ['Product_Cost_Sources_Recovered']:
                pd.testing.assert_series_equal(before.integrated_costs[column], after.integrated_costs[column])
        assert_frame_equal(before.events, after.events)


    def test_approved_capacity_rows_still_block_aggregate_overflow(self):
        from services.capstone_results import validated_resources
        from analytics.simulation.direct_supplier_hub_methodology import workload_fingerprint
        rows = [dict(Scenario='CENTRALIZED', Resource_ID=key, Hub_ID='MANILA', Busy_Time=1e308,
            Available_Time=1e308, Time_Unit='HOURS', Window_Start_Day=0., Window_End_Day=7.,
            Demand_Workload_SHA256=workload_fingerprint(self.tables['demand'], quantity_epsilon=0),
            Evidence_Source='SYNTHETIC_ONLY', Approval_Status='APPROVED', Approval_Reference='TEST_ONLY',
            Approved_By='SYNTHETIC') for key in ['R1','R2']]
        self.tables['resource_summary'] = pd.DataFrame(rows)
        resource, blockers = validated_resources(self.tables, 'CENTRALIZED', self.tables['demand'], 7., receiving_hubs={'MANILA'})
        self.assertIsNone(resource)
        self.assertEqual(blockers, ['RESOURCE_AGGREGATE_TIME_OVERFLOW'])
