import unittest,copy,json,csv,hashlib,os
from pathlib import Path
from research.prospective import digest,validate_prediction,validate_actuals
R=Path(__file__).resolve().parent
class ContractTests(unittest.TestCase):
 def fixture(self):
  # Synthetic future structural fixture. No company forecast or actual is published.
  rows=[dict(product_id='TEST_ONLY',base_uom='UNIT',model=m,period_start='2027-10-04',period_end='2027-10-10',prediction=2.0) for m in ['ARIMA_100_NON_SEASONAL','ES_LEVEL_ONLY']]
  b=dict(information_cutoff='2027-09-30T20:00:00+08:00',source_snapshot_received_at='2027-09-30T19:00:00+08:00',prediction_issued_at='2027-09-30T21:00:00+08:00',training_period_end='2027-09-26',scored_target_start='2027-10-04T00:00:00+08:00',scored_target_end='2027-10-24',frequency='W-SUN',predictions=rows,predictions_sha256=digest(rows))
  for k in ['dataset_sha256','transform_sha256','uom_contract_sha256','model_spec_sha256','code_sha256','environment_sha256']:b[k]='a'*64
  return b,self.receipt(b)
 def receipt(self,b):return dict(payload_sha256=digest(b),received_at='2027-09-30T21:01:00+08:00')
 def test_valid_contract_is_not_authentication(self):
  b,r=self.fixture();self.assertEqual(validate_prediction(b,r)['status'],'STRUCTURALLY_VALID_AUTHENTICITY_NOT_VERIFIED')
 def test_late_source_rejected(self):
  b,r=self.fixture();b['source_snapshot_received_at']='2027-10-01T00:00:00+08:00'
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_late_prediction_rejected(self):
  b,r=self.fixture();b['prediction_issued_at']='2027-10-05T00:00:00+08:00'
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_naive_clock_rejected(self):
  b,r=self.fixture();b['information_cutoff']='2027-09-30T20:00:00'
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_future_training_rejected(self):
  b,r=self.fixture();b['training_period_end']='2027-10-01'
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_tampered_predictions_rejected(self):
  b,r=self.fixture();b['predictions'][0]['prediction']=9
  with self.assertRaises(ValueError):validate_prediction(b,r)
 def test_duplicate_predictions_rejected(self):
  b,r=self.fixture();b['predictions'].append(dict(b['predictions'][0]));b['predictions_sha256']=digest(b['predictions'])
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_late_receipt_rejected(self):
  b,r=self.fixture();r['received_at']='2027-10-05T00:00:00+08:00'
  with self.assertRaises(ValueError):validate_prediction(b,r)
 def test_invalid_week_rejected(self):
  b,r=self.fixture();b['predictions'][0]['period_start']='2027-10-05';b['predictions_sha256']=digest(b['predictions'])
  with self.assertRaises(ValueError):validate_prediction(b,self.receipt(b))
 def test_unfinalized_actuals_rejected(self):
  b,r=self.fixture()
  with self.assertRaises(ValueError):validate_actuals(b,[],dict(finalized_at='2027-10-20T00:00:00Z',coverage_status='FINALIZED_COMPLETE_WITH_EXPLICIT_ZEROS',actuals_sha256=digest([])))
 def test_last_day_is_not_finalized_before_day_finishes(self):
  b,r=self.fixture()
  with self.assertRaises(ValueError):validate_actuals(b,[],dict(finalized_at='2027-10-24T00:01:00+08:00',coverage_status='FINALIZED_COMPLETE_WITH_EXPLICIT_ZEROS',actuals_sha256=digest([])))
 def test_missing_is_not_zero(self):
  b,r=self.fixture();a=[];out=validate_actuals(b,a,dict(finalized_at='2027-11-01T00:00:00Z',coverage_status='FINALIZED_COMPLETE_WITH_EXPLICIT_ZEROS',actuals_sha256=digest(a)));self.assertEqual(out['matched_product_period_keys'],0);self.assertEqual(len(out['missing_actual_keys']),1)
 def test_explicit_zero_actual_is_retained(self):
  b,r=self.fixture();a=[dict(product_id='TEST_ONLY',base_uom='UNIT',period_start='2027-10-04',period_end='2027-10-10',actual=0)];out=validate_actuals(b,a,dict(finalized_at='2027-11-01T00:00:00Z',coverage_status='FINALIZED_COMPLETE_WITH_EXPLICIT_ZEROS',actuals_sha256=digest(a)));self.assertEqual(out['matched_product_period_keys'],1)
 def test_missing_completeness_rejected(self):
  b,r=self.fixture()
  with self.assertRaises(ValueError):validate_actuals(b,[],dict(finalized_at='2027-11-01T00:00:00Z',actuals_sha256=digest([])))
 @unittest.skipUnless(os.getenv('MEDTEK_PRIVATE_RELEASE_ROOT'), 'Private preservation manifest required')
 def test_earlier_audit_preserved(self):
  before=json.loads((Path(os.environ['MEDTEK_PRIVATE_RELEASE_ROOT'])/'prospective-validation/PREVIOUS_AUDIT_BEFORE.json').read_text())
  self.assertTrue(all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items()))
if __name__=='__main__':unittest.main(verbosity=2)
