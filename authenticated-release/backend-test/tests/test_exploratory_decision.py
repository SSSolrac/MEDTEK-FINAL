"""Local-package regression and isolated input revisions; never reruns SimPy."""
import copy
import csv
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.routes.simulation import router
from services import exploratory_tlc as tlc

from tools.exploratory_inputs import test_proposal_directory, require_file


class ExploratoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.package=test_proposal_directory()
        self.temp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(self.temp)/'revision'
        shutil.copytree(self.package,self.root)
        self.enterContext(patch.dict(os.environ,{'MEDTEK_EXPLORATORY_INPUT_DIR':str(self.root)}))
        app=FastAPI();app.include_router(router)
        self.client=self.enterContext(TestClient(app))

    def calculate(self):return tlc.calculate_exploratory(self.root)
    def edit_json(self,name,update):
        path=self.root/name;data=tlc.load_json(path);update(data)
        path.write_text(json.dumps(data))
    def edit_csv(self,name,update):
        path=self.root/name;rows=tlc.rows_csv(path);update(rows)
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

    def test_actual_package_regression_and_sum_both_scenarios(self):
        r=self.calculate()
        for s,amount,score in [(tlc.C,111225796.67,75.6910),(tlc.D,175078562.66,75.2989)]:
            self.assertAlmostEqual(r['costs'][s]['total_php'],amount,places=2)
            self.assertAlmostEqual(r['exploratory_scoring']['scores'][s],score,places=4)
            self.assertEqual(set(r['costs'][s]['components']),set(tlc.COMPONENTS))
            self.assertEqual(r['costs'][s]['total_php'],math.fsum(r['costs'][s]['components'].values()))
            contributions=r['exploratory_scoring']['breakdown'][s]
            self.assertEqual(len(contributions),7)
            self.assertEqual(r['exploratory_scoring']['scores'][s],math.fsum(v['weighted_contribution'] for v in contributions.values()))
        self.assertEqual(r['exploratory_scoring']['preference'],tlc.C)

    def test_holding_independent_quantity_day_formula(self):
        r=self.calculate();rows=tlc.rows_csv(self.root/'sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv')
        overrides={(x['Scenario'],x['Product_ID'],x['UOM']):float(x['Proposed_Unit_Value_PHP']) for x in tlc.rows_csv(self.root/'proposed_inputs/missing_valuation_overrides.csv')}
        for s,states in [(tlc.C,616),(tlc.D,1074)]:
            terms=[]
            for row in rows:
                if row['Scenario']!=s:continue
                key=(s,row['Product_ID'],row['UOM'])
                price=overrides[key] if key in overrides else float(row['Supported_Unit_Value_PHP'])
                terms.append(float(row['Quantity_Days'])*price)
            self.assertAlmostEqual(r['holding'][s]['full_holding_php'],math.fsum(terms)*.2/365,places=6)
            self.assertEqual(r['holding'][s]['priced_states'],states)

    def test_financial_edits_recalculate_without_code_changes(self):
        before=self.calculate();source_hash=tlc.sha(tlc.__file__)
        self.edit_json('proposed_inputs/holding_assumption.json',lambda r:r.update(annual_rate=.1))
        after=self.calculate()
        for s in tlc.SCENARIOS:self.assertAlmostEqual(after['holding'][s]['full_holding_php']*2,before['holding'][s]['full_holding_php'])
        self.assertNotEqual(before['input_revision_sha256'],after['input_revision_sha256'])
        self.assertEqual(source_hash,tlc.sha(tlc.__file__))

    def test_valuation_proxy_edit_recalculates(self):
        before=self.calculate()
        def change(rows):
            pid=rows[0]['Product_ID']
            for r in rows:
                if r['Product_ID']==pid:r['Proposed_Unit_Value_PHP']=str(float(r['Proposed_Unit_Value_PHP'])*2)
        self.edit_csv('proposed_inputs/missing_valuation_overrides.csv',change)
        after=self.calculate()
        self.assertGreater(after['holding'][tlc.C]['full_holding_php'],before['holding'][tlc.C]['full_holding_php'])

    def test_each_component_is_editable_and_preference_not_forced(self):
        before=self.calculate()
        def change(rows):
            for r in rows:
                if r['Scenario']==tlc.C and r['Component']=='SUPPLIER_INBOUND':r['Amount_PHP']=str(float(r['Amount_PHP'])+200000000)
        self.edit_csv('proposed_inputs/component_costs.csv',change)
        after=self.calculate()
        self.assertAlmostEqual(after['costs'][tlc.C]['total_php']-before['costs'][tlc.C]['total_php'],200000000)
        self.assertEqual(after['exploratory_scoring']['preference'],tlc.D)
        self.assertIn('Decentralized leads',after['tradeoff'])

    def test_resource_and_normalization_edits_recalculate(self):
        before=self.calculate()
        self.edit_csv('proposed_inputs/resource_assumptions.csv',lambda rows:rows[0].update(Busy_Hours=str(float(rows[0]['Busy_Hours'])/2)))
        self.edit_json('proposed_inputs/normalization_proposal.json',lambda r:r['rules']['LEAD_TIME'].update(upper_bound=45))
        after=self.calculate()
        self.assertAlmostEqual(after['resource_assumptions'][tlc.C]['value_percent']*2,before['resource_assumptions'][tlc.C]['value_percent'])
        self.assertNotEqual(after['exploratory_scoring']['scores'][tlc.C],before['exploratory_scoring']['scores'][tlc.C])

    def test_missing_cost_never_becomes_zero_or_a_preference(self):
        self.edit_csv('proposed_inputs/component_costs.csv',lambda rows:rows[0].update(Amount_PHP=''))
        r=self.calculate()
        self.assertIsNone(r['costs'][tlc.C]['total_php']);self.assertIsNone(r['exploratory_scoring']['preference'])
        self.assertEqual(r['calculation_readiness'],'NOT_READY');self.assertTrue(r['missing_inputs'])

    def test_invalid_amounts_rejected(self):
        for value in ['-1','NaN','Infinity','True','invalid']:
            with self.subTest(value=value):
                self.edit_csv('proposed_inputs/component_costs.csv',lambda rows:rows[0].update(Amount_PHP=value))
                with self.assertRaises(tlc.InvalidInput):self.calculate()

    def test_missing_price_blocks_holding(self):
        self.edit_csv('proposed_inputs/missing_valuation_overrides.csv',lambda rows:rows[0].update(Proposed_Unit_Value_PHP=''))
        r=self.calculate();self.assertIsNone(r['holding'][tlc.C]['full_holding_php'])
        self.assertIsNone(r['costs'][tlc.C]['total_php'])

    def test_frozen_file_tampering_rejected(self):
        self.edit_json('frozen/paired_summary.json',lambda r:r['counts'].update(demand_rows=1))
        with self.assertRaisesRegex(tlc.InvalidInput,'fingerprint'):self.calculate()

    def test_edited_exposure_rejected_without_changing_frozen_evidence(self):
        self.edit_csv('sources/MedTek_Valuation_Review_Prefilled_UNAPPROVED.csv',lambda rows:rows[0].update(Quantity_Days='1'))
        with self.assertRaisesRegex(tlc.InvalidInput,'quantity-days'):self.calculate()

    def test_cross_scenario_price_conflict_rejected(self):
        self.edit_csv('proposed_inputs/missing_valuation_overrides.csv',lambda rows:rows[0].update(Proposed_Unit_Value_PHP='12345'))
        with self.assertRaisesRegex(tlc.InvalidInput,'inconsistent prices'):self.calculate()

    def test_invalid_holding_and_false_approval_rejected(self):
        for changes in [{'annual_rate':2},{'annual_rate':True},{'exclusions':[]},{'status':'APPROVED'}]:
            with self.subTest(changes=changes):
                source=tlc.load_json(self.package/'proposed_inputs/holding_assumption.json');source.update(changes)
                (self.root/'proposed_inputs/holding_assumption.json').write_text(json.dumps(source))
                with self.assertRaises(tlc.InvalidInput):self.calculate()

    def test_read_only_api_and_separate_statuses(self):
        hashes={str(p):tlc.sha(p) for p in self.root.rglob('*') if p.is_file()}
        response=self.client.get('/api/simulation/exploratory-decision')
        self.assertEqual(response.status_code,200,response.text)
        r=response.json();self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertEqual(r['calculation_readiness'],'COMPLETE_PROPOSED_COMPONENT_PROJECTION_NOT_ACCEPTED')
        for key in ['strict_operational_TLC_status','accepted_conditional_TLC_status','accepted_conditional_recommendation']:self.assertEqual(r[key],'NOT_READY')
        self.assertEqual(hashes,{str(p):tlc.sha(p) for p in self.root.rglob('*') if p.is_file()})
        self.assertEqual(self.client.post('/api/simulation/exploratory-decision').status_code,405)

    def test_missing_and_invalid_package_api_fail_closed(self):
        self.edit_csv('proposed_inputs/component_costs.csv',lambda rows:rows[0].update(Amount_PHP='confidential-invalid-value'))
        r=self.client.get('/api/simulation/exploratory-decision')
        self.assertEqual(r.status_code,422);self.assertNotIn('confidential',r.text)
        (self.root/'proposed_inputs/component_costs.csv').unlink()
        self.assertEqual(self.client.get('/api/simulation/exploratory-decision').status_code,503)

    def test_invalid_normalization_blocks_score(self):
        self.edit_json('proposed_inputs/normalization_proposal.json',lambda r:r['rules']['TOTAL_LOGISTICS_COST'].update(upper_bound=None))
        r=self.calculate();self.assertEqual(r['exploratory_scoring']['status'],'NOT_READY')
        self.assertIsNone(r['exploratory_scoring']['preference'])


