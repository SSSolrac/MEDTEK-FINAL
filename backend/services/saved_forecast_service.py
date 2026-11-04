from services.scenario_package import frame
from services.staging_settings import StagingError

GEOGRAPHIC={'NCR','NORTH LUZON','CENTRAL LUZON','SOUTH LUZON','NORTH VISAYAS','SOUTH VISAYAS','MINDANAO'}

def records(f):return f.astype(object).where(f.notna(),None).to_dict('records')

class SavedForecastService:
    def __init__(self,repo):self.repo=repo
    def package(self,key):
        p=self.repo.get('package',key);self.repo.artifact(p['forecast_artifact'])
        from research.evidence import status,HASHES
        scenario=next((k for k,v in HASHES.items() if v==p['forecast_artifact']),None)
        return dict(p,package_id=key,forecast_evidence=status(scenario) if scenario else {'status':'UNAVAILABLE_UNREGISTERED_EVIDENCE_CONTRACT'})
    def data(self,key):
        p=self.package(key)
        return frame(self.repo.artifact(p['forecast_artifact']).read_bytes())
    def metadata(self,key,product):
        p=self.package(key);f=self.data(key);f=f[f.Product_ID.eq(product)]
        if f.empty:raise StagingError('PRODUCT_NOT_FOUND','Product not in selected scenario.',404)
        row=records(f)[0]
        fields=['Selected_Model','Selected_Configuration','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status','Fallback_Reason','Training_Start_Week','Training_End_Week','Training_Weeks']
        metrics=None
        if p['selection_artifact']:
            sel=frame(self.repo.artifact(p['selection_artifact']).read_bytes());sel=sel[sel.Product_ID.eq(product)]
            metrics=records(sel[[c for c in sel if c.endswith(('_MAE','_RMSE','_MAPE','_Forecast_Bias'))]])[0]
        return {'product_id':product,'model':{c:row.get(c) for c in fields},'backtest_metrics':metrics,'metrics_status':'READY' if metrics is not None else 'UNAVAILABLE','metrics_artifact':p['selection_artifact']}
    def forecasts(self,key,product=None,period=None,offset=0,limit=100,region=None,assessment_id=None):
        p=self.package(key);f=self.data(key)
        if product:f=f[f.Product_ID.eq(product)]
        if period:f=f[f.Forecast_Week.str.startswith(str(period)+'-')]
        basis='SAVED_PRODUCT_WEEK_FORECAST'
        if region:
            if not assessment_id:raise StagingError('ALLOCATION_NOT_BUILT','Regional exposure requires an explicit assessment.',409)
            a=self.repo.get('assessment',assessment_id)
            if a['package_id']!=key:raise StagingError('LINEAGE_MISMATCH','Assessment belongs to another package.',409)
            l=frame(self.repo.artifact(a['ledger_artifact']).read_bytes())
            l=l[l.Region.eq(region)]
            if product:l=l[l.Product_ID.eq(product)]
            if period:l=l[l.Forecast_Week.str.startswith(str(period)+'-')]
            f=l;qty='Regional_Forecast_Qty';basis='CONDITIONAL_EXISTING_HISTORICAL_SHARE_EXPOSURE_NOT_APPROVED_WORKLOAD'
        else:qty='Forecast_Qty'
        return {'package_id':key,'forecast_scenario_id':p['forecast_scenario_id'],'official_selection_status':'PENDING', 'basis':basis,'forecast_evidence':p['forecast_evidence'],
                'count':len(f),'quantity':float(f[qty].sum()),'offset':offset,'limit':limit,'records':records(f.iloc[offset:offset+limit])}
    def options(self,key):
        f=self.data(key)
        return {'package_id':key,'products':sorted(f.Product_ID.unique()),'periods':sorted(f.Forecast_Week.str[:4].unique()),
                'region_buckets':[{'label':x,'scope':'GEOGRAPHIC'} for x in sorted(GEOGRAPHIC)]+[{'label':'INTERCO','scope':'NON_GEOGRAPHIC'},{'label':'UNKNOWN_REGION','scope':'UNKNOWN'},{'label':'UNKNOWN_RESIDUAL','scope':'UNKNOWN'}]}
