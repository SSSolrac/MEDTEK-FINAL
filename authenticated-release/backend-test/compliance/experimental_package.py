"""Publish a new experimental package; never mutate or relabel frozen A/B."""
import json
import pandas as pd
from services.scenario_package import validate_forecast
from services.scenario_repository import identity

def publish(repo,parent_id,refresh_id,model,rows,configuration):
    parent=repo.get('package',parent_id);f=pd.DataFrame(rows).copy()
    family='SARIMA' if model=='SARIMA' else 'EXPONENTIAL_SMOOTHING'
    config=json.dumps({k:configuration[k] for k in ['sarima_order','sarima_seasonal_order']} if model=='SARIMA' else {k:configuration[k] for k in ['es_trend','es_seasonal','seasonal_periods']},sort_keys=True)
    for key,value in {'Selected_Model':family,'Selected_Configuration':config,'Final_Model_Used':family,'Final_Configuration_Used':config,'Final_Fit_Status':'READY','Fallback_Reason':None}.items():f[key]=value
    raw=f.to_csv(index=False).encode();_,statistics=validate_forecast(raw,products=f.Product_ID.nunique(),weeks=configuration['horizon'],start=f.Forecast_Week.min())
    body={'schema_version':1,'forecast_scenario_id':'EXPERIMENTAL_'+model+'_'+refresh_id,'label':'Authorized experimental refresh '+model,
        'experiment_decline_pct':None,'package_revision':1,'forecast_artifact':repo.blob(raw),'selection_artifact':None,'selection_provenance':'FIXED_CONFIG_NO_MODEL_SELECTION',
        'references':parent['references'],'reference_bundle_id':parent['reference_bundle_id'],'package_status':'VALIDATED','official':False,'official_selection_status':'PENDING',
        'statistics':statistics,'parent_package_id':parent_id,'refresh_result_id':refresh_id,'provenance_status':'EXPERIMENTAL_REFRESH; SOURCE_DECLARATIONS_NOT_INDEPENDENT_ERP_AUTHENTICATION'}
    return repo.put('package',body)
