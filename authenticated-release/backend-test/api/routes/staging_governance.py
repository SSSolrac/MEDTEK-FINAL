"""Proposals/readiness only. No public signoff, execution-enable or official activation."""
from fastapi import APIRouter,Request,Query
from api.schemas.staging import PolicyRequest,CandidateRequest,ScopeRequest,RuleRequest,FourCaseRequest
from services.scenario_policy_contract import ScenarioPolicyContract
from services.scenario_workload_service import ScenarioWorkloadService
from services.scenario_governance import ScenarioGovernance
from services.scenario_metrics import capabilities,reference_cost_diagnostics
from services.scenario_readiness import four_cases,blocked_evidence
from analytics.simulation.scoring_rules import manuscript_rule
router=APIRouter()
@router.post('/forecast-scenarios/{package_id}/policies',status_code=201)
def policy(package_id:str,body:PolicyRequest,request:Request):return ScenarioPolicyContract(request.app.state.repo).create(package_id,**body.model_dump())
@router.get('/policies/{policy_id}')
def get_policy(policy_id:str,request:Request):return ScenarioPolicyContract(request.app.state.repo).get(policy_id)
@router.get('/forecast-scenarios/{package_id}/policies')
def policies(package_id:str,request:Request):
    repo=request.app.state.repo;repo.get('package',package_id)
    return [ScenarioPolicyContract(repo).get(p['id']) for p in repo.list('policy') if p['package_id']==package_id]
@router.post('/forecast-scenarios/{package_id}/candidates',status_code=201)
def candidate(package_id:str,body:CandidateRequest,request:Request):return ScenarioWorkloadService(request.app.state.repo).prepare_candidate(package_id,**body.model_dump())
@router.get('/candidates/{candidate_id}')
def get_candidate(candidate_id:str,request:Request):return ScenarioWorkloadService(request.app.state.repo).candidate(candidate_id)
@router.get('/candidates/{candidate_id}/scope')
def scope(candidate_id:str,request:Request,offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000)):
    import json
    repo=request.app.state.repo;c=ScenarioWorkloadService(repo).candidate(candidate_id)
    s=json.loads(repo.artifact(c['scope_artifact']).read_text());rows=s.pop('scope_records')
    return dict(s,candidate_id=candidate_id,count=len(rows),offset=offset,limit=limit,records=rows[offset:offset+limit])
@router.post('/approval-requests',status_code=201)
def scope_request(body:ScopeRequest,request:Request):return ScenarioGovernance(request.app.state.repo).scope_request(**body.model_dump())
@router.get('/approval-requests/{request_id}')
def get_request(request_id:str,request:Request):return ScenarioGovernance(request.app.state.repo).request(request_id)
@router.post('/rule-requests',status_code=201)
def rule_request(body:RuleRequest,request:Request):return ScenarioGovernance(request.app.state.repo).rule_request(body.candidate_id)
@router.get('/rule-requests/{request_id}')
def get_rule_request(request_id:str,request:Request):return ScenarioGovernance(request.app.state.repo).request(request_id,'rule_request')
@router.get('/decision-rules')
def rules():return manuscript_rule()
@router.get('/forecast-scenarios/{package_id}/capabilities')
def metric_capabilities(package_id:str,request:Request):
    repo=request.app.state.repo;p=repo.get('package',package_id)
    return {'package_id':package_id,'definitions':capabilities(),'evidence_limits':blocked_evidence(p),'cost_reference':reference_cost_diagnostics(repo,package_id),'results_status':'RUN_SPECIFIC_NO_LEGACY_SUBSTITUTION'}
@router.post('/workflow-readiness')
def readiness(body:FourCaseRequest,request:Request):return four_cases(request.app.state.repo,**body.model_dump())
@router.get('/boundary-status')
def boundary(request:Request):
    repo=request.app.state.repo
    return {'official_selection_status':'PENDING','official_activation_supported':False,'execution_enabled':repo.settings.execution_enabled,
            'forecast_packages':[{'package_id':p['id'],'forecast_scenario_id':p['forecast_scenario_id'],'official':False} for p in repo.list('package')],
            'legacy_simulations':'NOT_REGISTERED_AS_REVISED_RESULTS','numerical_authorization':'EXACT_WORKLOAD_SIGNOFF_AND_PERMIT_REQUIRED'}
