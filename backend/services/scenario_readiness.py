"""D16–D19/D22: explicit missing evidence and four-case readiness."""
from services.scenario_package import frame
from services.staging_settings import StagingError
from services.scenario_repository import identity


def blocked_evidence(package):
    return [
      {'task':'D16','status':'HOLD_UNTIL_SCOPE_DISPOSITION','value':None,'reason':'UNRESOLVED_IDENTITIES_UNITS_OR_INVENTORY_CANNOT_BE_CREATED'},
      {'task':'D17','status':'NOT_READY','value':None,'reason':'STRICT_COST_AND_SHIPPING_INPUTS_UNRESOLVED'},
      {'task':'D18','status':'NOT_READY','value':None,'reason':'NO_DEFENSIBLE_RESOURCE_CAPACITY_DENOMINATOR'},
      {'task':'D19','status':'AVAILABLE' if package.get('selection_artifact') else 'UNAVAILABLE','value':None,
       'artifact_id':package.get('selection_artifact'),'reason':'EXACT_SELECTION_HASH_ONLY; HISTORICAL_SOURCE_LIMITATIONS_RETAINED'}]


def validate_ledger(forecast,ledger):
    import numpy as np
    keys=['Product_ID','Forecast_Week']
    if ledger.duplicated(keys+['Region']).any():raise StagingError('SCOPE_DUPLICATE','Duplicate scope ledger key.')
    q=ledger.Regional_Forecast_Qty
    if not np.isfinite(q).all() or not q.ge(0).all():raise StagingError('SCOPE_QUANTITY','Invalid scope quantities.')
    actual=ledger.groupby(keys).Regional_Forecast_Qty.sum().sort_index()
    expected=forecast.set_index(keys).Forecast_Qty.sort_index()
    if not actual.index.equals(expected.index) or not np.isclose(actual,expected,atol=1e-6,rtol=0).all():
        raise StagingError('CONSERVATION','Scope must account for every forecast key and quantity.')


def four_cases(repo,left_candidate_id,right_candidate_id,left_workload_id=None,right_workload_id=None,
               left_approval_id=None,right_approval_id=None,left_permit_id=None,right_permit_id=None,
               left_result_id=None,right_result_id=None,seed=42):
    from services.scenario_workload_service import ScenarioWorkloadService
    from services.saved_simulation_service import SavedSimulationService
    from services.staging_result_repository import StagingResultRepository
    from services.staging_dss_service import kpi_contract,StagingDSSService
    from services.scenario_execution_contract import validate_permit
    svc=ScenarioWorkloadService(repo);rr=StagingResultRepository(repo)
    candidates=[svc.candidate(left_candidate_id),svc.candidate(right_candidate_id)]
    if candidates[0]['package_id']==candidates[1]['package_id']:raise StagingError('SCENARIO_PAIR','Choose two different forecast packages.')
    cases=[]
    for c,wid,aid,pid,rid in zip(candidates,[left_workload_id,right_workload_id],[left_approval_id,right_approval_id],
                                [left_permit_id,right_permit_id],[left_result_id,right_result_id]):
        p=repo.get('package',c['package_id']);result=rr.get(rid,c['package_id']) if rid else None
        if result:
            if wid and result['workload_id']!=wid:raise StagingError('LINEAGE_MISMATCH','Result differs from selected workload.',409)
            wid=result['workload_id']
        w=repo.get('workload',wid) if wid else None
        if w and (w.get('candidate_id')!=c['candidate_id'] or w['package_id']!=c['package_id']):
            raise StagingError('LINEAGE_MISMATCH','Workload does not belong to this candidate.',409)
        gates=[]
        if not w:gates=['APPROVED_SCOPE_REQUIRED','MODEL_ASSUMPTION_SIGNOFF_PENDING']+c['flow_gate_codes']
        elif not aid:gates=['WORKLOAD_APPROVAL_ID_REQUIRED']
        else:
            try:
                SavedSimulationService(repo).validated_workload(wid,aid)
                validate_permit(repo,pid,wid,aid,seed)
            except StagingError as exc:gates.append(exc.code)
        if not repo.settings.execution_enabled:gates.append('EXECUTION_DISABLED')
        if not pid:gates.append('EXPLICIT_EXECUTION_AUTHORIZATION_REQUIRED')
        decision=StagingDSSService(rr).recommendation(rid) if result else None
        for network in ['CENTRALIZED','DECENTRALIZED']:
            n=next(row for row in result['networks'] if row['network']==network) if result else None
            metrics={k['code']:k for k in kpi_contract(n['kpis'])} if n else {}
            cases.append({'forecast_scenario_id':p['forecast_scenario_id'],'package_id':c['package_id'],'candidate_id':c['candidate_id'],
              'network':network,'workload_status':w['status'] if w else 'CANDIDATE_PENDING_APPROVAL',
              'execution_status':'COMPLETED' if result else 'NOT_RUN','execution_enabled':repo.settings.execution_enabled,
              'numerical_readiness':'EXECUTED_WITH_REPORTED_LIMITATIONS' if result else 'BLOCKED' if gates else 'READY_FOR_AUTHORIZED_RUN',
              'approved_workload_id':wid,'result_id':rid,'strict_tlc':metrics.get('TOTAL_LOGISTICS_COST',{}).get('value'),
              'resource_utilization':metrics.get('RESOURCE_UTILIZATION',{}).get('value'),
              'recommended_network':decision['recommended_network'] if decision else None,
              'blockers':sorted(set(gates)),'evidence_origin':result.get('evidence_origin') if result else 'STATIC_NOT_RUN',
              'kpis':list(metrics.values()) if result else None})
    return {'official_selection_status':'PENDING','cases':cases,'same_reference_bundle':candidates[0]['reference_bundle_id']==candidates[1]['reference_bundle_id'],
            'same_scope_contract':candidates[0]['scope_id']==candidates[1]['scope_id'],'selection_basis':'EXPLICIT_IDS_NO_LATEST_OR_LEGACY_FALLBACK'}
