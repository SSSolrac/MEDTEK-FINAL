from fastapi import APIRouter,Request
from api.schemas.staging import RecommendationResponse
from services.staging_result_repository import StagingResultRepository
from services.staging_dss_service import StagingDSSService
router=APIRouter()
@router.get('/simulation-runs/{result_id}/evaluation')
def evaluation(result_id:str,request:Request):return StagingDSSService(StagingResultRepository(request.app.state.repo)).evaluation(result_id)
@router.get('/simulation-runs/{result_id}/recommendation',response_model=RecommendationResponse)
def recommendation(result_id:str,request:Request):return StagingDSSService(StagingResultRepository(request.app.state.repo)).recommendation(result_id)
@router.get('/simulation-runs/{result_id}/assumptions')
def assumptions(result_id:str,request:Request):return StagingResultRepository(request.app.state.repo).assumptions(result_id)
