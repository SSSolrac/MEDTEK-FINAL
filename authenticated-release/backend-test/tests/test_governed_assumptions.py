import tempfile
from pathlib import Path
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from services.governed_assumptions import merge_governed_assumptions, read_existing_register, AssumptionRegisterError


class GovernedAssumptionTests(unittest.TestCase):
    def setUp(self):
        self.existing=pd.DataFrame([dict(Parameter='Holding_Cost_Rate_Annual',Value=.2,Unit='PROPORTION_PER_YEAR',
            Source='CAPSTONE_PROPOSED_ASSUMPTION',Status='PROPOSED_PENDING_ADVISER_APPROVAL',Applied_Flag=False,Notes='Pending approval'),
            dict(Parameter='GENERATED_PARAMETER',Value=1.,Unit='DAYS',Source='DERIVED',Status='DERIVED',Applied_Flag=True,Notes='old')])
        self.generated=self.existing.copy();self.generated.loc[0,['Value','Source','Status']]=[float('nan'),'NOT_YET_APPROVED','NEEDS_APPROVAL']
        self.generated.loc[1,'Value']=2.

    def test_proposed_rate_and_unapplied_flag_survive(self):
        out=merge_governed_assumptions(self.existing,self.generated)
        row=out[out.Parameter.eq('Holding_Cost_Rate_Annual')].iloc[0]
        self.assertEqual(row.Value,.2);self.assertFalse(row.Applied_Flag)
        self.assertEqual(row.Status,'PROPOSED_PENDING_ADVISER_APPROVAL');self.assertEqual(row.Source,'CAPSTONE_PROPOSED_ASSUMPTION')
        self.assertEqual(row.Notes,'Pending approval')

    def test_generated_unrelated_values_update(self):
        out=merge_governed_assumptions(self.existing,self.generated)
        self.assertEqual(out[out.Parameter.eq('GENERATED_PARAMETER')].iloc[0].Value,2.)

    def test_governed_parameter_removed_from_defaults_is_retained(self):
        out=merge_governed_assumptions(self.existing,self.generated.iloc[[1]])
        self.assertEqual(out[out.Parameter.eq('Holding_Cost_Rate_Annual')].iloc[0].Value,.2)

    def test_duplicate_existing_and_generated_rows_fail(self):
        for label in ['existing','generated']:
            with self.subTest(label=label):
                existing=self.existing;generated=self.generated
                if label=='existing':existing=pd.concat([existing,existing.iloc[[0]]])
                else:generated=pd.concat([generated,generated.iloc[[0]]])
                with self.assertRaises(AssumptionRegisterError):merge_governed_assumptions(existing,generated)

    def test_blank_malformed_register_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'register.csv'
            for contents in ['', 'bad,header\n1,2\n']:
                path.write_text(contents)
                with self.assertRaises(AssumptionRegisterError):read_existing_register(path)
                self.assertEqual(path.read_text(),contents)

    def test_missing_register_returns_generated_without_inventing_rate(self):
        out=merge_governed_assumptions(None,self.generated)
        self.assertTrue(pd.isna(out.iloc[0].Value))

    def test_generated_approval_cannot_implicitly_replace_proposal(self):
        self.generated.loc[0,['Status','Source','Applied_Flag']]=['APPROVED','ADVISER_APPROVED',True]
        out=merge_governed_assumptions(self.existing,self.generated)
        self.assertFalse(out.iloc[0].Applied_Flag);self.assertEqual(out.iloc[0].Status,'PROPOSED_PENDING_ADVISER_APPROVAL')

    def test_newer_authoritative_revision_can_update_already_approved_value(self):
        existing=self.existing.iloc[[0]].assign(Status='APPROVED',Applied_Flag=True,Governance_Revision=1)
        generated=existing.assign(Value=.25,Governance_Revision=2,Supersedes_Existing_Flag=True)
        self.assertEqual(merge_governed_assumptions(existing,generated).iloc[0].Value,.25)
        generated['Supersedes_Existing_Flag']=False
        self.assertEqual(merge_governed_assumptions(existing,generated).iloc[0].Value,.2)

    def test_newer_revision_cannot_promote_pending_governance(self):
        existing=self.existing.iloc[[0]].assign(Governance_Revision=1)
        generated=existing.assign(Value=.25,Status='APPROVED',Applied_Flag=True,Governance_Revision=2,Supersedes_Existing_Flag=True)
        with self.assertRaises(AssumptionRegisterError):merge_governed_assumptions(existing,generated)

    def test_malformed_flags_and_blank_parameter_fail(self):
        for column,value in [('Applied_Flag','unknown'),('Parameter','')]:
            with self.subTest(column=column):
                existing=self.existing.copy();existing[column]=existing[column].astype(object);existing.loc[0,column]=value
                with self.assertRaises(AssumptionRegisterError):merge_governed_assumptions(existing,self.generated)

    def test_inputs_are_not_mutated(self):
        existing=self.existing.copy(deep=True);generated=self.generated.copy(deep=True)
        merge_governed_assumptions(existing,generated)
        assert_frame_equal(existing,self.existing);assert_frame_equal(generated,self.generated)