class ExploratoryMathTests(unittest.TestCase):
    def test_fixed_seven_weights(self):
        self.assertEqual(list(tlc.WEIGHTS.values()),[30,20,15,15,10,5,5]);self.assertEqual(sum(tlc.WEIGHTS.values()),100)
    def test_fixed_reference_normalization_and_clamp(self):
        rule={'method':'LINEAR','lower_bound':0,'upper_bound':100,'reference_basis':'TEST_ONLY'}
        self.assertEqual(tlc.normalize('TOTAL_LOGISTICS_COST',25,rule),75)
        self.assertEqual(tlc.normalize('DELIVERY_SERVICE_LEVEL_OTIF',25,rule),25)
        self.assertEqual(tlc.normalize('TOTAL_LOGISTICS_COST',125,rule),0)
        target={'method':'TARGET_RANGE','minimum_reference':0,'target_lower':75,'target_upper':85,'maximum_reference':100,'reference_basis':'TEST_ONLY'}
        self.assertEqual(tlc.normalize('RESOURCE_UTILIZATION',80,target),100)
        self.assertAlmostEqual(tlc.normalize('RESOURCE_UTILIZATION',50,target),100*50/75)
    def test_resource_busy_capacity_invalid(self):
        with self.assertRaises(tlc.InvalidInput):tlc.compute_utilization([{'Scenario':tlc.C,'Resource_ID':'TEST','Busy_Hours':2,'Available_Hours':1}])


