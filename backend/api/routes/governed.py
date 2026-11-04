"""Read-only company previews and a strictly separate miniature execution endpoint."""
from fastapi import APIRouter,Request,Body
from governed.service import preview,run_fixture,get_result
from governed.adapter import SCOPES,VERSION
from services.staging_settings import StagingError
router=APIRouter(prefix='/governed',tags=['Governed experiment adapter'])
@router.get('/capabilities')
def capabilities():return dict(adapter_version=VERSION,execution_classes={'ENGINEERING_DEMO':'EXPLICIT_OPT_IN_SERVER_MINIATURE_ONLY','CAPSTONE_EXPERIMENT':'DENIED_NO_PERMIT','OFFICIAL_OPERATIONAL':'DISABLED'},scopes={k:dict(product_count=v[0],quantity=v[1],approved=False) for k,v in SCOPES.items()},official_scenario_selected=None,company_execution_enabled=False)
@router.get('/profiles/{network}/{scope}')
def profile(network:str,scope:str,variant:str='REFERENCE'):return preview(network,scope,variant)
@router.post('/runs')
def run(request:Request,body:dict=Body(...)):
 try:return run_fixture(body,request.app.state.repo.settings.root)
 except StagingError:raise
 except (ValueError,KeyError,TypeError,AssertionError,OSError) as exc:
  raise StagingError('GOVERNED_DEMO_INPUT_BLOCKED',str(exc),409) from exc
@router.get('/runs/{run_id}')
def result(request:Request,run_id:str):return get_result(run_id,request.app.state.repo.settings.root)

@router.post('/handoff/plans')
def handoff_plan(request:Request,body:dict=Body(...)):
 from governed.handoff import make_plan
 if set(body)!={'scope','seed','variant'}:raise StagingError('HANDOFF_REQUEST','Explicit scope, seed and variant required.',422)
 try:return make_plan(request.app.state.repo,**body)
 except StagingError:raise
 except (ValueError,KeyError,TypeError,AssertionError,OSError) as exc:raise StagingError('HANDOFF_INPUT_BLOCKED',str(exc),409) from exc

@router.get('/handoff/plans/{plan_id}')
def get_handoff_plan(request:Request,plan_id:str):
 from governed.handoff import current_plan
 return dict(current_plan(request.app.state.repo,plan_id),plan_id=plan_id)

@router.post('/handoff/validate')
def handoff_validate(request:Request,body:dict=Body(...)):
 from governed.handoff import validate_binding
 try:return validate_binding(request.app.state.repo,body)
 except StagingError:raise
 except (ValueError,KeyError,TypeError,AssertionError,OSError) as exc:raise StagingError('HANDOFF_INPUT_BLOCKED',str(exc),409) from exc
