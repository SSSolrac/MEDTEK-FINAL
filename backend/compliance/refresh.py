"""Authorized experimental weekly refresh, separate from both frozen packages."""
import json,math
import pandas as pd
import numpy as np
from services.scenario_repository import identity
from services.staging_settings import StagingError
from compliance.october import fit_predict

def fit_horizon(train,model,config,horizon):
 if model=='SARIMA':
  from statsmodels.tsa.statespace.sarimax import SARIMAX
  fit=SARIMAX(train,order=tuple(config['sarima_order']),seasonal_order=tuple(config['sarima_seasonal_order']),enforce_stationarity=False,enforce_invertibility=False).fit(disp=False)
 else:
  from statsmodels.tsa.holtwinters import ExponentialSmoothing
  fit=ExponentialSmoothing(train,trend=config['es_trend'],seasonal=config['es_seasonal'],seasonal_periods=config['seasonal_periods'] if config['es_seasonal'] else None,initialization_method='estimated').fit()
 return list(map(float,fit.forecast(horizon)))

def refresh(rows,*,spec,predictor=None):
 fields={'cutoff','horizon','frequency','minimum_train_weeks','zero_absent_weeks','sarima_order','sarima_seasonal_order','es_trend','es_seasonal','seasonal_periods','source_hashes','evidence'}
 if set(spec)!=fields or spec['frequency']!='W-SUN' or type(spec['horizon']) is not int or not 1<=spec['horizon']<=52 or type(spec['minimum_train_weeks']) is not int or spec['minimum_train_weeks']<3:raise StagingError('REFRESH_SPEC','Explicit weekly fixed-configuration experiment required.')
 cutoff=pd.Timestamp(spec['cutoff'])
 if cutoff.dayofweek!=6 or cutoff!=cutoff.normalize():raise StagingError('REFRESH_CUTOFF','Complete Sunday cutoff required; no partial week or implicit date shift.')
 out={'status':'NOT_VERIFIED','spec':spec,'predictions':{},'failures':[],'excluded':[],'frozen_packages_replaced':False}
 if not spec['source_hashes'] or any(spec['evidence'].get(k) is not True for k in ['actuals_authenticated','point_in_time_eligibility','base_uom_authenticated','complete_week_coverage']):out['blocker']='AUTHENTICATED_POINT_IN_TIME_WEEKLY_SOURCE_REQUIRED';return out
 f=pd.DataFrame(rows)
 if not {'invoice_date','product_id','base_qty','base_uom','eligible'}<=set(f):raise StagingError('REFRESH_SOURCE','Normalized transaction contract required.')
 if not f.eligible.map(lambda x:type(x) is bool).all():raise StagingError('REFRESH_SOURCE','Boolean eligibility required.')
 if f.base_qty.map(lambda x:isinstance(x,(bool,np.bool_))).any() or f.base_uom.map(lambda x:not isinstance(x,str) or not x.strip()).any():raise StagingError('REFRESH_SOURCE','Explicit quantity and nonblank base unit required.')
 f['invoice_date']=pd.to_datetime(f.invoice_date,format='ISO8601').dt.normalize();f['base_qty']=pd.to_numeric(f.base_qty)
 if not np.isfinite(f.base_qty).all() or f.base_qty.lt(0).any():raise StagingError('REFRESH_SOURCE','Finite nonnegative source quantities required.')
 train=f[f.invoice_date.le(cutoff)&f.eligible]
 weeks=pd.date_range(cutoff+pd.Timedelta(days=7),periods=spec['horizon'],freq='W-SUN')
 for product,g in train.groupby('product_id',sort=True):
  if g.base_uom.isna().any() or g.base_uom.nunique()!=1:out['excluded'].append({'product':str(product),'reason':'BASE_UOM_NOT_UNIQUE'});continue
  g=g.set_index('invoice_date');series=g.base_qty.resample('W-SUN').sum();index=pd.date_range(series.index.min(),cutoff,freq='W-SUN');observed=set(g.index.to_period('W-SUN').end_time.normalize())
  if any(w not in observed for w in index) and spec['zero_absent_weeks'] is not True:out['excluded'].append({'product':str(product),'reason':'ABSENT_WEEK_ZERO_CONVENTION_NOT_APPROVED'});continue
  series=series.reindex(index,fill_value=0.)
  if len(series)<spec['minimum_train_weeks']:out['excluded'].append({'product':str(product),'reason':'INSUFFICIENT_TRAINING'});continue
  for model in ['SARIMA','ES']:
   try:
    pred=(predictor or fit_horizon)(series.copy(),model,spec,spec['horizon'])
    if len(pred)!=spec['horizon'] or any(type(q) not in {float,int} or not math.isfinite(q) or q<0 for q in pred):raise ValueError('Invalid prediction horizon/quantities; no clipping')
    out['predictions'].setdefault(model,[]).extend({'Product_ID':str(product),'Forecast_Week':w.date().isoformat(),'Forecast_Qty':float(q),'Base_UOM':str(g.base_uom.iloc[0]),'Model':model,'Training_Start_Week':series.index.min().date().isoformat(),'Training_End_Week':series.index.max().date().isoformat(),'Training_Weeks':len(series)} for w,q in zip(weeks,pred))
   except Exception as exc:out['failures'].append({'product':str(product),'model':model,'reason':str(exc)})
 out['status']='EXPERIMENTAL_REFRESH_COMPLETE' if out['predictions'] else 'NOT_VERIFIED';out['refresh_id']=identity(out);return out

