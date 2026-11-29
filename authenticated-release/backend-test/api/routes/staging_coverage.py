from fastapi import APIRouter,Request,Query
from api.schemas.staging import AssessmentRequest,CoverageResponse
from services.scenario_workload_service import ScenarioWorkloadService
router=APIRouter()
@router.get('/forecast-scenarios/{package_id}/coverage',response_model=CoverageResponse)
def coverage(package_id:str,request:Request,assessment_id:str|None=None,offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000)):
    return ScenarioWorkloadService(request.app.state.repo).coverage(package_id,assessment_id,offset,limit)
@router.post('/forecast-scenarios/{package_id}/assessments',status_code=201)
def assess(package_id:str,body:AssessmentRequest,request:Request):return ScenarioWorkloadService(request.app.state.repo).assess(package_id)
@router.get('/assessments/{assessment_id}')
def assessment(assessment_id:str,request:Request):return dict(request.app.state.repo.get('assessment',assessment_id),assessment_id=assessment_id)
@router.get('/workloads/{workload_id}')
def workload(workload_id:str,request:Request):return dict(request.app.state.repo.get('workload',workload_id),workload_id=workload_id)
