"""Research preparation and miniature-only sensitivity; no company execution endpoint."""
from fastapi import APIRouter,Request,Body
from functools import wraps
from services.staging_settings import StagingError
router=APIRouter(prefix='/research',tags=['Research improvements'])
def guarded(fn):
 @wraps(fn)
 def call(*a,**kw):
  try:return fn(*a,**kw)
  except StagingError:raise
  except FileNotFoundError as e:raise StagingError('PRIVATE_EVIDENCE_REQUIRED','Verified private research evidence must be configured separately.',503) from e
  except (ValueError,KeyError,TypeError,AssertionError,OSError) as e:raise StagingError('RESEARCH_CONTRACT',str(e),422) from e
 return call
@router.get('/scope')
@guarded
def scope():
 from research.scope import analyze
 return analyze()
@router.get('/assumptions')
@guarded
def assumptions():
 from research.assumptions import register
 return register()
@router.post('/assumptions')
@guarded
def propose(request:Request,body:dict=Body(...)):
 from research.assumptions import proposal
 p=proposal(body);key=request.app.state.repo.put('research_assumption',p);return dict(p,record_id=key)
@router.get('/assumptions/{profile_id}')
@guarded
def assumption_version(profile_id:str,request:Request):
 return request.app.state.repo.get('research_assumption',profile_id)
@router.get('/kpi-contract')
def kpis():
 from research.kpis import CONTRACT,VERSION
 return dict(version=VERSION,definitions={k:dict(equation=v[0],unit=v[1],interpretation=v[2],status='PENDING_EXECUTION',value=None) for k,v in CONTRACT.items()},overall_weighted_score=None)
@router.get('/sensitivity/design')
def sensitivity_design():
 from research.sensitivity import design
 return design()
@router.post('/sensitivity/demo')
@guarded
def sensitivity_demo(request:Request,body:dict=Body(...)):
 from research.sensitivity import run
 result=run(body,request.app.state.repo.settings.root);key=request.app.state.repo.put('research_demo',result);return dict(result,record_id=key)
@router.get('/forecast-evidence/{scenario}')
@guarded
def forecast_evidence(scenario:str):
 from research.evidence import status
 return status(scenario)
@router.get('/approvals/{profile_hash}')
@guarded
def approvals(profile_hash:str,request:Request):
 from research.governance import template
 return dict(required_decisions=template(profile_hash),revisions=[x for x in request.app.state.repo.list('research_decision') if x['record']['profile_hash']==profile_hash],approved_external_mirrors=[x for x in request.app.state.repo.list('research_decision_mirror') if x['record']['profile_hash']==profile_hash],company_execution='DENIED')
@router.post('/approvals')
@guarded
def review(request:Request,body:dict=Body(...)):
 from research.governance import submit
 return submit(request.app.state.repo,body)
@router.post('/preparation')
@guarded
def preparation(request:Request,body:dict=Body(...)):
 from research.lifecycle import prepare
 if set(body)!={'scope','seed','variant'}:raise ValueError('EXACT_SCOPE_SEED_VARIANT_REQUIRED')
 return prepare(request.app.state.repo,**body)
@router.get('/export')
@guarded
def export():
 from research.scope import analyze
 from research.assumptions import register
 from research.evidence import status
 from research.sensitivity import design
 return dict(scope=analyze(),assumptions=register(),forecast_evidence=[status('A'),status('B')],sensitivity=design(),company_numerical_results=None,execution='DENIED')
