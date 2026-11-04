from fastapi import APIRouter,Request
from api.schemas.staging import ComparisonRequest
from services.scenario_comparison import ScenarioComparison
router=APIRouter()
@router.post('/comparisons')
def compare(body:ComparisonRequest,request:Request):return ScenarioComparison(request.app.state.repo).compare(**body.model_dump())
