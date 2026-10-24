"""Financial transformation tests; no physical engine or UI modifications."""
import math
import tempfile
import unittest
from pathlib import Path
from services import exploratory_tlc as tlc
from tools.exploratory_inputs import test_proposal_directory
from tools.verify_exploratory_sensitivity import Experiment,OUTPUT,margin

class SensitivityTests(unittest.TestCase):
    def setUp(self):
        OUTPUT.mkdir(parents=True,exist_ok=True)
        self.temp=self.enterContext(tempfile.TemporaryDirectory(dir=OUTPUT))
        self.exp=Experiment(test_proposal_directory(),Path(self.temp)/'copy')

    def test_missing_archive_identifies_the_required_input(self):
        with self.assertRaisesRegex(FileNotFoundError, 'Sensitivity proposal archive'):
            Experiment(self.exp.source,Path(self.temp)/'other',archive=Path(self.temp)/'absent.zip')

    def test_missing_external_delivery_directory_is_actionable(self):
        with self.assertRaisesRegex(FileNotFoundError, 'Delivery event reconciliation'):
            Experiment(self.exp.source,Path(self.temp)/'other',delivery_evidence=Path(self.temp)/'absent')

    def test_changed_pinned_external_delivery_evidence_is_rejected(self):
        import json
        evidence=Path(self.temp)/'changed';evidence.mkdir()
        for scenario in tlc.SCENARIOS:
            (evidence/(scenario+'_event_reconciliation.json')).write_text(json.dumps({'Event_Count':1}))
        with self.assertRaisesRegex(ValueError, 'Delivery evidence fingerprint changed'):
            Experiment(self.exp.source,Path(self.temp)/'other',delivery_evidence=evidence)

    def test_baseline_reproduction(self):
        result,_=self.exp.run({})
        self.assertEqual(result['costs'],self.exp.base['costs'])
        self.assertEqual(result['exploratory_scoring'],self.exp.base['exploratory_scoring'])

    def test_inbound_rate_margin_matches_independent_linear_scoring(self):
        result,_=self.exp.run({'D_inbound_rate_factor':.9})
        saving=self.exp.base['costs'][tlc.D]['components']['SUPPLIER_INBOUND']*.1
        expected=saving*30/self.exp.norm['rules']['TOTAL_LOGISTICS_COST']['upper_bound']
        self.assertAlmostEqual(margin(result)-margin(self.exp.base),expected,places=10)
        self.assertEqual(result['costs'][tlc.C],self.exp.base['costs'][tlc.C])

    def test_holding_rate_recomputes_both_networks_and_preserves_other_components(self):
        result,_=self.exp.run({'holding_rate':.1})
        for s in tlc.SCENARIOS:
            self.assertAlmostEqual(result['holding'][s]['full_holding_php']*2,self.exp.base['holding'][s]['full_holding_php'])
            for key in tlc.MANUAL:self.assertEqual(result['costs'][s]['components'][key],self.exp.base['costs'][s]['components'][key])

    def test_consolidation_keeps_ceiling_and_integer_switch(self):
        left,trace_left=self.exp.run({'D_events_per_shipment':39})
        right,trace_right=self.exp.run({'D_events_per_shipment':40})
        for n,r,t in [(39,left,trace_left),(40,right,trace_right)]:
            count=math.ceil(self.exp.events[tlc.D]/n)
            self.assertEqual(t['estimated_billable_shipments'][tlc.D]['delivery'],count)
            self.assertAlmostEqual(r['costs'][tlc.D]['components']['CUSTOMER_DELIVERY'],count*self.exp.ship[tlc.D]['delivery_rate'],places=5)
        self.assertLess(margin(left),0);self.assertGreater(margin(right),0)

    def test_operating_changes_recalculate_linked_other_without_inventing_resource_changes(self):
        result,_=self.exp.run({'D_facility_factor':.9,'D_labour_factor':.8})
        c=result['costs'][tlc.D]['components']
        self.assertAlmostEqual(c['OTHER_LOGISTICS'],(c['FACILITY_WAREHOUSE']+c['LOGISTICS_LABOUR'])*.02,places=5)
        self.assertEqual(result['resource_assumptions'],self.exp.base['resource_assumptions'])

    def test_utilization_score_is_nonmonotonic_and_not_a_cost_or_service_response(self):
        target,_=self.exp.run({'D_util_pct':80});over,_=self.exp.run({'D_util_pct':95})
        self.assertGreater(margin(target),0);self.assertLess(margin(over),0)
        for r in [target,over]:
            self.assertEqual(r['costs'],self.exp.base['costs'])
            self.assertEqual(r['actual_cached_service_kpis'],self.exp.base['actual_cached_service_kpis'])

    def test_common_normalization_edit_changes_scores_not_costs_or_weights(self):
        result,_=self.exp.run({'tlc_upper_per_unit':1100})
        self.assertEqual(result['costs'],self.exp.base['costs'])
        self.assertGreater(margin(result),0)
        for s in tlc.SCENARIOS:
            items=result['exploratory_scoring']['breakdown'][s]
            self.assertEqual({k:v['weight'] for k,v in items.items()},tlc.WEIGHTS)
        self.assertEqual(result['accepted_conditional_recommendation'],'NOT_READY')

if __name__=='__main__':unittest.main()
