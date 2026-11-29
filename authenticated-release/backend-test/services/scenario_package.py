"""Register saved bytes. No forecasting imports, fitting, clipping or rescaling."""
import argparse,json
from io import BytesIO
import pandas as pd
import numpy as np
from services.staging_settings import StagingError,StagingSettings
from services.scenario_repository import ScenarioRepository,digest,identity
from database.migrate_staging_schema import initialize

KNOWN = {
 'A': {'forecast_scenario_id':'A_minus23_018','label':'−23.018%','experiment_decline_pct':-23.018,
       'sha256':'985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9',
       'selection_sha256':'54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba'},
 'B': {'forecast_scenario_id':'B_minus19','label':'−19%','experiment_decline_pct':-19.,
       'sha256':'dd4ee7b42bd3daff7eeb27ee092bd03e35eedf6f5703f5d96db8f1dbf87f066d','selection_sha256':None}}

def frame(data):
    try:return pd.read_csv(BytesIO(data),float_precision='round_trip',dtype={'Product_ID':'string'},low_memory=False)
    except Exception as exc:raise StagingError('INVALID_CSV','CSV artifact is unreadable.') from exc

def validate_forecast(data,products=758,weeks=52,start='2026-01-04'):
    f=frame(data)
    required={'Product_ID','Forecast_Week','Forecast_Qty','Selected_Model','Selected_Configuration','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status','Fallback_Reason'}
    if not required.issubset(f):raise StagingError('FORECAST_SCHEMA','Required saved forecast metadata missing.')
    ids=f.Product_ID
    if ids.isna().any() or ids.str.strip().eq('').any() or ids.ne(ids.str.strip()).any():raise StagingError('PRODUCT_ID','Invalid product identifiers.')
    try:
        q=pd.to_numeric(f.Forecast_Qty,errors='raise');d=pd.to_datetime(f.Forecast_Week,format='%Y-%m-%d',errors='raise')
    except Exception as exc:raise StagingError('FORECAST_VALUES','Invalid date or quantity.') from exc
    if not np.isfinite(q).all() or not q.ge(0).all():raise StagingError('FORECAST_VALUES','Quantities must be finite and nonnegative.')
    if f.duplicated(['Product_ID','Forecast_Week']).any():raise StagingError('DUPLICATE_KEYS','Duplicate product-week keys.')
    expected=set(pd.date_range(start,periods=weeks,freq='W-SUN').strftime('%Y-%m-%d'))
    if ids.nunique()!=products or len(f)!=products*weeks or not all(set(g.Forecast_Week)==expected for _,g in f.groupby('Product_ID')):
        raise StagingError('FORECAST_CALENDAR','Every product must have the exact expected weekly calendar.')
    return f,{'products':int(ids.nunique()),'weekly_records':len(f),'quantity':float(q.sum()),'first_week':str(d.min().date()),'last_week':str(d.max().date()),'parser':'pandas-round_trip; Product_ID=text; no rescaling', 'quantity_basis':'SUM_OF_HETEROGENEOUS_BASE_UOM_UNITS_NOT_REVENUE'}

def register(repo,scenario,forecast_path,*,selection_path=None,references=None):
    if scenario not in KNOWN:raise StagingError('SCENARIO','Choose explicit A or B.')
    spec=KNOWN[scenario];data=repo.settings.source(forecast_path).read_bytes()
    if digest(data)!=spec['sha256']:raise StagingError('CHECKSUM_MISMATCH','Saved scenario forecast hash mismatch.')
    f,stats=validate_forecast(data)
    selection=None
    if selection_path:
        if not spec['selection_sha256']:raise StagingError('SELECTION_PROVENANCE','No authenticated selection artifact registered for this scenario.')
        raw=repo.settings.source(selection_path).read_bytes()
        if digest(raw)!=spec['selection_sha256']:raise StagingError('SELECTION_PROVENANCE','Selection hash does not match scenario handoff.')
        sel=frame(raw)
        if sel.Product_ID.duplicated().any() or set(sel.Product_ID)!=set(f.Product_ID):raise StagingError('SELECTION_PROVENANCE','Selection product set mismatch.')
        merged=f.drop_duplicates('Product_ID').merge(sel,on='Product_ID',suffixes=('_f','_s'),validate='one_to_one')
        if any(merged[c+'_f'].ne(merged[c+'_s']).any() for c in ['Selected_Model','Selected_Configuration']):raise StagingError('SELECTION_PROVENANCE','Selection metadata mismatch.')
        selection=repo.blob(raw)
    refs={role:repo.snapshot(path) for role,path in sorted((references or {}).items())}
    body={'schema_version':1,'forecast_scenario_id':spec['forecast_scenario_id'],'label':spec['label'],'experiment_decline_pct':spec['experiment_decline_pct'],
          'package_revision':1,'forecast_artifact':repo.blob(data),'selection_artifact':selection,'selection_provenance':'A_HANDOFF_SHA256' if selection else 'UNAVAILABLE',
          'references':refs,'reference_bundle_id':identity(refs),
          'package_status':'VALIDATED','official':False,'official_selection_status':'PENDING','statistics':stats,
          'provenance_status':'SAVED_OUTPUT_VERIFIED; HISTORICAL_INPUT_LIMITATIONS_RETAINED'}
    return repo.put('package',body)

def main():
    p=argparse.ArgumentParser();p.add_argument('--register',choices=['A','B'],required=True);p.add_argument('--forecast',required=True);p.add_argument('--selection');p.add_argument('--references',help='JSON role to allowlisted source path');a=p.parse_args()
    settings=StagingSettings.from_env();initialize(settings);repo=ScenarioRepository(settings)
    print(register(repo,a.register,a.forecast,selection_path=a.selection,references=json.loads(open(a.references).read()) if a.references else None))
if __name__=='__main__':main()