def record(repo,spec_path,authorization_path,*,attest_recorded=False):
 if not attest_recorded:raise StagingError('REFRESH_AUTHORIZATION','Existing recorded authorization must be attested.',409)
 from pathlib import Path
 raw=repo.settings.source(Path(spec_path)).read_bytes();spec=json.loads(raw)
 if set(spec)!={'transactions_artifact','configuration'}:raise StagingError('REFRESH_SPEC','Exact refresh source/config required.')
 rows=json.loads(repo.artifact(spec['transactions_artifact']).read_text())
 for key in spec['configuration']['source_hashes']:repo.artifact(key)
 refresh(rows,spec=dict(spec['configuration'],evidence={})) # validates schema without fitting
 sid=repo.put('refresh_spec',spec);authraw=repo.settings.source(Path(authorization_path)).read_bytes();auth=json.loads(authraw)
 if set(auth)!={'spec_id','authorized_by','purpose'} or auth['spec_id']!=sid or not isinstance(auth['authorized_by'],str) or not auth['authorized_by'].strip() or auth['purpose']!='ISOLATED_EXPERIMENTAL_WEEKLY_REFRESH':raise StagingError('REFRESH_AUTHORIZATION','Authorization must bind this exact experimental source/config.')
 return {'spec_id':sid,'authorization_id':repo.put('refresh_authorization',dict(auth,source_artifact=repo.blob(authraw)))}

def run(repo,request,marts,parent_package_id=None):
 if set(request)!={'spec_id','authorization_id'}:raise StagingError('REFRESH_REQUEST','Exact experimental refresh request required.')
 spec=repo.get('refresh_spec',request['spec_id']);auth=repo.get('refresh_authorization',request['authorization_id']);repo.artifact(auth['source_artifact'])
 if auth['spec_id']!=request['spec_id']:raise StagingError('REFRESH_AUTHORIZATION','Mismatched refresh authorization.',409)
 rows=json.loads(repo.artifact(spec['transactions_artifact']).read_text());result=refresh(rows,spec=spec['configuration']);rid=repo.put('experimental_forecast_refresh',result);versions={};packages={}
 for model,records in result['predictions'].items():
  # A new experimental package identity; never claim these values belong to frozen A or B.
  derived=identity({'refresh_id':rid,'model':model})
  if parent_package_id:
   from compliance.experimental_package import publish
   derived=publish(repo,parent_package_id,rid,model,records,spec['configuration']);packages[model]=derived
  versions[model]=marts.publish('forecasting',records,lineage={'source_hashes':spec['configuration']['source_hashes'],'package_id':derived,'experimental_refresh_id':rid,'model':model,'official':False})['version']
 return {'status':'COMPLETED' if result['status']=='EXPERIMENTAL_REFRESH_COMPLETE' else 'BLOCKED','refresh_id':rid,'publications':versions,'package_ids':packages,'automatic_simulation_activation':False}
