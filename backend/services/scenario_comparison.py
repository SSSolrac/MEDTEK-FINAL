import pandas as pd
from services.saved_forecast_service import SavedForecastService,records
from services.staging_result_repository import StagingResultRepository
from services.staging_dss_service import kpi_contract
from services.staging_settings import StagingError

def delta(left,right):return {'difference':None,'percent':None} if left is None or right is None else {'difference':right-left,'percent':None if left==0 else 100*(right-left)/left}

class ScenarioComparison:
    def __init__(self,repo):self.repo=repo
    def compare(self,left_package_id,right_package_id,left_result_id=None,right_result_id=None):
        service=SavedForecastService(self.repo);a=service.data(left_package_id);b=service.data(right_package_id)
        merged=a[['Product_ID','Forecast_Week','Forecast_Qty']].merge(b[['Product_ID','Forecast_Week','Forecast_Qty']],on=['Product_ID','Forecast_Week'],how='outer',suffixes=('_left','_right'),indicator=True,validate='one_to_one')
        matched=bool(merged._merge.eq('both').all())
        merged['difference']=merged.Forecast_Qty_right-merged.Forecast_Qty_left
        forecast={'same_keys':matched,'left_quantity':float(a.Forecast_Qty.sum()),'right_quantity':float(b.Forecast_Qty.sum()),
                  **delta(float(a.Forecast_Qty.sum()),float(b.Forecast_Qty.sum())),
                  'weekly_deltas':records(merged.groupby('Forecast_Week')[['Forecast_Qty_left','Forecast_Qty_right','difference']].sum().reset_index()) if matched else None,
                  'product_deltas':records(merged.groupby('Product_ID')[['Forecast_Qty_left','Forecast_Qty_right','difference']].sum().reset_index()) if matched else None,
                  'basis':'SAVED_DEMAND_SENSITIVITY_NOT_ACCURACY_OR_REVENUE'}
        logistics={'status':'UNAVAILABLE','reason_codes':['MATCHING_COMPLETED_RESULTS_REQUIRED'],'networks':None}
        if left_result_id or right_result_id:
            rr=StagingResultRepository(self.repo)
            left=rr.get(left_result_id,left_package_id) if left_result_id else None
            right=rr.get(right_result_id,right_package_id) if right_result_id else None
            if left and right:
                fields=['scope_id','reference_bundle_id','metric_definition_version','policy_version','code_sha256','environment_sha256','seed','approval_policy_version']
                if left.get('network_model_version') or right.get('network_model_version'):fields+=['network_model_version','network_profile_bundle_id']
                mismatch=[x for x in fields if left.get(x)!=right.get(x) or left.get(x) is None]
                if mismatch:logistics={'status':'UNAVAILABLE','reason_codes':['INCOMPATIBLE_RESULT_CONTRACT'],'confounders':mismatch,'networks':None}
                else:
                    out=[]
                    for network in ['CENTRALIZED','DECENTRALIZED']:
                        ln=next(x for x in left['networks'] if x['network']==network);rn=next(x for x in right['networks'] if x['network']==network)
                        if ln['horizon_days']!=rn['horizon_days']:raise StagingError('INCOMPATIBLE_HORIZON','Result horizons differ.',409)
                        lk={x['code']:x for x in kpi_contract(ln['kpis'])};rk={x['code']:x for x in kpi_contract(rn['kpis'])}
                        out.append({'network':network,'kpis':[{'code':code,**delta(lk[code]['value'],rk[code]['value']),'status':'UNAVAILABLE' if lk[code]['value'] is None or rk[code]['value'] is None else 'READY'} for code in lk]})
                    logistics={'status':'COMPATIBLE_RESULT_SCOPE','reason_codes':[],'networks':out}
        return {'left_package_id':left_package_id,'right_package_id':right_package_id,'official_selection_status':'PENDING','forecast':forecast,'logistics':logistics}