class ProposalInstallationTests(unittest.TestCase):
    def setUp(self):
        self.package=test_proposal_directory()
        self.temp=self.enterContext(tempfile.TemporaryDirectory())
        self.destination=Path(self.temp)/'new-revision'
        archive=os.environ.get('MEDTEK_PROPOSAL_ARCHIVE') or tlc.load_json(self.package/'manifest.json').get('sensitivity_inputs',{}).get('archive')
        if not archive:raise ValueError('Installer regression requires MEDTEK_PROPOSAL_ARCHIVE or sensitivity_inputs.archive in the configured manifest')
        self.archive=require_file(archive, 'Configured proposal archive')
    def install(self):
        from tools.install_exploratory_proposal import install
        return install(self.archive,self.package/'frozen',
                       self.package/'frozen/valuation_exposure_readiness.csv',self.destination,'TEST_COPY_UNAPPROVED')
    def test_reference_installation_records_inputs_without_copying_private_data(self):
        from tools.install_exploratory_proposal import install
        evidence=Path(self.temp)/'synthetic-delivery-evidence';evidence.mkdir()
        for scenario in tlc.SCENARIOS:
            (evidence/(scenario+'_event_reconciliation.json')).write_text(json.dumps({'Event_Count':1}))
        install(self.archive,self.package/'frozen',self.package/'frozen/valuation_exposure_readiness.csv',
                self.destination,'runtime-v1',sensitivity_evidence=evidence,reference_inputs=self.package)
        manifest=tlc.load_json(self.destination/'manifest.json')
        self.assertEqual(manifest['sensitivity_inputs']['archive'],str(self.archive))
        self.assertEqual(manifest['sensitivity_inputs']['delivery_evidence_dir'],str(evidence))
        self.assertTrue((self.destination/'frozen/paired_result.json').is_symlink())
        self.assertTrue((self.destination/'proposed_inputs/component_costs.csv').is_symlink())
        regular=[p.relative_to(self.destination).as_posix() for p in self.destination.rglob('*') if p.is_file() and not p.is_symlink()]
        self.assertEqual(regular,['manifest.json'])

    def test_new_copy_calculates_without_installing_executable_archive_code(self):
        self.install();actual=tlc.calculate_exploratory(self.destination)
        self.assertAlmostEqual(actual['costs'][tlc.C]['total_php'],111225796.67,places=2)
        self.assertFalse(list(self.destination.rglob('*.py')))
        self.assertEqual(actual['assumption_version'],'TEST_COPY_UNAPPROVED')
    def test_existing_owner_edits_cannot_be_overwritten(self):
        self.destination.mkdir();(self.destination/'owner.txt').write_text('PRESERVE')
        with self.assertRaisesRegex(ValueError,'Destination exists'):self.install()
        self.assertEqual((self.destination/'owner.txt').read_text(),'PRESERVE')
    def test_invalid_cache_fails_without_publishing_revision(self):
        from tools.install_exploratory_proposal import install
        with self.assertRaises(FileNotFoundError):
            install(self.archive,Path(self.temp)/'absent',
                    self.package/'frozen/valuation_exposure_readiness.csv',self.destination,'TEST_COPY_UNAPPROVED')
        self.assertFalse(self.destination.exists())

if __name__=='__main__':unittest.main()
