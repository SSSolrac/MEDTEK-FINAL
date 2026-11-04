"""Read-only prospective structural checks. No IO, estimators, or authenticity claims.
Receipt authenticity must be verified by a separate trusted service.
"""
from datetime import datetime,date,timedelta,time
import hashlib,json,re,math

def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def instant(s):
 d=datetime.fromisoformat(s.replace('Z','+00:00'))
 if d.tzinfo is None:raise ValueError('Timezone-aware timestamp required')
 return d
def sha(s):
 if not isinstance(s,str) or re.fullmatch('[a-f0-9]{64}',s) is None:raise ValueError('SHA256 required')
 return s
def validate_prediction(bundle,receipt_metadata):
 """Receipt metadata is NOT authenticated here; passing means structural consistency only."""
 cutoff=instant(bundle['information_cutoff']);issued=instant(bundle['prediction_issued_at']);target=instant(bundle['scored_target_start'])
 if not cutoff<=issued<target:raise ValueError('Issue must follow cutoff and precede scored target')
 if instant(bundle['source_snapshot_received_at'])>cutoff:raise ValueError('Snapshot received after information cutoff')
 if date.fromisoformat(bundle['training_period_end'])>cutoff.date():raise ValueError('Training extends beyond cutoff')
 for k in ['dataset_sha256','transform_sha256','uom_contract_sha256','model_spec_sha256','code_sha256','environment_sha256']:sha(bundle[k])
 payload=bundle['predictions'];seen=set()
 if not payload:raise ValueError('No predictions')
 for row in payload:
  key=tuple(row[k] for k in ['product_id','base_uom','model','period_start','period_end'])
  if not all(isinstance(x,str) and x.strip() for x in key):raise ValueError('Missing prediction key')
  if key in seen:raise ValueError('Duplicate prediction key')
  seen.add(key);start=date.fromisoformat(row['period_start']);end=date.fromisoformat(row['period_end'])
  if start>end or start<target.date() or end>date.fromisoformat(bundle['scored_target_end']):raise ValueError('Prediction outside scored horizon')
  if bundle['frequency']=='W-SUN' and (end.weekday()!=6 or end-start!=timedelta(days=6)):raise ValueError('Invalid complete Sunday week')
  q=row['prediction']
  if type(q) not in {int,float} or not math.isfinite(q) or q<0:raise ValueError('Invalid prediction')
  if row['model'] not in {'ARIMA_100_NON_SEASONAL','ES_LEVEL_ONLY'}:raise ValueError('Model specification must be explicit')
 if digest(payload)!=sha(bundle['predictions_sha256']):raise ValueError('Prediction payload changed')
 if receipt_metadata['payload_sha256']!=digest(bundle):raise ValueError('Receipt does not bind this exact bundle')
 if instant(receipt_metadata['received_at'])<issued or instant(receipt_metadata['received_at'])>=target:raise ValueError('Prediction was not receipted before scored target')
 return {'status':'STRUCTURALLY_VALID_AUTHENTICITY_NOT_VERIFIED','prediction_observations':len(payload),'bundle_sha256':digest(bundle)}

def validate_actuals(bundle,actuals,actual_metadata):
 end_exclusive=datetime.combine(date.fromisoformat(bundle['scored_target_end'])+timedelta(days=1),time.min,tzinfo=instant(bundle['scored_target_start']).tzinfo)
 if instant(actual_metadata['finalized_at'])<end_exclusive:raise ValueError('Actuals finalized before horizon ended')
 if actual_metadata.get('coverage_status')!='FINALIZED_COMPLETE_WITH_EXPLICIT_ZEROS':raise ValueError('Actual completeness contract missing')
 if digest(actuals)!=sha(actual_metadata['actuals_sha256']):raise ValueError('Actual payload changed')
 index={}
 for row in actuals:
  key=tuple(row[k] for k in ['product_id','base_uom','period_start','period_end'])
  if key in index:raise ValueError('Duplicate actual key')
  q=row['actual']
  if type(q) not in {int,float} or not math.isfinite(q) or q<0:raise ValueError('Invalid actual')
  index[key]=row
 forecast_keys={tuple(r[k] for k in ['product_id','base_uom','period_start','period_end']) for r in bundle['predictions']}
 return {'status':'STRUCTURAL_JOIN_ONLY_NOT_AUTHENTICATED_ACCURACY','matched_product_period_keys':len(forecast_keys&index.keys()),'missing_actual_keys':sorted(forecast_keys-index.keys()),'actual_only_keys':sorted(index.keys()-forecast_keys),'predictions_sha256':bundle['predictions_sha256'],'actuals_sha256':actual_metadata['actuals_sha256']}
