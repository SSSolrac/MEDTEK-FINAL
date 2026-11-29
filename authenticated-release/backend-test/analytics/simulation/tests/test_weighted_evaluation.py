"""Synthetic approved references are test fixtures, never production bounds."""
from copy import deepcopy
import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from analytics.simulation.scoring_rules import manuscript_rule, WEIGHTS, DIRECTIONS
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from analytics.simulation.recommendation import build_recommendation, build_manuscript_recommendation
from analytics.simulation.kpi import build_kpi_summary
from pathlib import Path


def approved_test_rule():
    rule=manuscript_rule();rule.update(scoring_rule_version='SYNTHETIC_FIXED_TEST_V1',status='APPROVED',provenance='TEST_FIXTURE_ONLY')
    for item in rule['items']:
        item.update(normalization_status='APPROVED',normalization_provenance='SYNTHETIC_TEST_REFERENCES',notes='Only synthetic unit-test bounds.')
        if item['direction']=='TARGET_RANGE':
            item['normalization_method']='FIXED_TARGET_RANGE'
            item['normalization_parameters']={'minimum_reference':0,'target_lower':75,'target_upper':85,'maximum_reference':100,'clamp':True}
        else:
            item['normalization_method']='FIXED_REFERENCE_LINEAR'
            item['normalization_parameters']={'lower_bound':0,'upper_bound':100,'clamp':True}
    return rule


class WeightedEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.costs=pd.DataFrame([dict(Scenario=s,Total_Logistics_Cost=value,TLC_Status='READY',
            Scenario_Comparable_Logistics_Cost=value,Scenario_Comparable_Status='READY') for s,value in [('CENTRALIZED',60.),('DECENTRALIZED',40.)]])
        rows=[]
        for s in ['CENTRALIZED','DECENTRALIZED']:
            for code,value in [('LEAD_TIME',10.),('DELIVERY_SERVICE_LEVEL_OTIF',95.),('ORDER_FULFILLMENT_RATE',97.),
                               ('PRODUCT_AVAILABILITY',95.),('STOCKOUT_EVENT_RATE',3.),('RESOURCE_UTILIZATION',80.)]:
                rows.append(dict(Scenario=s,KPI_Code=code,Value=value,Status='READY',Unit='days' if code=='LEAD_TIME' else '%'))
        self.kpis=pd.DataFrame(rows)

    def evaluate(self,rule=None):return build_weighted_evaluation(self.costs,self.kpis,scoring_rule=rule)
    def item(self,evaluation,code,scenario='CENTRALIZED'):
        return next(i for s in evaluation['scenarios'] if s['scenario']==scenario for i in s['items'] if i['kpi_code']==code)

    def test_exact_weights_sum_to_100(self):
        self.assertEqual(WEIGHTS,{'TOTAL_LOGISTICS_COST':30,'DELIVERY_SERVICE_LEVEL_OTIF':20,'LEAD_TIME':15,
            'ORDER_FULFILLMENT_RATE':15,'PRODUCT_AVAILABILITY':10,'STOCKOUT_EVENT_RATE':5,'RESOURCE_UTILIZATION':5})
        self.assertEqual(sum(WEIGHTS.values()),100)

    def test_exact_directions(self):
        self.assertEqual(DIRECTIONS,dict(TOTAL_LOGISTICS_COST='LOWER',DELIVERY_SERVICE_LEVEL_OTIF='HIGHER',
            LEAD_TIME='LOWER',ORDER_FULFILLMENT_RATE='HIGHER',PRODUCT_AVAILABILITY='HIGHER',
            STOCKOUT_EVENT_RATE='LOWER',RESOURCE_UTILIZATION='TARGET_RANGE'))

    def test_current_unconfigured_rule_keeps_every_score_null(self):
        e=self.evaluate();self.assertEqual(e['evaluation_status'],'NOT_READY')
        self.assertIsNone(e['centralized_score']);self.assertIsNone(e['decentralized_score']);self.assertIsNone(e['score_difference'])
        for s in e['scenarios']:
            for i in s['items']:
                self.assertIsNone(i['normalized_score']);self.assertIsNone(i['weighted_contribution'])
        self.assertEqual(len(e['normalization_blockers']),14)

    def test_strict_tlc_not_ready_cannot_use_comparable_or_subtotal(self):
        self.costs['TLC_Status']='NOT_READY';self.costs['Total_Logistics_Cost']=np.nan
        self.costs['Known_Provisional_Logistics_Cost_Subtotal']=[1.,2.]
        e=self.evaluate(approved_test_rule())
        i=self.item(e,'TOTAL_LOGISTICS_COST');self.assertEqual(i['raw_status'],'NOT_READY')
        self.assertIsNone(i['raw_value']);self.assertIsNone(i['normalized_score']);self.assertEqual(i['weight'],30)
        self.assertEqual(e['evaluation_status'],'NOT_READY');self.assertIn('never substitutes',i['blocker'])

    def test_missing_tlc_weight_is_retained(self):
        self.costs=self.costs.drop(columns=['Total_Logistics_Cost','TLC_Status'])
        e=self.evaluate(approved_test_rule());self.assertEqual(self.item(e,'TOTAL_LOGISTICS_COST')['weight'],30)
        self.assertEqual(sum(i['weight'] for i in e['scenarios'][0]['items']),100)
        self.assertIsNone(e['centralized_score'])

    def test_ru_unready_never_zero_omitted_or_reweighted(self):
        mask=self.kpis.KPI_Code.eq('RESOURCE_UTILIZATION')
        self.kpis.loc[mask,'Value']=np.nan;self.kpis.loc[mask,'Status']='NOT_READY'
        e=self.evaluate(approved_test_rule());i=self.item(e,'RESOURCE_UTILIZATION')
        self.assertIsNone(i['raw_value']);self.assertIsNone(i['weighted_contribution']);self.assertEqual(i['weight'],5)
        self.assertEqual(i['benchmark_status'],'NOT_EVALUATED');self.assertEqual(len(e['scenarios'][0]['items']),7)
        self.assertEqual(sum(i['weight'] for i in e['scenarios'][0]['items']),100)
        self.assertEqual(e['evaluation_status'],'NOT_READY')

    def test_two_scenario_minmax_is_never_inferred(self):
        e=self.evaluate(approved_test_rule())
        self.assertEqual(self.item(e,'TOTAL_LOGISTICS_COST','CENTRALIZED')['normalized_score'],40)
        self.assertEqual(self.item(e,'TOTAL_LOGISTICS_COST','DECENTRALIZED')['normalized_score'],60)
        rule=approved_test_rule();rule['items'][0]['normalization_method']='TWO_SCENARIO_MIN_MAX'
        e=self.evaluate(rule);self.assertEqual(e['evaluation_status'],'NOT_READY')
        self.assertIsNone(self.item(e,'TOTAL_LOGISTICS_COST')['normalized_score'])

    def test_target_range_requires_exterior_references_not_benchmark_inference(self):
        rule=approved_test_rule();rule['items'][-1]['normalization_parameters']={'target_lower':75,'target_upper':85,'clamp':True}
        e=self.evaluate(rule);self.assertIsNone(self.item(e,'RESOURCE_UTILIZATION')['normalized_score'])
        self.assertEqual(e['evaluation_status'],'NOT_READY')

    def test_benchmarks_are_proposed_and_separate_from_scoring(self):
        self.kpis.loc[self.kpis.KPI_Code.eq('DELIVERY_SERVICE_LEVEL_OTIF'),'Value']=80.
        e=self.evaluate(approved_test_rule());i=self.item(e,'DELIVERY_SERVICE_LEVEL_OTIF')
        self.assertEqual(i['normalized_score'],80);self.assertEqual(i['benchmark_status'],'FAIL')
        self.assertEqual(i['benchmark_provenance'],'MANUSCRIPT_PROPOSED_BENCHMARK')
        self.assertEqual(e['evaluation_status'],'READY')
        decision=build_manuscript_recommendation(self.costs,self.kpis,evaluation=e)
        self.assertEqual(decision.status,'PROVISIONAL');self.assertIsNone(decision.recommended_scenario)

    def test_unapproved_configuration_or_missing_provenance_cannot_score(self):
        for change in ['approval','provenance']:
            with self.subTest(change=change):
                rule=approved_test_rule()
                if change=='approval':rule['status']='PROPOSED'
                else:rule['items'][0]['normalization_provenance']=None
                e=self.evaluate(rule);self.assertEqual(e['evaluation_status'],'NOT_READY')

    def test_user_authorized_research_scales_apply_only_to_conditional_scenarios(self):
        rule=approved_test_rule()
        rule['scoring_rule_version']='RESEARCH_ONLY_TEST_RULE'
        rule['status']='USER_AUTHORIZED_RESEARCH_ONLY'
        for item in rule['items']:
            item['normalization_status']='USER_AUTHORIZED_RESEARCH_ONLY'
            item['normalization_provenance']='USER_TASK_DIRECTIVE_TEST_FIXTURE'
        costs=pd.DataFrame([dict(Scenario=s, Conditional_Total_Logistics_Cost=v,
            Conditional_TLC_Status='CONDITIONAL_SCENARIO_COST_READY',
            Conditional_Cost_Contract_Version='PROSPECTIVE_COST_V1',
            Conditional_Cost_Evidence_Scope='ACCEPTED_SCENARIO_ONLY_NOT_OPERATIONAL',
            Conditional_Cost_Boundary='FULL_LOGISTICS_COST_NOT_INCREMENTAL',
            Conditional_Cost_Inputs_SHA256='a'*64, Conditional_Cost_Blockers=[])
            for s,v in [('CENTRALIZED',60.),('DECENTRALIZED',40.)]])
        conditional=build_weighted_evaluation(costs,self.kpis,scoring_rule=rule,
            cost_evidence_scope='CONDITIONAL_SCENARIO_ONLY')
        self.assertEqual(conditional['evaluation_status'],'READY')
        self.assertEqual(conditional['centralized_score'],conditional['scenarios'][0]['overall_score'])
        self.assertEqual(conditional['scenarios'][0]['items'][0]['normalization_status'],'READY_RESEARCH_ONLY')
        strict=build_weighted_evaluation(costs,self.kpis,scoring_rule=rule)
        self.assertEqual(strict['evaluation_status'],'NOT_READY')
        self.assertIsNone(strict['centralized_score'])

    def test_invalid_bounds_and_units_block(self):
        rule=approved_test_rule();rule['items'][0]['normalization_parameters']['upper_bound']=0
        self.assertEqual(self.evaluate(rule)['evaluation_status'],'NOT_READY')
        rule['items'][0]['normalization_parameters']['upper_bound']=np.nan
        self.assertEqual(self.evaluate(rule)['evaluation_status'],'NOT_READY')
        self.kpis.loc[self.kpis.KPI_Code.eq('ORDER_FULFILLMENT_RATE'),'Unit']='PROPORTION'
        self.assertEqual(self.evaluate(approved_test_rule())['evaluation_status'],'NOT_READY')
        self.costs['Currency']='USD'
        self.assertIsNone(self.item(self.evaluate(approved_test_rule()),'TOTAL_LOGISTICS_COST')['normalized_score'])

    def test_no_weights_redistribution_or_unapproved_missing_policy(self):
        for change in ['weight','policy','benchmark']:
            with self.subTest(change=change):
                rule=approved_test_rule()
                if change=='weight':rule['items'][0]['weight']=35
                if change=='policy':rule['missing_kpi_policy']='DROP_AND_REWEIGHT'
                if change=='benchmark':rule['items'][1]['benchmark']={'minimum':80}
                with self.assertRaises(ValueError):self.evaluate(rule)

    def test_product_availability_remains_inventory_state_time(self):
        snapshot=pd.DataFrame([dict(Available_Duration_Days=7.,Availability_Tracked_Days=10.,Required_Policy_Flag=True)])
        values=build_kpi_summary(pd.DataFrame(),scenario='CENTRALIZED',inventory_snapshot=snapshot)
        self.assertEqual(values.loc[values.KPI.eq('Product Availability'),'Value'].iloc[0],70.)
        self.kpis.loc[self.kpis.KPI_Code.eq('PRODUCT_AVAILABILITY'),'Value']=70.
        self.assertEqual(self.item(self.evaluate(),'PRODUCT_AVAILABILITY')['raw_value'],70)

    def test_diagnostic_winner_remains_but_final_gate_blocks(self):
        self.kpis.loc[self.kpis.Scenario.eq('DECENTRALIZED')&self.kpis.KPI_Code.eq('LEAD_TIME'),'Value']=5.
        diagnostic=build_recommendation(self.costs,self.kpis)
        self.assertEqual(diagnostic.cost_winner,'DECENTRALIZED');self.assertEqual(diagnostic.service_winner,'DECENTRALIZED')
        self.assertEqual(diagnostic.status,'READY')
        final=build_manuscript_recommendation(self.costs,self.kpis)
        self.assertEqual(final.cost_winner,diagnostic.cost_winner);self.assertEqual(final.service_winner,diagnostic.service_winner)
        self.assertEqual(final.status,'NOT_READY');self.assertIsNone(final.recommended_scenario)
        self.assertEqual(final.benchmarks,diagnostic.benchmarks);self.assertEqual(final.service_directions,diagnostic.service_directions)

    def test_approved_fixed_evaluation_supports_final_recommendation(self):
        e=self.evaluate(approved_test_rule());self.assertEqual(e['evaluation_status'],'READY')
        self.assertAlmostEqual(e['score_difference'],6.)
        final=build_manuscript_recommendation(self.costs,self.kpis,evaluation=e)
        self.assertEqual(final.status,'READY');self.assertEqual(final.recommended_scenario,'DECENTRALIZED')

    def test_missing_duplicates_and_nonfinite_evidence_do_not_score(self):
        original=self.kpis.copy()
        for change in ['missing','duplicate','nonfinite']:
            with self.subTest(change=change):
                self.kpis=original.copy()
                if change=='missing':self.kpis=self.kpis[~self.kpis.KPI_Code.eq('LEAD_TIME')]
                if change=='duplicate':self.kpis=pd.concat([self.kpis,self.kpis.iloc[[0]]],ignore_index=True)
                if change=='nonfinite':self.kpis.loc[0,'Value']=np.inf
                self.assertEqual(self.evaluate(approved_test_rule())['evaluation_status'],'NOT_READY')

    def test_evaluation_deterministic_and_does_not_mutate_inputs(self):
        costs=self.costs.copy(deep=True);kpis=self.kpis.copy(deep=True);rule=approved_test_rule();copy=deepcopy(rule)
        self.assertEqual(self.evaluate(rule),self.evaluate(rule))
        assert_frame_equal(costs,self.costs);assert_frame_equal(kpis,self.kpis);self.assertEqual(rule,copy)

    def test_current_reference_output_ready_diagnostics_unready_weighted(self):
        root=Path(__file__).resolve().parents[3]/'data/outputs/simulation_runs'
        if not all((root/name).is_file() for name in ('SIM_COST_COMPARISON.csv', 'SIM_KPI_COMPARISON.csv')):
            self.skipTest('Private legacy simulation exports are not installed in this checkout')
        costs=pd.read_csv(root/'SIM_COST_COMPARISON.csv');kpis=pd.read_csv(root/'SIM_KPI_COMPARISON.csv')
        e=build_weighted_evaluation(costs,kpis);self.assertEqual(e['evaluation_status'],'NOT_READY')
        self.assertIsNone(e['centralized_score']);self.assertIsNone(e['decentralized_score'])
        raw_codes={entry['kpi_code'] for entry in e['missing_evidence']}
        self.assertEqual(raw_codes,{'TOTAL_LOGISTICS_COST','RESOURCE_UTILIZATION'})
        final=build_manuscript_recommendation(costs,kpis,evaluation=e)
        self.assertEqual(final.cost_winner,'DECENTRALIZED');self.assertEqual(final.service_winner,'DECENTRALIZED')
        self.assertEqual(final.status,'NOT_READY');self.assertIsNone(final.recommended_scenario)


if __name__=='__main__':unittest.main()
