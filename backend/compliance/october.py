"""Separate month-end September->October experiment. Never touches final forecasts."""
import math,json
import numpy as np
import pandas as pd
from services.scenario_repository import identity
from services.staging_settings import StagingError
DEFAULT={'frequency':'MS','sarima_order':[1,0,0],'sarima_seasonal_order':[0,0,0,12],
 'es_trend':None,'es_seasonal':None,'minimum_train_months':24,'zero_absent_months':False,'bias_sign':'prediction-minus-actual'}

def fit_predict(train,model,config):
 # No target, full source frame or selection artifact reaches these functions.
 if model=='SARIMA':
  from statsmodels.tsa.statespace.sarimax import SARIMAX
  result=SARIMAX(train,order=tuple(config['sarima_order']),seasonal_order=tuple(config['sarima_seasonal_order']),enforce_stationarity=False,enforce_invertibility=False).fit(disp=False)
 else:
  from statsmodels.tsa.holtwinters import ExponentialSmoothing
  result=ExponentialSmoothing(train,trend=config['es_trend'],seasonal=config['es_seasonal'],seasonal_periods=12 if config['es_seasonal'] else None,initialization_method='estimated').fit()
 return float(result.forecast(1).iloc[0])

def evaluate(rows,*,year,source_hashes,evidence,config=None,predictor=None):
 config=dict(DEFAULT if config is None else config)
 if set(config)!=set(DEFAULT) or config['frequency']!='MS' or type(config['minimum_train_months']) is not int or config['minimum_train_months']<3:raise StagingError('OCTOBER_CONFIG','Explicit month-end experiment configuration required.')
 if type(year) is not int or not 1900<year<2100 or not source_hashes:raise StagingError('OCTOBER_IDENTITY','Explicit year and source hashes required.')
 manifest={'year':year,'cutoff':f'{year}-09-30','target_start':f'{year}-10-01','target_end':f'{year}-10-31','source_hashes':source_hashes,'config':config,'evidence':evidence,'status':'NOT_VERIFIED','results':[],'failures':[],'excluded':[],'metrics':None,'period_basis':'ONE_OCTOBER_MONTH_TOTAL_PER_PRODUCT_BASE_UOM; NOT_WEEKLY_FINAL_FORECAST'}
 blockers=[k for k in ['actuals_authenticated','point_in_time_eligibility','base_uom_authenticated','complete_month_coverage'] if evidence.get(k) is not True]
 if blockers:manifest['blockers']=blockers;return manifest
 f=pd.DataFrame(rows)
 required={'invoice_date','product_id','base_qty','base_uom','eligible'}
 if not required<=set(f):raise StagingError('OCTOBER_SCHEMA','Transaction fields missing.')
 if not f.eligible.map(lambda x:type(x) is bool).all():raise StagingError('OCTOBER_ELIGIBILITY','Boolean eligibility required.')
 if f.base_qty.map(lambda x:isinstance(x,(bool,np.bool_))).any() or f.base_uom.map(lambda x:not isinstance(x,str) or not x.strip()).any():raise StagingError('OCTOBER_VALUES','Explicit numeric quantity and nonblank base unit required.')
 f['invoice_date']=pd.to_datetime(f.invoice_date,errors='raise',format='ISO8601').dt.normalize();f['base_qty']=pd.to_numeric(f.base_qty,errors='raise')
 if not np.isfinite(f.base_qty).all() or (f.base_qty<0).any() or f[['product_id','base_uom']].isna().any().any():raise StagingError('OCTOBER_VALUES','Invalid quantity or unit.')
 train=f[f.invoice_date.le(manifest['cutoff']) & f.eligible].copy();actual=f[f.invoice_date.between(manifest['target_start'],manifest['target_end']) & f.eligible].copy()
 manifest['excluded_rows']=int((~f.eligible).sum());manifest['training_rows']=len(train);manifest['target_rows']=len(actual)
 manifest['target_only_products']=sorted(str(x) for x in set(actual.product_id)-set(train.product_id))
 # Cohort and length are derived solely from training. October cannot select products or configurations.
 for product,g in train.groupby('product_id',sort=True):
  units=set(g.base_uom)
  if len(units)!=1:manifest['excluded'].append({'product':product,'reason':'MULTIPLE_TRAINING_BASE_UOMS'});continue
  unit=next(iter(units));g=g.set_index('invoice_date');series=g.base_qty.resample('MS').sum();end=pd.Timestamp(year,9,1)
  # Missing months are explicit; only approved complete coverage + zero convention permits filling.
  months=pd.date_range(series.index.min(),end,freq='MS');observed=set(g.index.to_period('M').astype(str));missing=[d for d in months if str(d.to_period('M')) not in observed]
  if missing and not config['zero_absent_months']:manifest['excluded'].append({'product':product,'reason':'ABSENT_MONTH_ZERO_ASSUMPTION_NOT_ENABLED'});continue
  series=series.reindex(months,fill_value=0.)
  if len(series)<config['minimum_train_months']:manifest['excluded'].append({'product':product,'reason':'INSUFFICIENT_PRE_CUTOFF_MONTHS','months':len(series)});continue
  target=actual[actual.product_id.eq(product)]
  if not target.empty and set(target.base_uom)!={unit}:manifest['excluded'].append({'product':product,'reason':'TARGET_BASE_UOM_MISMATCH'});continue
  if target.empty:manifest['excluded'].append({'product':product,'reason':'TARGET_OBSERVATION_MISSING'});continue
  truth=float(target.base_qty.sum());train_hash=identity({'dates':[d.isoformat() for d in series.index],'quantities':series.tolist()})
  for model in ['SARIMA','ES']:
   try:
    pred=(predictor or fit_predict)(series.copy(),model,dict(config))
    if not math.isfinite(pred) or pred<0:raise ValueError('Nonfinite or negative forecast; no silent clipping')
    manifest['results'].append({'product_id':str(product),'base_uom':unit,'model':model,'training_sha256':train_hash,'training_end':series.index.max().isoformat(),'actual_october':truth,'prediction_october':pred,'error':pred-truth})
   except Exception as exc:manifest['failures'].append({'product_id':str(product),'model':model,'reason':type(exc).__name__+': '+str(exc)})
 manifest['matched_products']=len({r['product_id'] for r in manifest['results']})
 manifest['metrics']={}
 for model in ['SARIMA','ES']:
  r=[r for r in manifest['results'] if r['model']==model];errors=[r['error'] for r in r]
  manifest['metrics'][model]={'matched_products':len(r),'MAE':float(np.mean(np.abs(errors))) if r else None,'RMSE':float(np.sqrt(np.mean(np.square(errors)))) if r else None,'forecast_bias':float(np.mean(errors)) if r else None,'MAPE':float(np.mean([abs(x['error'])/x['actual_october'] for x in r])*100) if r and all(x['actual_october']>0 for x in r) else None}
 common=set(r['product_id'] for r in manifest['results'] if r['model']=='SARIMA') & set(r['product_id'] for r in manifest['results'] if r['model']=='ES')
 manifest['paired_products']=len(common);manifest['comparison_basis']='Use common-product subset for model ranking; unpaired metrics do not establish superiority.'
 manifest['paired_metrics']={}
 for model in ['SARIMA','ES']:
  errors=[r['error'] for r in manifest['results'] if r['model']==model and r['product_id'] in common]
  manifest['paired_metrics'][model]={'MAE':float(np.mean(np.abs(errors))) if errors else None,'RMSE':float(np.sqrt(np.mean(np.square(errors)))) if errors else None,'forecast_bias':float(np.mean(errors)) if errors else None}
 manifest['status']='EVALUATED' if manifest['results'] else 'NOT_VERIFIED';manifest['experiment_id']=identity(manifest)
 return manifest
