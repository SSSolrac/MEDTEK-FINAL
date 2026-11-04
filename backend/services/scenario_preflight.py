"""Flow blockers and cost/decision limitations are deliberately separate."""
import pandas as pd
from analytics.simulation.validation import validate_simulation_inputs,production_ready

def preflight(demand,refs,*,approval_status='PENDING'):
    missing=[x for x in ['master','policy','hub_map','lead_times','satellite_policy'] if x not in refs]
    checks=[];ready=False
    if not missing:
        try:
            report=validate_simulation_inputs(demand,refs['policy'],refs['hub_map'],refs['master'],refs['lead_times'],refs['satellite_policy'])
            checks=report.astype(object).where(report.notna(),None).to_dict('records');ready=production_ready(report)
        except (ValueError,KeyError,TypeError) as exc:
            checks=[{'Check_ID':'INVALID_REFERENCE_CONTRACT','Status':'FAIL','Message':str(exc)[:300]}]
    blockers=[]
    if missing:blockers.append({'code':'REFERENCES_UNAVAILABLE','roles':missing})
    if not ready:blockers.append({'code':'LEGACY_EXECUTION_PREFLIGHT_NOT_READY'})
    if approval_status!='APPROVED':blockers.append({'code':'SCOPE_AND_MODEL_APPROVAL_PENDING'})
    return {'execution_ready':ready and approval_status=='APPROVED','flow_blockers':blockers,'checks':checks,
            'service_readiness':'NOT_RUN','cost_readiness':'NOT_READY','evaluation_status':'NOT_READY',
            'metric_limitations':['STRICT_TLC_COMPONENTS_UNRESOLVED','RESOURCE_CAPACITY_UNAVAILABLE','NORMALIZATION_NOT_APPROVED']}
