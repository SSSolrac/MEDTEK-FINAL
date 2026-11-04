"""Adapters around inherited KPI/decision formulas; never invent a metric."""
import pandas as pd
import math
from analytics.simulation.kpi_contract import KPI_CODE_MAP
from analytics.simulation.recommendation import build_recommendation,build_manuscript_recommendation
from analytics.simulation.weighted_evaluation import build_weighted_evaluation
from services.saved_forecast_service import records
from services.staging_settings import StagingError
from services.scenario_repository import canonical

HEADLINE=['TOTAL_LOGISTICS_COST','LEAD_TIME','DELIVERY_SERVICE_LEVEL_OTIF','STOCKOUT_OCCURRENCE','ORDER_FULFILLMENT_RATE','PRODUCT_AVAILABILITY','RESOURCE_UTILIZATION']
NAMES={v:k for k,v in KPI_CODE_MAP.items()}

def kpi_contract(raw):
    mapped={}
    for row in raw:
        code=row.get('code') or row.get('KPI_Code') or KPI_CODE_MAP.get(row.get('KPI'))
        if code not in NAMES:raise StagingError('KPI_CODE','Unknown KPI code.')
        if code in mapped:raise StagingError('KPI_DUPLICATE','Duplicate KPI record.')
        mapped[code]=row
    out=[]
    for code in HEADLINE+['STOCKOUT_EVENT_RATE']:
        row=mapped.get(code,{})
        state=row.get('status',row.get('Status','NOT_READY'))
        value=row.get('value',row.get('Value'))
        # Strict output remains null when the source says not ready.
        if state!='READY':value=None
        elif value is None or isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0 or (code not in {'TOTAL_LOGISTICS_COST','LEAD_TIME','STOCKOUT_OCCURRENCE'} and value>100):
            raise StagingError('KPI_VALUE','READY KPI requires a finite valid value in its declared unit.')
        item={'code':code,'name':NAMES[code],'role':'headline' if code in HEADLINE else 'supporting',
              'weighted_criterion':code not in {'STOCKOUT_OCCURRENCE'},'value':value,'status':state,
              'unit':row.get('unit',row.get('Unit','PHP' if code=='TOTAL_LOGISTICS_COST' else 'days' if code=='LEAD_TIME' else 'events' if code=='STOCKOUT_OCCURRENCE' else '%')),
              'calculation_basis':row.get('Definition',row.get('calculation_basis')),'notes':row.get('Notes',row.get('notes')),
              'numerator':row.get('numerator'),'denominator':row.get('denominator'),
              'reason_code':None if state=='READY' else 'SOURCE_METRIC_UNAVAILABLE'}
        valid_units = {'PHP'} if code=='TOTAL_LOGISTICS_COST' else {'DAYS','DAY'} if code=='LEAD_TIME' else {'EVENTS','EVENT'} if code=='STOCKOUT_OCCURRENCE' else {'%','PERCENT','PERCENTAGE'}
        if str(item['unit']).upper() not in valid_units:
            raise StagingError('KPI_UNIT','KPI unit is inconsistent with its stable code.')
        canonical(item);out.append(item)
    return out

def cost_contract(rows):
    out=[]
    statuses={'Total_Logistics_Cost':'TLC_Status','Supplier_Inbound_Transportation_Cost':'Supplier_Inbound_Status',
              'Stock_Transfer_Transportation_Cost':'Stock_Transfer_Status','Customer_Delivery_Transportation_Cost':'Customer_Delivery_Transport_Status',
              'Inventory_Holding_Cost':'Inventory_Holding_Status','Facility_Warehouse_Cost':'Facility_Warehouse_Status',
              'Other_Approved_Logistics_Cost':'Other_Approved_Logistics_Status'}
    for row in rows:
        r=dict(row)
        for value,status in statuses.items():
            if value in r and r.get(status)!='READY':r[value]=None
        canonical(r);out.append(r)
    return out

def result_payload(results,workload,assumption_register=None):
    # Comparable costs must be built from these live result frames, never an old CSV.
    from analytics.simulation.comparable_cost import build_scenario_comparable_cost
    comparable = None
    if assumption_register is not None and all(all(k in r for k in ['_COST_FRAME','_COST_DETAIL_FRAME','_EVENT_FRAME']) for r in results):
        comparable = build_scenario_comparable_cost(pd.concat([r['_COST_FRAME'] for r in results],ignore_index=True),
            cost_details={r['Scenario']:r['_COST_DETAIL_FRAME'] for r in results},scenario_events={r['Scenario']:r['_EVENT_FRAME'] for r in results},
            assumption_register=assumption_register)
    networks=[]
    for r in results:
        networks.append({'network':r['Scenario'],'workload_hash':r['Demand_Workload_SHA256'],
            'kpis':kpi_contract(records(r['_KPI_FRAME'])),'costs':cost_contract(records(comparable[comparable.Scenario.eq(r['Scenario'])] if comparable is not None else r['_COST_FRAME'])),
            'horizon_days':r.get('Simulation_Horizon_Days'),'completion_event_last_day':r.get('Completion_Event_Last_Day'),'denominator_notes':'Declared demand horizon; event queue may drain beyond horizon.'})
    return {'networks':networks,'evidence_origin':'ISOLATED_STAGING_EXECUTION','scope_id':workload['scope_id'],
            'metric_definition_version':'EXISTING_KPI_V1','policy_version':workload['policy_version'],'reference_bundle_id':workload['reference_bundle_id']}

class StagingDSSService:
    def __init__(self,results):self.results=results
    def frames(self,result):
        ks=[];cs=[]
        for n in result['networks']:
            for k in kpi_contract(n['kpis']):ks.append({'Scenario':n['network'],'KPI_Code':k['code'],'Value':k['value'],'Status':k['status'],'Unit':k['unit']})
            for c in cost_contract(n['costs']):cs.append(dict(c,Scenario=n['network']))
        return pd.DataFrame(cs),pd.DataFrame(ks)
    def scoring_rule(self,result):
        from services.scenario_governance import scoring_rule_for_workload
        w=self.results.repo.get('workload',result['workload_id'])
        return scoring_rule_for_workload(self.results.repo,w)
    def evaluation(self,key):
        r=self.results.get(key);c,k=self.frames(r)
        # No approved rule scales supplied in phase1. Existing default requires all seven.
        return dict(build_weighted_evaluation(c,k,scoring_rule=self.scoring_rule(r)),result_id=key,package_id=r['package_id'])
    def recommendation(self,key):
        r=self.results.get(key);c,k=self.frames(r);e=build_weighted_evaluation(c,k,scoring_rule=self.scoring_rule(r))
        d=build_recommendation(c,k);final=build_manuscript_recommendation(c,k,evaluation=e)
        return {'result_id':key,'package_id':r['package_id'],'status':final.status,'recommended_network':final.recommended_scenario,
                'summary':final.recommendation_summary,'rationale':final.rationale,'evaluation_status':e['evaluation_status'],
                'centralized_score':e['centralized_score'],'decentralized_score':e['decentralized_score'],
                'diagnostic':d.as_dict(),'blockers':e['evaluation_blockers'],'official_selection_status':'PENDING'}
