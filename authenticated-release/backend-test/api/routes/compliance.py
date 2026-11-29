"""Explicit compliance output marts and nonactivating readiness APIs."""
from pathlib import Path
from fastapi import APIRouter,Request,Query
from pydantic import BaseModel,ConfigDict
from compliance.marts import MartStore
from compliance.pipeline import Pipeline
from compliance.routing import topology_status
from compliance.evidence import FORMULAS,OVERLAPS,registry
from compliance.decision import policy
from services.staging_settings import StagingError
from api.schemas.staging import EvidenceID
router=APIRouter(prefix='/compliance')
class RunRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 package_id:EvidenceID
 mode:str='validate'

def mart(request):
 root=request.app.state.repo.settings.path('compliance')
 if not (root/'marts.db').is_file():raise StagingError('MART_NOT_BUILT','No compliance marts published.',404)
 return MartStore(root)
@router.get('/marts/{name}/versions')
def versions(name:str,request:Request):return {'mart':name,'versions':mart(request).versions(name)}
@router.get('/marts/{name}/{version}')
def version(name:str,version:str,request:Request,offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000)):return mart(request).get(name,version,offset,limit)
@router.post('/pipelines',status_code=201)
def pipeline(body:RunRequest,request:Request):
 if body.mode not in {'dry-run','validate','run'}:raise StagingError('PIPELINE_MODE','Unsupported pipeline mode.')
 return Pipeline(request.app.state.repo).run(package_id=body.package_id,mode=body.mode)
@router.get('/pipelines/{run_id}')
def run(run_id:str,request:Request):
 root=request.app.state.repo.settings.path('compliance')
 if not (root/'pipeline.db').exists():raise StagingError('PIPELINE_NOT_FOUND','No pipeline run.',404)
 return Pipeline(request.app.state.repo).get(run_id)
@router.get('/routing')
def routing():return topology_status()
@router.get('/kpi-definitions')
def formulas():return {'period':'Exact result horizon; missing/zero denominators yield NOT_READY','formulas':FORMULAS,'overlap_warnings':OVERLAPS,'weights_status':'BUSINESS_PROPOSAL_NOT_APPROVED'}
@router.get('/cost-evidence/{package_id}')
def costs(package_id:str,request:Request,offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000)):
 data=registry(request.app.state.repo,package_id);rows=data.pop('records');return dict(data,count=len(rows),offset=offset,limit=limit,records=rows[offset:offset+limit])
@router.get('/decision-policy')
def decision():return policy()
@router.get('/forecast-intent')
def intent():return {'intended_primary':'A_minus23_018','sensitivity':'B_minus19','official_selection_status':'PENDING','activation_authorized':False}
class WeightRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 weights:dict[str,float]
class CompareDecisionRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 result_id:EvidenceID
 policy_id:EvidenceID
@router.post('/decision-policies',status_code=201)
def policy_draft(body:WeightRequest,request:Request):
 p=policy(body.weights);key=request.app.state.repo.put('decision_policy_draft',p);return dict(p,draft_id=key)
@router.get('/decision-policies/{policy_id}')
def get_policy(policy_id:str,request:Request):return request.app.state.repo.get('decision_policy_draft',policy_id)
@router.post('/decision-comparisons')
def compare_decision(body:CompareDecisionRequest,request:Request):
 from compliance.decision import compare_saved_result
 repo=request.app.state.repo;return compare_saved_result(repo,body.result_id,repo.get('decision_policy_draft',body.policy_id))
@router.get('/dashboard',include_in_schema=True)
def dashboard():
 from fastapi.responses import HTMLResponse
 return HTMLResponse((Path(__file__).resolve().parents[2]/'compliance/dashboard.html').read_text())

@router.get('/routing/direct-readiness/{package_id}')
def direct_readiness(package_id:str,request:Request):
 from compliance.network_contract import readiness
 return readiness(request.app.state.repo,package_id)
