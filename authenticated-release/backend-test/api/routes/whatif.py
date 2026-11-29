"""Engineering fixture namespace, never normal forecast-result reporting."""
import os
from fastapi import APIRouter,Request,Body
from whatif.service import WhatIfService
from whatif.profiles import template,D
from whatif.fixtures import FIXTURE_ID
router=APIRouter(prefix='/whatif',tags=['Isolated What-If'])
def service(request):return WhatIfService(request.app.state.repo)
@router.get('/capabilities')
def capabilities(request:Request):
 return dict(engineering_enabled=os.getenv('MEDTEK_WHATIF_FIXTURES_ENABLED')=='1',forecast_execution_enabled=request.app.state.repo.settings.execution_enabled,official_activation=False,fixture_id=FIXTURE_ID,execution_classes={'ENGINEERING_FIXTURE':'EXPLICIT_OPT_IN_ONLY','CAPSTONE_EXPERIMENT':'REQUIRES_GOVERNED_SCOPE_PROFILE_NETWORK_AND_PERMIT','OPERATIONAL':'OUT_OF_SCOPE'},parameter_contract=D)
@router.get('/profile-template')
def profile_template():return template()
@router.post('/profiles')
def create_profile(request:Request,body:dict=Body(...)):return service(request).save_profile(body)
@router.get('/profiles/{profile_id}')
def get_profile(request:Request,profile_id:str):return dict(profile_id=profile_id,profile=service(request).get('profiles',profile_id))
@router.post('/runs')
def run(request:Request,body:dict=Body(...)):return service(request).run(body)
@router.get('/runs/{run_id}')
def result(request:Request,run_id:str):return service(request).result(run_id)
@router.get('/runs/{run_id}/export')
def export(request:Request,run_id:str):
 from fastapi.responses import Response
 from services.scenario_repository import canonical
 return Response(canonical(service(request).result(run_id)),media_type='application/json',headers={'Content-Disposition':f'attachment; filename="engineering-whatif-{run_id}.json"'})
@router.post('/sensitivity')
def sensitivity(request:Request,body:dict=Body(...)):return service(request).sensitivity(body)
