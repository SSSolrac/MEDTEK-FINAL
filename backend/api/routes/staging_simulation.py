from fastapi import APIRouter,Request
from api.schemas.staging import JobRequest,JobResponse,ResultResponse
from services.saved_simulation_service import SavedSimulationService
from services.staging_result_repository import StagingResultRepository
from services.staging_dss_service import kpi_contract,cost_contract
router=APIRouter()
@router.post('/simulation-jobs',status_code=202,response_model=JobResponse)
def enqueue(body:JobRequest,request:Request):return SavedSimulationService(request.app.state.repo).enqueue(**body.model_dump())
@router.get('/simulation-jobs/{job_id}',response_model=JobResponse)
def job(job_id:str,request:Request):return SavedSimulationService(request.app.state.repo).jobs.get(job_id)
@router.get('/forecast-scenarios/{package_id}/simulation-runs',response_model=list[ResultResponse])
def runs(package_id:str,request:Request):return StagingResultRepository(request.app.state.repo).for_package(package_id)
@router.get('/simulation-runs/{result_id}',response_model=ResultResponse)
def result(result_id:str,request:Request,package_id:str|None=None):return StagingResultRepository(request.app.state.repo).get(result_id,package_id)
@router.get('/simulation-runs/{result_id}/kpis')
def kpis(result_id:str,request:Request):
    r=StagingResultRepository(request.app.state.repo).get(result_id)
    return {'result_id':result_id,'package_id':r['package_id'],'workload_id':r['workload_id'],'networks':[{'network':n['network'],'horizon_days':n['horizon_days'],'kpis':kpi_contract(n['kpis'])} for n in r['networks']]}
@router.get('/simulation-runs/{result_id}/costs')
def costs(result_id:str,request:Request):
    r=StagingResultRepository(request.app.state.repo).get(result_id)
    return {'result_id':result_id,'package_id':r['package_id'],'networks':[{'network':n['network'],'costs':cost_contract(n['costs'])} for n in r['networks']]}
